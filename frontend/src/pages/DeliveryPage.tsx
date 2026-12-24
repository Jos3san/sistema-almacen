/**
 * One dispatch, for who delivers it (UC-24, UC-25, HU-31, HU-32): where to go, leave,
 * hand it over with what was rejected, and collect. The warehouse completes the receipt
 * or changes the courier here.
 */
import { useState } from 'react'

import { CoreError, type Schemas, unwrap } from '../api/coreClient'
import { useCan, useCore } from '../api/useCore'
import { CourierSelect } from '../components/CourierSelect'
import { PaymentForm } from '../components/PaymentForm'
import { ReceiptFields } from '../components/ReceiptFields'
import {
  Card,
  ErrorMessage,
  Screen,
  buttonClass,
  inputClass,
  secondaryButtonClass,
} from '../components/Screen'
import { DISPATCH_STATUS, mapsLink, showDay } from '../lib/delivery'
import { DELIVERY_MODE, money } from '../lib/orders'
import { type ReceiptDraft, receiptOf } from '../lib/receipt'
import { useLoad } from '../lib/useLoad'

type Dispatch = Schemas['DispatchOut']

export function DeliveryPage({ id }: { id: number }) {
  const core = useCore()
  const can = useCan()
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const path = { params: { path: { dispatch_id: id } } }
  const { data: dispatch, ...loaded } = useLoad(String(id), () =>
    unwrap(core.GET('/v1/dispatches/{dispatch_id}', path)),
  )

  /** Run an action, then show the dispatch as core left it. Returns the error, or null. */
  async function act(action: () => Promise<unknown>): Promise<CoreError | null> {
    setBusy(true)
    setError(null)
    try {
      await action()
      return null
    } catch (caught) {
      setError((caught as CoreError).message)
      return caught as CoreError
    } finally {
      setBusy(false)
      loaded.reload()
    }
  }

  const update = (body: Schemas['DispatchUpdate']) =>
    act(() => unwrap(core.PATCH('/v1/dispatches/{dispatch_id}', { ...path, body })))

  return (
    <Screen
      title={dispatch ? `Entrega · pedido N.º ${dispatch.order_number}` : 'Entrega'}
      back="/entregas"
    >
      <ErrorMessage message={error ?? loaded.error} />
      {!dispatch && !loaded.error && <p className="text-sm text-slate-500">Cargando…</p>}
      {dispatch && (
        <>
          <Customer dispatch={dispatch} />

          {dispatch.status === 'DISPATCHED' && can('dispatch.deliver') && (
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                void act(() => unwrap(core.POST('/v1/dispatches/{dispatch_id}/on-the-way', path)))
              }
              className={`${buttonClass} w-full`}
            >
              Salir a entregar
            </button>
          )}

          <Products
            // Another status is another form: nothing written before is kept.
            key={dispatch.status}
            dispatch={dispatch}
            canDeliver={dispatch.status === 'ON_THE_WAY' && can('dispatch.deliver')}
            busy={busy}
            onDeliver={(rejected) =>
              void act(() =>
                unwrap(
                  core.POST('/v1/dispatches/{dispatch_id}/deliver', {
                    ...path,
                    body: { rejected },
                  }),
                ),
              )
            }
          />

          <Card>
            <p className="flex justify-between text-lg font-semibold text-slate-900">
              <span>Por cobrar</span>
              <span>{money(dispatch.balance_due)}</span>
            </p>
            {dispatch.status === 'ON_THE_WAY' && Number(dispatch.balance_due) > 0 && (
              <p className="text-xs text-slate-600">
                Si rechaza algo, registra primero la entrega: el monto se corrige solo.
              </p>
            )}
            {can('payment.register') && Number(dispatch.balance_due) > 0 && (
              <PaymentForm
                canCorrect={false}
                busy={busy}
                onSubmit={(body, key) =>
                  act(() =>
                    unwrap(
                      core.POST('/v1/orders/{order_id}/payments', {
                        params: {
                          path: { order_id: dispatch.order_id },
                          header: { 'Idempotency-Key': key },
                        },
                        body,
                      }),
                    ),
                  )
                }
              />
            )}
          </Card>

          <Paperwork
            key={`${dispatch.receipt_type}-${dispatch.receipt_number}-${dispatch.courier_id}`}
            dispatch={dispatch}
            editable={can('dispatch.create')}
            busy={busy}
            onSave={(body) => void update(body)}
          />
        </>
      )}
    </Screen>
  )
}

/** Who receives it and where: call and open the map with one tap. */
function Customer({ dispatch }: { dispatch: Dispatch }) {
  const { customer_address: address, customer_phone: phone } = dispatch
  return (
    <Card>
      <p className="font-medium text-slate-900">{dispatch.customer_name}</p>
      <p className="text-sm text-slate-600">
        {DISPATCH_STATUS[dispatch.status]} ·{' '}
        {DELIVERY_MODE[dispatch.delivery_mode] ?? dispatch.delivery_mode}
        {dispatch.delivery_date && ` · para el ${showDay(dispatch.delivery_date)}`}
      </p>
      {dispatch.delivery_mode !== 'PICKUP' && (
        <p className="text-slate-800">{address ?? 'El cliente no tiene dirección registrada.'}</p>
      )}
      {dispatch.order_notes && <p className="text-sm text-slate-700">{dispatch.order_notes}</p>}
      <div className="flex flex-wrap gap-2">
        {/* Not for an agency: this is the customer's address, not where the courier goes. */}
        {address && dispatch.delivery_mode === 'OWN_DELIVERY' && (
          <a
            href={mapsLink(address)}
            target="_blank"
            rel="noopener noreferrer"
            className={secondaryButtonClass}
          >
            Abrir en Google Maps
          </a>
        )}
        {phone && (
          <a href={`tel:${phone.replace(/[^\d+]/g, '')}`} className={secondaryButtonClass}>
            Llamar {phone}
          </a>
        )}
      </div>
    </Card>
  )
}

