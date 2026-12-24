/**
 * Create an order from the phone (UC-16, HU-20): customer, location, lines, confirm.
 * Before confirming it shows, per line, what would be reserved and what stays "to get".
 */
import { type FormEvent, useRef, useState } from 'react'

import { CoreError, type Schemas, mayHaveBeenSaved, unwrap } from '../api/coreClient'
import { useCore } from '../api/useCore'
import { CustomerPicker } from '../components/CustomerPicker'
import { type Product, ProductPicker, type ProductStock } from '../components/ProductPicker'
import {
  Card,
  ErrorMessage,
  Screen,
  buttonClass,
  inputClass,
  secondaryButtonClass,
} from '../components/Screen'
import { todayInLima } from '../lib/delivery'
import { blockEnterSubmit } from '../lib/forms'
import {
  DELIVERY_MODE,
  freePresentation,
  lineAmount,
  money,
  priceFor,
  reservationPreview,
  sellable,
  sumAmounts,
} from '../lib/orders'
import { useLoad } from '../lib/useLoad'
import { uuid } from '../lib/uuid'
import { navigate, useLeaveGuard } from '../router'

type DeliveryMode = Schemas['OrderCreate']['delivery_mode']

/** A line being written: the product (with prices), its stock and the chosen presentation. */
interface Line {
  key: number
  product: Product
  stock: ProductStock
  presentationId: number
  quantity: number
}

export function NewOrderPage() {
  const core = useCore()
  const [customer, setCustomer] = useState<Schemas['CustomerOut'] | null>(null)
  const [locationId, setLocationId] = useState<number | null>(null)
  const [mode, setMode] = useState<DeliveryMode>('PICKUP')
  const [deliveryDate, setDeliveryDate] = useState('')
  const [lines, setLines] = useState<Line[]>([])
  const [notes, setNotes] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [lineError, setLineError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  // Sent, but the answer never arrived (no signal, server down): the order may exist.
  const [uncertain, setUncertain] = useState(false)
  const nextKey = useRef(1)
  // One key per order, kept on retries: if the answer is lost, resending does not duplicate it.
  const idempotencyKey = useRef(uuid())

  const locationsLoad = useLoad('locations', () => unwrap(core.GET('/v1/locations')))
  const locations = locationsLoad.data ?? []
  const chosenLocation = locationId ?? locations[0]?.id ?? null

  const dirty = customer !== null || lines.length > 0 || notes.trim() !== ''
  useLeaveGuard(dirty ? 'Hay un pedido sin confirmar. ¿Salir y perderlo?' : null)

  function addLine(product: Product, stock: ProductStock) {
    const used = lines.filter((line) => line.product.id === product.id)
    const first = freePresentation(
      product.presentations,
      used.map((line) => line.presentationId),
    )
    if (!first) {
      setLineError(`${product.name} ya está en el pedido con todas sus presentaciones.`)
      return
    }
    setLineError(null)
    const key = nextKey.current++
    setLines((old) => [...old, { key, product, stock, presentationId: first.id, quantity: 1 }])
  }

  function changeLine(key: number, change: Partial<Line>) {
    setLines((old) => old.map((line) => (line.key === key ? { ...line, ...change } : line)))
  }

  function presentationOf(line: Line) {
    return line.product.presentations.find((item) => item.id === line.presentationId)!
  }

  const available = (productId: number) =>
    lines
      .find((line) => line.product.id === productId)
      ?.stock.locations.find((row) => row.location_id === chosenLocation)?.available ?? 0
  const preview = reservationPreview(
    lines.map((line) => ({
      productId: line.product.id,
      factor: presentationOf(line).factor,
      quantity: line.quantity,
    })),
    available,
  )
  const amounts = lines.map((line) => {
    const price = priceFor(presentationOf(line).price_tiers, line.quantity) ?? '0'
    return { price, amount: lineAmount(price, line.quantity) }
  })
  const total = sumAmounts(amounts.map((item) => item.amount))
  const presentationIds = lines.map((line) => line.presentationId)
  const valid =
    customer !== null &&
    chosenLocation !== null &&
    lines.length > 0 &&
    new Set(presentationIds).size === presentationIds.length &&
    (deliveryDate === '' || deliveryDate >= todayInLima()) &&
    lines.every((line) => Number.isInteger(line.quantity) && line.quantity >= 1)

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!valid || customer === null || chosenLocation === null) return
    setSaving(true)
    setError(null)
    try {
      const order = await unwrap(
        core.POST('/v1/orders', {
          params: { header: { 'Idempotency-Key': idempotencyKey.current } },
          body: {
            customer_id: customer.id,
            location_id: chosenLocation,
            delivery_mode: mode,
            delivery_date: deliveryDate || null,
            notes: notes.trim() || null,
            lines: lines.map((line) => ({
              presentation_id: line.presentationId,
              quantity: line.quantity,
            })),
          },
        }),
      )
      navigate(`/pedidos/${order.id}`, { force: true })
    } catch (caught) {
      const failure = caught as CoreError
      // If it may have been saved, editing and sending again with the same key would
      // return the first order and lose the changes: only "retry as it is" is allowed.
      // A refusal (4xx) proves it was not saved, so editing is safe again.
      setUncertain(mayHaveBeenSaved(failure))
      setError(failure.message)
      setSaving(false)
    }
  }

  return (
    <Screen title="Nuevo pedido" back="/">
      <form onSubmit={(event) => void submit(event)} onKeyDown={blockEnterSubmit}>
        <fieldset disabled={saving || uncertain} className="space-y-3">
          <Card>
            <h2 className="text-sm font-semibold text-slate-600">Cliente</h2>
            <CustomerPicker value={customer} onChange={setCustomer} />
          </Card>

          <Card>
            <label className="block space-y-1">
              <span className="text-sm font-semibold text-slate-600">Sale de</span>
              <select
                value={chosenLocation ?? ''}
                onChange={(event) => setLocationId(Number(event.target.value))}
                className={inputClass}
              >
                {locations.map((location) => (
                  <option key={location.id} value={location.id}>
                    {location.name}
                  </option>
                ))}
              </select>
            </label>
            <ErrorMessage message={locationsLoad.error} />
            <fieldset className="space-y-1">
              <legend className="text-sm font-semibold text-slate-600">Entrega</legend>
              <div className="grid grid-cols-3 gap-2">
                {(Object.keys(DELIVERY_MODE) as DeliveryMode[]).map((value) => (
                  <button
                    key={value}
                    type="button"
                    aria-pressed={mode === value}
                    onClick={() => setMode(value)}
                    className={`rounded-lg border px-2 py-2 text-sm ${
                      mode === value
                        ? 'border-brand bg-brand text-white'
                        : 'border-slate-300 bg-white text-slate-800'
                    }`}
                  >
                    {DELIVERY_MODE[value]}
                  </button>
                ))}
              </div>
            </fieldset>
            <label className="block space-y-1">
              <span className="text-sm font-semibold text-slate-600">
                Fecha de entrega (opcional)
              </span>
              <input
                type="date"
                min={todayInLima()}
                value={deliveryDate}
                onChange={(event) => setDeliveryDate(event.target.value)}
                className={inputClass}
              />
            </label>
          </Card>

          <Card>
            <h2 className="text-sm font-semibold text-slate-600">Productos</h2>
            {lines.map((line, index) => (
              <OrderLineEditor
                key={line.key}
                line={line}
                taken={lines
                  .filter((other) => other.key !== line.key && other.product.id === line.product.id)
                  .map((other) => other.presentationId)}
                price={amounts[index].price}
                amount={amounts[index].amount}
                reserved={preview[index].reserved}
                shortage={preview[index].shortage}
                onChange={(change) => changeLine(line.key, change)}
                onRemove={() => setLines((old) => old.filter((item) => item.key !== line.key))}
              />
            ))}
            <ErrorMessage message={lineError} />
            <ProductPicker onPick={addLine} />
          </Card>

          <Card>
            <label className="block space-y-1">
              <span className="text-sm font-semibold text-slate-600">Notas (opcional)</span>
              <textarea
                value={notes}
                onChange={(event) => setNotes(event.target.value)}
                maxLength={500}
                rows={2}
                className={inputClass}
              />
            </label>
            <p className="flex justify-between text-lg font-semibold text-slate-900">
              <span>Total estimado</span>
              <span>{money(total)}</span>
            </p>
          </Card>
        </fieldset>

        <div className="mt-3 space-y-3">
          <ErrorMessage message={error} />
          {uncertain && (
            <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900">
              No sabemos si el pedido llegó. <b>Reintentar</b> lo envía igual y no se duplica. Si
              quieres cambiarlo, primero revisa en "Pedidos" si ya se creó.
            </p>
          )}
          <button type="submit" disabled={!valid || saving} className={`${buttonClass} w-full`}>
            {saving ? 'Guardando…' : uncertain ? 'Reintentar' : 'Confirmar pedido'}
          </button>
          {uncertain && (
            <button
              type="button"
              onClick={() => navigate('/pedidos')}
              className={`${secondaryButtonClass} w-full`}
            >
              Revisar pedidos
            </button>
          )}
        </div>
      </form>
    </Screen>
  )
}

