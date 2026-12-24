/** Create or change a user, set a new password, unlock or deactivate them (UC-02, HU-04). */
import { type FormEvent, useState } from 'react'

import type { components } from '../api/auth'
import { CoreError, unwrap } from '../api/coreClient'
import { useAuthApi } from '../api/useAuthApi'
import { useSession } from '../auth/context'
import { AccessFields } from '../components/AccessFields'
import { ActiveSwitch } from '../components/ActiveSwitch'
import { Field } from '../components/Field'
import { PasswordField } from '../components/PasswordField'
import {
  Card,
  ErrorMessage,
  Screen,
  buttonClass,
  inputClass,
  secondaryButtonClass,
} from '../components/Screen'
import { MIN_PASSWORD } from '../lib/password'
import { changedFields } from '../lib/people'
import { useLoad } from '../lib/useLoad'
import {
  type AppUser,
  type Profile,
  userBody,
  userDraft,
  userProblem,
  userSaveError,
} from '../lib/users'
import { navigate, useLeaveGuard } from '../router'

type Permission = components['schemas']['PermissionOut']

export function UserPage({ id }: { id: string | null }) {
  const auth = useAuthApi()
  const { data, error, loading, reload } = useLoad(`user-${id}`, () =>
    Promise.all([
      unwrap(auth.GET('/v1/users')),
      unwrap(auth.GET('/v1/profiles')),
      unwrap(auth.GET('/v1/permissions')),
    ]),
  )
  const [users, profiles, permissions] = data ?? [[], [], []]
  const user = users.find((other) => other.id === id)

  return (
    <Screen title={id === null ? 'Usuario nuevo' : 'Usuario'} back="/usuarios">
      <ErrorMessage message={error} />
      {loading && !data && <p className="text-sm text-slate-500">Cargando…</p>}
      {data && id !== null && !user && <p className="text-slate-700">Este usuario no existe.</p>}
      {data && (id === null || user) && (
        <UserForm user={user} profiles={profiles} permissions={permissions} />
      )}
      {user && <Access user={user} onDone={reload} />}
    </Screen>
  )
}

