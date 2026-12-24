/** Tests for showing quantities in boxes and dozens. */
import { describe, expect, it } from 'vitest'

import { countingPacks, packed, packedWithTotal, withUnit } from './units'

const PACKS = [
  { id: 1, name: 'UNIDAD', factor: 1 },
  { id: 2, name: 'CUARTO DE DOCENA', factor: 3 },
  { id: 3, name: 'DOCENA', factor: 12 },
  { id: 4, name: 'MEDIO CAJÓN', factor: 72 },
  { id: 5, name: 'CAJÓN', factor: 144 },
]

describe('packed', () => {
  it.each([
    [144, '1 cajón'],
    [132, '11 docenas'],
    [456, '3 cajones + 2 docenas'],
    [127, '10 docenas + 7 unidades'],
    [1, '1 unidad'],
    [0, '0 unidades'],
  ])('shows %i units as "%s"', (units, text) => {
    expect(packed(units, 'UNIDAD', PACKS)).toBe(text)
  })

  it('does not count with halves and quarters: 1 box and 8 dozens', () => {
    expect(packed(144 + 96, 'UNIDAD', PACKS)).toBe('1 cajón + 8 docenas')
    expect(countingPacks(PACKS).map((pack) => pack.name)).toEqual(['CAJÓN', 'DOCENA', 'UNIDAD'])
  })

  it('every way of showing it adds up to the same units', () => {
    const worth: Record<string, number> = { cajón: 144, docena: 12, unidad: 1 }
    const singular = (word: string) =>
      ({ cajones: 'cajón', docenas: 'docena', unidades: 'unidad' })[word] ?? word
    for (let units = 0; units < 1000; units++) {
      const total = packed(units, 'UNIDAD', PACKS)
        .split(' + ')
        .map((part) => part.split(' '))
        .reduce((sum, [count, word]) => sum + Number(count) * worth[singular(word)], 0)
      expect(total).toBe(units)
    }
  })

  it('a product without boxes shows only its units', () => {
    expect(packed(40, 'PLIEGO', [{ id: 1, name: 'PLIEGO', factor: 1 }])).toBe('40 pliegos')
  })
})

it('packedWithTotal adds the units only when they say something new', () => {
  expect(packedWithTotal(456, 'UNIDAD', PACKS)).toBe('3 cajones + 2 docenas (456 unidades)')
  expect(packedWithTotal(5, 'UNIDAD', PACKS)).toBe('5 unidades')
})

it('withUnit writes the plural, and leaves alone what it does not know', () => {
  expect(withUnit(2, 'CUARTO DE DOCENA')).toBe('2 cuartos de docena')
  expect(withUnit(2, 'CAJON')).toBe('2 cajones')
  expect(withUnit(2, 'CAJA CHICA')).toBe('2 caja chica')
  expect(withUnit(5, 'KG')).toBe('5 kg')
  expect(withUnit(-3, 'UNIDAD', '−3')).toBe('−3 unidades')
})
