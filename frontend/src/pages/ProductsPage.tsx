/** The products of the store with their price (UC-04, HU-07). */
import { unwrap } from '../api/coreClient'
import { useCore } from '../api/useCore'
import { Directory } from '../components/Directory'
import { money } from '../lib/orders'
import { listPrice } from '../lib/products'
import { useLoad } from '../lib/useLoad'

export function ProductsPage() {
  const core = useCore()
  const categories = useLoad('categories', () => unwrap(core.GET('/v1/categories')))
  return (
    <Directory
      title="Productos y precios"
      path="/productos"
      searchLabel="Nombre, SKU o código de barras"
      filter={{ label: 'Todas las categorías', options: categories.data ?? [] }}
      load={({ filter, ...query }) =>
        unwrap(core.GET('/v1/products', { params: { query: { ...query, category_id: filter } } }))
      }
    >
      {(product) => {
        const price = listPrice(product)
        return (
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="font-medium text-slate-900">{product.name}</p>
              <p className="text-xs text-slate-600">
                {[product.sku, product.category.name, product.brand?.name]
                  .filter(Boolean)
                  .join(' · ')}
              </p>
            </div>
            {price ? (
              <p className="shrink-0 text-right">
                <span className="block font-semibold text-slate-900">{money(price.price)}</span>
                <span className="text-xs text-slate-600">{price.name.toLowerCase()}</span>
              </p>
            ) : (
              <span className="shrink-0 rounded bg-amber-100 px-2 text-xs text-amber-800">
                Sin precio
              </span>
            )}
          </div>
        )
      }}
    </Directory>
  )
}
