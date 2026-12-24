/** Tests for delivery dates: Lima's day, the groups of the lists, and the maps link. */
import { describe, expect, it } from 'vitest'

import { groupByUrgency, mapsLink, todayInLima, urgencyOf } from './delivery'

describe('todayInLima', () => {
  it('is still the same day at 11 p.m. in Lima, when it is already tomorrow in UTC', () => {
    expect(todayInLima(new Date('2026-12-25T04:30:00Z'))).toBe('2026-12-24')
    expect(todayInLima(new Date('2026-12-25T05:00:00Z'))).toBe('2026-12-25')
  })
})

describe('urgencyOf', () => {
  it.each([
    ['2026-12-30', 'late'],
    ['2026-12-31', 'today'],
    ['2027-01-01', 'tomorrow'], // across the year
    ['2027-01-02', 'later'],
    [null, 'undated'],
  ])('%s is %s', (date, expected) => {
    expect(urgencyOf(date, '2026-12-31')).toBe(expected)
  })
})

describe('groupByUrgency', () => {
  it('puts the most urgent first, sorts by day and leaves out empty groups', () => {
    const items = [
      { id: 1, delivery_date: '2027-01-20' },
      { id: 2, delivery_date: null },
      { id: 3, delivery_date: '2026-12-01' },
      { id: 4, delivery_date: '2027-01-10' },
    ]
    const groups = groupByUrgency(items, '2026-12-31')
    expect(groups.map((group) => [group.urgency, group.items.map((item) => item.id)])).toEqual([
      ['late', [3]],
      ['undated', [2]],
      ['later', [4, 1]],
    ])
  })
})

describe('mapsLink', () => {
  it('escapes the address, so it cannot add other parameters', () => {
    expect(mapsLink('Av. Ejemplo 123 & #4, Lima')).toBe(
      'https://www.google.com/maps/search/?api=1&query=Av.%20Ejemplo%20123%20%26%20%234%2C%20Lima',
    )
  })
})
