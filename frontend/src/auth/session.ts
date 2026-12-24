/**
 * Session with the auth service (docs/06 D1.3), without React so it can be tested alone.
 *
 * - The access token (15 minutes) lives only in memory: a script injected into
 *   the page cannot find it in localStorage.
 * - The refresh token travels in an HttpOnly cookie that this code never sees.
 * - Each refresh rotates that cookie. Two tabs refreshing at the same time
 *   would send the same cookie twice, and auth treats that as a stolen token
 *   (it closes every session). The Web Locks API makes tabs take turns.
 */
import createClient from 'openapi-fetch'

import type { paths } from '../api/auth'

const auth = createClient<paths>({
  baseUrl: new URL('/api/auth', window.location.origin).href,
  // Read fetch on every call, so tests can replace it.
  fetch: (request) => globalThis.fetch(request),
})

export interface User {
  id: string
  name: string
  permissions: string[]
}

export interface Session {
  user: User
  accessToken: string
  /** Milliseconds since 1970 when the access token stops working. */
  expiresAt: number
}

/** A problem the person can understand, in Spanish. */
export class SessionError extends Error {}

export const MESSAGES = {
  wrongCredentials:
    'Correo o contraseña incorrectos. Después de 5 intentos fallidos, la cuenta se bloquea 15 minutos.',
  invalidData: 'Revisa el correo y la contraseña.',
  offline: 'No hay conexión con el sistema. Revisa tu internet e intenta de nuevo.',
  serverError: 'El sistema no responde. Intenta de nuevo en unos minutos.',
  expired: 'Tu sesión terminó. Vuelve a entrar.',
  wrongCurrent:
    'La contraseña actual no es correcta. Después de 5 intentos fallidos, la cuenta se bloquea 15 minutos.',
  invalidNew: 'El sistema no acepta esa contraseña nueva. Prueba con otra.',
  changeUnknown:
    'No llegó la respuesta. Puede que la contraseña ya haya cambiado: si tu sesión se cierra, entra con la nueva.',
}

/** Read the user from the token. Only to show it: core and auth check the signature. */
export function readUser(accessToken: string): User {
  const payload = accessToken.split('.')[1] ?? ''
  const base64 = payload.replace(/-/g, '+').replace(/_/g, '/')
  const bytes = Uint8Array.from(atob(base64), (char) => char.charCodeAt(0))
  const claims = JSON.parse(new TextDecoder().decode(bytes)) as {
    sub: string
    name: string
    perms: string[]
  }
  return { id: claims.sub, name: claims.name, permissions: claims.perms }
}

function toSession(data: { access_token: string; expires_in: number }): Session {
  return {
    user: readUser(data.access_token),
    accessToken: data.access_token,
    expiresAt: Date.now() + data.expires_in * 1000,
  }
}

async function call<T>(request: () => Promise<T>): Promise<T> {
  try {
    return await request()
  } catch {
    throw new SessionError(MESSAGES.offline) // fetch only throws when there is no network
  }
}

/** Sign in. Throws SessionError with a message for the screen. */
export async function login(email: string, password: string): Promise<Session> {
  const { data, response } = await call(() => auth.POST('/v1/login', { body: { email, password } }))
  if (data) return toSession(data)
  if (response.status === 401) throw new SessionError(MESSAGES.wrongCredentials)
  if (response.status === 422) throw new SessionError(MESSAGES.invalidData)
  throw new SessionError(MESSAGES.serverError)
}

/**
 * Change your own password. auth closes your other sessions and answers with a new one,
 * and a new cookie: that is why it takes turns with the renewals of other tabs.
 */
export function changePassword(
  accessToken: string,
  current: string,
  next: string,
): Promise<Session> {
  return oneTabAtATime(async () => {
    let result
    try {
      result = await auth.PUT('/v1/me/password', {
        headers: { Authorization: `Bearer ${accessToken}` },
        body: { current_password: current, new_password: next },
      })
    } catch {
      throw new SessionError(MESSAGES.changeUnknown)
    }
    const { data, response } = result
    if (data) return toSession(data)
    if (response.status === 403) throw new SessionError(MESSAGES.wrongCurrent)
    if (response.status === 422) throw new SessionError(MESSAGES.invalidNew)
    if (response.status === 401) throw new SessionError(MESSAGES.expired)
    throw new SessionError(MESSAGES.changeUnknown)
  })
}

let refreshing: Promise<Session | null> | null = null

/**
 * Get a new access token with the cookie. null means there is no session.
 * Calls made while one is running get the same answer (React may ask twice).
 */
export function refresh(): Promise<Session | null> {
  refreshing ??= oneTabAtATime(async () => {
    const { data, response } = await call(() => auth.POST('/v1/refresh'))
    if (data) return toSession(data)
    if (response.status === 401) return null
    throw new SessionError(MESSAGES.serverError)
  }).finally(() => {
    refreshing = null
  })
  return refreshing
}

/** Close the session in auth. Never fails: the screen signs out anyway. */
export async function logout(): Promise<void> {
  try {
    await auth.POST('/v1/logout')
  } catch {
    // Without network the cookie stays, but it expires and was never readable.
  }
}

function oneTabAtATime<T>(task: () => Promise<T>): Promise<T> {
  if (!('locks' in navigator)) return task()
  return navigator.locks.request('almacen-session-refresh', task)
}
