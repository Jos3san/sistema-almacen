/** Stock corrections: who proposed them, and the owner's decision (UC-13, UC-14, HU-18). */
import { useState } from 'react'

import { CoreError, type Schemas, unwrap } from '../api/coreClient'
import { useCan, useCore } from '../api/useCore'
import { DocumentLines, DocumentList } from '../components/DocumentList'
import { ErrorMessage, buttonClass, inputClass, secondaryButtonClass } from '../components/Screen'
import { ADJUSTMENT_STATUS, REASON, showMoment, signed } from '../lib/stock'
import { withUnit } from '../lib/units'

type Status = 'PENDING' | 'APPROVED' | 'REJECTED'

export function AdjustmentsPage() {
  const core = useCore()
  const mayApprove = useCan()('adjustment.approve')
  // Who approves comes to see what is waiting; who proposes, how their proposals went.
  const [status, setStatus] = useState<Status | ''>(mayApprove ? 'PENDING' : '')
  return (
    <DocumentList
      key={status}
      title="Ajustes"
      path="/ajustes"
      empty={status === 'PENDING' ? 'No hay ajustes por aprobar.' : 'No hay ajustes.'}
      filterKey={status}
      filter={
        <select
          value={status}
          onChange={(event) => setStatus(event.target.value as Status | '')}
          aria-label="Estado"
          className={inputClass}
        >
          <option value="">Todos</option>
          {Object.entries(ADJUSTMENT_STATUS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      }
      load={(query) =>
        unwrap(
          core.GET('/v1/adjustments', {
            params: { query: { ...query, status: status || undefined } },
          }),
        )
      }
    >
      {(adjustment, reload) => (
        <AdjustmentCard adjustment={adjustment} mayApprove={mayApprove} onDecided={reload} />
      )}
    </DocumentList>
  )
}

function AdjustmentCard({
  adjustment,
  mayApprove,
  onDecided,
}: {
  adjustment: Schemas['AdjustmentOut']
  mayApprove: boolean
  onDecided: () => void
}) {
  const core = useCore()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const pending = adjustment.status === 'PENDING'

  async function decide(approve: boolean) {
    const question = approve ? '¿Aprobar? El stock cambia ahora.' : '¿Rechazar? El stock no cambia.'
    if (!window.confirm(question)) return
    setBusy(true)
    setError(null)
    const params = { params: { path: { adjustment_id: adjustment.id } } }
    try {
      await unwrap(
        approve
          ? core.POST('/v1/adjustments/{adjustment_id}/approve', params)
          : core.POST('/v1/adjustments/{adjustment_id}/reject', params),
      )
      onDecided()
    } catch (caught) {
      const failure = caught instanceof CoreError ? caught : new CoreError(0, 'Algo salió mal.')
      setError(
        failure.status === 422
          ? 'No se puede aprobar: hoy hay menos de lo que el ajuste quita. Recházalo y pide un conteo nuevo.'
          : failure.status === 409
            ? 'Ya se había decidido. Recarga la página para ver cómo quedó.'
            : failure.message,
      )
    }
    setBusy(false)
  }

  return (
    <>
      <div className="flex items-start justify-between gap-2">
        <p className="font-medium text-slate-900">
          {REASON[adjustment.reason] ?? adjustment.reason} · {adjustment.location_name}
        </p>
        <span
          className={`shrink-0 rounded px-2 text-xs ${
            pending ? 'bg-amber-100 text-amber-800' : 'bg-slate-100 text-slate-700'
          }`}
        >
          {ADJUSTMENT_STATUS[adjustment.status] ?? adjustment.status}
        </span>
      </div>
      <p className="text-xs text-slate-600">
        {showMoment(adjustment.requested_at)} · {adjustment.requested_by_name}
      </p>
      {adjustment.decided_at && (
        <p className="text-xs text-slate-600">
          Decidió {adjustment.decided_by_name}, {showMoment(adjustment.decided_at)}
        </p>
      )}
      {adjustment.notes && <p className="text-sm text-slate-700">{adjustment.notes}</p>}
      <DocumentLines
        open={pending}
        lines={adjustment.lines.map((line) => ({
          name: line.product_name,
          quantity: withUnit(line.quantity, line.base_unit, signed(line.quantity)),
        }))}
      />
      <ErrorMessage message={error} />
      {pending && mayApprove && (
        <div className="flex gap-2">
          <button
            type="button"
            disabled={busy}
            onClick={() => void decide(true)}
            className={`${buttonClass} flex-1`}
          >
            Aprobar
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => void decide(false)}
            className={`${secondaryButtonClass} flex-1`}
          >
            Rechazar
          </button>
        </div>
      )}
    </>
  )
}
