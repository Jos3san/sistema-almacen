/** Chooses the screen from the session and the address: loading, sign in, or the app. */
import { useSession } from './auth/context'
import { Screen } from './components/Screen'
import { AdjustmentsPage } from './pages/AdjustmentsPage'
import { BoxOpeningsPage } from './pages/BoxOpeningsPage'
import { CategoriesPage } from './pages/CategoriesPage'
import { CustomerPage } from './pages/CustomerPage'
import { CustomersPage } from './pages/CustomersPage'
import { DeliveriesPage } from './pages/DeliveriesPage'
import { DeliveryPage } from './pages/DeliveryPage'
import { DispatchOrderPage } from './pages/DispatchOrderPage'
import { HomePage } from './pages/HomePage'
import { LocationsPage } from './pages/LocationsPage'
import { LoginPage } from './pages/LoginPage'
import { MyPasswordPage } from './pages/MyPasswordPage'
import { NewAdjustmentPage } from './pages/NewAdjustmentPage'
import { NewOrderPage } from './pages/NewOrderPage'
import { NewReceiptPage } from './pages/NewReceiptPage'
import { NewTransferPage } from './pages/NewTransferPage'
import { OrderPage } from './pages/OrderPage'
import { OrdersPage } from './pages/OrdersPage'
import { ProductPage } from './pages/ProductPage'
import { ProductsPage } from './pages/ProductsPage'
import { ReadyOrdersPage } from './pages/ReadyOrdersPage'
import { ReceiptsPage } from './pages/ReceiptsPage'
import { StockPage } from './pages/StockPage'
import { SupplierPage } from './pages/SupplierPage'
import { SuppliersPage } from './pages/SuppliersPage'
import { ToBuyPage } from './pages/ToBuyPage'
import { TransfersPage } from './pages/TransfersPage'
import { UserPage } from './pages/UserPage'
import { UsersPage } from './pages/UsersPage'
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
    case 'customers':
      return <CustomersPage />
    case 'customer':
      return <CustomerPage key={route.id} id={route.id} />
    case 'suppliers':
      return <SuppliersPage />
    case 'supplier':
      return <SupplierPage key={route.id} id={route.id} />
    case 'products':
      return <ProductsPage />
    case 'product':
      return <ProductPage key={route.id} id={route.id} />
    case 'categories':
      return <CategoriesPage />
    case 'locations':
      return <LocationsPage />
    case 'receipts':
      return <ReceiptsPage />
    case 'newReceipt':
      return <NewReceiptPage />
    case 'transfers':
      return <TransfersPage />
    case 'newTransfer':
      return <NewTransferPage />
    case 'boxOpenings':
      return <BoxOpeningsPage />
    case 'adjustments':
      return <AdjustmentsPage />
    case 'newAdjustment':
      return <NewAdjustmentPage />
    case 'users':
      return <UsersPage />
    case 'user':
      return <UserPage key={route.id} id={route.id} />
    case 'myPassword':
      return <MyPasswordPage />
    case 'notFound':
      return (
        <Screen title="No encontrado" back="/">
          <p className="text-slate-700">Esta dirección no existe.</p>
        </Screen>
      )
  }
}
