/** Tests for the receipt: complete, empty, or half written. */
import { expect, it } from 'vitest'

import { receiptOf } from './receipt'

it('is optional, but never half written', () => {
  expect(receiptOf({ type: '', number: ' ' })).toBeNull()
  expect(receiptOf({ type: 'BOLETA', number: '' })).toBeUndefined()
  expect(receiptOf({ type: '', number: 'B1' })).toBeUndefined()
  expect(receiptOf({ type: 'BOLETA', number: ' B1 ' })).toEqual({ type: 'BOLETA', number: 'B1' })
})
