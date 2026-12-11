/** Chooses the screen from the session and the address: loading, sign in, or the app. */
import { useSession } from './auth/context'
import { Screen } from './components/Screen'
import { HomePage } from './pages/HomePage'
import { LoginPage } from './pages/LoginPage'
import { NewOrderPage } from './pages/NewOrderPage'
import { OrderPage } from './pages/OrderPage'
import { OrdersPage } from './pages/OrdersPage'
import { StockPage } from './pages/StockPage'
import { useRoute } from './router'

export default function App() {
  const { state } = useSession()
  const route = useRoute()

  if (state.status === 'loading') {
    return <p className="flex min-h-dvh items-center justify-center text-slate-600">Cargando…</p>
  }
  if (state.status === 'signedOut') return <LoginPage notice={state.notice} />

  switch (route.name) {
    case 'home':
      return <HomePage user={state.session.user} />
    case 'stock':
      return <StockPage />
    case 'orders':
      return <OrdersPage />
    case 'newOrder':
      return <NewOrderPage />
    case 'order':
      return <OrderPage id={route.id} />
    case 'notFound':
      return (
        <Screen title="No encontrado" back="/">
          <p className="text-slate-700">Esta dirección no existe.</p>
        </Screen>
      )
  }
}
