"""Apply a read template to the catalog: all or nothing, with a "check only" mode (HU-10).

Decisions of 01/12 (docs/09):
- If any row has a problem, nothing is saved and every problem is reported.
- A SKU that already exists is updated; base unit and presentation factors never change.
- dry_run checks everything (including the database rules) and then rolls back.

The changes run in ONE transaction; the audit log gets one entry per product
and a summary entry for the import.
"""

from collections import defaultdict
from dataclasses import dataclass, field

from almacen_security import TokenClaims
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core.audit import service as audit
from core.catalog import repository as repo
from core.catalog.importer import ParsedTemplate, ProductRow
from core.catalog.models import (
    Brand,
    Category,
    Location,
    MinimumStock,
    Presentation,
    PriceTier,
    Product,
)
from core.excel import RowError


@dataclass
class ImportResult:
    """What happened (or would happen, in a dry run)."""

    dry_run: bool
    created: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    updated: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    errors: list[RowError] = field(default_factory=list)


class _Importer:
    """Holds the state of one import: the session, the user and what was found so far."""

    def __init__(self, session: Session, user: TokenClaims, result: ImportResult) -> None:
        self.session = session
        self.user = user
        self.result = result
        self.locations: dict[str, Location] = {}
        self.products: dict[str, Product] = {}

    def error(self, sheet: str, row: int, message: str) -> None:
        """Record a problem; the import will not be saved."""
        self.result.errors.append(RowError(sheet, row, message))

    # ---------- locations ----------

    def locations_sheet(self, parsed: ParsedTemplate) -> None:
        """Create new locations; existing ones (same name) keep their type."""
        for row in parsed.locations:
            location = self._find_by_name(Location, row.name)
            if location is None:
                location = Location(name=row.name, type=row.type, address=row.address)
                self.session.add(location)
                self.result.created["locations"] += 1
            elif location.type != row.type:
                self.error("Ubicaciones", row.row, "Ya existe con otro tipo: el tipo no se cambia")
                continue
            elif row.address and row.address != location.address:
                location.address = row.address
                self.result.updated["locations"] += 1
            self.locations[row.name.lower()] = location

    # ---------- products ----------

    def products_sheet(self, parsed: ParsedTemplate) -> None:
        """Create or update products by SKU; a new product gets its base presentation."""
        seen: set[str] = set()
        for row in parsed.products:
            key = row.sku.lower()
            if key in seen:
                self.error("Productos", row.row, f"El SKU {row.sku} está repetido en la hoja")
                continue
            seen.add(key)
            if row.cost is not None and not self.user.has("cost.view"):
                self.error("Productos", row.row, "Cargar costos requiere el permiso cost.view")
                continue
            product = self._product_by_sku(row.sku)
            if product is None:
                self._create_product(row)
            else:
                self._update_product(product, row)

    def _create_product(self, row: ProductRow) -> None:
        """New product plus its base presentation (factor 1, docs/09)."""
        if row.barcode and repo.barcode_taken(self.session, row.barcode):
            self.error("Productos", row.row, f"El código de barras {row.barcode} ya se usa")
            return
        product = Product(
            sku=row.sku,
            barcode=row.barcode,
            name=row.name,
            category_id=self._category(row).id,
            brand_id=self._brand(row),
            base_unit=row.base_unit,
            cost=row.cost,
            active=row.active,
        )
        self.session.add(product)
        self.session.flush()
        self.session.add(Presentation(product_id=product.id, name=row.base_unit, factor=1))
        self.products[row.sku.lower()] = product
        self.result.created["products"] += 1
        audit.record(
            self.session,
            self.user,
            "product.import",
            "product",
            product.id,
            after={"sku": row.sku, "name": row.name},
        )

    def _update_product(self, product: Product, row: ProductRow) -> None:
        """Update an existing product; its base unit never changes."""
        if product.base_unit != row.base_unit:
            self.error("Productos", row.row, "La unidad base de un producto no se cambia")
            return
        if row.barcode and repo.barcode_taken(
            self.session, row.barcode, exclude_product_id=product.id
        ):
            self.error("Productos", row.row, f"El código de barras {row.barcode} ya se usa")
            return
        before = {"name": product.name, "cost": str(product.cost), "active": product.active}
        product.barcode = row.barcode
        product.name = row.name
        product.category_id = self._category(row).id
        product.brand_id = self._brand(row)
        if row.cost is not None:
            product.cost = row.cost
        product.active = row.active
        self.products[row.sku.lower()] = product
        self.result.updated["products"] += 1
        audit.record(
            self.session,
            self.user,
            "product.import",
            "product",
            product.id,
            before,
            {"name": row.name, "cost": str(product.cost), "active": row.active},
        )

    def _category(self, row: ProductRow) -> Category:
        """The category with that name, created if it does not exist yet."""
        category = self._find_by_name(Category, row.category)
        if category is None:
            category = Category(name=row.category)
            self.session.add(category)
            self.session.flush()
            self.result.created["categories"] += 1
        return category

    def _brand(self, row: ProductRow) -> int | None:
        """The id of the brand with that name (created if needed), or None."""
        if not row.brand:
            return None
        brand = self._find_by_name(Brand, row.brand)
        if brand is None:
            brand = Brand(name=row.brand)
            self.session.add(brand)
            self.session.flush()
            self.result.created["brands"] += 1
        return brand.id

    # ---------- presentations and prices ----------

    def presentations_sheet(self, parsed: ParsedTemplate) -> None:
        """Create presentations or update their barcode; a factor never changes."""
        for row in parsed.presentations:
            product = self._product_by_sku(row.sku)
            if product is None:
                self.error("Presentaciones", row.row, f"El SKU {row.sku} no existe")
                continue
            presentation = self._presentation(product, row.name)
            if presentation is not None and presentation.factor != row.factor:
                self.error("Presentaciones", row.row, "El factor de una presentación no se cambia")
                continue
            if row.barcode and repo.barcode_taken(
                self.session,
                row.barcode,
                exclude_presentation_id=presentation.id if presentation else None,
            ):
                self.error(
                    "Presentaciones", row.row, f"El código de barras {row.barcode} ya se usa"
                )
                continue
            if presentation is None:
                self.session.add(
                    Presentation(
                        product_id=product.id, name=row.name, factor=row.factor, barcode=row.barcode
                    )
                )
                self.result.created["presentations"] += 1
            elif row.barcode != presentation.barcode:
                presentation.barcode = row.barcode
                self.result.updated["presentations"] += 1
        self.session.flush()

    def prices_sheet(self, parsed: ParsedTemplate) -> None:
        """Replace the tiers of every presentation that appears in "Precios"."""
        groups: dict[tuple[str, str], list] = defaultdict(list)
        for row in parsed.prices:
            groups[(row.sku.lower(), row.presentation)].append(row)
        for (_, name), rows in groups.items():
            product = self._product_by_sku(rows[0].sku)
            presentation = self._presentation(product, name) if product else None
            if presentation is None:
                self.error(
                    "Precios", rows[0].row, f"No existe la presentación {name} de {rows[0].sku}"
                )
                continue
            quantities = [r.min_quantity for r in rows]
            if len(set(quantities)) != len(quantities):
                self.error(
                    "Precios", rows[0].row, f"Cantidades repetidas para {rows[0].sku} {name}"
                )
                continue
            if 1 not in quantities:
                self.error(
                    "Precios", rows[0].row, f"Falta el precio desde 1 de {rows[0].sku} {name}"
                )
                continue
            before = {"tiers": [[t.min_quantity, str(t.price)] for t in presentation.price_tiers]}
            presentation.price_tiers.clear()
            self.session.flush()
            for row in sorted(rows, key=lambda r: r.min_quantity):
                presentation.price_tiers.append(
                    PriceTier(min_quantity=row.min_quantity, price=row.price)
                )
            self.result.updated["price_lists"] += 1
            audit.record(
                self.session,
                self.user,
                "price_tiers.import",
                "presentation",
                presentation.id,
                before,
                {"tiers": [[r.min_quantity, str(r.price)] for r in rows]},
            )
        self.session.flush()

    def check_every_presentation_has_a_price(self, parsed: ParsedTemplate) -> None:
        """Each active presentation of the imported products needs a price from 1 (rule 6)."""
        for row in parsed.products:
            product = self._product_by_sku(row.sku)
            if product is None:
                continue
            self.session.refresh(product, ["presentations"])
            for presentation in product.presentations:
                has_one = any(t.min_quantity == 1 for t in presentation.price_tiers)
                if presentation.active and not has_one:
                    self.error(
                        "Precios", 0, f"Falta el precio desde 1 de {row.sku} {presentation.name}"
                    )

    # ---------- minimum stock ----------

    def minimum_stock_sheet(self, parsed: ParsedTemplate) -> None:
        """Set the alert threshold of each product in each location."""
        for row in parsed.minimum_stock:
            product = self._product_by_sku(row.sku)
            location = self.locations.get(row.location.lower()) or self._find_by_name(
                Location, row.location
            )
            if product is None or location is None:
                missing = f"El SKU {row.sku}" if product is None else f"La ubicación {row.location}"
                self.error("Stock mínimo", row.row, f"{missing} no existe")
                continue
            self.session.flush()
            current = repo.get_minimum_stock(self.session, product.id, location.id)
            if current is None:
                self.session.add(
                    MinimumStock(
                        product_id=product.id, location_id=location.id, quantity=row.quantity
                    )
                )
                self.result.created["minimum_stock"] += 1
            else:
                current.quantity = row.quantity
                self.result.updated["minimum_stock"] += 1

    # ---------- lookups ----------

    def _find_by_name(self, model, name: str):
        """A category, brand or location by name, regardless of case."""
        return self.session.scalar(select(model).where(func.lower(model.name) == name.lower()))

    def _product_by_sku(self, sku: str) -> Product | None:
        """A product of this import or already in the database."""
        key = sku.lower()
        if key not in self.products:
            product = self.session.scalar(select(Product).where(func.lower(Product.sku) == key))
            if product is None:
                return None
            self.products[key] = product
        return self.products[key]

    def _presentation(self, product: Product, name: str) -> Presentation | None:
        """A presentation of the product by name."""
        return self.session.scalar(
            select(Presentation).where(
                Presentation.product_id == product.id, Presentation.name == name
            )
        )


def import_catalog(
    session: Session, user: TokenClaims, parsed: ParsedTemplate, dry_run: bool
) -> ImportResult:
    """Apply the file in one transaction; keep it only if there are no errors and not dry_run."""
    result = ImportResult(dry_run=dry_run, errors=list(parsed.errors))
    if result.errors:
        return result
    importer = _Importer(session, user, result)
    transaction = session.begin()
    try:
        importer.locations_sheet(parsed)
        session.flush()
        importer.products_sheet(parsed)
        importer.presentations_sheet(parsed)
        importer.prices_sheet(parsed)
        importer.check_every_presentation_has_a_price(parsed)
        importer.minimum_stock_sheet(parsed)
        session.flush()
        audit.record(
            session,
            user,
            "catalog.import",
            "catalog",
            "template",
            after={"created": dict(result.created), "updated": dict(result.updated)},
        )
    except IntegrityError:
        result.errors.append(RowError("Archivo", 0, "El archivo choca con datos existentes"))
    if result.errors or dry_run:
        transaction.rollback()
    else:
        transaction.commit()
    return result


__all__ = ["ImportResult", "import_catalog"]
