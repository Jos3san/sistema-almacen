/** "Newer" and "older" (or "previous" and "next") buttons under a long list. Hidden when everything fits in a page. */
import { secondaryButtonClass } from './Screen'

export function Pager({
  offset,
  size,
  shown,
  total,
  onChange,
  labels = ['Más recientes', 'Anteriores'],
}: {
  offset: number
  size: number
  /** How many items this page shows. */
  shown: number
  total: number
  onChange: (offset: number) => void
  /** The back and forward buttons; the default is for lists sorted by date. */
  labels?: [string, string]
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
        ← {labels[0]}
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
        {labels[1]} →
      </button>
    </div>
  )
}
