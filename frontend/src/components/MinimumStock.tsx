/** From how many units on a product appears in "Por comprar", in each location (RF-24). */
import { type FormEvent, useState } from 'react'

import { type Schemas, unwrap } from '../api/coreClient'
import { useCore } from '../api/useCore'
import { saveError } from '../lib/people'
import { wholeNumber } from '../lib/products'
import { useLoad } from '../lib/useLoad'
import { useLeaveGuard } from '../router'
import { Card, ErrorMessage, buttonClass, inputClass } from './Screen'

export function MinimumStock({ product }: { product: Schemas['ProductOut'] }) {
  const core = useCore()
  const { data, error } = useLoad(`minimums-${product.id}`, () =>
    Promise.all([
      unwrap(core.GET('/v1/locations')),
      unwrap(
        core.GET('/v1/products/{product_id}/minimum-stock', {
          params: { path: { product_id: product.id } },
        }),
      ),
    ]),
  )
  return (
    <>
      <h2 className="pt-2 font-semibold text-slate-700">Stock mínimo</h2>
      <ErrorMessage message={error} />
      {data && data[0].length === 0 && (
        <p className="text-sm text-slate-600">Todavía no hay ubicaciones.</p>
      )}
      {data && data[0].length > 0 && (
        <MinimumForm
          productId={product.id}
          unit={product.base_unit.toLowerCase()}
          locations={data[0]}
          minimums={data[1]}
        />
      )}
    </>
  )
}

function MinimumForm({
  productId,
  unit,
  locations,
  minimums,
}: {
  productId: number
  unit: string
  locations: Schemas['LocationOut'][]
  minimums: Schemas['MinimumStockOut'][]
}) {
  const core = useCore()
  const [saved, setSaved] = useState<Record<number, number>>(() =>
    Object.fromEntries(minimums.map((row) => [row.location_id, row.quantity])),
  )
  const [texts, setTexts] = useState<Record<number, string>>({})
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const textOf = (id: number) => texts[id] ?? String(saved[id] || '')
  // Empty means "no alert", which the API writes as 0.
  const valueOf = (id: number) => (textOf(id).trim() === '' ? 0 : wholeNumber(textOf(id)))
  const changed = locations.filter(({ id }) => valueOf(id) !== (saved[id] ?? 0))
  const invalid = changed.some(({ id }) => valueOf(id) === null || valueOf(id)! > 10_000_000)
  useLeaveGuard(changed.length > 0 ? 'El stock mínimo no se guardó. ¿Salir?' : null)

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (busy || invalid || changed.length === 0) return
    setBusy(true)
    setError(null)
    try {
      for (const { id } of changed) {
        const quantity = valueOf(id)!
        await unwrap(
          core.PUT('/v1/products/{product_id}/minimum-stock/{location_id}', {
            params: { path: { product_id: productId, location_id: id } },
            body: { quantity },
          }),
        )
        // One by one: if the next one fails, this one is already marked as saved.
        setSaved((old) => ({ ...old, [id]: quantity }))
      }
      setDone(true)
    } catch (caught) {
      setError(saveError(caught, 'Alguien lo cambió. Recarga la página.', false))
    }
    setBusy(false)
  }

  return (
    <form onSubmit={(event) => void submit(event)}>
      <Card>
        <p className="text-sm text-slate-600">
          Si lo disponible baja de esta cantidad, aparece en «Por comprar». En {unit}; vacío = sin
          aviso.
        </p>
        {locations.map((location) => (
          <label key={location.id} className="flex items-center justify-between gap-3">
            <span className="min-w-0 text-sm text-slate-800">{location.name}</span>
            <span className="w-28 shrink-0">
              <input
                value={textOf(location.id)}
                onChange={(event) => {
                  setTexts({ ...texts, [location.id]: event.target.value })
                  setDone(false)
                }}
                inputMode="numeric"
                maxLength={8}
                className={`${inputClass} text-right`}
              />
            </span>
          </label>
        ))}
        {invalid && <p className="text-sm text-amber-800">Escribe números enteros.</p>}
        <ErrorMessage message={error} />
        {done && changed.length === 0 && (
          <p role="status" className="text-sm text-green-800">
            Guardado.
          </p>
        )}
        <button
          type="submit"
          disabled={busy || invalid || changed.length === 0}
          className={`${buttonClass} w-full`}
        >
          {busy ? 'Guardando…' : 'Guardar mínimos'}
        </button>
      </Card>
    </form>
  )
}
