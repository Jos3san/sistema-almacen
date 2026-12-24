/** Create or change a customer (UC-07, HU-12). */
import { type FormEvent, useState } from 'react'

import { type Schemas, unwrap } from '../api/coreClient'
import { useCore } from '../api/useCore'
import { ActiveSwitch } from '../components/ActiveSwitch'
import { CustomerFields } from '../components/CustomerFields'
import { Card, ErrorMessage, Screen, buttonClass } from '../components/Screen'
import {
  SAME_DOCUMENT,
  customerBody,
  customerChanges,
  customerDraft,
  customerProblem,
  saveError,
} from '../lib/people'
import { useLoad } from '../lib/useLoad'
import { navigate, useLeaveGuard } from '../router'

export function CustomerPage({ id }: { id: number | null }) {
  const core = useCore()
  const { data, error, loading } = useLoad(id === null ? null : `customer-${id}`, () =>
    unwrap(core.GET('/v1/customers/{customer_id}', { params: { path: { customer_id: id! } } })),
  )
  return (
    <Screen title={id === null ? 'Cliente nuevo' : 'Cliente'} back="/clientes">
      <ErrorMessage message={error} />
      {loading && <p className="text-sm text-slate-500">Cargando…</p>}
      {(id === null || data) && <CustomerForm customer={data} />}
    </Screen>
  )
}

function CustomerForm({ customer }: { customer?: Schemas['CustomerOut'] }) {
  const core = useCore()
  const [saved] = useState(() => customerDraft(customer))
  const [draft, setDraft] = useState(saved)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const changes = customerChanges(saved, draft)
  const dirty = Object.keys(changes).length > 0
  const problem = customerProblem(draft)
  useLeaveGuard(dirty ? 'Hay cambios sin guardar. ¿Salir de todas formas?' : null)

  async function save(body: Schemas['CustomerUpdate']) {
    setBusy(true)
    setError(null)
    try {
      await unwrap(
        customer
          ? core.PATCH('/v1/customers/{customer_id}', {
              params: { path: { customer_id: customer.id } },
              body,
            })
          : core.POST('/v1/customers', { body: customerBody(draft) }),
      )
      navigate('/clientes', { force: true })
    } catch (caught) {
      setError(saveError(caught, SAME_DOCUMENT, !customer))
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
          <CustomerFields value={draft} onChange={setDraft} />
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
      {customer && !dirty && (
        <ActiveSwitch
          active={customer.active}
          busy={busy}
          explanation="Un cliente inactivo no aparece al tomar pedidos."
          onChange={(active) => void save({ active })}
        />
      )}
    </>
  )
}
