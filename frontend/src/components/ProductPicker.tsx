/** Search a product for an order or a stock document; returns it with its prices and stock. */
import { useState } from 'react'

import { CoreError, type Schemas, unwrap } from '../api/coreClient'
import { useCore } from '../api/useCore'
import { sellable } from '../lib/orders'
import { useDebounced } from '../lib/useDebounced'
import { useLoad } from '../lib/useLoad'
import { ErrorMessage, inputClass } from './Screen'

export type Product = Schemas['ProductOut']
export type ProductStock = Schemas['ProductStockOut']

export function ProductPicker({
  onPick,
  forSale = true,
}: {
  onPick: (product: Product, stock: ProductStock) => void
  /** Only products with a price. Goods can be received before having one. */
  forSale?: boolean
}) {
  const core = useCore()
  const [text, setText] = useState('')
  const query = useDebounced(text.trim())
  const search = useLoad(query.length >= 2 ? query : null, () =>
    unwrap(core.GET('/v1/stock', { params: { query: { q: query, limit: 8 } } })),
  )
  // Hide the list at once when the text is cleared, without waiting for the debounce.
  const results = text.trim().length >= 2 ? (search.data?.items ?? []) : []
  const [pickError, setPickError] = useState<string | null>(null)
  const error = pickError ?? search.error

  async function pick(stock: ProductStock) {
    setPickError(null)
    try {
      // GET /v1/products/{id} hides the cost by permission, so its schema is untyped
      // in OpenAPI; its shape is ProductOut (docs/codigo/frontend.md).
      const product = (await unwrap(
        core.GET('/v1/products/{product_id}', {
          params: { path: { product_id: stock.product_id } },
        }),
      )) as Product
      if (forSale && !product.presentations.some(sellable)) {
        setPickError('Este producto no tiene precio todavía: no se puede vender.')
        return
      }
      onPick(product, stock)
      setText('')
    } catch (caught) {
      setPickError((caught as CoreError).message)
    }
  }

  return (
    <div className="space-y-2">
      <input
        type="search"
        value={text}
        onChange={(event) => setText(event.target.value)}
        placeholder="Agregar producto: nombre, SKU o código"
        aria-label="Buscar producto para agregar"
        className={inputClass}
      />
      <ErrorMessage message={error} />
      <ul className="divide-y divide-slate-100">
        {results.map((stock) => (
          <li key={stock.product_id}>
            <button
              type="button"
              onClick={() => void pick(stock)}
              className="w-full py-2 text-left text-slate-800"
            >
              {stock.name} <span className="text-xs text-slate-500">· {stock.sku}</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}
