/** Tests for the order preview rules the screen shows before confirming (fictitious prices). */
import { describe, expect, it } from 'vitest'

import {
  freePresentation,
  lineAmount,
  money,
  priceFor,
  reservationPreview,
  sellable,
  sumAmounts,
} from './orders'

const tiers = [
  { min_quantity: 1, price: '5.00' },
  { min_quantity: 10, price: '4.50' },
  { min_quantity: 50, price: '4.00' },
]

describe('priceFor', () => {
  it('uses the tier with the largest minimum that the quantity reaches', () => {
    expect(priceFor(tiers, 1)).toBe('5.00')
    expect(priceFor(tiers, 9)).toBe('5.00')
    expect(priceFor(tiers, 10)).toBe('4.50')
    expect(priceFor(tiers, 120)).toBe('4.00')
  })

  it('does not depend on the order of the tiers', () => {
    expect(priceFor([...tiers].reverse(), 12)).toBe('4.50')
  })

  it('returns null when no tier fits', () => {
    expect(priceFor([], 3)).toBeNull()
    expect(priceFor([{ min_quantity: 5, price: '1.00' }], 3)).toBeNull()
  })
})

describe('sellable', () => {
  it('needs to be active and to have a price from 1', () => {
    expect(sellable({ active: true, price_tiers: tiers })).toBe(true)
    expect(sellable({ active: false, price_tiers: tiers })).toBe(false)
    expect(sellable({ active: true, price_tiers: [{ min_quantity: 10, price: '1' }] })).toBe(false)
  })
})

describe('freePresentation', () => {
  const presentations = [
    { id: 1, active: true, price_tiers: tiers },
    { id: 2, active: false, price_tiers: tiers },
    { id: 3, active: true, price_tiers: tiers },
  ]

  it('gives the first sellable presentation not used by another line', () => {
    expect(freePresentation(presentations, [])?.id).toBe(1)
    expect(freePresentation(presentations, [1])?.id).toBe(3)
  })

  it('gives nothing when every sellable presentation is used', () => {
    expect(freePresentation(presentations, [1, 3])).toBeUndefined()
  })
})

describe('reservationPreview', () => {
  it('reserves what is available and leaves the rest "to get", in base units', () => {
    const preview = reservationPreview([{ productId: 1, factor: 12, quantity: 2 }], () => 20)
    expect(preview).toEqual([{ reserved: 20, shortage: 4 }])
  })

  it('shares the stock of a product among its lines, first line first', () => {
    const preview = reservationPreview(
      [
        { productId: 1, factor: 12, quantity: 1 },
        { productId: 2, factor: 1, quantity: 3 },
        { productId: 1, factor: 1, quantity: 10 },
      ],
      (id) => (id === 1 ? 15 : 0),
    )
    expect(preview).toEqual([
      { reserved: 12, shortage: 0 },
      { reserved: 0, shortage: 3 },
      { reserved: 3, shortage: 7 },
    ])
  })

  it('treats a negative available as zero', () => {
    expect(reservationPreview([{ productId: 1, factor: 1, quantity: 2 }], () => -5)).toEqual([
      { reserved: 0, shortage: 2 },
    ])
  })
})

describe('amounts', () => {
  it('multiplies and sums in cents, without float errors', () => {
    expect(lineAmount('0.10', 3)).toBe('0.30')
    expect(lineAmount('4.50', 12)).toBe('54.00')
    expect(sumAmounts(['0.10', '0.20'])).toBe('0.30')
    expect(sumAmounts([])).toBe('0.00')
  })

  it('shows soles with two decimals and thousands separator', () => {
    expect(money('1234.5')).toBe('S/ 1,234.50')
    expect(money(0)).toBe('S/ 0.00')
  })
})
