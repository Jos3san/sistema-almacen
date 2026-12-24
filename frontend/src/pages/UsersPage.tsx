/** Who can enter the system and with which profile (UC-02, HU-04). Only with user.manage. */
import { unwrap } from '../api/coreClient'
import { useAuthApi } from '../api/useAuthApi'
import { InactiveTag } from '../components/Directory'
import { Card, ErrorMessage, Screen } from '../components/Screen'
import { useLoad } from '../lib/useLoad'
import { navigate } from '../router'

export function UsersPage() {
  const auth = useAuthApi()
  const { data, error, loading } = useLoad('users', () =>
    Promise.all([unwrap(auth.GET('/v1/users')), unwrap(auth.GET('/v1/profiles'))]),
  )
  const [users, profiles] = data ?? [[], []]
  const nameOf = (code: string) => profiles.find((profile) => profile.code === code)?.name ?? code
  // The active ones first; the API already sorts them by name.
  const sorted = [...users].sort((a, b) => Number(b.active) - Number(a.active))

  return (
    <Screen
      title="Usuarios"
      back="/"
      actions={
        <button
          type="button"
          onClick={() => navigate('/usuarios/nuevo')}
          className="text-sm font-medium text-white"
        >
          + Nuevo
        </button>
      }
    >
      <ErrorMessage message={error} />
      {loading && <p className="text-sm text-slate-500">Cargando…</p>}
      {sorted.map((user) => (
        <button
          key={user.id}
          type="button"
          onClick={() => navigate(`/usuarios/${user.id}`)}
          className="block w-full text-left"
        >
          <Card>
            <p className="font-medium text-slate-900">{user.name}</p>
            <p className="truncate text-xs text-slate-600">{user.email}</p>
            <div className="flex flex-wrap gap-1 text-xs">
              {user.profiles.map((code) => (
                <span key={code} className="rounded bg-slate-100 px-2 text-slate-700">
                  {nameOf(code)}
                </span>
              ))}
              {user.permissions.length > 0 && (
                <span className="rounded bg-slate-100 px-2 text-slate-700">
                  +{user.permissions.length}{' '}
                  {user.permissions.length === 1 ? 'permiso' : 'permisos'}
                </span>
              )}
              {user.locked && (
                <span className="rounded bg-amber-100 px-2 text-amber-800">Bloqueado</span>
              )}
              {!user.active && <InactiveTag />}
            </div>
          </Card>
        </button>
      ))}
    </Screen>
  )
}
