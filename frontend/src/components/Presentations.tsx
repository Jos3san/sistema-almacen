/** How a product is sold: by unit, box, dozen… each with its prices (HU-07, HU-08). */
import { type FormEvent, useState } from 'react'

import { type Schemas, unwrap } from '../api/coreClient'
import { useCan, useCore } from '../api/useCore'
import { sellable } from '../lib/orders'
import { saveError } from '../lib/people'
import { SAME_PRESENTATION, presentationProblem, wholeNumber } from '../lib/products'
import { useLeaveGuard } from '../router'
import { InactiveTag } from './Directory'
import { Field } from './Field'
import { PriceTiers } from './PriceTiers'
import { Card, ErrorMessage, buttonClass, inputClass, secondaryButtonClass } from './Screen'

type Product = Schemas['ProductOut']
type Presentation = Schemas['PresentationOut']

interface Props {
  product: Product
  onChange: (product: Product) => void
}

export function Presentations({ product, onChange }: Props) {
  const [adding, setAdding] = useState(false)
  return (
    <>
      <h2 className="pt-2 font-semibold text-slate-700">Presentaciones y precios</h2>
      <p className="text-sm text-slate-600">
        Los precios incluyen IGV. Los pedidos ya hechos mantienen el precio que tenían.
      </p>
      {product.active && !product.presentations.some(sellable) && (
        <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900">
          Todavía no se puede vender: le falta un precio.
        </p>
      )}
      {product.presentations.map((presentation) => (
        <PresentationCard
          key={presentation.id}
          product={product}
          presentation={presentation}
          onChange={onChange}
        />
      ))}
      {adding ? (
        <NewPresentation
          product={product}
          onChange={(updated) => {
            onChange(updated)
            setAdding(false)
          }}
          onCancel={() => setAdding(false)}
        />
      ) : (
        <button
          type="button"
          onClick={() => setAdding(true)}
          className={`${secondaryButtonClass} w-full`}
        >
          + Agregar presentación (caja, docena…)
        </button>
      )}
    </>
  )
}

function PresentationCard({
  product,
  presentation,
  onChange,
}: Props & { presentation: Presentation }) {
  const core = useCore()
  const mayPrice = useCan()('price.edit')
  const [editing, setEditing] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const unit = product.base_unit.toLowerCase()
  // The base presentation (factor 1) is the product itself: it cannot be deactivated.
  const isBase = presentation.factor === 1

  async function save(body: Schemas['PresentationUpdate']) {
    setBusy(true)
    setError(null)
    try {
      const updated = await unwrap(
        core.PATCH('/v1/presentations/{presentation_id}', {
          params: { path: { presentation_id: presentation.id } },
          body,
        }),
      )
      onChange(updated)
      setEditing(false)
    } catch (caught) {
      setError(saveError(caught, SAME_PRESENTATION, false))
    }
    setBusy(false)
  }

  return (
    <Card>
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 className="font-medium text-slate-900">{presentation.name}</h3>
          <p className="text-xs text-slate-600">
            {isBase ? 'La unidad base' : `Trae ${presentation.factor} × ${unit}`}
            {presentation.barcode && ` · ${presentation.barcode}`}
          </p>
          {!presentation.active && <InactiveTag />}
        </div>
        {!isBase && !editing && (
          <button
            type="button"
            onClick={() => setEditing(true)}
            aria-label={`Editar ${presentation.name}`}
            className="px-2 py-1 text-sm text-brand underline"
          >
            Editar
          </button>
        )}
      </div>
      {editing && (
        <EditPresentation
          presentation={presentation}
          busy={busy}
          onSave={(body) => void save(body)}
          onCancel={() => setEditing(false)}
        />
      )}
      <ErrorMessage message={error} />
      <PriceTiers
        presentation={presentation}
        unit={unit}
        readOnly={!mayPrice || !presentation.active}
        onChange={onChange}
      />
    </Card>
  )
}

