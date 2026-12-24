/** Create or change a supplier (UC-08, HU-13). The RUC cannot change after creating it. */
import { type FormEvent, useState } from 'react'

import { type Schemas, unwrap } from '../api/coreClient'
import { useCore } from '../api/useCore'
import { ActiveSwitch } from '../components/ActiveSwitch'
import { Field } from '../components/Field'
import { Card, ErrorMessage, Screen, buttonClass, inputClass } from '../components/Screen'
import {
  SAME_RUC,
  type SupplierDraft,
  changedFields,
  saveError,
  supplierBody,
  supplierDraft,
  supplierProblem,
} from '../lib/people'
import { useLoad } from '../lib/useLoad'
import { navigate, useLeaveGuard } from '../router'

export function SupplierPage({ id }: { id: number | null }) {
  const core = useCore()
  const { data, error, loading } = useLoad(id === null ? null : `supplier-${id}`, () =>
    unwrap(core.GET('/v1/suppliers/{supplier_id}', { params: { path: { supplier_id: id! } } })),
  )
  return (
    <Screen title={id === null ? 'Proveedor nuevo' : 'Proveedor'} back="/proveedores">
      <ErrorMessage message={error} />
      {loading && <p className="text-sm text-slate-500">Cargando…</p>}
      {(id === null || data) && <SupplierForm supplier={data} />}
    </Screen>
  )
}

function SupplierForm({ supplier }: { supplier?: Schemas['SupplierOut'] }) {
  const core = useCore()
  const [saved] = useState(() => supplierDraft(supplier))
  const [draft, setDraft] = useState(saved)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const changes = changedFields(supplierBody(saved), supplierBody(draft))
  const dirty = Object.keys(changes).length > 0 || draft.ruc !== saved.ruc
  const problem = supplierProblem(draft)
  const set = (change: Partial<SupplierDraft>) => setDraft({ ...draft, ...change })
  useLeaveGuard(dirty ? 'Hay cambios sin guardar. ¿Salir de todas formas?' : null)

  async function save(body: Schemas['SupplierUpdate']) {
    setBusy(true)
    setError(null)
    try {
      await unwrap(
        supplier
          ? core.PATCH('/v1/suppliers/{supplier_id}', {
              params: { path: { supplier_id: supplier.id } },
              body,
            })
          : core.POST('/v1/suppliers', { body: { ruc: draft.ruc.trim(), ...supplierBody(draft) } }),
      )
      navigate('/proveedores', { force: true })
    } catch (caught) {
      setError(saveError(caught, SAME_RUC, !supplier))
      setBusy(false)
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    if (dirty && !problem && !busy) void save(changes)
  }

  return (
    <>
      <form onSubmit={submit}>
        <Card>
          <Field
            label="RUC"
            hint={supplier ? 'No se puede cambiar.' : 'Revísalo bien: después no se puede cambiar.'}
          >
            <input
              value={draft.ruc}
              onChange={(event) => set({ ruc: event.target.value })}
              disabled={supplier !== undefined}
              inputMode="numeric"
              maxLength={11}
              className={`${inputClass} disabled:bg-slate-100`}
            />
          </Field>
          <Field label="Nombre o razón social">
            <input
              value={draft.name}
              onChange={(event) => set({ name: event.target.value })}
              maxLength={200}
              className={inputClass}
            />
          </Field>
          <Field label="Persona de contacto">
            <input
              value={draft.contact}
              onChange={(event) => set({ contact: event.target.value })}
              maxLength={120}
              className={inputClass}
            />
          </Field>
          <Field label="Teléfono">
            <input
              value={draft.phone}
              onChange={(event) => set({ phone: event.target.value })}
              inputMode="tel"
              maxLength={20}
              className={inputClass}
            />
          </Field>
          {dirty && problem && <p className="text-sm text-amber-800">{problem}</p>}
          <ErrorMessage message={error} />
          <button
            type="submit"
            disabled={busy || !dirty || problem !== null}
            className={`${buttonClass} w-full`}
          >
            {busy ? 'Guardando…' : 'Guardar'}
          </button>
        </Card>
      </form>
      {supplier && !dirty && (
        <ActiveSwitch
          active={supplier.active}
          busy={busy}
          explanation="Un proveedor inactivo no aparece al ingresar mercadería."
          onChange={(active) => void save({ active })}
        />
      )}
    </>
  )
}
