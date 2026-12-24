/** Register a payment of an order (UC-20): from the order, or from its delivery. */
import { type FormEvent, useRef, useState } from 'react'

import { type CoreError, type Schemas, mayHaveBeenSaved } from '../api/coreClient'
import { PAYMENT_METHOD } from '../lib/orders'
import { uuid } from '../lib/uuid'
import { buttonClass, inputClass } from './Screen'

export function PaymentForm({
  canCorrect,
  busy,
  onSubmit,
}: {
  canCorrect: boolean
  busy: boolean
  /** Resolves to null when the payment was saved, or to the error. */
  onSubmit: (body: Schemas['PaymentIn'], key: string) => Promise<CoreError | null>
}) {
  const [amount, setAmount] = useState('')
  const [method, setMethod] = useState<Schemas['PaymentIn']['method']>('CASH')
  const [notes, setNotes] = useState('')
  // One key per payment (DT-9): if the answer is lost, resending does not charge twice.
  const idempotencyKey = useRef(uuid())
  const value = Number(amount)
  const negative = value < 0
  // A negative payment corrects a mistake: only the owner, and always with a note (docs/09).
  const valid =
    /^-?\d+(\.\d{1,2})?$/.test(amount) &&
    value !== 0 &&
    (!negative || (canCorrect && notes.trim() !== ''))

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!valid) return
    const error = await onSubmit(
      { amount, method, notes: notes.trim() || null },
      idempotencyKey.current,
    )
    // Without an answer it may be saved: the key stays, so a retry is the same payment.
    if (error && mayHaveBeenSaved(error)) return
    idempotencyKey.current = uuid()
    // Clear only when it was saved: after an error the person fixes it or retries.
    if (!error) {
      setAmount('')
      setNotes('')
    }
  }

  return (
    <form
      onSubmit={(event) => void submit(event)}
      className="space-y-2 border-t border-slate-100 pt-2"
    >
      <h3 className="text-sm font-semibold text-slate-600">Registrar pago</h3>
      <div className="flex gap-2">
        <input
          value={amount}
          onChange={(event) => setAmount(event.target.value.replace(',', '.'))}
          inputMode="decimal"
          placeholder="Monto S/"
          aria-label="Monto"
          className={inputClass}
        />
        <select
          value={method}
          onChange={(event) => setMethod(event.target.value as Schemas['PaymentIn']['method'])}
          aria-label="Medio de pago"
          className={inputClass}
        >
          {Object.entries(PAYMENT_METHOD).map(([key, label]) => (
            <option key={key} value={key}>
              {label}
            </option>
          ))}
        </select>
      </div>
      <input
        value={notes}
        onChange={(event) => setNotes(event.target.value)}
        placeholder={negative ? 'Motivo de la corrección (obligatorio)' : 'Nota (opcional)'}
        aria-label="Nota del pago"
        maxLength={200}
        className={inputClass}
      />
      {negative && !canCorrect && (
        <p className="text-xs text-red-700">Solo el dueño puede registrar un monto negativo.</p>
      )}
      <button type="submit" disabled={!valid || busy} className={`${buttonClass} w-full`}>
        Registrar pago
      </button>
    </form>
  )
}
