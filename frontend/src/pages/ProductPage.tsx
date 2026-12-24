/**
 * Create or change a product, with its presentations, prices and minimum stock
 * (UC-04, HU-07 to HU-09). Each card saves on its own.
 */
import { type FormEvent, type ReactNode, useState } from 'react'

import { type Schemas, unwrap } from '../api/coreClient'
import { useCan, useCore } from '../api/useCore'
import { ActiveSwitch } from '../components/ActiveSwitch'
import { Field } from '../components/Field'
import { MinimumStock } from '../components/MinimumStock'
import { Presentations } from '../components/Presentations'
import {
  Card,
  ErrorMessage,
  Screen,
  buttonClass,
  inputClass,
  secondaryButtonClass,
} from '../components/Screen'
import { changedFields, saveError } from '../lib/people'
import {
  type ProductDraft,
  SAME_PRODUCT,
  amount,
  deactivateError,
  productBody,
  productDraft,
  productProblem,
} from '../lib/products'
import { useLoad } from '../lib/useLoad'
import { navigate, useLeaveGuard } from '../router'

type Product = Schemas['ProductOut']

export function ProductPage({ id }: { id: number | null }) {
  const core = useCore()
  // Every change answers with the whole product: it replaces the one loaded at first.
  const [changed, setChanged] = useState<Product>()
  const { data, error, loading } = useLoad(`product-${id}`, () =>
    Promise.all([
      id === null
        ? undefined
        : unwrap(core.GET('/v1/products/{product_id}', { params: { path: { product_id: id } } })),
      unwrap(core.GET('/v1/categories')),
      unwrap(core.GET('/v1/brands')),
    ]),
  )
  const [loaded, categories = [], brands = []] = data ?? []
  const product = changed ?? loaded

  return (
    <Screen title={id === null ? 'Producto nuevo' : 'Producto'} back="/productos">
      <ErrorMessage message={error} />
      {loading && <p className="text-sm text-slate-500">Cargando…</p>}
      {data && (
        <ProductForm
          product={product}
          categories={categories}
          brands={brands}
          onChange={setChanged}
        >
          {product && (
            <>
              <Presentations product={product} onChange={setChanged} />
              <MinimumStock product={product} />
            </>
          )}
        </ProductForm>
      )}
    </Screen>
  )
}

/** The chosen option even if it is inactive now, so the form does not lose it. */
function withCurrent(options: Schemas['NamedOut'][], current?: Schemas['NamedOut'] | null) {
  if (!current || options.some((option) => option.id === current.id)) return options
  return [...options, current]
}

