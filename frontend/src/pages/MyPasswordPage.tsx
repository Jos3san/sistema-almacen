/** Change your own password, so nobody else knows it (not even the owner, who set the first one). */
import { type FormEvent, useState } from 'react'

import { useSession } from '../auth/context'
import { Field } from '../components/Field'
import { Card, ErrorMessage, Screen, buttonClass, inputClass } from '../components/Screen'
import { MIN_PASSWORD, newPasswordProblem } from '../lib/password'
import { navigate } from '../router'

export function MyPasswordPage() {
  const { changePassword } = useSession()
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [repeated, setRepeated] = useState('')
  const [visible, setVisible] = useState(false)
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const problem = newPasswordProblem(current, next, repeated)
  const type = visible ? 'text' : 'password'

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (problem || busy) return
    setBusy(true)
    setError(null)
    try {
      await changePassword(current, next)
      setDone(true)
    } catch (caught) {
      setError((caught as Error).message)
    } finally {
      setBusy(false)
    }
  }

  if (done) {
    return (
      <Screen title="Mi contraseña" back="/">
        <Card>
          <h2 className="font-semibold text-slate-900">Contraseña cambiada</h2>
          <p className="text-sm text-slate-700">
            Se cerró tu sesión en los demás equipos. En ellos entra con la nueva.
          </p>
          <button type="button" onClick={() => navigate('/')} className={`${buttonClass} w-full`}>
            Volver al inicio
          </button>
        </Card>
      </Screen>
    )
  }

  return (
    <Screen title="Mi contraseña" back="/">
      <form onSubmit={(event) => void submit(event)}>
        <Card>
          <Field label="Contraseña actual">
            <input
              type={type}
              value={current}
              onChange={(event) => setCurrent(event.target.value)}
              autoComplete="current-password"
              maxLength={128}
              className={inputClass}
            />
          </Field>
          <Field
            label="Contraseña nueva"
            hint={`Al menos ${MIN_PASSWORD} caracteres. Una frase es fácil de recordar.`}
          >
            <input
              type={type}
              value={next}
              onChange={(event) => setNext(event.target.value)}
              autoComplete="new-password"
              maxLength={128}
              className={inputClass}
            />
          </Field>
          <Field label="Repite la nueva">
            <input
              type={type}
              value={repeated}
              onChange={(event) => setRepeated(event.target.value)}
              autoComplete="new-password"
              maxLength={128}
              className={inputClass}
            />
          </Field>
          <label className="flex items-center gap-3 py-1 text-sm text-slate-700">
            <input
              type="checkbox"
              className="size-5"
              checked={visible}
              onChange={(event) => setVisible(event.target.checked)}
            />
            Ver las contraseñas
          </label>
          {repeated && problem && <p className="text-sm text-amber-800">{problem}</p>}
          <ErrorMessage message={error} />
          <button
            type="submit"
            disabled={busy || problem !== null}
            className={`${buttonClass} w-full`}
          >
            {busy ? 'Guardando…' : 'Cambiar contraseña'}
          </button>
        </Card>
      </form>
    </Screen>
  )
}
