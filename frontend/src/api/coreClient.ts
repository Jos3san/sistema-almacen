/**
 * Client of the core service, typed from its OpenAPI (DT-7).
 *
 * Every request carries the access token of the current session. The token is
 * read on each call (getToken), so a renewed token is used at once.
 */
import createClient, { type Middleware } from 'openapi-fetch'

import type { components, paths } from './core'

export type Schemas = components['schemas']
export type CoreClient = ReturnType<typeof createCoreClient>

/** A problem the person can understand, in Spanish. */
export class CoreError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

/**
 * True when a request that changes data may have been saved even though it failed:
 * no answer (0) or a server/gateway failure (5xx). A 4xx means it was refused.
 */
export function mayHaveBeenSaved(error: CoreError): boolean {
  return error.status === 0 || error.status >= 500
}

/** One Spanish message per kind of answer; the API's details are for developers. */
export function messageFor(status: number): string {
  if (status === 0) return 'No hay conexión con el sistema. Revisa tu internet e intenta de nuevo.'
  if (status === 401) return 'Tu sesión terminó. Vuelve a entrar.'
  if (status === 403) return 'No tienes permiso para hacer esto.'
  if (status === 404) return 'No se encontró. Puede que lo hayan borrado o desactivado.'
  if (status === 409)
    return 'Alguien cambió estos datos o ya no se pueden modificar. Recarga e intenta de nuevo.'
  if (status === 422) return 'Revisa los datos: hay algo que el sistema no acepta.'
  return 'El sistema no responde. Intenta de nuevo en unos minutos.'
}

/**
 * Puts the current token in each request; with renewToken, a 401 renews the session
 * and retries once. Shared by the clients of core and auth.
 */
export function sessionMiddleware(
  getToken: () => string | null,
  /** Renews the session and returns the new token, or null if it ended. */
  renewToken?: () => Promise<string | null>,
): Middleware {
  // A copy of each request, to send it again after renewing the token (its body
  // can be read only once).
  const copies = new WeakMap<Request, Request>()
  return {
    onRequest({ request }) {
      const token = getToken()
      if (token) request.headers.set('Authorization', `Bearer ${token}`)
      if (renewToken) copies.set(request, request.clone())
      return request
    },
    // The token expired (a phone that slept longer than its 15 minutes): renew it
    // and try once more, instead of telling the person the session ended.
    async onResponse({ request, response }) {
      const copy = copies.get(request)
      if (response.status !== 401 || !renewToken || !copy) return response
      const token = await renewToken()
      if (!token) return response
      copy.headers.set('Authorization', `Bearer ${token}`)
      return globalThis.fetch(copy)
    },
  }
}

/** The typed client of core, through the gateway (/api/core). */
export function createCoreClient(
  getToken: () => string | null,
  renewToken?: () => Promise<string | null>,
) {
  const client = createClient<paths>({
    baseUrl: new URL('/api/core', window.location.origin).href,
    // Read fetch on every call, so tests can replace it.
    fetch: (request) => globalThis.fetch(request),
  })
  client.use(sessionMiddleware(getToken, renewToken))
  return client
}

/**
 * Wait for a call and return its data, or throw a CoreError with a Spanish message.
 * fetch itself only throws when there is no network.
 */
export async function unwrap<T>(
  call: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  let result
  try {
    result = await call
  } catch {
    throw new CoreError(0, messageFor(0))
  }
  const { data, response } = result
  // 204 = done, with nothing to return (for example, unlocking a user).
  if (response.ok && (data !== undefined || response.status === 204)) return data as T
  throw new CoreError(response.status, messageFor(response.status))
}
