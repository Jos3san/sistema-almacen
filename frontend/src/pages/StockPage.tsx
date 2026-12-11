/** Check the stock of a product in every location, on the phone (UC-10, HU-15). */
import { useState } from 'react'

import { type Schemas, unwrap } from '../api/coreClient'
import { useCore } from '../api/useCore'
import { Card, ErrorMessage, Screen, inputClass } from '../components/Screen'
import { useDebounced } from '../lib/useDebounced'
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
        <p className="text-xs text-slate-500">
          {item.sku} · en {item.base_unit.toLowerCase()}
        </p>
      </div>
      <ul className="divide-y divide-slate-100">
        {item.locations.map((row) => (
          <li key={row.location_id} className="flex items-start justify-between gap-3 py-2">
            <div className="min-w-0">
              <p className="text-sm text-slate-800">{row.location_name}</p>
              <p className="text-xs text-slate-500">
                Físico {row.physical} · reservado {row.reserved}
                {row.available > 0 && ` · ${row.equivalence}`}
              </p>
              {row.below_minimum && (
                <span className="mt-1 inline-block rounded bg-amber-100 px-2 text-xs text-amber-800">
                  Bajo el mínimo ({row.minimum})
                </span>
              )}
            </div>
            <p className="shrink-0 text-right">
              <span className="block text-xl font-semibold text-slate-900">{row.available}</span>
              <span className="text-xs text-slate-500">disponible</span>
            </p>
          </li>
        ))}
      </ul>
    </Card>
  )
}