function UserForm({
  user,
  profiles,
  permissions,
}: {
  user?: AppUser
  profiles: Profile[]
  permissions: Permission[]
}) {
  const auth = useAuthApi()
  const { state } = useSession()
  const isMe = state.status === 'signedIn' && state.session.user.id === user?.id
  const [saved] = useState(() => userDraft(user))
  const [draft, setDraft] = useState(saved)
  const [password, setPassword] = useState('')
  const [created, setCreated] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const changes = changedFields(userBody(saved), userBody(draft))
  const dirty = Object.keys(changes).length > 0 || password !== ''
  const problem = userProblem(draft, user ? null : password)
  useLeaveGuard(dirty && !created ? 'Hay cambios sin guardar. ¿Salir de todas formas?' : null)

  async function save(body: components['schemas']['UserUpdate']) {
    setBusy(true)
    setError(null)
    try {
      if (user) {
        await unwrap(
          auth.PATCH('/v1/users/{user_id}', { params: { path: { user_id: user.id } }, body }),
        )
        navigate('/usuarios', { force: true })
      } else {
        await unwrap(auth.POST('/v1/users', { body: { ...userBody(draft), password } }))
        setCreated(true) // stays here: this is the last time the password can be seen
      }
    } catch (caught) {
      setError(userSaveError(caught, !user))
      setBusy(false)
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    if (dirty && !problem && !busy) void save(changes)
  }

  if (created) {
    return (
      <Card>
        <h2 className="font-semibold text-slate-900">Usuario creado</h2>
        <HandOver email={userBody(draft).email} password={password} />
        <button
          type="button"
          onClick={() => navigate('/usuarios', { force: true })}
          className={`${buttonClass} w-full`}
        >
          Ya la anoté
        </button>
      </Card>
    )
  }

  return (
    <>
      <form onSubmit={submit}>
        <Card>
          <Field label="Nombre">
            <input
              value={draft.name}
              onChange={(event) => setDraft({ ...draft, name: event.target.value })}
              autoComplete="off"
              maxLength={120}
              className={inputClass}
            />
          </Field>
          <Field label="Correo" hint="Con este correo entra al sistema.">
            <input
              value={draft.email}
              onChange={(event) => setDraft({ ...draft, email: event.target.value })}
              inputMode="email"
              autoCapitalize="none"
              autoComplete="off"
              maxLength={254}
              className={inputClass}
            />
          </Field>
          {!user && <PasswordField value={password} onChange={setPassword} />}
          <AccessFields
            value={draft}
            onChange={setDraft}
            profiles={profiles}
            permissions={permissions}
          />
          {user && dirty && (
            <p className="text-xs text-slate-600">
              Los permisos nuevos se aplican en 15 minutos como máximo.
            </p>
          )}
          {dirty && problem && <p className="text-sm text-amber-800">{problem}</p>}
          <ErrorMessage message={error} />
          <button
            type="submit"
            disabled={busy || !dirty || problem !== null}
            className={`${buttonClass} w-full`}
          >
            {busy ? 'Guardando…' : 'Guardar'}
          </button>
        </Card>
      </form>
      {/* Not for yourself: you would be locked out of the system. */}
      {user && !dirty && !isMe && (
        <ActiveSwitch
          active={user.active}
          busy={busy}
          explanation="Un usuario inactivo no puede entrar y se cierran sus sesiones."
          onChange={(active) => void save({ active })}
        />
      )}
    </>
  )
}

/** Forgotten password, and unlocking after too many failed attempts. */
function Access({ user, onDone }: { user: AppUser; onDone: () => void }) {
  const auth = useAuthApi()
  const { state } = useSession()
  const isMe = state.status === 'signedIn' && state.session.user.id === user.id
  const [password, setPassword] = useState('')
  const [changed, setChanged] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const params = { path: { user_id: user.id } }

  async function run(action: () => Promise<unknown>, after: () => void) {
    setBusy(true)
    setError(null)
    try {
      await action()
      after()
      onDone()
    } catch (caught) {
      setError(caught instanceof CoreError ? caught.message : 'Algo salió mal.')
    } finally {
      setBusy(false)
    }
  }

  if (isMe) {
    return (
      <Card>
        <h2 className="font-semibold text-slate-700">Contraseña</h2>
        <button
          type="button"
          onClick={() => navigate('/mi-contrasena')}
          className={secondaryButtonClass}
        >
          Cambiar mi contraseña
        </button>
      </Card>
    )
  }

  return (
    <Card>
      <h2 className="font-semibold text-slate-700">Contraseña</h2>
      {user.locked && (
        <div className="space-y-2 rounded-lg bg-amber-50 p-3">
          <p className="text-sm text-amber-800">
            Está bloqueado por varios intentos fallidos. Se desbloquea solo en unos minutos.
          </p>
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              void run(
                () => unwrap(auth.POST('/v1/users/{user_id}/unlock', { params })),
                () => {},
              )
            }
            className={secondaryButtonClass}
          >
            Desbloquear ahora
          </button>
        </div>
      )}
      {changed ? (
        <HandOver email={user.email} password={password} />
      ) : (
        <>
          <p className="text-sm text-slate-700">
            Si la olvidó, ponle una nueva. Se cerrarán sus sesiones abiertas.
          </p>
          <PasswordField value={password} onChange={setPassword} />
          <button
            type="button"
            disabled={busy || password.length < MIN_PASSWORD}
            onClick={() =>
              void run(
                () =>
                  unwrap(auth.PUT('/v1/users/{user_id}/password', { params, body: { password } })),
                () => setChanged(true),
              )
            }
            className={secondaryButtonClass}
          >
            Cambiar contraseña
          </button>
        </>
      )}
      <ErrorMessage message={error} />
    </Card>
  )
}

/** The access to hand over. It is shown once: the system keeps only a hash of it. */
function HandOver({ email, password }: { email: string; password: string }) {
  return (
    <div className="space-y-1 rounded-lg bg-slate-100 p-3 text-slate-900">
      <p className="text-sm break-all">{email}</p>
      <p className="font-mono text-lg break-all select-all">{password}</p>
      <p className="text-xs text-slate-600">
        Entrégasela en persona o por llamada: después no se podrá volver a ver. Pídele que la cambie
        por una suya en “Cambiar mi contraseña”.
      </p>
    </div>
  )
}
