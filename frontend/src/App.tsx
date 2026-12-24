/** Chooses the screen from the session and the address: loading, sign in, or the app. */
import { useSession } from './auth/context'
import { Screen } from './components/Screen'
import { DeliveriesPage } from './pages/DeliveriesPage'
import { DeliveryPage } from './pages/DeliveryPage'
import { DispatchOrderPage } from './pages/DispatchOrderPage'
import { HomePage } from './pages/HomePage'
import { LoginPage } from './pages/LoginPage'
import { NewOrderPage } from './pages/NewOrderPage'
import { OrderPage } from './pages/OrderPage'
import { OrdersPage } from './pages/OrdersPage'
import { ReadyOrdersPage } from './pages/ReadyOrdersPage'
import { StockPage } from './pages/StockPage'
import { ToBuyPage } from './pages/ToBuyPage'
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
    case 'ready':
      return <ReadyOrdersPage />
    case 'dispatchOrder':
      return <DispatchOrderPage key={route.id} id={route.id} />
    case 'deliveries':
      return <DeliveriesPage />
    case 'delivery':
      return <DeliveryPage key={route.id} id={route.id} />
    case 'toBuy':
      return <ToBuyPage />
    case 'notFound':
      return (
        <Screen title="No encontrado" back="/">
          <p className="text-slate-700">Esta dirección no existe.</p>
        </Screen>
      )
  }
}
