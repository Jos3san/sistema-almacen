/** Check the stock of a product in every location, on the phone (UC-10, HU-15). */
import { useState } from 'react'

import { type Schemas, unwrap } from '../api/coreClient'
import { useCore } from '../api/useCore'
import { OpenedBox } from '../components/OpenedBox'
import { Card, ErrorMessage, Screen, inputClass } from '../components/Screen'
import { useDebounced } from '../lib/useDebounced'
import { packed, withUnit } from '../lib/units'
import { useLoad } from '../lib/useLoad'

export function StockPage() {
  const core = useCore()
  const [text, setText] = useState('')
  const query = useDebounced(text.trim())
  const search = useLoad(query.length >= 2 ? query : null, () =>
    unwrap(core.GET('/v1/stock', { params: { query: { q: query, limit: 20 } } })),
  )
  const items = search.data?.items ?? []
  const { error, loading } = search

  return (
    <Screen title="Consultar stock" back="/">
      <input
        type="search"
        value={text}
        onChange={(event) => setText(event.target.value)}
        placeholder="Nombre, SKU o código de barras"
        aria-label="Buscar producto"
        autoFocus
        className={inputClass}
      />
      <ErrorMessage message={error} />
      {loading && <p className="text-sm text-slate-500">Buscando…</p>}
      {!loading && query.length >= 2 && items.length === 0 && !error && (
        <p className="text-slate-600">No hay productos activos con "{query}".</p>
      )}
      {items.map((item) => (
        <ProductStock key={item.product_id} item={item} />
      ))}
    </Screen>
  )
}

function ProductStock({ item }: { item: Schemas['ProductStockOut'] }) {
  return (
    <Card>
      <div>
        <p className="font-medium text-slate-900">{item.name}</p>
        <p className="text-xs text-slate-500">{item.sku}</p>
      </div>
      <ul className="divide-y divide-slate-100">
        {item.locations.map((row) => (
          <li key={row.location_id} className="py-2">
            <p className="text-sm text-slate-700">{row.location_name}</p>
            <p className="text-lg font-semibold text-slate-900">
              {row.available > 0
                ? packed(row.available, item.base_unit, item.presentations)
                : 'Nada disponible'}
            </p>
            <p className="text-xs text-slate-600">
              {withUnit(row.available, item.base_unit)} para vender
              {row.reserved > 0 &&
                ` · hay ${row.physical}, ${row.reserved} reservadas para pedidos`}
            </p>
            {row.below_minimum && (
              <span className="mt-1 inline-block rounded bg-amber-100 px-2 text-xs text-amber-800">
                Bajo el mínimo ({packed(row.minimum ?? 0, item.base_unit, item.presentations)})
              </span>
            )}
          </li>
        ))}
      </ul>
      <OpenedBox item={item} />
    </Card>
  )
}
