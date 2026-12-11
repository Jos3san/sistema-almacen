/** Find the customer of an order, or create one on the spot (UC-16 precondition, UC-07). */
import { type FormEvent, useState } from 'react'

import { CoreError, type Schemas, unwrap } from '../api/coreClient'
import { useCore } from '../api/useCore'
import { useDebounced } from '../lib/useDebounced'
import { useLoad } from '../lib/useLoad'
import { ErrorMessage, inputClass, secondaryButtonClass } from './Screen'

type Customer = Schemas['CustomerOut']

export function CustomerPicker({
  value,
  onChange,
}: {
  value: Customer | null
  onChange: (customer: Customer | null) => void
}) {
  const core = useCore()
  const [text, setText] = useState('')
  const query = useDebounced(text.trim())
  const [creating, setCreating] = useState(false)
  const search = useLoad(!value && query.length >= 2 ? query : null, () =>
    unwrap(core.GET('/v1/customers', { params: { query: { q: query, limit: 8 } } })),
  )
  const results = text.trim().length >= 2 ? (search.data?.items ?? []) : []

  if (value) {
    return (
      <div className="flex items-center justify-between gap-2">
        <div className="min-w-0">
          <p className="truncate font-medium text-slate-900">{value.name}</p>
          {value.document_number && (
            <p className="text-xs text-slate-500">
              {value.document_type} {value.document_number}
            </p>
          )}
        </div>
        <button type="button" onClick={() => onChange(null)} className={secondaryButtonClass}>
          Cambiar
        </button>
      </div>
    )
  }

  if (creating) {
    return (
      <NewCustomer
        initialName={text}
        onCreated={(customer) => {
          setCreating(false)
          onChange(customer)
        }}
        onCancel={() => setCreating(false)}
      />
    )
  }

  return (
    <div className="space-y-2">
      <input
        type="search"
        value={text}
        onChange={(event) => setText(event.target.value)}
        placeholder="Nombre o DNI/RUC del cliente"
        aria-label="Buscar cliente"
        className={inputClass}
      />
      <ErrorMessage message={search.error} />
      <ul className="divide-y divide-slate-100">
        {results.map((customer) => (
          <li key={customer.id}>
            <button
              type="button"
              onClick={() => onChange(customer)}
              className="w-full py-2 text-left text-slate-800"
            >
              {customer.name}
              {customer.document_number && (
                <span className="text-xs text-slate-500"> · {customer.document_number}</span>
              )}
            </button>
          </li>
        ))}
      </ul>
      <button type="button" onClick={() => setCreating(true)} className={secondaryButtonClass}>
        + Cliente nuevo
      </button>
    </div>
  )
}

function NewCustomer({
  initialName,
  onCreated,
  onCancel,
}: {
  initialName: string
  onCreated: (customer: Customer) => void
  onCancel: () => void
}) {
  const core = useCore()
  const [name, setName] = useState(initialName)
  const [phone, setPhone] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setSaving(true)
    setError(null)
    try {
      const body = { name: name.trim(), phone: phone.trim() || null }
      onCreated(await unwrap(core.POST('/v1/customers', { body })))
    } catch (caught) {
      setError((caught as CoreError).message)
    } finally {
      setSaving(false)
    }
  }

  // A <div> and not a <form>: this sits inside the order's form, and forms cannot nest.
  return (
    <div className="space-y-2">
      <input
        value={name}
        onChange={(event) => setName(event.target.value)}
        placeholder="Nombre del cliente"
        aria-label="Nombre del cliente"
        maxLength={200}
        className={inputClass}
      />
      <input
        value={phone}
        onChange={(event) => setPhone(event.target.value)}
        placeholder="Teléfono (opcional)"
        aria-label="Teléfono"
        inputMode="tel"
        maxLength={20}
        className={inputClass}
      />
      <ErrorMessage message={error} />
      <div className="flex gap-2">
        <button
          type="button"
          onClick={(event) => void submit(event)}
          disabled={saving || !name.trim()}
          className={secondaryButtonClass}
        >
          {saving ? 'Guardando…' : 'Guardar cliente'}
        </button>
        <button type="button" onClick={onCancel} className={secondaryButtonClass}>
          Cancelar
        </button>
      </div>
    </div>
  )
}
