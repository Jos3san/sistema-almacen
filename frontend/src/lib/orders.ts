/**
 * Order rules the screen needs BEFORE confirming (RF-13), mirroring core.
 * Core recalculates everything when saving: these are only a preview.
 */

export interface Tier {
  min_quantity: number
  price: string
}

/** Price of the tier with the largest min_quantity <= quantity (docs/03 rule 6), or null. */
export function priceFor(tiers: Tier[], quantity: number): string | null {
  const fitting = tiers.filter((tier) => tier.min_quantity <= quantity)
  if (fitting.length === 0) return null
  return fitting.reduce((best, tier) => (tier.min_quantity > best.min_quantity ? tier : best)).price
}

/** A presentation can be sold when it is active and has a price from 1 (docs/09). */
export function sellable(presentation: { active: boolean; price_tiers: Tier[] }): boolean {
  return presentation.active && presentation.price_tiers.some((tier) => tier.min_quantity === 1)
}

/**
 * The first sellable presentation not used yet by another line of the same product
 * (core accepts each presentation once per order), or undefined if none is left.
 */
export function freePresentation<P extends { id: number; active: boolean; price_tiers: Tier[] }>(
  presentations: P[],
  used: number[],
): P | undefined {
  return presentations.find((item) => sellable(item) && !used.includes(item.id))
}

export interface DraftLine {
  productId: number
  factor: number
  quantity: number
}

/**
 * What each line would reserve now and what would stay "to get", in base units (rule 3).
 * Lines of the same product share its available stock, first line first, as core does.
 */
export function reservationPreview(
  lines: DraftLine[],
  available: (productId: number) => number,
): { reserved: number; shortage: number }[] {
  const left = new Map<number, number>()
  return lines.map((line) => {
    const base = line.quantity * line.factor
    const free = left.get(line.productId) ?? Math.max(0, available(line.productId))
    const reserved = Math.min(free, base)
    left.set(line.productId, free - reserved)
    return { reserved, shortage: base - reserved }
  })
}

/** Amount of a line: price x quantity, in cents to avoid float errors. Returns "12.50". */
export function lineAmount(price: string, quantity: number): string {
  const cents = Math.round(Number(price) * 100) * quantity
  return (cents / 100).toFixed(2)
}

/** Sum of amounts like "12.50", in cents. */
export function sumAmounts(amounts: string[]): string {
  const cents = amounts.reduce((total, amount) => total + Math.round(Number(amount) * 100), 0)
  return (cents / 100).toFixed(2)
}

/** S/ 1,234.50 (PEN). */
export function money(amount: string | number): string {
  return `S/ ${Number(amount).toLocaleString('en-US', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`
}

export const ORDER_STATUS: Record<string, string> = {
  PENDING: 'Pendiente',
  PREPARING: 'En preparación',
  PARTIALLY_DISPATCHED: 'Despachado parcial',
  DISPATCHED: 'Despachado',
  ON_THE_WAY: 'En camino',
  DELIVERED: 'Entregado',
  CANCELLED: 'Anulado',
}

export const PAYMENT_STATUS: Record<string, string> = {
  PENDING: 'Sin pago',
  PARTIAL: 'Adelanto',
  PAID: 'Pagado',
}

export const DELIVERY_MODE: Record<string, string> = {
  PICKUP: 'Recojo en tienda',
  OWN_DELIVERY: 'Reparto',
  AGENCY: 'Agencia',
}

export const PAYMENT_METHOD: Record<string, string> = {
  CASH: 'Efectivo',
  YAPE: 'Yape',
  TRANSFER: 'Transferencia',
}
