/** First passwords for new users: random, and easy to dictate or copy by hand. */

/** The API's minimum (auth/users/passwords.py). */
export const MIN_PASSWORD = 12

// No i, l, o, 0 or 1: on paper they look the same.
const LETTERS = 'abcdefghjkmnpqrstuvwxyz23456789'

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
