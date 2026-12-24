/**
 * The frame of a form that moves stock when it is sent, and must do it only once.
 *
 * It keeps one Idempotency-Key per document. If the answer never arrives (no signal,
 * server down) the document may exist: the fields are locked and only "retry" is
 * offered, because core answers a repeated key with the document already saved.
 */
import { type FormEvent, type ReactNode, useRef, useState } from 'react'

import { CoreError, mayHaveBeenSaved } from '../api/coreClient'
import { blockEnterSubmit } from '../lib/forms'
import { uuid } from '../lib/uuid'
import { navigate, useLeaveGuard } from '../router'
import { ErrorMessage, Screen, buttonClass, secondaryButtonClass } from './Screen'

export function OneTimeForm({
  title,
  list,
  dirty,
  problem,
  submitLabel,
  confirmation,
  refusal,
  onSend,
  children,
}: {
  title: string
  /** The address of the list: where "back" goes, and where the saved document appears. */
  list: string
  /** There is something written that would be lost. */
  dirty: boolean
  /** What is missing or wrong; null = it can be sent. */
  problem: string | null
  submitLabel: string
  /** The question before sending: these documents cannot be edited later. */
  confirmation: string
  /** What a refusal by a business rule (422) means in this form. */
  refusal: string
  onSend: (key: string) => Promise<unknown>
  children: ReactNode
}) {
  const [sending, setSending] = useState(false)
  const [uncertain, setUncertain] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const key = useRef(uuid())
  useLeaveGuard(dirty ? 'Todavía no se guardó. ¿Salir y perderlo?' : null)

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (problem || sending) return
    // A retry sends exactly the same: it was already confirmed.
    if (!uncertain && !window.confirm(confirmation)) return
    setSending(true)
    setError(null)
    try {
      await onSend(key.current)
      navigate(list, { force: true })
    } catch (caught) {
      const failure = caught instanceof CoreError ? caught : new CoreError(0, 'Algo salió mal.')
      setUncertain(mayHaveBeenSaved(failure))
      setError(failure.status === 422 ? refusal : failure.message)
      setSending(false)
    }
  }

  return (
    <Screen title={title} back={list}>
      <form onSubmit={(event) => void submit(event)} onKeyDown={blockEnterSubmit}>
        <fieldset disabled={sending || uncertain} className="space-y-3">
          {children}
        </fieldset>
        <div className="mt-3 space-y-3">
          {dirty && problem && <p className="text-sm text-amber-800">{problem}</p>}
          <ErrorMessage message={error} />
          {uncertain && (
            <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900">
              No sabemos si llegó. <b>Reintentar</b> lo envía igual y no se duplica. Si quieres
              cambiarlo, primero revisa en la lista si ya se guardó.
            </p>
          )}
          <button
            type="submit"
            disabled={problem !== null || sending}
            className={`${buttonClass} w-full`}
          >
            {sending ? 'Guardando…' : uncertain ? 'Reintentar' : submitLabel}
          </button>
          {uncertain && (
            <button
              type="button"
              onClick={() => navigate(list)}
              className={`${secondaryButtonClass} w-full`}
            >
              Revisar la lista
            </button>
          )}
        </div>
      </form>
    </Screen>
  )
}
