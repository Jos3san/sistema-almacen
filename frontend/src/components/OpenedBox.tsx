/**
 * Tell the owner that a closed box was opened. The stock does not change: the box and
 * the loose dozens are the same units.
 *
 * Anyone who can check the stock can do it, so it lives in that screen.
 */
import { useRef, useState } from 'react'

import { CoreError, type Schemas, mayHaveBeenSaved, unwrap } from '../api/coreClient'
import { useCore } from '../api/useCore'
import { wholeNumber } from '../lib/products'
import { countingPacks, withUnit } from '../lib/units'
import { uuid } from '../lib/uuid'
import { ErrorMessage, buttonClass, inputClass, secondaryButtonClass } from './Screen'

export function OpenedBox({ item }: { item: Schemas['ProductStockOut'] }) {
  const core = useCore()
  const boxes = countingPacks(item.presentations).filter((pack) => pack.factor > 1)
  const places = item.locations.filter((row) => row.physical > 0)
  const [open, setOpen] = useState(false)
  const [boxId, setBoxId] = useState(boxes[0]?.id)
  // Chosen by itself only when there is no doubt.
  const [placeId, setPlaceId] = useState(places.length === 1 ? places[0].location_id : 0)
  const [quantity, setQuantity] = useState('1')
  const [sending, setSending] = useState(false)
  const [uncertain, setUncertain] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState<string | null>(null)
  const key = useRef(uuid())

  const box = boxes.find((pack) => pack.id === boxId)
  const count = wholeNumber(quantity)
  const ready = box && placeId !== 0 && count !== null && count >= 1 && count <= 1000
  if (boxes.length === 0 || places.length === 0) return null

  async function send() {
    if (!box || !ready || sending) return
    setSending(true)
    setError(null)
    try {
      await unwrap(
        core.POST('/v1/box-openings', {
          params: { header: { 'Idempotency-Key': key.current } },
          body: { presentation_id: box.id, location_id: placeId, quantity: count },
        }),
      )
      key.current = uuid() // the next notice is another one
      setDone(`Avisado: abriste ${withUnit(count, box.name)}.`)
      setQuantity('1')
      setUncertain(false)
      setOpen(false)
    } catch (caught) {
      const failure = caught instanceof CoreError ? caught : new CoreError(0, 'Algo salió mal.')
      setUncertain(mayHaveBeenSaved(failure))
      setError(failure.message)
    }
    setSending(false)
  }

  if (!open) {
    return (
      <div className="space-y-2">
        {done && (
          <p role="status" className="text-sm text-green-800">
            {done}
          </p>
        )}
        <button
          type="button"
          onClick={() => {
            setDone(null)
            setOpen(true)
          }}
          className="py-1 text-sm font-medium text-brand"
        >
          Avisar que abrí un cajón o caja
        </button>
      </div>
    )
  }
  return (
    <div className="space-y-2 rounded-lg bg-slate-50 p-3">
      <p className="text-xs text-slate-600">
        El dueño verá quién lo abrió y cuándo. El stock no cambia.
      </p>
      <fieldset disabled={sending || uncertain} className="space-y-2">
        <div className="flex gap-2">
          <span className="w-20 shrink-0">
            <input
              value={quantity}
              onChange={(event) => setQuantity(event.target.value)}
              inputMode="numeric"
              maxLength={4}
              aria-label="Cuántos abriste"
              className={inputClass}
            />
          </span>
          <select
            value={boxId}
            onChange={(event) => setBoxId(Number(event.target.value))}
            aria-label="Qué abriste"
            className={inputClass}
          >
            {boxes.map((pack) => (
              <option key={pack.id} value={pack.id}>
                {pack.name} ({pack.factor})
              </option>
            ))}
          </select>
        </div>
        <select
          value={placeId}
          onChange={(event) => setPlaceId(Number(event.target.value))}
          aria-label="Dónde"
          className={inputClass}
        >
          <option value={0}>¿Dónde?</option>
          {places.map((row) => (
            <option key={row.location_id} value={row.location_id}>
              {row.location_name}
            </option>
          ))}
        </select>
      </fieldset>
      <ErrorMessage message={error} />
      <div className="flex gap-2">
        <button
          type="button"
          disabled={!ready || sending}
          onClick={() => void send()}
          className={`${buttonClass} flex-1`}
        >
          {sending ? 'Avisando…' : uncertain ? 'Reintentar' : 'Avisar'}
        </button>
        {!uncertain && (
          <button
            type="button"
            disabled={sending}
            onClick={() => setOpen(false)}
            className={`${secondaryButtonClass} flex-1`}
          >
            Cancelar
          </button>
        )}
      </div>
    </div>
  )
}
