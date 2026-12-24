/** The history of receipts, transfers or adjustments: newest first, a page at a time. */
import { type ReactNode, useState } from 'react'

import { useLoad } from '../lib/useLoad'
import { navigate } from '../router'
import { Pager } from './Pager'
import { Card, ErrorMessage, Screen } from './Screen'

const PAGE = 20

export interface DocumentQuery {
  limit: number
  offset: number
}

export function DocumentList<T extends { id: number }>({
  title,
  path,
  empty,
  creatable = true,
  filter,
  filterKey = '',
  load,
  children,
}: {
  title: string
  /** The address of the list; a new document is written at path/nuevo. */
  path: string
  empty: string
  /** false = nothing is written from here: no "+ Nuevo". */
  creatable?: boolean
  /** Optional controls over the list. Use filterKey as key of this component. */
  filter?: ReactNode
  /** Changes when the filter changes, to ask again. */
  filterKey?: string
  load: (query: DocumentQuery) => Promise<{ items: T[]; total: number }>
  /** What a card shows; reload asks for the list again after a change. */
  children: (item: T, reload: () => void) => ReactNode
}) {
  const [offset, setOffset] = useState(0)
  const { data, error, loading, reload } = useLoad(`${path}-${filterKey}-${offset}`, () =>
    load({ limit: PAGE, offset }),
  )
  return (
    <Screen
      title={title}
      back="/"
      actions={
        creatable && (
          <button
            type="button"
            onClick={() => navigate(`${path}/nuevo`)}
            className="text-sm font-medium text-white"
          >
            + Nuevo
          </button>
        )
      }
    >
      {filter}
      <ErrorMessage message={error} />
      {loading && !data && <p className="text-sm text-slate-500">Cargando…</p>}
      {data?.items.length === 0 && <p className="text-slate-600">{empty}</p>}
      {data?.items.map((item) => (
        <Card key={item.id}>{children(item, reload)}</Card>
      ))}
      <Pager
        offset={offset}
        size={PAGE}
        shown={data?.items.length ?? 0}
        total={data?.total ?? 0}
        onChange={setOffset}
      />
    </Screen>
  )
}

/** The products of a document, folded: a receipt can have dozens. */
export function DocumentLines({
  lines,
  open = false,
}: {
  lines: { name: string; quantity: string }[]
  open?: boolean
}) {
  return (
    <details open={open}>
      <summary className="cursor-pointer py-1 text-sm text-brand">
        {lines.length === 1 ? '1 línea' : `${lines.length} líneas`}
      </summary>
      <ul className="divide-y divide-slate-100">
        {lines.map((line, index) => (
          <li key={index} className="flex justify-between gap-3 py-2 text-sm">
            <span className="min-w-0 text-slate-800">{line.name}</span>
            <span className="shrink-0 font-medium text-slate-900">{line.quantity}</span>
          </li>
        ))}
      </ul>
    </details>
  )
}
