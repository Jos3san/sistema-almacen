/** Tests for the rules of the forms that move stock. */
import { describe, expect, it } from 'vitest'

import {
  type StockLine,
  availableAt,
  countDifference,
  countLines,
  countProblem,
  countedUnits,
  linesProblem,
  nextPresentation,
  signed,
  unitsByProduct,
  unitsOf,
} from './stock'

const STORE = 1
const UNIT = 10
const BOX = 11

/** A pencil sold by unit and by box of 12, with 40 in the store (5 reserved). */
function line(quantity: string, change: Partial<StockLine> = {}): StockLine {
  const presentation = (id: number, name: string, factor: number, active = true) => ({
    id,
    name,
    factor,
    barcode: null,
    active,
    price_tiers: [],
  })
  return {
    key: 1,
    presentationId: UNIT,
    quantity,
    product: {
      id: 7,
      sku: 'L-1',
      barcode: null,
      name: 'Lápiz',
      category: { id: 1, name: 'Útiles', active: true },
      brand: null,
      base_unit: 'UNIDAD',
      active: true,
      presentations: [
        presentation(UNIT, 'UNIDAD', 1),
        presentation(BOX, 'CAJA', 12),
        presentation(12, 'VIEJA', 6, false),
      ],
    },
    stock: {
      product_id: 7,
      sku: 'L-1',
      name: 'Lápiz',
      base_unit: 'UNIDAD',
      presentations: [
        { id: BOX, name: 'CAJA', factor: 12 },
        { id: UNIT, name: 'UNIDAD', factor: 1 },
      ],
      locations: [
        {
          location_id: STORE,
          location_name: 'Tienda',
          physical: 40,
          reserved: 5,
          available: 35,
          minimum: null,
          below_minimum: false,
        },
      ],
    },
    ...change,
  }
}

describe('units', () => {
  it('a box counts as the units it brings', () => {
    expect(unitsOf(line('2', { presentationId: BOX }))).toBe(24)
    expect(unitsOf(line('1.5'))).toBeNull()
  })

  it('adds the lines of the same product', () => {
    const lines = [line('2', { presentationId: BOX }), line('3', { key: 2 })]
    expect(unitsByProduct(lines).get(7)).toBe(27)
  })

  it('offers each active presentation once', () => {
    const { product } = line('1')
    expect(nextPresentation(product, [])?.id).toBe(UNIT)
    expect(nextPresentation(product, [line('1')])?.id).toBe(BOX)
    const both = [line('1'), line('1', { presentationId: BOX })]
    expect(nextPresentation(product, both)).toBeUndefined()
  })
})

describe('linesProblem', () => {
  it('needs a product and whole quantities', () => {
    expect(linesProblem([])).toBe('Agrega al menos un producto.')
    for (const quantity of ['', '0', '1.5', '-2']) {
      expect(linesProblem([line(quantity)])).toMatch(/cantidad entera desde 1/)
    }
    expect(linesProblem([line('100000', { presentationId: BOX })])).toMatch(/demasiado grande/)
    expect(linesProblem([line('5')])).toBeNull()
  })

  it('compares the TOTAL of a product with what is available, not each line', () => {
    const limit = (item: StockLine) => availableAt(item, STORE)
    const boxes = line('2', { presentationId: BOX }) // 24 units
    expect(linesProblem([boxes, line('11', { key: 2 })], limit)).toBeNull()
    expect(linesProblem([boxes, line('12', { key: 2 })], limit)).toMatch(
      /solo hay 2 cajas \+ 11 unidades \(35 unidades\)/,
    )
  })
})

describe('counts', () => {
  const count = (units: string, boxes = '', change: Partial<StockLine> = {}) =>
    line('', { counted: { [UNIT]: units, [BOX]: boxes }, ...change })

  it('add boxes and loose units, without multiplying by hand', () => {
    expect(countedUnits(count('1', '3'))).toBe(37)
    expect(countedUnits(count('', '3'))).toBe(36)
    expect(countedUnits(count('0'))).toBe(0)
  })

  it('are not complete when nothing is written or a number is wrong', () => {
    expect(countedUnits(line(''))).toBeNull()
    expect(countedUnits(count('', ''))).toBeNull()
    expect(countedUnits(count('1.5', '3'))).toBeNull()
  })

  it('compare with the physical stock: what is reserved is still on the shelf', () => {
    expect(countDifference(count('1', '3'), STORE)).toBe(-3)
    expect(countDifference(count('0'), STORE)).toBe(-40)
  })

  it('a product without stock in the location starts from 0', () => {
    expect(countDifference(count('5'), 99)).toBe(5)
  })

  it('send only the differences', () => {
    const other = count('40', '', { key: 2 })
    other.product = { ...other.product, id: 8 }
    expect(countLines([count('37'), other], STORE)).toEqual([{ product_id: 7, quantity: -3 }])
  })

  it.each([
    [[], /Agrega/],
    [[count('')], /cuánto contaste/],
    [[count('4', '3')], /Todo coincide/],
    [[count('1'), count('2', '', { key: 2 })], /repetido/],
  ])('rejects %#', (lines, message) => {
    expect(countProblem(lines, STORE)).toMatch(message)
  })

  it('accepts 0: nothing was left', () => {
    expect(countProblem([count('0')], STORE)).toBeNull()
  })
})

it('signed shows the direction', () => {
  expect([signed(5), signed(-3)]).toEqual(['+5', '−3'])
})
