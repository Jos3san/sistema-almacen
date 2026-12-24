/** The boleta or factura being written, and what the API expects of it (RF-36). */
import type { Schemas } from '../api/coreClient'

export interface ReceiptDraft {
  type: '' | Schemas['ReceiptIn']['type']
  number: string
}

/** What the API expects: null without a receipt, undefined if it is half written. */
export function receiptOf(draft: ReceiptDraft): Schemas['ReceiptIn'] | null | undefined {
  const number = draft.number.trim()
  if (draft.type === '' && number === '') return null
  if (draft.type === '' || number === '') return undefined
  return { type: draft.type, number }
}
