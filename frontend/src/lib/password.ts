/** Passwords: the random first one of a new user, and the rules to change your own. */

/** The API's minimum (auth/users/passwords.py). */
export const MIN_PASSWORD = 12

// No i, l, o, 0 or 1: on paper they look the same.
const LETTERS = 'abcdefghjkmnpqrstuvwxyz23456789'

/** What is wrong when changing your own password, or null. The API checks the first two again. */
export function newPasswordProblem(current: string, next: string, repeated: string): string | null {
  if (!current) return 'Escribe tu contraseña actual.'
  if (next.length < MIN_PASSWORD) {
    return `La contraseña nueva necesita al menos ${MIN_PASSWORD} caracteres.`
  }
  if (next === current) return 'La contraseña nueva debe ser distinta de la actual.'
  return next === repeated ? null : 'Las dos contraseñas nuevas no son iguales.'
}

/** Four groups of four, such as "k7mq-9tzc-w3hd-ra8f" (about 79 bits: it cannot be guessed). */
export function generatePassword(): string {
  const chars: string[] = []
  while (chars.length < 16) {
    // Bytes over the last multiple are thrown away, so every character is equally likely.
    for (const byte of crypto.getRandomValues(new Uint8Array(32))) {
      if (byte < 256 - (256 % LETTERS.length) && chars.length < 16) {
        chars.push(LETTERS[byte % LETTERS.length])
      }
    }
  }
  return chars.join('').replace(/(.{4})(?=.)/g, '$1-')
}
