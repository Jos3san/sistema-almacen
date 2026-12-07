/** Chooses the screen from the session: loading, sign in, or the app. */
import { useSession } from './auth/context'
import { HomePage } from './pages/HomePage'
import { LoginPage } from './pages/LoginPage'

export default function App() {
  const { state } = useSession()

  if (state.status === 'loading') {
    return <p className="flex min-h-dvh items-center justify-center text-slate-600">Cargando…</p>
  }
  if (state.status === 'signedOut') return <LoginPage notice={state.notice} />
  return <HomePage user={state.session.user} />
}