/** What was sent; on the way, also how many units the customer did not accept (rule 8). */
function Products({
  dispatch,
  canDeliver,
  busy,
  onDeliver,
}: {
  dispatch: Dispatch
  canDeliver: boolean
  busy: boolean
  onDeliver: (rejected: Schemas['RejectedIn'][]) => void
}) {
  const [withRejection, setWithRejection] = useState(false)
  const [units, setUnits] = useState<Record<number, number>>({})
  const rejected = withRejection
    ? dispatch.lines
        .map((line) => ({ line_id: line.id, units: units[line.id] ?? 0 }))
        .filter((item) => item.units !== 0)
    : []
  const valid =
    (!withRejection || rejected.length > 0) &&
    dispatch.lines.every((line) => {
      const value = units[line.id] ?? 0
      return !withRejection || (Number.isInteger(value) && value >= 0 && value <= line.quantity)
    })

  function deliver() {
    const total = rejected.reduce((sum, item) => sum + item.units, 0)
    const question = total
      ? `¿Registrar la entrega con ${total} unidades rechazadas? Vuelven al stock.`
      : '¿El cliente recibió todo?'
    if (confirm(question)) onDeliver(rejected)
  }

  return (
    <Card>
      <h2 className="text-sm font-semibold text-slate-600">Productos</h2>
      <ul className="divide-y divide-slate-100">
        {dispatch.lines.map((line) => (
          <li key={line.id} className="flex items-center justify-between gap-3 py-2">
            <div className="min-w-0">
              <p className="text-slate-900">
                {line.quantity / line.factor} {line.presentation_name} · {line.product_name}
              </p>
              <p className="text-xs text-slate-600">
                {line.quantity} unidades
                {line.rejected_quantity > 0 && ` · rechazó ${line.rejected_quantity}`}
              </p>
            </div>
            {canDeliver && withRejection && (
              <label className="shrink-0 text-right text-xs text-slate-600">
                Rechazó (unidades)
                <input
                  type="number"
                  inputMode="numeric"
                  min={0}
                  max={line.quantity}
                  step={1}
                  placeholder="0"
                  onChange={(event) =>
                    setUnits((old) => ({
                      ...old,
                      [line.id]: event.target.value === '' ? 0 : event.target.valueAsNumber,
                    }))
                  }
                  aria-label={`Unidades rechazadas de ${line.product_name}`}
                  className={`${inputClass} max-w-28`}
                />
              </label>
            )}
          </li>
        ))}
      </ul>
      {canDeliver && (
        <>
          <label className="flex items-center gap-2 text-sm text-slate-800">
            <input
              type="checkbox"
              checked={withRejection}
              onChange={(event) => {
                setWithRejection(event.target.checked)
                setUnits({})
              }}
            />
            El cliente rechazó algo
          </label>
          <button
            type="button"
            disabled={!valid || busy}
            onClick={deliver}
            className={`${buttonClass} w-full`}
          >
            Registrar entrega
          </button>
        </>
      )}
    </Card>
  )
}

/** The receipt, at any time; the courier, only before leaving. */
function Paperwork({
  dispatch,
  editable,
  busy,
  onSave,
}: {
  dispatch: Dispatch
  editable: boolean
  busy: boolean
  onSave: (body: Schemas['DispatchUpdate']) => void
}) {
  const [receipt, setReceipt] = useState<ReceiptDraft>({
    type: (dispatch.receipt_type ?? '') as ReceiptDraft['type'],
    number: dispatch.receipt_number ?? '',
  })
  const [courier, setCourier] = useState<Schemas['CourierIn'] | null>(null)
  const body = receiptOf(receipt)
  const receiptChanged =
    body?.type !== dispatch.receipt_type || body?.number !== dispatch.receipt_number

  return (
    <Card>
      <p className="text-sm text-slate-600">
        Preparó: {dispatch.prepared_by_name}
        {dispatch.courier_name && ` · Lleva: ${dispatch.courier_name}`}
      </p>
      {!editable && dispatch.receipt_number && (
        <p className="text-sm text-slate-700">
          {dispatch.receipt_type === 'FACTURA' ? 'Factura' : 'Boleta'} {dispatch.receipt_number}
        </p>
      )}
      {editable && (
        <>
          <h2 className="text-sm font-semibold text-slate-600">Boleta o factura</h2>
          <ReceiptFields value={receipt} onChange={setReceipt} />
          {body && receiptChanged && (
            <button
              type="button"
              disabled={busy}
              onClick={() => onSave({ receipt: body })}
              className={secondaryButtonClass}
            >
              Guardar comprobante
            </button>
          )}
        </>
      )}
      {editable && dispatch.status === 'DISPATCHED' && (
        <>
          <h2 className="text-sm font-semibold text-slate-600">Cambiar repartidor</h2>
          <CourierSelect value={courier} onChange={setCourier} />
          {courier && courier.id !== dispatch.courier_id && (
            <button
              type="button"
              disabled={busy}
              onClick={() => onSave({ courier })}
              className={secondaryButtonClass}
            >
              Cambiar a {courier.name}
            </button>
          )}
        </>
      )}
    </Card>
  )
}
