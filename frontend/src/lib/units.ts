/**
 * Quantities as the store says them: "3 cajones + 8 docenas", not "528 unidades".
 *
 * The stock is always kept in base units (docs/03 rule 5). Opening a box changes
 * nothing: these functions only decide how to show, or read, the same number.
 */

/** A way to count a product: its name and how many base units it brings. */
export interface Pack {
  id: number
  name: string
  factor: number
}

/** "CAJÓN" → "cajones", "CUARTO DE DOCENA" → "cuartos de docena". */
function plural(name: string): string {
  const [first, ...rest] = name.toLowerCase().split(' ')
  // "caja chica" has no safe automatic plural: better as it is than wrong.
  if (rest.length > 0 && rest[0] !== 'de') return name.toLowerCase()
  // Short names are usually abbreviations (KG, UND).
  if (first.length <= 3 || first.endsWith('s')) return name.toLowerCase()
  const plain = first.replace(/[áéíóú](?=n$)/, (letter) => 'aeiou'['áéíóú'.indexOf(letter)])
  return [/[aeiou]$/.test(first) ? `${first}s` : `${plain}es`, ...rest].join(' ')
}

/** "36 unidades", "1 pliego". text replaces the number, for example "−3". */
export function withUnit(quantity: number, unit: string, text = String(quantity)): string {
  return `${text} ${Math.abs(quantity) === 1 ? unit.toLowerCase() : plural(unit)}`
}

/**
 * Half and quarter packs exist to be SOLD, not to count what is on the shelf: nobody
 * says "1 cajón + 1 medio cajón + 2 docenas". They are known by their name.
 */
function isFraction(name: string): boolean {
  return /^(medi[oa]|cuarto|½|¼|1\/[24])( |$)/i.test(name.trim())
}

/** The packs to count with, largest first and without fractions. The base unit is last. */
export function countingPacks<P extends Pack>(packs: P[]): P[] {
  return packs
    .filter((pack) => pack.factor === 1 || !isFraction(pack.name))
    .sort((a, b) => b.factor - a.factor)
}

/** 461 with a box of 144 and a dozen → "3 cajones + 2 docenas + 5 unidades". */
export function packed(units: number, baseUnit: string, packs: Pack[]): string {
  const parts: string[] = []
  let rest = units
  for (const pack of countingPacks(packs)) {
    if (pack.factor < 2) continue
    const count = Math.floor(rest / pack.factor)
    if (count > 0) parts.push(withUnit(count, pack.name))
    rest -= Math.max(0, count) * pack.factor
  }
  if (rest !== 0 || parts.length === 0) parts.push(withUnit(rest, baseUnit))
  return parts.join(' + ')
}

/** "3 cajones + 2 docenas (456 unidades)"; only the units when there is no pack in it. */
export function packedWithTotal(units: number, baseUnit: string, packs: Pack[]): string {
  const text = packed(units, baseUnit, packs)
  const total = withUnit(units, baseUnit)
  return text === total ? total : `${text} (${total})`
}
