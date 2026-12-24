/**
 * First screen after signing in: the figures of the day and the modules, both according
 * to the user's permissions (HU-06, RF-47).
 */
import { unwrap } from '../api/coreClient'
import { useCan, useCore } from '../api/useCore'
import { useSession } from '../auth/context'
import type { User } from '../auth/session'
import { Logo } from '../components/Logo'
import { ModuleCards } from '../components/Menu'
import { ErrorMessage, Screen, secondaryButtonClass } from '../components/Screen'
import { money } from '../lib/orders'
import { useLoad } from '../lib/useLoad'
import { navigate } from '../router'

export function HomePage({ user }: { user: User }) {
  const { signOut } = useSession()
  return (
    <Screen
      title={user.name}
      actions={
        <button type="button" onClick={() => void signOut()} className={secondaryButtonClass}>
          Salir
        </button>
      }
    >
      <Logo className="mx-auto h-24 lg:hidden" />
      <Summary />
      <ModuleCards />
    </Screen>
  )
}

/** Each figure is asked for only if the user may see it, and opens its screen. */
function Summary() {
  const core = useCore()
  const can = useCan()
  const everything = can('report.view')
  const prepares = can('dispatch.prepare')
  const delivers = can('dispatch.deliver')
  // A seller sees their own orders; the warehouse, which creates none, sees all of them.
  const mine = !everything && can('order.create')

  const orders = useLoad(can('order.read') ? `orders-${mine}` : null, () =>
    unwrap(core.GET('/v1/orders-summary', { params: { query: { mine } } })),
  )
  const ready = useLoad(prepares ? 'ready' : null, () =>
    unwrap(core.GET('/v1/ready-orders', { params: { query: { limit: 1 } } })),
  )
  const deliveries = useLoad(prepares || delivers ? 'deliveries' : null, () =>
    unwrap(core.GET('/v1/dispatches', { params: { query: { pending: true, limit: 1 } } })),
  )
  // Reading the list needs adjustment.request; only who approves has something to do.
  const approves = can('adjustment.approve') && can('adjustment.request')
  const adjustments = useLoad(approves ? 'adjustments' : null, () =>
    unwrap(core.GET('/v1/adjustments', { params: { query: { status: 'PENDING', limit: 1 } } })),
  )
  // The owner asked to be told when someone opens a closed box (RF-49).
  const watches = everything && can('kardex.read')
  const openings = useLoad(watches ? 'openings' : null, () =>
    unwrap(core.GET('/v1/box-openings', { params: { query: { today: true, limit: 1 } } })),
  )
  const low = useLoad(everything ? 'low' : null, () => unwrap(core.GET('/v1/low-stock')))
  const shortages = useLoad(everything ? 'shortages' : null, () =>
    unwrap(core.GET('/v1/shortages')),
  )
  const error =
    adjustments.error ??
    openings.error ??
    orders.error ??
    ready.error ??
    deliveries.error ??
    low.error ??
    shortages.error ??
    null

  return (
    <section aria-label="Resumen" className="space-y-2">
      <ErrorMessage message={error} />
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
        {can('order.read') && (
          <>
            <Figure
              label={mine ? 'Mis pedidos de hoy' : 'Pedidos de hoy'}
              value={orders.data?.orders_today}
              path="/pedidos"
            />
            <Figure
              label={mine ? 'Mis atrasados' : 'Atrasados'}
              value={orders.data?.late_orders}
              path="/pedidos?atrasados=1"
              warn
            />
          </>
        )}
        {prepares && <Figure label="Por despachar" value={ready.data?.total} path="/despachos" />}
        {(prepares || delivers) && (
          <Figure
            label={prepares ? 'Entregas en curso' : 'Mis entregas'}
            value={deliveries.data?.total}
            path="/entregas"
          />
        )}
        {approves && (
          <Figure
            label="Ajustes por aprobar"
            value={adjustments.data?.total}
            path="/ajustes"
            warn
          />
        )}
        {watches && (
          <Figure label="Avisos de cajón hoy" value={openings.data?.total} path="/cajones" warn />
        )}
        {everything && (
          <>
            <Figure label="Cobrado hoy" value={moneyOf(orders.data?.collected_today)} />
            <Figure label="Por cobrar" value={moneyOf(orders.data?.balance_due)} />
            <Figure label="Stock bajo" value={low.data?.length} path="/por-comprar" warn />
            <Figure
              label="Faltantes de pedidos"
              value={shortages.data?.length}
              path="/por-comprar"
              warn
            />
          </>
        )}
      </div>
    </section>
  )
}

function moneyOf(amount: string | null | undefined): string | undefined {
  return amount == null ? undefined : money(amount)
}

/** One figure; "…" while it loads. warn marks it when it is more than 0. */
function Figure({
  label,
  value,
  path,
  warn,
}: {
  label: string
  value: number | string | undefined
  path?: string
  warn?: boolean
}) {
  const alert = warn && typeof value === 'number' && value > 0
  const content = (
    <>
      <span className="block text-sm text-slate-600">{label}</span>
      <span className={`block text-xl font-semibold ${alert ? 'text-amber-800' : 'text-brand'}`}>
        {value ?? '…'}
      </span>
    </>
  )
  const className = `rounded-xl p-3 text-left shadow-sm ${alert ? 'bg-amber-50' : 'bg-white'}`
  if (!path) return <div className={className}>{content}</div>
  return (
    <button type="button" onClick={() => navigate(path)} className={className}>
      {content}
    </button>
  )
}
