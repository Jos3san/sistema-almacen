/** The stores and warehouses where there is stock (UC-06, RF-05, HU-11). */
import { type FormEvent, useState } from 'react'

import { type Schemas, unwrap } from '../api/coreClient'
import { useCore } from '../api/useCore'
import { ActiveSwitch } from '../components/ActiveSwitch'
import { InactiveTag } from '../components/Directory'
import { Field } from '../components/Field'
import {
  Card,
  ErrorMessage,
  Screen,
  buttonClass,
  inputClass,
  secondaryButtonClass,
} from '../components/Screen'
import { changedFields, saveError } from '../lib/people'
import { SAME_NAME, deactivateError } from '../lib/products'
import { useLoad } from '../lib/useLoad'
import { useLeaveGuard } from '../router'

type Location = Schemas['LocationOut']
type LocationType = Schemas['LocationCreate']['type']

const TYPES: Record<string, string> = { STORE: 'Tienda', WAREHOUSE: 'Almacén' }

export function LocationsPage() {
  const core = useCore()
  const { data, error, loading, reload } = useLoad('locations', () =>
    unwrap(core.GET('/v1/locations', { params: { query: { all: true } } })),
  )
  const [open, setOpen] = useState<number | 'new' | null>(null)
  const saved = () => {
    setOpen(null)
    reload()
  }
  return (
    <Screen title="Ubicaciones" back="/">
      <ErrorMessage message={error} />
      {loading && !data && <p className="text-sm text-slate-500">Cargando…</p>}
      {data?.length === 0 && (
        <p className="text-slate-600">Todavía no hay ubicaciones. Crea tu tienda o almacén.</p>
      )}
      {data?.map((location) =>
        open === location.id ? (
          <LocationForm
            key={location.id}
            location={location}
            onSaved={saved}
            onCancel={() => setOpen(null)}
          />
        ) : (
          <Card key={location.id}>
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="font-medium text-slate-900">{location.name}</p>
                <p className="text-xs text-slate-600">
                  {[TYPES[location.type], location.address].filter(Boolean).join(' · ')}
                </p>
                {!location.active && <InactiveTag />}
              </div>
              {open === null && (
                <button
                  type="button"
                  onClick={() => setOpen(location.id)}
                  aria-label={`Editar ${location.name}`}
                  className="px-2 py-1 text-sm text-brand underline"
                >
                  Editar
                </button>
              )}
            </div>
          </Card>
        ),
      )}
      {data && open === null && (
        <button
          type="button"
          onClick={() => setOpen('new')}
          className={`${secondaryButtonClass} w-full`}
        >
          + Nueva ubicación
        </button>
      )}
      {open === 'new' && <LocationForm onSaved={saved} onCancel={() => setOpen(null)} />}
    </Screen>
  )
}

function LocationForm({
  location,
  onSaved,
  onCancel,
}: {
  location?: Location
  onSaved: () => void
  onCancel: () => void
}) {
  const core = useCore()
  const [name, setName] = useState(location?.name ?? '')
  const [address, setAddress] = useState(location?.address ?? '')
  const [type, setType] = useState<LocationType>('STORE')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const body = { name: name.trim(), address: address.trim() || null }
  const changes = changedFields(
    { name: location?.name ?? '', address: location?.address ?? null },
    body,
  )
  const dirty = Object.keys(changes).length > 0
  useLeaveGuard(dirty ? 'Hay cambios sin guardar. ¿Salir de todas formas?' : null)

  async function save(update: Schemas['LocationUpdate']) {
    setBusy(true)
    setError(null)
    try {
      await unwrap(
        location
          ? core.PATCH('/v1/locations/{location_id}', {
              params: { path: { location_id: location.id } },
              body: update,
            })
          : core.POST('/v1/locations', { body: { ...body, type } }),
      )
      onSaved()
    } catch (caught) {
      setError(
        update.active === false
          ? deactivateError(caught, 'Todavía tiene stock. Transfiérelo a otra ubicación antes.')
          : saveError(caught, SAME_NAME, false),
      )
      setBusy(false)
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    if (dirty && body.name && !busy) void save(changes)
  }

  return (
    <>
      <form onSubmit={submit}>
        <Card>
          <Field label="Nombre">
            <input
              value={name}
              onChange={(event) => setName(event.target.value)}
              maxLength={60}
              autoFocus
              className={inputClass}
            />
          </Field>
          {location ? (
            <p className="text-sm text-slate-600">{TYPES[location.type]}: el tipo no cambia.</p>
          ) : (
            <Field label="Tipo" hint="Después no se puede cambiar.">
              <select
                value={type}
                onChange={(event) => setType(event.target.value as LocationType)}
                className={inputClass}
              >
                <option value="STORE">Tienda</option>
                <option value="WAREHOUSE">Almacén</option>
              </select>
            </Field>
          )}
          <Field label="Dirección (opcional)">
            <input
              value={address}
              onChange={(event) => setAddress(event.target.value)}
              maxLength={200}
              className={inputClass}
            />
          </Field>
          <ErrorMessage message={error} />
          <div className="flex gap-2">
            <button type="submit" disabled={busy || !dirty || !body.name} className={buttonClass}>
              {busy ? 'Guardando…' : 'Guardar'}
            </button>
            <button
              type="button"
              onClick={onCancel}
              disabled={busy}
              className={secondaryButtonClass}
            >
              Cancelar
            </button>
          </div>
        </Card>
      </form>
      {location && !dirty && (
        <ActiveSwitch
          active={location.active}
          busy={busy}
          explanation="Una ubicación inactiva no aparece al vender, ingresar ni transferir."
          onChange={(active) => void save({ active })}
        />
      )}
    </>
  )
}
