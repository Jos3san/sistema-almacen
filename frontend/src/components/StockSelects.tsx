/** Choose a location or a supplier in the forms that move stock. */
import { useState } from 'react'

import { unwrap } from '../api/coreClient'
import { useCore } from '../api/useCore'
import { useDebounced } from '../lib/useDebounced'
import { useLoad } from '../lib/useLoad'
import { Field } from './Field'
import { ErrorMessage, inputClass } from './Screen'

/**
 * The store or warehouse. Nothing is chosen for the person: goods registered in the
 * wrong place are hard to notice, and the document cannot be edited.
 */
export function LocationSelect({
  label,
  value,
  except,
  onChange,
}: {
  label: string
  value: number | null
  /** A location that cannot be chosen (the other end of a transfer). */
  except?: number | null
  onChange: (id: number | null, name: string) => void
}) {
  const core = useCore()
  const { data, error } = useLoad('locations', () => unwrap(core.GET('/v1/locations')))
  return (
    <>
      <Field label={label}>
        <select
          value={value ?? ''}
          onChange={(event) => {
            const id = Number(event.target.value) || null
            onChange(id, data?.find((location) => location.id === id)?.name ?? '')
          }}
          className={inputClass}
        >
          <option value="">{data ? 'Elige una' : 'Cargando…'}</option>
          {data?.map((location) => (
            <option key={location.id} value={location.id} disabled={location.id === except}>
              {location.name}
            </option>
          ))}
        </select>
      </Field>
      <ErrorMessage message={error} />
    </>
  )
}

const PAGE = 100

/** The supplier. A search box appears only if they do not fit in the list. */
export function SupplierSelect({
  value,
  onChange,
}: {
  value: number | null
  onChange: (id: number | null) => void
}) {
  const core = useCore()
  const [text, setText] = useState('')
  const q = useDebounced(text.trim())
  const { data, error } = useLoad(`suppliers-${q}`, () =>
    unwrap(core.GET('/v1/suppliers', { params: { query: { q: q || undefined, limit: PAGE } } })),
  )
  return (
    <>
      {(q !== '' || text !== '' || (data?.total ?? 0) > PAGE) && (
        <input
          type="search"
          value={text}
          onChange={(event) => {
            setText(event.target.value)
            onChange(null) // the chosen one may not be in the new list
          }}
          placeholder="Buscar proveedor"
          aria-label="Buscar proveedor"
          maxLength={100}
          className={inputClass}
        />
      )}
      <Field label="Proveedor">
        <select
          value={value ?? ''}
          onChange={(event) => onChange(Number(event.target.value) || null)}
          className={inputClass}
        >
          <option value="">{data ? 'Elige uno' : 'Cargando…'}</option>
          {data?.items.map((supplier) => (
            <option key={supplier.id} value={supplier.id}>
              {supplier.business_name}
            </option>
          ))}
        </select>
      </Field>
      {data?.total === 0 && q === '' && (
        <p className="text-sm text-amber-800">
          Todavía no hay proveedores. Los crea el dueño en Personas.
        </p>
      )}
      <ErrorMessage message={error} />
    </>
  )
}
