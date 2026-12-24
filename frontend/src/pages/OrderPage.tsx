/**
 * One order: its lines (reserved and "to get"), totals, payments and actions
 * (UC-18 detail, UC-17 close shortages and cancel, UC-19 payments, HU-25 sale note).
 */
import { useState } from 'react'

import { CoreError, type Schemas, unwrap } from '../api/coreClient'
import { useCan, useCore } from '../api/useCore'
import { PaymentForm } from '../components/PaymentForm'
import {
  Card,
  ErrorMessage,
  Screen,
  buttonClass,
  inputClass,
  secondaryButtonClass,
} from '../components/Screen'
import { showDay, todayInLima } from '../lib/delivery'
import { DELIVERY_MODE, ORDER_STATUS, PAYMENT_METHOD, PAYMENT_STATUS, money } from '../lib/orders'
import { useLoad } from '../lib/useLoad'
import { navigate } from '../router'

type Order = Schemas['OrderOut']
type Payment = Schemas['PaymentOut']

export function OrderPage({ id }: { id: number }) {
  const core = useCore()
  const can = useCan()
  const [actionError, setActionError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const loaded = useLoad(String(id), () => {
    const path = { params: { path: { order_id: id } } }
    return Promise.all([
      unwrap(core.GET('/v1/orders/{order_id}', path)),
      unwrap(core.GET('/v1/orders/{order_id}/payments', path)),
    ])
  })
  const [order, payments]: [Order | null, Payment[]] = loaded.data ?? [null, []]
  const error = actionError ?? loaded.error

  /** Run an action, then show the order as core left it. Returns the error, or null. */
  async function act(action: () => Promise<unknown>): Promise<CoreError | null> {
    setBusy(true)
    setActionError(null)
    try {
      await action()
      return null
    } catch (caught) {
      setActionError((caught as CoreError).message)
      return caught as CoreError
    } finally {
      setBusy(false)
      loaded.reload()
    }
  }

  const path = { params: { path: { order_id: id } } }
  const open = order !== null && order.status !== 'CANCELLED' && order.status !== 'DELIVERED'

  return (
    <Screen title={order ? `Pedido N.º ${order.number}` : 'Pedido'} back="/pedidos">
      <ErrorMessage message={error} />
      {!order && !error && <p className="text-sm text-slate-500">Cargando…</p>}
      {order && (
        <>
          <Card>
            <p className="font-medium text-slate-900">{order.customer_name}</p>
            <p className="text-sm text-slate-600">
              {ORDER_STATUS[order.status] ?? order.status} ·{' '}
              {DELIVERY_MODE[order.delivery_mode] ?? order.delivery_mode}
            </p>
            <p className="text-xs text-slate-500">
              {new Date(order.created_at).toLocaleString('es-PE', { timeZone: 'America/Lima' })} ·{' '}
              {order.seller_name}
            </p>
            {order.notes && <p className="text-sm text-slate-700">{order.notes}</p>}
            <DeliveryDate
              key={order.delivery_date ?? ''}
              value={order.delivery_date}
              editable={open && can('order.update')}
              busy={busy}
              onSave={(delivery_date) =>
                void act(() =>
                  unwrap(core.PATCH('/v1/orders/{order_id}', { ...path, body: { delivery_date } })),
                )
              }
            />
          </Card>

          {open &&
            can('dispatch.create') &&
            order.lines.some((line) => line.reserved_quantity > 0) && (
              <button
                type="button"
                onClick={() => navigate(`/despachos/${id}`)}
                className={`${buttonClass} w-full`}
              >
                Despachar
              </button>
            )}

          <Card>
            <h2 className="text-sm font-semibold text-slate-600">Productos</h2>
            <ul className="divide-y divide-slate-100">
              {order.lines.map((line) => (
                <OrderLine key={line.id} line={line} />
              ))}
            </ul>
            {open && order.has_shortage && can('order.close_shortage') && (
              <button
                type="button"
                disabled={busy}
                onClick={() =>
                  confirm('¿Cerrar todo lo que queda por conseguir? Se libera y no se cobra.') &&
                  void act(() =>
                    unwrap(
                      core.POST('/v1/orders/{order_id}/close-shortages', { ...path, body: {} }),
                    ),
                  )
                }
                className={secondaryButtonClass}
              >
                Cerrar lo que falta
              </button>
            )}
          </Card>

          <Card>
            <Row label="Total" value={money(order.total)} strong />
            <Row label="Pagado" value={money(order.paid)} />
            {Number(order.balance_due) > 0 && (
              <Row label="Por cobrar" value={money(order.balance_due)} />
            )}
            {Number(order.balance_in_favor) > 0 && (
              <Row label="A favor del cliente" value={money(order.balance_in_favor)} />
            )}
            <p className="text-xs text-slate-500">{PAYMENT_STATUS[order.payment_status]}</p>
            {payments.length > 0 && (
              <ul className="divide-y divide-slate-100 text-sm">
                {payments.map((payment) => (
                  <li key={payment.id} className="flex justify-between gap-2 py-1">
                    <span className="min-w-0 text-slate-700">
                      {PAYMENT_METHOD[payment.method] ?? payment.method}
                      {payment.notes && <span className="text-slate-500"> · {payment.notes}</span>}
                    </span>
                    <span className="shrink-0">{money(payment.amount)}</span>
                  </li>
                ))}
              </ul>
            )}
            {order.status !== 'CANCELLED' && can('payment.register') && (
              <PaymentForm
                canCorrect={can('payment.correct')}
                busy={busy}
                onSubmit={(body, key) =>
                  act(() =>
                    unwrap(
                      core.POST('/v1/orders/{order_id}/payments', {
                        params: { ...path.params, header: { 'Idempotency-Key': key } },
                        body,
                      }),
                    ),
                  )
                }
              />
            )}
          </Card>

          <SaleNote key={`${order.updated_at}-${payments.length}`} id={id} number={order.number} />

          {open && can('order.cancel') && (
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                confirm(`¿Anular el pedido N.º ${order.number}? Se libera todo lo reservado.`) &&
                void act(() => unwrap(core.POST('/v1/orders/{order_id}/cancel', path)))
              }
              className="w-full rounded-lg px-4 py-3 text-red-700 disabled:opacity-50"
            >
              Anular pedido
            </button>
          )}
        </>
      )}
    </Screen>
  )
}

