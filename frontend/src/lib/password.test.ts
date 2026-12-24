/** Tests for the generated first password. */
import { describe, expect, it } from 'vitest'

import { MIN_PASSWORD, generatePassword } from './password'

describe('generatePassword', () => {
  it('is long enough and has no characters that look alike', () => {
    for (let i = 0; i < 200; i++) {
      const password = generatePassword()
      expect(password).toMatch(/^([a-z2-9]{4}-){3}[a-z2-9]{4}$/)
      expect(password).not.toMatch(/[ilo01]/)
      expect(password.length).toBeGreaterThanOrEqual(MIN_PASSWORD)
    }
  })

  it('does not repeat', () => {
    expect(new Set(Array.from({ length: 200 }, generatePassword)).size).toBe(200)
  })
})
