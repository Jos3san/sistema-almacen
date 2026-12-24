/** What to buy: what orders are waiting for, and what is below its minimum (UC-30, RF-24). */
import { unwrap } from '../api/coreClient'
import { useCore } from '../api/useCore'
import { Card, ErrorMessage, Screen } from '../components/Screen'
import { useLoad } from '../lib/useLoad'

export function ToBuyPage() {
  const core = useCore()
  const { data, error, loading } = useLoad('to-buy', () =>
    Promise.all([
      unwrap(core.GET('/v1/shortages')),
      unwrap(core.GET('/v1/low-stock')),
      unwrap(core.GET('/v1/locations')),
    ]),
  )
  const [shortages, low, locations] = data ?? [[], [], []]
  const placeOf = (id: number) => locations.find((location) => location.id === id)?.name ?? ''

  return (
    <Screen title="Por comprar" back="/">
      <ErrorMessage message={error} />
      {loading && <p className="text-sm text-slate-500">Cargando…</p>}
      {data && (
        <>
          <Card>
            <h2 className="font-semibold text-slate-700">Faltantes de pedidos</h2>
            <p className="text-xs text-slate-600">
              Clientes ya los pidieron. Al ingresar la mercadería se reservan solos.
            </p>
            {shortages.length === 0 && <p className="text-slate-600">No falta nada.</p>}
            <ul className="divide-y divide-slate-100">
              {shortages.map((row) => (
                <Row
                  key={`${row.product_id}-${row.location_id}`}
                  name={row.product_name}
                  detail={`${row.sku} · ${placeOf(row.location_id)} · ${row.orders} ${
                    row.orders === 1 ? 'pedido' : 'pedidos'
                  }`}
                  value={`${row.units} u.`}
                />
              ))}
            </ul>
          </Card>
          <Card>
            <h2 className="font-semibold text-slate-700">Stock bajo</h2>
            <p className="text-xs text-slate-600">Disponible menor que el mínimo del producto.</p>
            {low.length === 0 && <p className="text-slate-600">Todo está sobre su mínimo.</p>}
            <ul className="divide-y divide-slate-100">
              {low.map((row) => (
                <Row
                  key={`${row.product_id}-${row.location_id}`}
                  name={row.product_name}
                  detail={`${row.sku} · ${row.location_name} · mínimo ${row.minimum}`}
                  value={`${row.available} u.`}
                />
              ))}
            </ul>
          </Card>
        </>
      )}
    </Screen>
  )
}

function Row({ name, detail, value }: { name: string; detail: string; value: string }) {
  return (
    <li className="flex items-center justify-between gap-3 py-2">
      <div className="min-w-0">
        <p className="text-slate-900">{name}</p>
        <p className="text-xs text-slate-600">{detail}</p>
      </div>
      <p className="shrink-0 font-semibold text-slate-900">{value}</p>
    </li>
  )
}