function Row({ label, value, strong }: { label: string; value: string; strong?: boolean }) {
  return (
    <p
      className={`flex justify-between ${strong ? 'text-lg font-semibold text-slate-900' : 'text-slate-700'}`}
    >
      <span>{label}</span>
      <span>{value}</span>
    </p>
  )
}

/** The day the customer expects the order, with a field to change it (RF-44). */
function DeliveryDate({
  value,
  editable,
  busy,
  onSave,
}: {
  value: string | null
  editable: boolean
  busy: boolean
  onSave: (date: string | null) => void
}) {
  const [date, setDate] = useState(value ?? '')
  const today = todayInLima()
  if (!editable) {
    return value ? <p className="text-sm text-slate-700">Entregar el {showDay(value)}</p> : null
  }
  const changed = date !== (value ?? '')
  return (
    <div className="flex items-end gap-2">
      <label className="min-w-0 flex-1 space-y-1">
        <span className="text-sm text-slate-600">
          Fecha de entrega
          {value !== null && value < today && (
            <span className="ml-1 rounded bg-amber-100 px-1 text-amber-800">atrasado</span>
          )}
        </span>
        <input
          type="date"
          min={today}
          value={date}
          onChange={(event) => setDate(event.target.value)}
          className={inputClass}
        />
      </label>
      {changed && (
        <button
          type="button"
          disabled={busy || (date !== '' && date < today)}
          onClick={() => onSave(date || null)}
          className={buttonClass}
        >
          Guardar
        </button>
      )}
    </div>
  )
}

function OrderLine({ line }: { line: Schemas['OrderLineOut'] }) {
  return (
    <li className="space-y-1 py-2">
      <div className="flex justify-between gap-2">
        <p className="min-w-0 text-slate-900">
          {line.quantity} {line.presentation_name} · {line.product_name}
        </p>
        <p className="shrink-0 font-medium">{money(line.amount)}</p>
      </div>
      <p className="text-xs text-slate-600">
        {money(line.unit_price)} c/u · reservado {line.reserved_quantity}
        {line.dispatched_quantity > 0 && ` · despachado ${line.dispatched_quantity}`}
        {line.cancelled_quantity > line.rejected_quantity &&
          ` · cerrado ${line.cancelled_quantity - line.rejected_quantity}`}
        {line.rejected_quantity > 0 && ` · rechazado ${line.rejected_quantity}`}
        {line.shortage > 0 && (
          <span className="ml-1 rounded bg-amber-100 px-1 text-amber-800">
            por conseguir {line.shortage}
          </span>
        )}
      </p>
    </li>
  )
}

/**
 * The sale note in two steps: "Preparar" downloads the PDF with the session's token;
 * then "Compartir" opens the phone's share sheet (WhatsApp...) and "Descargar" saves it.
 * Two taps because iPhone allows sharing only right after a tap, not after a download.
 */
function SaleNote({ id, number }: { id: number; number: number }) {
  const core = useCore()
  const [file, setFile] = useState<File | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function prepare() {
    setBusy(true)
    setError(null)
    try {
      const blob = await unwrap(
        core.GET('/v1/orders/{order_id}/sale-note.pdf', {
          params: { path: { order_id: id } },
          parseAs: 'blob',
        }),
      )
      setFile(new File([blob as Blob], `nota-de-venta-${number}.pdf`, { type: 'application/pdf' }))
    } catch (caught) {
      setError((caught as CoreError).message)
    } finally {
      setBusy(false)
    }
  }

  async function share(pdf: File) {
    setError(null)
    try {
      await navigator.share({ files: [pdf], title: `Nota de venta N.º ${number}` })
    } catch (caught) {
      // Closing the share sheet is not an error.
      if (!(caught instanceof DOMException && caught.name === 'AbortError')) {
        setError('No se pudo compartir. Usa "Descargar" y envíalo desde tus archivos.')
      }
    }
  }

  /** Save the PDF: a temporary link that exists only for this tap. */
  function download(pdf: File) {
    const url = URL.createObjectURL(pdf)
    const link = document.createElement('a')
    link.href = url
    link.download = pdf.name
    link.click()
    setTimeout(() => URL.revokeObjectURL(url), 60_000)
  }

  if (!file) {
    return (
      <div className="space-y-2">
        <ErrorMessage message={error} />
        <button
          type="button"
          disabled={busy}
          onClick={() => void prepare()}
          className={`${buttonClass} w-full`}
        >
          {busy ? 'Preparando…' : 'Nota de venta (PDF)'}
        </button>
      </div>
    )
  }
  const canShare = navigator.canShare?.({ files: [file] }) ?? false
  return (
    <div className="space-y-2">
      <ErrorMessage message={error} />
      <div className="flex gap-2">
        {canShare && (
          <button
            type="button"
            onClick={() => void share(file)}
            className={`${buttonClass} flex-1`}
          >
            Compartir
          </button>
        )}
        <button
          type="button"
          onClick={() => download(file)}
          className={`${canShare ? secondaryButtonClass : buttonClass} flex-1`}
        >
          Descargar
        </button>
      </div>
    </div>
  )
}
