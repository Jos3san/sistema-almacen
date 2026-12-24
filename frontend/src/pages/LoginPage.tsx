/** Sign-in screen (HU-06): made for a phone first, usable at 360 px. */
import { type FormEvent, useState } from 'react'

import { useSession } from '../auth/context'
import { Logo } from '../components/Logo'

export function LoginPage({ notice }: { notice?: string }) {
  const { signIn } = useSession()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState(notice ?? '')
  const [sending, setSending] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setSending(true)
    setError('')
    try {
      await signIn(email, password)
    } catch (problem) {
      setError((problem as Error).message)
      setSending(false)
    }
  }

  return (
    <main className="flex min-h-dvh items-center justify-center bg-brand px-4">
      <form
        onSubmit={submit}
        className="w-full max-w-sm space-y-5 rounded-xl border-t-8 border-accent bg-white p-6 shadow-sm"
      >
        <Logo className="mx-auto h-28" />
        <h1 className="text-2xl font-semibold text-slate-900">Iniciar sesión</h1>

        <label className="block space-y-1">
          <span className="text-sm font-medium text-slate-700">Correo</span>
          <input
            type="email"
            inputMode="email"
            autoComplete="username"
            required
            maxLength={254}
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            className="w-full rounded-lg border border-slate-300 px-3 py-3 text-base"
          />
        </label>

        <label className="block space-y-1">
          <span className="text-sm font-medium text-slate-700">Contraseña</span>
          <div className="flex gap-2">
            <input
              type={showPassword ? 'text' : 'password'}
              autoComplete="current-password"
              required
              maxLength={128}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-3 text-base"
            />
            <button
              type="button"
              onClick={() => setShowPassword(!showPassword)}
              className="shrink-0 rounded-lg border border-slate-300 px-3 text-sm text-slate-700"
            >
              {showPassword ? 'Ocultar' : 'Ver'}
            </button>
          </div>
        </label>

        {error && (
          <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-800">
            {error}
          </p>
        )}

        <button
          type="submit"
          disabled={sending}
          className="w-full rounded-lg bg-brand py-3 text-base font-medium text-white disabled:opacity-60"
        >
          {sending ? 'Entrando…' : 'Entrar'}
        </button>
      </form>
    </main>
  )
}
