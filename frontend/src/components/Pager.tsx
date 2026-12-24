/** "Newer" and "older" buttons under a long list. Hidden when everything fits in a page. */
import { secondaryButtonClass } from './Screen'

export function Pager({
  offset,
  size,
  shown,
  total,
  onChange,
}: {
  offset: number
  size: number
  /** How many items this page shows. */
  shown: number
  total: number
  onChange: (offset: number) => void
}) {
  if (total <= size) return null
  return (
    <div className="flex items-center justify-between gap-2 text-sm text-slate-600">
      <button
        type="button"
        disabled={offset === 0}
        onClick={() => onChange(Math.max(0, offset - size))}
        className={secondaryButtonClass}
      >
        ← Más recientes
      </button>
      <span>
        {offset + 1}–{offset + shown} de {total}
      </span>
      <button
        type="button"
        disabled={offset + size >= total}
        onClick={() => onChange(offset + size)}
        className={secondaryButtonClass}
      >
        Anteriores →
      </button>
    </div>
  )
}
