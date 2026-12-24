/** Tests for the rules of the product, presentation and price forms. */
import { describe, expect, it } from 'vitest'

import { CoreError, type Schemas, messageFor } from '../api/coreClient'
import {
  amount,
  deactivateError,
  listPrice,
  presentationProblem,
  pricePerUnit,
  productBody,
  productDraft,
  productProblem,
  tierDrafts,
  tiersBody,
  tiersProblem,
  tiersWarning,
  wholeNumber,
} from './products'

const PEN = { ...productDraft(), sku: 'L-1', name: 'Lapicero', categoryId: '3' }

function product(presentations: Partial<Schemas['PresentationOut']>[]): Schemas['ProductOut'] {
  return {
    id: 1,
    sku: 'L-1',
    barcode: null,
    name: 'Lapicero',
    category: { id: 3, name: 'Escritura', active: true },
    brand: null,
    base_unit: 'UNIDAD',
    active: true,
    presentations: presentations.map((item, id) => ({
      id,
      name: 'UNIDAD',
      factor: 1,
      barcode: null,
      active: true,
      price_tiers: [],
      ...item,
    })),
  }
}

describe('amount', () => {
  it.each([
    ['12.5', '12.50'],
    ['12,50', '12.50'],
    [' 7 ', '7.00'],
    ['0012', '12.00'],
    ['9999999999.99', '9999999999.99'],
  ])('reads %s as %s, without floats', (text, expected) => {
    expect(amount(text)).toBe(expected)
  })

  it.each(['', '1.234', '1,234.50', '-1', '1e3', 'abc', '.5'])('rejects "%s"', (text) => {
    expect(amount(text)).toBeNull()
  })
})

describe('wholeNumber', () => {
  it('accepts only digits', () => {
    expect(wholeNumber(' 12 ')).toBe(12)
    for (const text of ['', '1.5', '1e3', '-1']) expect(wholeNumber(text)).toBeNull()
  })
})

describe('productProblem', () => {
  it('accepts a product without brand, barcode or cost', () => {
    expect(productProblem(PEN)).toBeNull()
  })

  it.each([
    [{ sku: ' ' }, 'Falta el SKU.'],
    [{ name: '' }, 'Falta el nombre.'],
    [{ categoryId: '' }, 'Elige la categoría.'],
    [{ baseUnit: '' }, 'Falta la unidad base.'],
    [{ cost: '1.234' }, 'El costo debe ser un monto como 12.50.'],
  ])('rejects %o', (change, message) => {
    expect(productProblem({ ...PEN, ...change })).toBe(message)
  })

  it('rejects a barcode with spaces', () => {
    expect(productProblem({ ...PEN, barcode: '775 123' })).toMatch(/código de barras/)
  })
})

describe('productBody', () => {
  it('sends the cost only to who may see it', () => {
    expect(productBody({ ...PEN, cost: '2,5' }, true)).toMatchObject({ cost: '2.50' })
    expect(productBody({ ...PEN, cost: '2,5' }, false)).not.toHaveProperty('cost')
  })

  it('an empty cost, brand and barcode are null', () => {
    expect(productBody(PEN, true)).toEqual({
      name: 'Lapicero',
      category_id: 3,
      brand_id: null,
      barcode: null,
      cost: null,
    })
  })
})

describe('presentationProblem', () => {
  it('a box brings 2 units or more, whole', () => {
    const box = { name: 'CAJA', factor: '12', barcode: '' }
    expect(presentationProblem(box)).toBeNull()
    for (const factor of ['', '0', '1', '1.5', '100001']) {
      expect(presentationProblem({ ...box, factor })).toMatch(/entero desde 2/)
    }
  })
})

describe('prices', () => {
  it('start with an empty price from 1', () => {
    expect(tierDrafts([])).toEqual([{ from: '1', price: '' }])
  })

  it.each([
    [[{ from: '2', price: '1' }], 'Debe haber un precio desde 1.'],
    [
      [
        { from: '1', price: '2' },
        { from: '01', price: '1' },
      ],
      'Hay una cantidad repetida.',
    ],
    [[{ from: '1', price: '0' }], 'Cada precio debe ser un monto mayor que cero, como 12.50.'],
    [[{ from: '1', price: '' }], 'Cada precio debe ser un monto mayor que cero, como 12.50.'],
    [[{ from: '', price: '1' }], 'Cada cantidad debe ser un número entero.'],
  ])('rejects %o', (tiers, message) => {
    expect(tiersProblem(tiers)).toBe(message)
  })

  it('are sent sorted by quantity', () => {
    const tiers = [
      { from: '12', price: '0,9' },
      { from: '1', price: '1' },
    ]
    expect(tiersProblem(tiers)).toBeNull()
    expect(tiersBody(tiers)).toEqual([
      { min_quantity: 1, price: '1.00' },
      { min_quantity: 12, price: '0.90' },
    ])
  })

  it('warn when buying more costs more', () => {
    const first = { from: '1', price: '1.00' }
    expect(tiersWarning([first, { from: '12', price: '9.00' }])).toMatch(/desde 12/)
    expect(tiersWarning([first, { from: '12', price: '0.90' }])).toBeNull()
    expect(tiersWarning([{ from: '1', price: '' }])).toBeNull()
  })

  it('show what each unit of a box costs', () => {
    expect(pricePerUnit('15.00', 12)).toBe('1.25')
    expect(pricePerUnit('15.00', 1)).toBeNull()
    expect(pricePerUnit('', 12)).toBeNull()
  })
})

describe('listPrice', () => {
  const tier = (price: string) => [{ min_quantity: 1, price }]

  it('is the first active presentation with a price', () => {
    const pen = product([
      { price_tiers: [] },
      { name: 'CAJA', price_tiers: tier('9.00'), active: false },
      { name: 'DOCENA', price_tiers: tier('10.00') },
    ])
    expect(listPrice(pen)).toEqual({ name: 'DOCENA', price: '10.00' })
  })

  it('is null when it cannot be sold yet', () => {
    expect(listPrice(product([{}]))).toBeNull()
  })
})

describe('deactivateError', () => {
  it('explains the stock only when the rule refused it (422)', () => {
    const error = (status: number) => new CoreError(status, messageFor(status))
    expect(deactivateError(error(422), 'Tiene stock')).toBe('Tiene stock')
    expect(deactivateError(error(0), 'Tiene stock')).toBe(messageFor(0))
  })
})
