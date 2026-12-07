/** First screen after signing in (HU-06): who is in, and how to leave. */
import type { User } from '../auth/session'
import { useSession } from '../auth/context'

export function HomePage({ user }: { user: User }) {
  const { signOut } = useSession()

  return (
    <div className="min-h-dvh bg-slate-100">
      <header className="flex items-center justify-between gap-3 bg-white px-4 py-3 shadow-sm">
        <span className="truncate font-medium text-slate-900">{user.name}</span>
        <button
          type="button"
          onClick={() => void signOut()}
          className="shrink-0 rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-700"
        >
          Cerrar sesión
        </button>
      </header>
      <main className="space-y-2 p-4">
        <h1 className="text-xl font-semibold text-slate-900">Hola, {user.name}</h1>
        <p className="text-slate-700">Aquí aparecerán tus opciones según tus permisos.</p>
      </main>
    </div>
  )
}
