/** Rules of the catalog forms (products, presentations, prices), apart from the screens. */
import { CoreError, type Schemas } from '../api/coreClient'
import { priceFor } from './orders'

/** A product as the form edits it: every field is text, empty = no data. */
export interface ProductDraft {
  sku: string
  name: string
  categoryId: string
  brandId: string
  baseUnit: string
  barcode: string
  cost: string
}

/** One price tier as the form edits it: "from this quantity, this price". */
export interface TierDraft {
  from: string
  price: string
}

export interface PresentationDraft {
  name: string
  factor: string
  barcode: string
}

export function productDraft(product?: Schemas['ProductOut']): ProductDraft {
  return {
    sku: product?.sku ?? '',
    name: product?.name ?? '',
    categoryId: product ? String(product.category.id) : '',
    brandId: product?.brand ? String(product.brand.id) : '',
    baseUnit: product?.base_unit ?? 'UNIDAD',
    barcode: product?.barcode ?? '',
    cost: product?.cost ?? '',
  }
}

/** "12,5" or "12.50" as "12.50" for the API, or null if it is not an amount with cents. */
export function amount(text: string): string | null {
  const clean = text.trim().replace(',', '.')
  if (!/^\d{1,10}(\.\d{1,2})?$/.test(clean)) return null
  const [whole, cents = ''] = clean.split('.')
  return `${Number(whole)}.${cents.padEnd(2, '0')}`
}

/** A whole number written with digits only, or null. "1.5" and "1e3" are not quantities. */
export function wholeNumber(text: string): number | null {
  return /^\d{1,8}$/.test(text.trim()) ? Number(text) : null
}

function barcodeProblem(text: string): string | null {
  if (!text.trim() || /^[0-9A-Za-z-]{4,32}$/.test(text.trim())) return null
  return 'El código de barras tiene de 4 a 32 letras, números o guiones, sin espacios.'
}

/** What is wrong with a product, or null. The API checks the same rules (docs/09). */
export function productProblem(draft: ProductDraft): string | null {
  if (!draft.sku.trim()) return 'Falta el SKU.'
  if (!draft.name.trim()) return 'Falta el nombre.'
  if (!draft.categoryId) return 'Elige la categoría.'
  if (!draft.baseUnit.trim()) return 'Falta la unidad base.'
  if (draft.cost.trim() && amount(draft.cost) === null) {
    return 'El costo debe ser un monto como 12.50.'
  }
  return barcodeProblem(draft.barcode)
}

/** What can change after creating a product. Without cost.view the cost is not sent. */
export function productBody(draft: ProductDraft, withCost: boolean) {
  return {
    name: draft.name.trim(),
    category_id: Number(draft.categoryId),
    brand_id: draft.brandId ? Number(draft.brandId) : null,
    barcode: draft.barcode.trim() || null,
    ...(withCost ? { cost: amount(draft.cost) } : {}),
  }
}

// ---------- presentations ----------

export function presentationProblem(draft: PresentationDraft): string | null {
  if (!draft.name.trim()) return 'Falta el nombre (CAJA, DOCENA…).'
  const factor = wholeNumber(draft.factor)
  if (factor === null || factor < 2 || factor > 100_000) {
    return 'Escribe cuántas unidades trae: un número entero desde 2.'
  }
  return barcodeProblem(draft.barcode)
}

// ---------- prices ----------

/** The tiers to edit; a presentation without prices starts with an empty one from 1. */
export function tierDrafts(tiers: Schemas['PriceTierOut'][]): TierDraft[] {
  if (tiers.length === 0) return [{ from: '1', price: '' }]
  return tiers.map((tier) => ({ from: String(tier.min_quantity), price: tier.price }))
}

/** What is wrong with the tiers, or null. There is always one from 1 (docs/03 rule 6). */
export function tiersProblem(tiers: TierDraft[]): string | null {
  const quantities = tiers.map((tier) => wholeNumber(tier.from))
  if (quantities.some((quantity) => quantity === null || quantity < 1)) {
    return 'Cada cantidad debe ser un número entero.'
  }
  if (!quantities.includes(1)) return 'Debe haber un precio desde 1.'
  if (new Set(quantities).size !== quantities.length) return 'Hay una cantidad repetida.'
  if (tiers.some((tier) => !(Number(amount(tier.price)) > 0))) {
    return 'Cada precio debe ser un monto mayor que cero, como 12.50.'
  }
  return null
}

/** The tiers for the API, sorted by quantity. Call it only when tiersProblem is null. */
export function tiersBody(tiers: TierDraft[]): Schemas['PriceTierIn'][] {
  return tiers
    .map((tier) => ({ min_quantity: Number(tier.from), price: amount(tier.price)! }))
    .sort((a, b) => a.min_quantity - b.min_quantity)
}

/**
 * Prices that are probably a typing mistake: buying more costs more per piece.
 * It only warns: the owner may want it.
 */
export function tiersWarning(tiers: TierDraft[]): string | null {
  if (tiersProblem(tiers) !== null) return null
  const sorted = tiersBody(tiers)
  const odd = sorted.find((tier, i) => i > 0 && Number(tier.price) > Number(sorted[i - 1].price))
  return odd ? `Ojo: desde ${odd.min_quantity} el precio sube en vez de bajar.` : null
}

/** What one base unit costs inside a box, "1.25"; null for the unit itself. */
export function pricePerUnit(price: string, factor: number): string | null {
  const value = amount(price)
  if (value === null || factor < 2) return null
  return (Number(value) / factor).toFixed(2)
}

/** The price shown in the list: the first active presentation with a price from 1. */
export function listPrice(product: Schemas['ProductOut']) {
  for (const presentation of product.presentations) {
    const price = presentation.active ? priceFor(presentation.price_tiers, 1) : null
    if (price !== null) return { name: presentation.name, price }
  }
  return null
}

// ---------- messages ----------

export const SAME_PRODUCT = 'Otro producto ya usa ese SKU o ese código de barras.'
export const SAME_PRESENTATION =
  'El producto ya tiene una presentación con ese nombre, o el código de barras ya se usa.'
export const SAME_NAME = 'Ya existe uno con ese nombre (puede estar inactivo).'

/** Deactivating is refused (422) while there is stock; anything else keeps its message. */
export function deactivateError(caught: unknown, stillHasStock: string): string {
  if (!(caught instanceof CoreError)) return 'Algo salió mal.'
  return caught.status === 422 ? stillHasStock : caught.message
}