function ProductForm({
  product,
  categories,
  brands,
  onChange,
  children,
}: {
  product?: Product
  categories: Schemas['NamedOut'][]
  brands: Schemas['NamedOut'][]
  onChange: (product: Product) => void
  /** What goes between the data and the button to deactivate. */
  children: ReactNode
}) {
  const core = useCore()
  const withCost = useCan()('cost.view')
  const [saved, setSaved] = useState(() => productDraft(product))
  const [draft, setDraft] = useState(saved)
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const badCost = draft.cost.trim() !== '' && amount(draft.cost) === null
  const changes = changedFields(productBody(saved, withCost), productBody(draft, withCost))
  const dirty = Object.keys(changes).length > 0 || badCost || (!product && draft.sku.trim() !== '')
  const problem = productProblem(draft)
  const set = (change: Partial<ProductDraft>) => {
    setDraft({ ...draft, ...change })
    setDone(false)
  }
  useLeaveGuard(dirty ? 'Hay cambios sin guardar. ¿Salir de todas formas?' : null)

  async function save(body: Schemas['ProductUpdate']) {
    setBusy(true)
    setError(null)
    try {
      const result = await unwrap(
        product
          ? core.PATCH('/v1/products/{product_id}', {
              params: { path: { product_id: product.id } },
              body,
            })
          : core.POST('/v1/products', {
              body: {
                ...productBody(draft, withCost),
                sku: draft.sku.trim(),
                base_unit: draft.baseUnit.trim(),
              },
            }),
      )
      if (!product) {
        // Its own screen is next: a new product still needs a price to be sold.
        navigate(`/productos/${result.id}`, { force: true })
        return
      }
      setSaved(productDraft(result))
      setDraft(productDraft(result))
      setDone(true)
      onChange(result)
    } catch (caught) {
      setError(
        body.active === false
          ? deactivateError(
              caught,
              'Todavía tiene stock. Déjalo en cero antes de desactivarlo, para que no se pierda de vista.',
            )
          : saveError(caught, SAME_PRODUCT, !product),
      )
    }
    setBusy(false)
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    if (dirty && !problem && !busy) void save(changes)
  }

  return (
    <>
      <form onSubmit={submit}>
        <Card>
          {categories.length === 0 && !product && (
            <div className="space-y-2 rounded-lg bg-amber-50 p-3 text-sm text-amber-900">
              <p>Primero crea una categoría: todo producto pertenece a una.</p>
              <button
                type="button"
                onClick={() => navigate('/categorias')}
                className={secondaryButtonClass}
              >
                Crear categorías
              </button>
            </div>
          )}
          <Field label="Nombre">
            <input
              value={draft.name}
              onChange={(event) => set({ name: event.target.value })}
              maxLength={200}
              className={inputClass}
            />
          </Field>
          <Field
            label="SKU"
            hint={
              product ? 'No se puede cambiar.' : 'El código interno. Después no se puede cambiar.'
            }
          >
            <input
              value={draft.sku}
              onChange={(event) => set({ sku: event.target.value })}
              disabled={product !== undefined}
              maxLength={40}
              className={`${inputClass} disabled:bg-slate-100`}
            />
          </Field>
          <Field
            label="Unidad base"
            hint={
              product
                ? 'No se puede cambiar: el stock se cuenta en ella.'
                : 'La unidad más chica que vendes (UNIDAD, PLIEGO…). Después no se puede cambiar.'
            }
          >
            <input
              value={draft.baseUnit}
              onChange={(event) => set({ baseUnit: event.target.value.toUpperCase() })}
              disabled={product !== undefined}
              maxLength={20}
              className={`${inputClass} disabled:bg-slate-100`}
            />
          </Field>
          <Field label="Categoría">
            <select
              value={draft.categoryId}
              onChange={(event) => set({ categoryId: event.target.value })}
              className={inputClass}
            >
              <option value="">Elige una</option>
              {withCurrent(categories, product?.category).map((category) => (
                <option key={category.id} value={category.id}>
                  {category.name}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Marca (opcional)">
            <select
              value={draft.brandId}
              onChange={(event) => set({ brandId: event.target.value })}
              className={inputClass}
            >
              <option value="">Sin marca</option>
              {withCurrent(brands, product?.brand).map((brand) => (
                <option key={brand.id} value={brand.id}>
                  {brand.name}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Código de barras (opcional)">
            <input
              value={draft.barcode}
              onChange={(event) => set({ barcode: event.target.value })}
              maxLength={32}
              className={inputClass}
            />
          </Field>
          {withCost && (
            <Field
              label={`Costo por ${draft.baseUnit.trim().toLowerCase() || 'unidad'} (opcional)`}
              hint="En soles. Solo lo ve quien tiene permiso de ver costos."
            >
              <input
                value={draft.cost}
                onChange={(event) => set({ cost: event.target.value })}
                inputMode="decimal"
                maxLength={13}
                className={inputClass}
              />
            </Field>
          )}
          {dirty && problem && <p className="text-sm text-amber-800">{problem}</p>}
          <ErrorMessage message={error} />
          {done && (
            <p role="status" className="text-sm text-green-800">
              Guardado.
            </p>
          )}
          <button
            type="submit"
            disabled={busy || !dirty || problem !== null}
            className={`${buttonClass} w-full`}
          >
            {busy ? 'Guardando…' : product ? 'Guardar' : 'Guardar y poner precios'}
          </button>
        </Card>
      </form>
      {children}
      {product && !dirty && (
        <ActiveSwitch
          active={product.active}
          busy={busy}
          explanation="Un producto inactivo no se puede vender ni ingresar al almacén."
          onChange={(active) => void save({ active })}
        />
      )}
    </>
  )
}
