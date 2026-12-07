"""The sale note: an A4 PDF of an order, to print or send by WhatsApp (UC-19, RF-15).

It is NOT a tax document: invoices are issued in the business's other system
(CLAUDE.md). It carries the order's number (decision 1 of orders) and always
shows the CURRENT quantities: what was closed or cancelled is no longer
charged (docs/03 rule 19).
"""

from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

from fpdf import FPDF

from core.catalog.public import CustomerInfo
from core.config import BusinessSettings
from core.orders.schemas import OrderOut

# Lima has no daylight saving time: UTC-5 all year. A fixed offset avoids
# depending on the operating system's time zone files inside the image.
LIMA = timezone(timedelta(hours=-5), "America/Lima")
DELIVERY = {"PICKUP": "Recojo en tienda", "OWN_DELIVERY": "Reparto", "AGENCY": "Agencia"}
PAYMENT = {"PENDING": "Pendiente", "PARTIAL": "Adelanto", "PAID": "Pagado"}


def _text(value: object) -> str:
    """Text the PDF's built-in font can print (Latin-1: Spanish letters work; others become ?)."""
    return str(value).encode("latin-1", "replace").decode("latin-1")


def money(amount: Decimal) -> str:
    """S/ 1,234.50 (PEN, two decimals)."""
    return f"S/ {amount:,.2f}"


def _quantity(kept: int, factor: int) -> str:
    """Kept quantity in the line's presentation; in base units if it is not whole."""
    whole, rest = divmod(kept, factor)
    return str(whole) if rest == 0 else f"{kept} u."


def render(order: OrderOut, customer: CustomerInfo | None, business: BusinessSettings) -> bytes:
    """Build the PDF of one order and return its bytes."""
    pdf = FPDF(format="A4")
    pdf.set_margins(15, 15, 15)
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_title(_text(f"Nota de venta {order.number:06d}"))
    _business(pdf, business)
    _order_details(pdf, order, customer)
    _lines(pdf, order)
    _totals(pdf, order)
    _footer(pdf, order)
    return bytes(pdf.output())


def _write_lines(pdf: FPDF, lines: list[str | None]) -> None:
    """One short line of text per item, skipping empty ones."""
    for line in lines:
        if line:
            pdf.cell(0, 5, _text(line), new_x="LMARGIN", new_y="NEXT")


def _business(pdf: FPDF, business: BusinessSettings) -> None:
    """Logo (if mounted), name, RUC, address and phone of the business."""
    if business.logo_path and business.logo_path.is_file():
        # Top right, inside a 40 x 20 mm box, keeping its proportions.
        pdf.image(str(business.logo_path), x=pdf.w - 55, y=15, w=40, h=20, keep_aspect_ratio=True)
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 7, _text(business.name), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    _write_lines(pdf, [f"RUC {business.ruc}", business.address, business.phone])
    pdf.ln(4)


def _order_details(pdf: FPDF, order: OrderOut, customer: CustomerInfo | None) -> None:
    """Number, date (Lima time), customer, delivery mode and seller."""
    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(0, 8, _text(f"NOTA DE VENTA N.º {order.number:06d}"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    document = phone = address = None
    if customer is not None:
        if customer.document_type:
            document = f"{customer.document_type}: {customer.document_number}"
        address = customer.address and f"Dirección: {customer.address}"
        phone = customer.phone and f"Teléfono: {customer.phone}"
    _write_lines(
        pdf,
        [
            f"Fecha: {order.created_at.astimezone(LIMA):%d/%m/%Y %H:%M}",
            f"Cliente: {order.customer_name}",
            document,
            address,
            phone,
            f"Entrega: {DELIVERY.get(order.delivery_mode, order.delivery_mode)}",
            f"Vendedor: {order.seller_name}",
        ],
    )
    pdf.ln(3)


def _lines(pdf: FPDF, order: OrderOut) -> None:
    """The products with their CURRENT quantity; fully closed lines are left out (rule 19)."""
    pdf.set_font("Helvetica", "", 9)
    with pdf.table(
        col_widths=(18, 92, 35, 35),
        text_align=("RIGHT", "LEFT", "RIGHT", "RIGHT"),
        line_height=6,
    ) as table:
        row = table.row()
        for heading in ("Cant.", "Descripción", "P. unit.", "Importe"):
            row.cell(_text(heading))
        for line in order.lines:
            kept = line.base_quantity - line.cancelled_quantity
            if kept == 0:
                continue
            row = table.row()
            row.cell(_quantity(kept, line.factor))
            row.cell(_text(f"{line.product_name} ({line.presentation_name})"))
            row.cell(money(line.unit_price))
            row.cell(money(line.amount))
    pdf.ln(2)


def _totals(pdf: FPDF, order: OrderOut) -> None:
    """Total, paid, what is owed and any balance in favor of the customer (rule 10)."""
    pdf.set_font("Helvetica", "B", 10)
    rows = [("Total", order.total), ("Pagado", order.paid), ("Saldo", order.balance_due)]
    if order.balance_in_favor > 0:
        rows.append(("Saldo a favor del cliente", order.balance_in_favor))
    for label, value in rows:
        pdf.cell(145, 6, _text(label), align="R")
        pdf.cell(35, 6, money(value), align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(0, 6, _text(f"Estado de pago: {PAYMENT[order.payment_status]}"))
    pdf.ln(8)


def _paragraph(pdf: FPDF, height: float, text: str) -> None:
    """A text that wraps, then back to the left margin on the next line."""
    pdf.multi_cell(0, height, _text(text), new_x="LMARGIN", new_y="NEXT")


def _footer(pdf: FPDF, order: OrderOut) -> None:
    """Pending products, notes, and that this is not a tax receipt."""
    if order.has_shortage:
        _paragraph(pdf, 5, "Incluye productos por conseguir: se entregan cuando llegue el stock.")
    if order.notes:
        _paragraph(pdf, 5, f"Observaciones: {order.notes}")
    pdf.ln(2)
    pdf.set_font("Helvetica", "I", 8)
    printed = datetime.now(UTC).astimezone(LIMA)
    _paragraph(
        pdf, 4, f"Este documento no es un comprobante de pago. Impreso el {printed:%d/%m/%Y %H:%M}."
    )
