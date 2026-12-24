/** The prices of one presentation: "from 1, S/ 2.00; from 12, S/ 1.80" (RF-03, HU-08). */
import { type FormEvent, useState } from 'react'

import { type Schemas, unwrap } from '../api/coreClient'
import { useCore } from '../api/useCore'
import { money } from '../lib/orders'
import { saveError } from '../lib/people'
import {
  type TierDraft,
  pricePerUnit,
  tierDrafts,
  tiersBody,
  tiersProblem,
  tiersWarning,
} from '../lib/products'
import { useLeaveGuard } from '../router'
import { ErrorMessage, buttonClass, inputClass, secondaryButtonClass } from './Screen'

interface Props {
  presentation: Schemas['PresentationOut']
  /** The base unit of the product, in lower case. */
  unit: string
  onChange: (product: Schemas['ProductOut']) => void
}

export function PriceTiers({ readOnly, ...props }: Props & { readOnly: boolean }) {
  const [editing, setEditing] = useState(false)
  const { presentation, unit } = props
  if (editing && !readOnly) return <TierEditor {...props} onClose={() => setEditing(false)} />
  return (
    <>
      <ul className="divide-y divide-slate-100">
        {presentation.price_tiers.map((tier) => {
          const each = pricePerUnit(tier.price, presentation.factor)
          return (
            <li key={tier.min_quantity} className="flex justify-between gap-3 py-2 text-sm">
              <span className="text-slate-700">Desde {tier.min_quantity}</span>
              <span className="text-right">
                <span className="font-semibold text-slate-900">{money(tier.price)}</span>
                {each && (
                  <span className="block text-xs text-slate-600">
                    {money(each)} por {unit}
                  </span>
                )}
              </span>
            </li>
          )
        })}
      </ul>
      {presentation.price_tiers.length === 0 && (
        <p className="text-sm text-slate-600">Sin precio: no se vende así.</p>
      )}
      {!readOnly && (
        <button
          type="button"
          onClick={() => setEditing(true)}
          aria-label={`Precios de ${presentation.name}`}
          className={`${secondaryButtonClass} w-full`}
        >
          {presentation.price_tiers.length === 0 ? 'Poner precio' : 'Cambiar precios'}
        </button>
      )}
    </>
  )
}

function TierEditor({ presentation, onChange, onClose }: Props & { onClose: () => void }) {
  const core = useCore()
  const [saved] = useState(() => tierDrafts(presentation.price_tiers))
  const [tiers, setTiers] = useState(saved)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const problem = tiersProblem(tiers)
  const warning = tiersWarning(tiers)
  const dirty = JSON.stringify(tiers) !== JSON.stringify(saved)
  const name = presentation.name.toLowerCase()
  useLeaveGuard(dirty ? 'Los precios no se guardaron. ¿Salir de todas formas?' : null)

  const set = (index: number, change: Partial<TierDraft>) =>
    setTiers(tiers.map((tier, i) => (i === index ? { ...tier, ...change } : tier)))

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (problem || !dirty || busy) return
    setBusy(true)
    setError(null)
    try {
      const updated = await unwrap(
        core.PUT('/v1/presentations/{presentation_id}/price-tiers', {
          params: { path: { presentation_id: presentation.id } },
          body: { tiers: tiersBody(tiers) },
        }),
      )
      onChange(updated)
      onClose()
    } catch (caught) {
      // Saving the same prices again changes nothing, so trying again is safe.
      setError(saveError(caught, 'Alguien cambió estos precios. Recarga la página.', false))
      setBusy(false)
    }
  }

  return (
    <form onSubmit={(event) => void submit(event)} className="space-y-2 rounded-lg bg-slate-50 p-3">
      <p className="text-xs text-slate-600">
        Precio de cada {name} según cuántas compren. La primera fila es el precio normal.
      </p>
      {tiers.map((tier, index) => (
        <div key={index} className="flex items-end gap-2">
          <label className="w-24 space-y-1">
            <span className="text-xs text-slate-700">Desde</span>
            <input
              value={tier.from}
              onChange={(event) => set(index, { from: event.target.value })}
              disabled={index === 0}
              inputMode="numeric"
              maxLength={6}
              className={`${inputClass} disabled:bg-slate-100`}
            />
          </label>
          <label className="min-w-0 flex-1 space-y-1">
            <span className="text-xs text-slate-700">Precio S/</span>
            <input
              value={tier.price}
              onChange={(event) => set(index, { price: event.target.value })}
              inputMode="decimal"
              maxLength={13}
              className={inputClass}
            />
          </label>
          <button
            type="button"
            onClick={() => setTiers(tiers.filter((_, i) => i !== index))}
            aria-label={`Quitar el precio desde ${tier.from || '…'}`}
            className={`px-3 py-3 text-slate-600 ${index === 0 ? 'invisible' : ''}`}
          >
            ✕
          </button>
        </div>
      ))}
      <button
        type="button"
        disabled={tiers.length >= 20}
        onClick={() => setTiers([...tiers, { from: '', price: '' }])}
        className="py-2 text-sm text-brand underline"
      >
        + Precio por más cantidad
      </button>
      {dirty && problem && <p className="text-sm text-amber-800">{problem}</p>}
      {warning && <p className="text-sm text-amber-800">{warning}</p>}
      <ErrorMessage message={error} />
      <div className="flex gap-2">
        <button type="submit" disabled={busy || !dirty || problem !== null} className={buttonClass}>
          {busy ? 'Guardando…' : 'Guardar precios'}
        </button>
        <button type="button" onClick={onClose} disabled={busy} className={secondaryButtonClass}>
          Cancelar
        </button>
      </div>
    </form>
  )
}
