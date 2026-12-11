/**
 * The list of orders, newest first, a page at a time (UC-18).
 * "Only mine" is remembered on each device: on by default for who creates orders
 * (a seller's phone), off for the warehouse; the owner turns it off once.
 */
import { useState } from 'react'

import { unwrap } from '../api/coreClient'
import type { operations } from '../api/core'
import { useCan, useCore } from '../api/useCore'
import { useSession } from '../auth/context'
import {
  Card,
  ErrorMessage,
  Screen,
  buttonClass,
  inputClass,
  secondaryButtonClass,
} from '../components/Screen'
import { ORDER_STATUS, PAYMENT_STATUS, money } from '../lib/orders'
import { useDebounced } from '../lib/useDebounced'
import { useLoad } from '../lib/useLoad'
import { navigate } from '../router'

/** The statuses the list can filter by, as the API declares them. */
type Status = NonNullable<
  NonNullable<operations['list_orders_v1_orders_get']['parameters']['query']>['status']
>

const PAGE = 30
const ONLY_MINE = 'orders.onlyMine' // only this yes/no is kept on the device

export function OrdersPage() {
  const core = useCore()
  const can = useCan()
  const { state } = useSession()
  const userId = state.status === 'signedIn' ? state.session.user.id : null
  // What this device chose last; the first time, "mine" only for who creates orders
  // (a warehouse user would otherwise see an empty list).
  const [onlyMine, setOnlyMine] = useState(() => {
    const stored = localStorage.getItem(ONLY_MINE)
    return stored === null ? can('order.create') : stored === 'yes'
  })
  const [status, setStatus] = useState<Status | ''>('')
  const [numberText, setNumberText] = useState('')
  const [offset, setOffset] = useState(0)
  const number = useDebounced(numberText.trim())
  const query = {
    limit: PAGE,
    offset,
    seller_id: onlyMine && userId ? userId : undefined,
    status: status || undefined,
    number: /^\d+$/.test(number) ? Number(number) : undefined,
  }
  const { data, error, loading } = useLoad(JSON.stringify(query), () =>
    unwrap(core.GET('/v1/orders', { params: { query } })),
  )
  const orders = data?.items ?? []
  const total = data?.total ?? 0

  return (
    <Screen
      title="Pedidos"
      back="/"
      actions={
        can('order.create') && (
          <button
            type="button"
            onClick={() => navigate('/pedidos/nuevo')}
            className="text-sm font-medium text-slate-900"
          >
            + Nuevo
          </button>
        )
      }
    >
      <div className="flex gap-2">
        <input
          type="search"
          inputMode="numeric"
          value={numberText}
          onChange={(event) => {
            setNumberText(event.target.value)
            setOffset(0)
          }}
          placeholder="N.º de pedido"
          aria-label="Buscar por número"
          className={inputClass}
        />
        <select
          value={status}
          onChange={(event) => {
            setStatus(event.target.value as Status | '')
            setOffset(0)
          }}
          aria-label="Estado"
          className={inputClass}
        >
          <option value="">Todos</option>
          {Object.entries(ORDER_STATUS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </div>
      <label className="flex items-center gap-2 text-sm text-slate-700">
        <input
          type="checkbox"
          checked={onlyMine}
          onChange={(event) => {
            setOnlyMine(event.target.checked)
            localStorage.setItem(ONLY_MINE, event.target.checked ? 'yes' : 'no')
            setOffset(0)
          }}
        />
        Solo mis pedidos
      </label>
      <ErrorMessage message={error} />
      {loading && <p className="text-sm text-slate-500">Cargando…</p>}
      {!loading && orders.length === 0 && !error && (
        <div className="space-y-3 text-slate-600">
          <p>No hay pedidos con estos filtros.</p>
          {can('order.create') && (
            <button
              type="button"
              onClick={() => navigate('/pedidos/nuevo')}
              className={buttonClass}
            >
              Crear un pedido
            </button>
          )}
        </div>
      )}
      {orders.map((order) => (
        <button
          key={order.id}
          type="button"
          onClick={() => navigate(`/pedidos/${order.id}`)}
          className="block w-full text-left"
        >
          <Card>
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <p className="font-medium text-slate-900">
                  N.º {order.number} · <span className="truncate">{order.customer_name}</span>
                </p>
                <p className="text-xs text-slate-500">
                  {new Date(order.created_at).toLocaleString('es-PE', { timeZone: 'America/Lima' })}{' '}
                  · {order.seller_name}
                </p>
              </div>
              <p className="shrink-0 font-semibold text-slate-900">{money(order.total)}</p>
            </div>
            <div className="flex flex-wrap gap-1 text-xs">
              <span className="rounded bg-slate-100 px-2 text-slate-700">
                {ORDER_STATUS[order.status] ?? order.status}
              </span>
              <span className="rounded bg-slate-100 px-2 text-slate-700">
                {PAYMENT_STATUS[order.payment_status]}
              </span>
              {order.has_shortage && (
                <span className="rounded bg-amber-100 px-2 text-amber-800">Por conseguir</span>
              )}
            </div>
          </Card>
        </button>
      ))}
      {total > PAGE && (
        <div className="flex items-center justify-between gap-2 text-sm text-slate-600">
          <button
            type="button"
            disabled={offset === 0}
            onClick={() => setOffset(Math.max(0, offset - PAGE))}
            className={secondaryButtonClass}
          >
            ← Más recientes
          </button>
          <span>
            {offset + 1}–{offset + orders.length} de {total}
          </span>
          <button
            type="button"
            disabled={offset + PAGE >= total}
            onClick={() => setOffset(offset + PAGE)}
            className={secondaryButtonClass}
          >
            Anteriores →
          </button>
        </div>
      )}
    </Screen>
  )
}
