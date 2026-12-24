/** Tests for the generated first password and for changing your own. */
import { describe, expect, it } from 'vitest'

import { MIN_PASSWORD, generatePassword, newPasswordProblem } from './password'

describe('newPasswordProblem', () => {
  it.each([
    ['', 'una-frase-larga', 'una-frase-larga', 'Escribe tu contraseña actual.'],
    ['actual-123456', 'corta', 'corta', 'al menos 12 caracteres'],
    ['actual-123456', 'actual-123456', 'actual-123456', 'distinta de la actual'],
    ['actual-123456', 'una-frase-larga', 'una-frase-larg', 'no son iguales'],
  ])('%s → %s, %s', (current, next, repeated, message) => {
    expect(newPasswordProblem(current, next, repeated)).toContain(message)
  })

  it('accepts a different one, long enough and repeated', () => {
    expect(newPasswordProblem('x', 'una-frase-larga', 'una-frase-larga')).toBeNull()
  })
})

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
