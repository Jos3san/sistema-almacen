/** Tests for the Idempotency-Key generator. */
import { describe, expect, it } from 'vitest'

import { uuid } from './uuid'

describe('uuid', () => {
  it('makes a valid UUID v4, as core requires', () => {
    expect(uuid()).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/)
  })

  it('makes a different one each time', () => {
    expect(new Set(Array.from({ length: 100 }, uuid)).size).toBe(100)
  })
})
