/** Categories and brands: two lists of names to classify the products (RF-02, HU-07). */
import { type FormEvent, useState } from 'react'

import { type Schemas, unwrap } from '../api/coreClient'
import { useCore } from '../api/useCore'
import { InactiveTag } from '../components/Directory'
import {
  Card,
  ErrorMessage,
  Screen,
  buttonClass,
  inputClass,
  secondaryButtonClass,
} from '../components/Screen'
import { saveError } from '../lib/people'
import { SAME_NAME } from '../lib/products'
import { useLoad } from '../lib/useLoad'
import { useLeaveGuard } from '../router'

type Named = Schemas['NamedOut']

/** The calls of one list; categories and brands work the same way. */
interface NamedApi {
  list: () => Promise<Named[]>
  create: (name: string) => Promise<Named>
  update: (id: number, body: Schemas['NamedUpdate']) => Promise<Named>
}

export function CategoriesPage() {
  const core = useCore()
  const all = { params: { query: { all: true } } }
  const categories: NamedApi = {
    list: () => unwrap(core.GET('/v1/categories', all)),
    create: (name) => unwrap(core.POST('/v1/categories', { body: { name } })),
    update: (id, body) =>
      unwrap(
        core.PATCH('/v1/categories/{category_id}', { params: { path: { category_id: id } }, body }),
      ),
  }
  const brands: NamedApi = {
    list: () => unwrap(core.GET('/v1/brands', all)),
    create: (name) => unwrap(core.POST('/v1/brands', { body: { name } })),
    update: (id, body) =>
      unwrap(core.PATCH('/v1/brands/{brand_id}', { params: { path: { brand_id: id } }, body })),
  }
  return (
    <Screen title="Categorías y marcas" back="/">
      <p className="text-sm text-slate-600">
        Desactivar una no cambia sus productos: solo deja de aparecer al elegir.
      </p>
      <NamedList title="Categorías" newLabel="Categoría nueva" api={categories} />
      <NamedList title="Marcas" newLabel="Marca nueva" api={brands} />
    </Screen>
  )
}

function NamedList({ title, newLabel, api }: { title: string; newLabel: string; api: NamedApi }) {
  const { data, error, loading, reload } = useLoad(title, api.list)
  const [name, setName] = useState('')
  const [editing, setEditing] = useState<number | null>(null)
  const [busy, setBusy] = useState(false)
  const [failure, setFailure] = useState<string | null>(null)
  useLeaveGuard(name.trim() ? `«${name.trim()}» no se guardó. ¿Salir de todas formas?` : null)

  /** Run a change and reload the list; true if it was saved. */
  async function run(change: () => Promise<Named>): Promise<boolean> {
    setBusy(true)
    setFailure(null)
    try {
      await change()
      reload()
      return true
    } catch (caught) {
      setFailure(saveError(caught, SAME_NAME, false))
      return false
    } finally {
      setBusy(false)
    }
  }

  async function add(event: FormEvent) {
    event.preventDefault()
    if (name.trim() && !busy && (await run(() => api.create(name.trim())))) setName('')
  }

  return (
    <section aria-label={title}>
      <Card>
        <h2 className="font-semibold text-slate-700">{title}</h2>
        <form onSubmit={(event) => void add(event)} className="flex gap-2">
          <input
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder={newLabel}
            aria-label={newLabel}
            maxLength={60}
            className={inputClass}
          />
          <button type="submit" disabled={busy || !name.trim()} className={buttonClass}>
            Agregar
          </button>
        </form>
        <ErrorMessage message={failure ?? error} />
        {loading && !data && <p className="text-sm text-slate-500">Cargando…</p>}
        {data?.length === 0 && <p className="text-sm text-slate-600">Todavía no hay ninguna.</p>}
        <ul className="divide-y divide-slate-100">
          {data?.map((item) => (
            <li key={item.id} className="py-2">
              {editing === item.id ? (
                <NameEditor
                  item={item}
                  busy={busy}
                  onSave={async (body) => {
                    if (await run(() => api.update(item.id, body))) setEditing(null)
                  }}
                  onCancel={() => setEditing(null)}
                />
              ) : (
                <div className="flex items-center justify-between gap-3">
                  <span className="min-w-0 text-slate-900">
                    {item.name} {!item.active && <InactiveTag />}
                  </span>
                  <button
                    type="button"
                    onClick={() => setEditing(item.id)}
                    aria-label={`Editar ${item.name}`}
                    className="px-2 py-1 text-sm text-brand underline"
                  >
                    Editar
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      </Card>
    </section>
  )
}

function NameEditor({
  item,
  busy,
  onSave,
  onCancel,
}: {
  item: Named
  busy: boolean
  onSave: (body: Schemas['NamedUpdate']) => Promise<void>
  onCancel: () => void
}) {
  const [name, setName] = useState(item.name)
  const dirty = name.trim() !== item.name
  useLeaveGuard(dirty ? 'Hay cambios sin guardar. ¿Salir de todas formas?' : null)
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        if (dirty && name.trim() && !busy) void onSave({ name: name.trim() })
      }}
      className="space-y-2"
    >
      <input
        value={name}
        onChange={(event) => setName(event.target.value)}
        aria-label={`Nombre de ${item.name}`}
        maxLength={60}
        autoFocus
        className={inputClass}
      />
      <div className="flex flex-wrap gap-2">
        <button type="submit" disabled={busy || !dirty || !name.trim()} className={buttonClass}>
          Guardar
        </button>
        <button type="button" onClick={onCancel} disabled={busy} className={secondaryButtonClass}>
          Cancelar
        </button>
        <button
          type="button"
          disabled={busy || dirty}
          onClick={() => void onSave({ active: !item.active })}
          className={secondaryButtonClass}
        >
          {item.active ? 'Desactivar' : 'Volver a activar'}
        </button>
      </div>
    </form>
  )
}
