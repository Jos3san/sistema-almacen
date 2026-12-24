/**
 * Rules of the forms that move stock (receipts, transfers, adjustments), apart from
 * the screens. Core checks everything again: these only help before sending.
 */
import type { Schemas } from '../api/coreClient'
import { wholeNumber } from './products'
import { countingPacks, packedWithTotal } from './units'

/** A line being written: the product, its stock when it was chosen, and the quantity. */
export interface StockLine {
  key: number
  product: Schemas['ProductOut']
  stock: Schemas['ProductStockOut']
  presentationId: number
  /** As typed, in the chosen presentation. */
  quantity: string
  /** Only in a count, as typed: {presentation id: how many}. "3 boxes and 2 dozens". */
  counted?: Record<number, string>
}

/** Most units a line may move (the API has the same limit). */
const MAX_UNITS = 1_000_000

export const REASON: Record<string, string> = {
  LOSS: 'Pérdida',
  DAMAGE: 'Producto dañado',
  COUNT: 'Conteo',
  INITIAL_COUNT: 'Inventario inicial',
}

export const ADJUSTMENT_STATUS: Record<string, string> = {
  PENDING: 'Por aprobar',
  APPROVED: 'Aprobado',
  REJECTED: 'Rechazado',
}

function factorOf(line: StockLine): number {
  return line.product.presentations.find((item) => item.id === line.presentationId)?.factor ?? 1
}

/** The quantity of a line in base units, or null if it is not a whole number. */
export function unitsOf(line: StockLine): number | null {
  const quantity = wholeNumber(line.quantity)
  return quantity === null ? null : quantity * factorOf(line)
}

/** The first active presentation of the product not used yet, or undefined. */
export function nextPresentation(product: Schemas['ProductOut'], lines: StockLine[]) {
  const used = lines.map((line) => line.presentationId)
  return product.presentations.find((item) => item.active && !used.includes(item.id))
}

/** Units of the line's product as people say them: "3 cajones + 2 docenas (456 unidades)". */
export function inPacks(line: StockLine, units: number): string {
  return packedWithTotal(units, line.product.base_unit, line.stock.presentations)
}

function stockAt(line: StockLine, locationId: number | null) {
  return line.stock.locations.find((row) => row.location_id === locationId)
}

/** Physical units of the line's product in a location, when it was chosen. */
export function physicalAt(line: StockLine, locationId: number | null): number {
  return stockAt(line, locationId)?.physical ?? 0
}

/** Units free to move of the line's product in a location, when it was chosen. */
export function availableAt(line: StockLine, locationId: number | null): number {
  return stockAt(line, locationId)?.available ?? 0
}

/** {product id: base units}, adding the lines of the same product (2 boxes + 3 units). */
export function unitsByProduct(lines: StockLine[]): Map<number, number> {
  const totals = new Map<number, number>()
  for (const line of lines) {
    totals.set(line.product.id, (totals.get(line.product.id) ?? 0) + (unitsOf(line) ?? 0))
  }
  return totals
}

/** What is wrong with the lines, or null. limit gives the most units of each product. */
export function linesProblem(
  lines: StockLine[],
  limit?: (line: StockLine) => number,
): string | null {
  if (lines.length === 0) return 'Agrega al menos un producto.'
  for (const line of lines) {
    const units = unitsOf(line)
    if (units === null || units < 1) {
      return `${line.product.name}: escribe una cantidad entera desde 1.`
    }
    if (units > MAX_UNITS) return `${line.product.name}: la cantidad es demasiado grande.`
  }
  if (limit) {
    const totals = unitsByProduct(lines)
    const over = lines.find((line) => (totals.get(line.product.id) ?? 0) > limit(line))
    if (over) {
      return `${over.product.name}: solo hay ${inPacks(over, limit(over))}.`
    }
  }
  return null
}

// ---------- counts ----------

/** The packs of a count: one box to fill for each (boxes, dozens, units). */
export function packsToCount(line: StockLine) {
  return countingPacks(line.stock.presentations)
}

/** What was counted, in base units; null while nothing is written or something is wrong. */
export function countedUnits(line: StockLine): number | null {
  let total = 0
  let written = false
  for (const pack of packsToCount(line)) {
    const text = line.counted?.[pack.id]?.trim() ?? ''
    if (text === '') continue // an empty box is 0, if another one is written
    const count = wholeNumber(text)
    if (count === null) return null
    total += count * pack.factor
    written = true
  }
  return written ? total : null
}

/** Counted minus what the system had; null while the count is not complete. */
export function countDifference(line: StockLine, locationId: number | null): number | null {
  const counted = countedUnits(line)
  return counted === null ? null : counted - physicalAt(line, locationId)
}

/** What is wrong with a count, or null. 0 is valid: nothing was left. */
export function countProblem(lines: StockLine[], locationId: number | null): string | null {
  if (lines.length === 0) return 'Agrega al menos un producto.'
  const products = lines.map((line) => line.product.id)
  const repeated = lines.find((line, i) => products.indexOf(line.product.id) !== i)
  if (repeated) return `${repeated.product.name} está repetido: déjalo una sola vez.`
  for (const line of lines) {
    const difference = countDifference(line, locationId)
    if (difference === null) return `${line.product.name}: escribe cuánto contaste.`
    if (Math.abs(difference) > MAX_UNITS) {
      return `${line.product.name}: la cantidad es demasiado grande.`
    }
  }
  if (lines.every((line) => countDifference(line, locationId) === 0)) {
    return 'Todo coincide con el sistema: no hay nada que ajustar.'
  }
  return null
}

/** The lines of a count for the API: only the products that do not match. */
export function countLines(lines: StockLine[], locationId: number | null) {
  return lines
    .map((line) => ({
      product_id: line.product.id,
      quantity: countDifference(line, locationId) ?? 0,
    }))
    .filter((line) => line.quantity !== 0)
}

/** "+5" or "−3", for differences. */
export function signed(quantity: number): string {
  return quantity > 0 ? `+${quantity}` : `−${Math.abs(quantity)}`
}

/** "1 producto" or "3 productos". */
export function productCount(count: number): string {
  return count === 1 ? '1 producto' : `${count} productos`
}

/** "24/12/2026, 3:05 p. m." in Lima, whatever the phone's time zone. */
export function showMoment(moment: string): string {
  return new Date(moment).toLocaleString('es-PE', {
    timeZone: 'America/Lima',
    dateStyle: 'short',
    timeStyle: 'short',
  })
}
