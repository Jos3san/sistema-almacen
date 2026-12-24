/** The warehouse's tray: orders with something reserved, by delivery date (UC-21, HU-28). */
import { unwrap } from '../api/coreClient'
import { useCore } from '../api/useCore'
import { Card, ErrorMessage, Screen } from '../components/Screen'
import { URGENCY, groupByUrgency, showDay, todayInLima } from '../lib/delivery'
import { DELIVERY_MODE, ORDER_STATUS } from '../lib/orders'
import { useLoad } from '../lib/useLoad'
import { navigate } from '../router'

const LIMIT = 100

export function ReadyOrdersPage() {
  const core = useCore()
  const { data, error, loading } = useLoad('ready', () =>
    unwrap(core.GET('/v1/ready-orders', { params: { query: { limit: LIMIT } } })),
  )
  const orders = data?.items ?? []

  return (
    <Screen title="Por despachar" back="/">
      <ErrorMessage message={error} />
      {loading && <p className="text-sm text-slate-500">Cargando…</p>}
      {data && orders.length === 0 && (
        <p className="text-slate-600">No hay pedidos con productos reservados.</p>
      )}
      {(data?.total ?? 0) > LIMIT && (
        <p className="text-sm text-slate-600">
          Se muestran los {LIMIT} más urgentes de {data?.total}.
        </p>
      )}
      {groupByUrgency(orders, todayInLima()).map((group) => (
        <section key={group.urgency} className="space-y-2">
          <h2
            className={`font-semibold ${group.urgency === 'late' ? 'text-amber-800' : 'text-slate-700'}`}
          >
            {URGENCY[group.urgency]} ({group.items.length})
          </h2>
          {group.items.map((order) => (
            <button
              key={order.id}
              type="button"
              onClick={() => navigate(`/despachos/${order.id}`)}
              className="block w-full text-left"
            >
              <Card>
                <p className="font-medium text-slate-900">
                  N.º {order.number} · {order.customer_name}
                </p>
                <p className="text-sm text-slate-600">
                  {DELIVERY_MODE[order.delivery_mode] ?? order.delivery_mode} ·{' '}
                  {ORDER_STATUS[order.status] ?? order.status}
                  {order.delivery_date && ` · ${showDay(order.delivery_date)}`}
                </p>
                <ul className="text-sm text-slate-700">
                  {order.lines.map((line) => (
                    <li key={line.order_line_id}>
                      {line.ready} {line.presentation_name} · {line.product_name}
                      {line.shortage > 0 && (
                        <span className="ml-1 rounded bg-amber-100 px-1 text-xs text-amber-800">
                          faltan {line.shortage} u.
                        </span>
                      )}
                    </li>
                  ))}
                </ul>
              </Card>
            </button>
          ))}
        </section>
      ))}
    </Screen>
  )
}
