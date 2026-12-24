/** A list (people, products) sorted by name, with search, pages and the inactive on request. */
import { type ReactNode, useState } from 'react'

import { useDebounced } from '../lib/useDebounced'
import { useLoad } from '../lib/useLoad'
import { navigate } from '../router'
import { Pager } from './Pager'
import { Card, ErrorMessage, Screen, inputClass } from './Screen'

const PAGE = 30

export interface DirectoryQuery {
  q?: string
  all: boolean
  limit: number
  offset: number
  /** The chosen option of the filter, if the list has one. */
  filter?: number
}

export function Directory<T extends { id: number; active: boolean }>({
  title,
  path,
  searchLabel,
  filter,
  load,
  children,
}: {
  title: string
  /** The address of the list; each record opens at path/id and a new one at path/nuevo. */
  path: string
  searchLabel: string
  /** An optional list to filter by (for example, the categories). */
  filter?: { label: string; options: { id: number; name: string }[] }
  load: (query: DirectoryQuery) => Promise<{ items: T[]; total: number }>
  /** What a card shows of each record. */
  children: (item: T) => ReactNode
}) {
  const [text, setText] = useState('')
  const [all, setAll] = useState(false)
  const [chosen, setChosen] = useState<number | undefined>()
  const [offset, setOffset] = useState(0)
  const q = useDebounced(text.trim())
  const query = { q: q || undefined, all, limit: PAGE, offset, filter: chosen }
  const { data, error, loading } = useLoad(JSON.stringify(query), () => load(query))
  const items = data?.items ?? []

  return (
    <Screen
      title={title}
      back="/"
      actions={
        <button
          type="button"
          onClick={() => navigate(`${path}/nuevo`)}
          className="text-sm font-medium text-white"
        >
          + Nuevo
        </button>
      }
    >
      <input
        type="search"
        value={text}
        onChange={(event) => {
          setText(event.target.value)
          setOffset(0)
        }}
        placeholder={searchLabel}
        aria-label={searchLabel}
        maxLength={100}
        className={inputClass}
      />
      {filter && (
        <select
          value={chosen ?? ''}
          onChange={(event) => {
            setChosen(event.target.value ? Number(event.target.value) : undefined)
            setOffset(0)
          }}
          aria-label={filter.label}
          className={inputClass}
        >
          <option value="">{filter.label}</option>
          {filter.options.map((option) => (
            <option key={option.id} value={option.id}>
              {option.name}
            </option>
          ))}
        </select>
      )}
      <label className="flex items-center gap-2 text-sm text-slate-700">
        <input
          type="checkbox"
          checked={all}
          onChange={(event) => {
            setAll(event.target.checked)
            setOffset(0)
          }}
        />
        Mostrar también los inactivos
      </label>
      <ErrorMessage message={error} />
      {loading && <p className="text-sm text-slate-500">Cargando…</p>}
      {data && items.length === 0 && (
        <p className="text-slate-600">
          {q || chosen
            ? 'Nada coincide con la búsqueda.'
            : 'Todavía no hay registros. Crea el primero con «+ Nuevo».'}
        </p>
      )}
      {items.map((item) => (
        <button
          key={item.id}
          type="button"
          onClick={() => navigate(`${path}/${item.id}`)}
          className="block w-full text-left"
        >
          <Card>
            {children(item)}
            {!item.active && <InactiveTag />}
          </Card>
        </button>
      ))}
      <Pager
        offset={offset}
        size={PAGE}
        shown={items.length}
        total={data?.total ?? 0}
        onChange={setOffset}
        labels={['Anterior', 'Siguiente']}
      />
    </Screen>
  )
}

export function InactiveTag() {
  return <span className="rounded bg-slate-200 px-2 text-xs text-slate-700">Inactivo</span>
}