/** Name, barcode and status. How many units it brings never changes (docs/09). */
function EditPresentation({
  presentation,
  busy,
  onSave,
  onCancel,
}: {
  presentation: Presentation
  busy: boolean
  onSave: (body: Schemas['PresentationUpdate']) => void
  onCancel: () => void
}) {
  const [name, setName] = useState(presentation.name)
  const [barcode, setBarcode] = useState(presentation.barcode ?? '')
  const body: Schemas['PresentationUpdate'] = {}
  if (name.trim() !== presentation.name) body.name = name.trim()
  if ((barcode.trim() || null) !== presentation.barcode) body.barcode = barcode.trim() || null
  const dirty = Object.keys(body).length > 0
  const problem = presentationProblem({ name, barcode, factor: String(presentation.factor) })
  useLeaveGuard(dirty ? 'Hay cambios sin guardar. ¿Salir de todas formas?' : null)

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        if (dirty && !problem && !busy) onSave(body)
      }}
      className="space-y-2 rounded-lg bg-slate-50 p-3"
    >
      <Field label="Nombre">
        <input
          value={name}
          onChange={(event) => setName(event.target.value.toUpperCase())}
          maxLength={30}
          className={inputClass}
        />
      </Field>
      <Field label="Código de barras (opcional)">
        <input
          value={barcode}
          onChange={(event) => setBarcode(event.target.value)}
          maxLength={32}
          className={inputClass}
        />
      </Field>
      <p className="text-xs text-slate-600">
        Las unidades que trae no se pueden cambiar. Si están mal, desactívala y crea otra.
      </p>
      {dirty && problem && <p className="text-sm text-amber-800">{problem}</p>}
      <div className="flex flex-wrap gap-2">
        <button type="submit" disabled={busy || !dirty || problem !== null} className={buttonClass}>
          Guardar
        </button>
        <button type="button" onClick={onCancel} disabled={busy} className={secondaryButtonClass}>
          Cancelar
        </button>
        <button
          type="button"
          disabled={busy || dirty}
          onClick={() => onSave({ active: !presentation.active })}
          className={secondaryButtonClass}
        >
          {presentation.active ? 'Desactivar' : 'Volver a activar'}
        </button>
      </div>
    </form>
  )
}

function NewPresentation({ product, onChange, onCancel }: Props & { onCancel: () => void }) {
  const core = useCore()
  const [draft, setDraft] = useState({ name: '', factor: '', barcode: '' })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const problem = presentationProblem(draft)
  const dirty = Object.values(draft).some((text) => text.trim() !== '')
  useLeaveGuard(dirty ? 'La presentación nueva no se guardó. ¿Salir de todas formas?' : null)

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (problem || busy) return
    setBusy(true)
    setError(null)
    try {
      onChange(
        await unwrap(
          core.POST('/v1/products/{product_id}/presentations', {
            params: { path: { product_id: product.id } },
            body: {
              name: draft.name.trim(),
              factor: wholeNumber(draft.factor)!,
              barcode: draft.barcode.trim() || null,
            },
          }),
        ),
      )
    } catch (caught) {
      setError(saveError(caught, SAME_PRESENTATION, false))
      setBusy(false)
    }
  }

  return (
    <form onSubmit={(event) => void submit(event)}>
      <Card>
        <h3 className="font-medium text-slate-900">Presentación nueva</h3>
        <Field label="Nombre de la presentación">
          <input
            value={draft.name}
            onChange={(event) => setDraft({ ...draft, name: event.target.value.toUpperCase() })}
            placeholder="CAJA"
            maxLength={30}
            className={inputClass}
          />
        </Field>
        <Field
          label="¿Cuántas unidades trae?"
          hint={`En ${product.base_unit.toLowerCase()}. Revísalo bien: después no se puede cambiar.`}
        >
          <input
            value={draft.factor}
            onChange={(event) => setDraft({ ...draft, factor: event.target.value })}
            inputMode="numeric"
            placeholder="12"
            maxLength={6}
            className={inputClass}
          />
        </Field>
        <Field label="Código de barras de la presentación (opcional)">
          <input
            value={draft.barcode}
            onChange={(event) => setDraft({ ...draft, barcode: event.target.value })}
            maxLength={32}
            className={inputClass}
          />
        </Field>
        {dirty && problem && <p className="text-sm text-amber-800">{problem}</p>}
        <ErrorMessage message={error} />
        <div className="flex gap-2">
          <button type="submit" disabled={busy || problem !== null} className={buttonClass}>
            {busy ? 'Guardando…' : 'Agregar'}
          </button>
          <button type="button" onClick={onCancel} disabled={busy} className={secondaryButtonClass}>
            Cancelar
          </button>
        </div>
      </Card>
    </form>
  )
}
