/**
 * Dispatches to deliver, by date, and the delivered ones (UC-24, HU-31). A courier gets
 * only their own from the API; who prepares sees them all, with who takes each one.
 */
import { useState } from 'react'

import { type Schemas, unwrap } from '../api/coreClient'
import { useCan, useCore } from '../api/useCore'
import { Pager } from '../components/Pager'
import { Card, ErrorMessage, Screen } from '../components/Screen'
import { DISPATCH_STATUS, URGENCY, groupByUrgency, showDay, todayInLima } from '../lib/delivery'
import { money } from '../lib/orders'
import { useLoad } from '../lib/useLoad'
import { navigate } from '../router'

const PENDING_LIMIT = 100
const PAGE = 30

export function DeliveriesPage() {
  const core = useCore()
  const can = useCan()
  const seesAll = can('dispatch.prepare')
  const [delivered, setDelivered] = useState(false)
  const [mine, setMine] = useState(false)
  const [offset, setOffset] = useState(0)
  const query = delivered
    ? { status: 'DELIVERED' as const, mine, limit: PAGE, offset }
    : { pending: true, mine, limit: PENDING_LIMIT }
  const { data, error, loading } = useLoad(JSON.stringify(query), () =>
    unwrap(core.GET('/v1/dispatches', { params: { query } })),
  )
  const items = data?.items ?? []

  return (
    <Screen title={seesAll ? 'Entregas' : 'Mis entregas'} back="/">
      <div className="grid grid-cols-2 gap-2">
        {[false, true].map((value) => (
          <button
            key={String(value)}
            type="button"
            aria-pressed={delivered === value}
            onClick={() => {
              setDelivered(value)
              setOffset(0)
            }}
            className={`rounded-lg border px-2 py-2 ${
              delivered === value
                ? 'border-brand bg-brand text-white'
                : 'border-slate-300 bg-white text-slate-800'
            }`}
          >
            {value ? 'Entregadas' : 'Pendientes'}
          </button>
        ))}
      </div>
      {seesAll && can('dispatch.deliver') && (
        <label className="flex items-center gap-2 text-sm text-slate-700">
          <input
            type="checkbox"
            checked={mine}
            onChange={(event) => {
              setMine(event.target.checked)
              setOffset(0)
            }}
          />
          Solo las que llevo yo
        </label>
      )}
      <ErrorMessage message={error} />
      {loading && <p className="text-sm text-slate-500">Cargando…</p>}
      {data && items.length === 0 && (
        <p className="text-slate-600">
          {delivered ? 'Todavía no hay entregas.' : 'No hay entregas pendientes.'}
        </p>
      )}
      {!delivered && (data?.total ?? 0) > PENDING_LIMIT && (
        <p className="text-sm text-slate-600">
          Se muestran las {PENDING_LIMIT} más antiguas de {data?.total}.
        </p>
      )}
      {delivered ? (
        <>
          {items.map((dispatch) => (
            <DispatchCard key={dispatch.id} dispatch={dispatch} withCourier={seesAll} />
          ))}
          <Pager
            offset={offset}
            size={PAGE}
            shown={items.length}
            total={data?.total ?? 0}
            onChange={setOffset}
          />
        </>
      ) : (
        groupByUrgency(items, todayInLima()).map((group) => (
          <section key={group.urgency} className="space-y-2">
            <h2
              className={`font-semibold ${group.urgency === 'late' ? 'text-amber-800' : 'text-slate-700'}`}
            >
              {URGENCY[group.urgency]} ({group.items.length})
            </h2>
            {group.items.map((dispatch) => (
              <DispatchCard key={dispatch.id} dispatch={dispatch} withCourier={seesAll} />
            ))}
          </section>
        ))
      )}
    </Screen>
  )
}

function DispatchCard({
  dispatch,
  withCourier,
}: {
  dispatch: Schemas['DispatchOut']
  withCourier: boolean
}) {
  return (
    <button
      type="button"
      onClick={() => navigate(`/entregas/${dispatch.id}`)}
      className="block w-full text-left"
    >
      <Card>
        <div className="flex items-start justify-between gap-2">
          <p className="min-w-0 font-medium text-slate-900">
            Pedido N.º {dispatch.order_number} · {dispatch.customer_name}
          </p>
          <span className="shrink-0 rounded bg-slate-100 px-2 text-xs text-slate-700">
            {DISPATCH_STATUS[dispatch.status]}
          </span>
        </div>
        <p className="text-sm text-slate-600">
          {dispatch.delivery_mode === 'AGENCY' && 'Agencia · '}
          {dispatch.delivery_mode === 'PICKUP'
            ? 'Recojo en tienda'
            : (dispatch.customer_address ?? 'Sin dirección')}
          {dispatch.delivery_date && ` · ${showDay(dispatch.delivery_date)}`}
        </p>
        {withCourier && dispatch.courier_name && (
          <p className="text-sm text-slate-600">Lleva: {dispatch.courier_name}</p>
        )}
        {Number(dispatch.balance_due) > 0 && (
          <p className="text-sm font-medium text-slate-900">
            Por cobrar {money(dispatch.balance_due)}
          </p>
        )}
      </Card>
    </button>
  )
}
