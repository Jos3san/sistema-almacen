/**
 * Dispatch an order (UC-22, HU-29): how many of each presentation leave, who takes them
 * and the receipt. The stock goes down when it is confirmed.
 */
import { type FormEvent, useRef, useState } from 'react'

import { CoreError, type Schemas, mayHaveBeenSaved, unwrap } from '../api/coreClient'
import { useCan, useCore } from '../api/useCore'
import { CourierSelect } from '../components/CourierSelect'
import { ReceiptFields } from '../components/ReceiptFields'
import {
  Card,
  ErrorMessage,
  Screen,
  buttonClass,
  inputClass,
  secondaryButtonClass,
} from '../components/Screen'
import { showDay } from '../lib/delivery'
import { blockEnterSubmit } from '../lib/forms'
import { DELIVERY_MODE, ORDER_STATUS } from '../lib/orders'
import { type ReceiptDraft, receiptOf } from '../lib/receipt'
import { useLoad } from '../lib/useLoad'
import { uuid } from '../lib/uuid'
import { navigate } from '../router'

export function DispatchOrderPage({ id }: { id: number }) {
  const core = useCore()
  const can = useCan()
  const path = { order_id: id }
  const { data: order, ...loaded } = useLoad(String(id), () =>
    unwrap(core.GET('/v1/ready-orders/{order_id}', { params: { path } })),
  )
  // Only what the person changed; the rest is everything that is ready.
  const [changed, setChanged] = useState<Record<number, number>>({})
  const [closeRest, setCloseRest] = useState(false)
  const [courier, setCourier] = useState<Schemas['CourierIn'] | null>(null)
  const [receipt, setReceipt] = useState<ReceiptDraft>({ type: '', number: '' })
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  // Sent, but the answer never arrived: only "retry as it is" is safe (same key).
  const [uncertain, setUncertain] = useState(false)
  const idempotencyKey = useRef(uuid())

  const lines = order?.lines ?? []
  const quantityOf = (line: Schemas['ReadyLineOut']) => changed[line.order_line_id] ?? line.ready
  const pickup = order?.delivery_mode === 'PICKUP'
  const receiptBody = receiptOf(receipt)
  const reserved = lines.some((line) => line.reserved > 0)
  const quantitiesValid =
    closeRest ||
    (lines.some((line) => quantityOf(line) > 0) &&
      lines.every((line) => {
        const quantity = quantityOf(line)
        return Number.isInteger(quantity) && quantity >= 0 && quantity <= line.ready
      }))
  const valid =
    reserved && quantitiesValid && receiptBody !== undefined && (pickup || courier !== null)

  async function prepare() {
    setBusy(true)
    setError(null)
    try {
      await unwrap(core.POST('/v1/orders/{order_id}/prepare', { params: { path } }))
      loaded.reload()
    } catch (caught) {
      setError((caught as CoreError).message)
    } finally {
      setBusy(false)
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!valid || receiptBody === undefined) return
    if (closeRest && !confirm('¿Cerrar lo que falta? Ya no se le entregará ni se le cobrará.')) {
      return
    }
    setBusy(true)
    setError(null)
    try {
      const dispatch = await unwrap(
        core.POST('/v1/orders/{order_id}/dispatches', {
          params: { path, header: { 'Idempotency-Key': idempotencyKey.current } },
          body: {
            close_rest: closeRest,
            // What the person sees on the screen, never "whatever is ready by then".
            lines: closeRest
              ? null
              : lines
                  .filter((line) => quantityOf(line) > 0)
                  .map((line) => ({
                    order_line_id: line.order_line_id,
                    quantity: quantityOf(line),
                  })),
            courier: pickup ? null : courier,
            receipt: receiptBody,
          },
        }),
      )
      navigate(`/entregas/${dispatch.id}`)
    } catch (caught) {
      const failure = caught as CoreError
      const unknown = mayHaveBeenSaved(failure)
      setUncertain(unknown)
      setError(failure.message)
      setBusy(false)
      // Refused: what was ready may have changed, so show it as it is now.
      if (!unknown) {
        idempotencyKey.current = uuid()
        loaded.reload()
      }
    }
  }

  return (
    <Screen title={order ? `Despachar N.º ${order.number}` : 'Despachar'} back="/despachos">
      <ErrorMessage message={loaded.error} />
      {!order && !loaded.error && <p className="text-sm text-slate-500">Cargando…</p>}
      {order && (
        <form
          onSubmit={(event) => void submit(event)}
          onKeyDown={blockEnterSubmit}
          className="space-y-3"
        >
          <Card>
            <p className="font-medium text-slate-900">{order.customer_name}</p>
            <p className="text-sm text-slate-600">
              {DELIVERY_MODE[order.delivery_mode] ?? order.delivery_mode} ·{' '}
              {ORDER_STATUS[order.status] ?? order.status} · {order.seller_name}
            </p>
            {order.delivery_date && (
              <p className="text-sm text-slate-700">Entregar el {showDay(order.delivery_date)}</p>
            )}
            {order.notes && <p className="text-sm text-slate-700">{order.notes}</p>}
            {order.status === 'PENDING' && reserved && (
              <button
                type="button"
                disabled={busy || uncertain}
                onClick={() => void prepare()}
                className={secondaryButtonClass}
              >
                Marcar en preparación
              </button>
            )}
          </Card>
          {!reserved && (
            <p className="text-slate-600">Este pedido no tiene nada reservado para despachar.</p>
          )}
          {reserved && (
            <fieldset disabled={busy || uncertain} className="space-y-3">
              <Card>
                <h2 className="text-sm font-semibold text-slate-600">Qué sale ahora</h2>
                <ul className="divide-y divide-slate-100">
                  {lines.map((line) => (
                    <li
                      key={line.order_line_id}
                      className="flex items-center justify-between gap-3 py-2"
                    >
                      <div className="min-w-0">
                        <p className="text-slate-900">{line.product_name}</p>
                        <p className="text-xs text-slate-600">
                          {line.sku} · listas {line.ready} {line.presentation_name}
                          {line.shortage > 0 && ` · faltan ${line.shortage} u.`}
                        </p>
                        {line.reserved % line.factor > 0 && (
                          <p className="text-xs text-amber-800">
                            {line.reserved % line.factor} u. no completan 1 {line.presentation_name}
                            : esperan, o salen al cerrar lo que falta.
                          </p>
                        )}
                      </div>
                      {!closeRest && (
                        <input
                          type="number"
                          inputMode="numeric"
                          min={0}
                          max={line.ready}
                          step={1}
                          value={Number.isNaN(quantityOf(line)) ? '' : quantityOf(line)}
                          onChange={(event) =>
                            setChanged((old) => ({
                              ...old,
                              [line.order_line_id]: event.target.valueAsNumber,
                            }))
                          }
                          aria-label={`Cantidad de ${line.product_name} en ${line.presentation_name}`}
                          className={`${inputClass} max-w-24 shrink-0`}
                        />
                      )}
                    </li>
                  ))}
                </ul>
                {can('order.close_shortage') && lines.some((line) => line.shortage > 0) && (
                  <label className="flex items-start gap-2 text-sm text-slate-800">
                    <input
                      type="checkbox"
                      checked={closeRest}
                      onChange={(event) => setCloseRest(event.target.checked)}
                      className="mt-1"
                    />
                    El cliente no espera lo que falta: sale todo lo reservado y el resto se cierra.
                  </label>
                )}
              </Card>
              <Card>
                {!pickup && (
                  <>
                    <h2 className="text-sm font-semibold text-slate-600">
                      {order.delivery_mode === 'AGENCY'
                        ? 'Quién lo lleva a la agencia'
                        : 'Quién lo reparte'}
                    </h2>
                    <CourierSelect value={courier} onChange={setCourier} />
                  </>
                )}
                <h2 className="text-sm font-semibold text-slate-600">
                  Boleta o factura (opcional, se puede completar después)
                </h2>
                <ReceiptFields value={receipt} onChange={setReceipt} />
              </Card>
            </fieldset>
          )}
          <ErrorMessage message={error} />
          {uncertain && (
            <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900">
              No sabemos si el despacho llegó. <b>Reintentar</b> lo envía igual y no se duplica.
            </p>
          )}
          {reserved && can('dispatch.create') && (
            <button type="submit" disabled={!valid || busy} className={`${buttonClass} w-full`}>
              {busy
                ? 'Guardando…'
                : uncertain
                  ? 'Reintentar'
                  : pickup
                    ? 'Entregar al cliente'
                    : 'Despachar'}
            </button>
          )}
        </form>
      )}
    </Screen>
  )
}
