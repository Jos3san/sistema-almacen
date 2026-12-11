/** First screen after signing in: the options this user's permissions allow (HU-06). */
import { useCan } from '../api/useCore'
import type { User } from '../auth/session'
import { useSession } from '../auth/context'
import { Screen, secondaryButtonClass } from '../components/Screen'
import { navigate } from '../router'

const OPTIONS = [
  { permission: 'order.create', path: '/pedidos/nuevo', label: 'Nuevo pedido' },
  { permission: 'order.read', path: '/pedidos', label: 'Pedidos' },
  { permission: 'stock.read', path: '/stock', label: 'Consultar stock' },
]

export function HomePage({ user }: { user: User }) {
  const { signOut } = useSession()
  const can = useCan()
  const options = OPTIONS.filter((option) => can(option.permission))

  return (
    <Screen
      title={user.name}
      actions={
        <button type="button" onClick={() => void signOut()} className={secondaryButtonClass}>
          Salir
        </button>
      }
    >
      <nav className="grid gap-3">
        {options.map((option) => (
          <button
            key={option.path}
            type="button"
            onClick={() => navigate(option.path)}
            className="rounded-xl bg-white p-5 text-left text-lg font-medium text-slate-900 shadow-sm"
          >
            {option.label}
          </button>
        ))}
        {options.length === 0 && (
          <p className="text-slate-700">
            Tu usuario todavía no tiene opciones en esta versión. Pídele al dueño que revise tus
            permisos.
          </p>
        )}
      </nav>
    </Screen>
  )
}