function OrderLineEditor({
  line,
  taken,
  price,
  amount,
  reserved,
  shortage,
  onChange,
  onRemove,
}: {
  line: Line
  /** Presentations of the same product already used by other lines. */
  taken: number[]
  price: string
  amount: string
  reserved: number
  shortage: number
  onChange: (change: Partial<Line>) => void
  onRemove: () => void
}) {
  const unit = line.product.base_unit.toLowerCase()
  return (
    <div className="space-y-2 border-b border-slate-100 pb-3">
      <div className="flex items-start justify-between gap-2">
        <p className="min-w-0 font-medium text-slate-900">{line.product.name}</p>
        <button
          type="button"
          onClick={onRemove}
          aria-label={`Quitar ${line.product.name}`}
          className="px-2 text-slate-500"
        >
          ✕
        </button>
      </div>
      <div className="flex gap-2">
        <select
          value={line.presentationId}
          onChange={(event) => onChange({ presentationId: Number(event.target.value) })}
          aria-label="Presentación"
          className={inputClass}
        >
          {line.product.presentations.filter(sellable).map((presentation) => (
            <option
              key={presentation.id}
              value={presentation.id}
              disabled={taken.includes(presentation.id)}
            >
              {presentation.name} ({presentation.factor})
            </option>
          ))}
        </select>
        <input
          type="number"
          inputMode="numeric"
          min={1}
          step={1}
          value={line.quantity || ''}
          onChange={(event) => onChange({ quantity: Math.trunc(Number(event.target.value)) })}
          aria-label="Cantidad"
          className={`${inputClass} w-24`}
        />
      </div>
      <p className="flex justify-between text-sm text-slate-700">
        <span>{money(price)} c/u</span>
        <span className="font-medium">{money(amount)}</span>
      </p>
      <p className="text-xs text-slate-600">
        Se reservan {reserved} {unit}
        {shortage > 0 && (
          <span className="ml-1 rounded bg-amber-100 px-1 text-amber-800">
            faltan {shortage}: quedan por conseguir
          </span>
        )}
      </p>
    </div>
  )
}
