/** The frame of every screen: the side menu (computer), a header with "back" and the title. */
import type { ReactNode } from 'react'

import { navigate } from '../router'
import { SideMenu } from './Menu'

export function Screen({
  title,
  back,
  actions,
  children,
}: {
  title: string
  /** Where "back" goes; no button on the home screen. */
  back?: string
  actions?: ReactNode
  children: ReactNode
}) {
  return (
    <div className="flex min-h-dvh bg-slate-100">
      <SideMenu />
      <div className="min-w-0 flex-1">
        <header className="sticky top-0 z-10 flex items-center gap-2 border-b-4 border-accent bg-brand px-3 py-3 text-white shadow-sm">
          {back && (
            <button
              type="button"
              onClick={() => navigate(back)}
              aria-label="Volver"
              className="rounded-lg px-2 py-1 text-xl text-white"
            >
              ←
            </button>
          )}
          <h1 className="min-w-0 flex-1 truncate text-lg font-semibold">{title}</h1>
          {actions}
        </header>
        <main className="mx-auto max-w-2xl space-y-3 p-3">{children}</main>
      </div>
    </div>
  )
}

/** A red box with a message the person can act on. */
export function ErrorMessage({ message }: { message: string | null }) {
  if (!message) return null
  return (
    <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-800">
      {message}
    </p>
  )
}

/** A white card that groups related information. */
export function Card({ children }: { children: ReactNode }) {
  return <section className="space-y-2 rounded-xl bg-white p-3 shadow-sm">{children}</section>
}

export const buttonClass =
  'rounded-lg bg-brand px-4 py-3 font-medium text-white active:bg-brand-dark disabled:opacity-50'
export const secondaryButtonClass =
  'rounded-lg border border-slate-300 bg-white px-4 py-3 text-slate-800 disabled:opacity-50'
export const inputClass =
  'w-full rounded-lg border border-slate-300 bg-white px-3 py-3 text-base text-slate-900'
