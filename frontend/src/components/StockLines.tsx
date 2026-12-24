/** The products of a receipt, transfer or adjustment, with their quantities. */
import { type ReactNode, useRef, useState } from 'react'

import { type StockLine, nextPresentation, packsToCount } from '../lib/stock'
import { type Product, ProductPicker, type ProductStock } from './ProductPicker'
import { Card, ErrorMessage, inputClass } from './Screen'

export function StockLines({
  lines,
  onChange,
  counting = false,
  note,
}: {
  lines: StockLine[]
  onChange: (lines: StockLine[]) => void
  /** A count: one line per product, with a box to fill for each pack (boxes, dozens). */
  counting?: boolean
  /** What to show under each line (what is available, the difference). */
  note?: (line: StockLine) => ReactNode
}) {
  const nextKey = useRef(1)
  const [error, setError] = useState<string | null>(null)

  function add(product: Product, stock: ProductStock) {
    const same = lines.filter((line) => line.product.id === product.id)
    const base = product.presentations.find((item) => item.factor === 1)
    const chosen = counting
      ? same.length === 0
        ? base
        : undefined
      : nextPresentation(product, lines)
    if (!chosen) {
      setError(`${product.name} ya está en la lista.`)
      return
    }
    setError(null)
    onChange([
      ...lines,
      { key: nextKey.current++, product, stock, presentationId: chosen.id, quantity: '' },
    ])
  }

  function change(key: number, update: Partial<StockLine>) {
    onChange(lines.map((line) => (line.key === key ? { ...line, ...update } : line)))
  }

  return (
    <Card>
      <h2 className="text-sm font-semibold text-slate-600">Productos</h2>
      {lines.map((line) => (
        <div key={line.key} className="space-y-2 border-b border-slate-100 pb-3">
          <div className="flex items-start justify-between gap-2">
            <p className="min-w-0 font-medium text-slate-900">
              {line.product.name}
              <span className="block text-xs font-normal text-slate-600">{line.product.sku}</span>
            </p>
            <button
              type="button"
              onClick={() => onChange(lines.filter((item) => item.key !== line.key))}
              aria-label={`Quitar ${line.product.name}`}
              className="px-2 text-slate-600"
            >
              ✕
            </button>
          </div>
          {counting ? (
            <div className="grid grid-cols-3 gap-2">
              {packsToCount(line).map((pack) => (
                <label key={pack.id} className="space-y-1">
                  <span className="block truncate text-xs text-slate-700">
                    {pack.name} {pack.factor > 1 && `(${pack.factor})`}
                  </span>
                  <input
                    value={line.counted?.[pack.id] ?? ''}
                    onChange={(event) =>
                      change(line.key, {
                        counted: { ...line.counted, [pack.id]: event.target.value },
                      })
                    }
                    inputMode="numeric"
                    maxLength={7}
                    aria-label={`${pack.name} de ${line.product.name}`}
                    className={inputClass}
                  />
                </label>
              ))}
            </div>
          ) : (
            <div className="flex items-center gap-2">
              <select
                value={line.presentationId}
                onChange={(event) =>
                  change(line.key, { presentationId: Number(event.target.value) })
                }
                aria-label={`Presentación de ${line.product.name}`}
                className={inputClass}
              >
                {line.product.presentations
                  .filter((item) => item.active)
                  .map((item) => (
                    <option
                      key={item.id}
                      value={item.id}
                      disabled={lines.some(
                        (other) => other.key !== line.key && other.presentationId === item.id,
                      )}
                    >
                      {item.name} ({item.factor})
                    </option>
                  ))}
              </select>
              <span className="w-28 shrink-0">
                <input
                  value={line.quantity}
                  onChange={(event) => change(line.key, { quantity: event.target.value })}
                  inputMode="numeric"
                  maxLength={7}
                  placeholder="Cantidad"
                  aria-label={`Cantidad de ${line.product.name}`}
                  className={inputClass}
                />
              </span>
            </div>
          )}
          {note && <p className="text-xs text-slate-600">{note(line)}</p>}
        </div>
      ))}
      <ErrorMessage message={error} />
      <ProductPicker onPick={add} forSale={false} />
    </Card>
  )
}
