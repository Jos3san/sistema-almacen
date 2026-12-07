/** Tests for the session logic, with a fake fetch instead of the real auth service. */
import { afterEach, describe, expect, it, vi } from 'vitest'

import { MESSAGES, SessionError, login, readUser, refresh } from './session'

/** A token whose payload has a name with accents (the signature is not checked here). */
function fakeToken(name = 'Dueña Ñandú'): string {
  const json = JSON.stringify({ sub: 'user-1', name, perms: ['stock.read'] })
  const bytes = new TextEncoder().encode(json)
  const base64 = btoa(String.fromCharCode(...bytes))
  const payload = base64.replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
  return `header.${payload}.signature`
}

function answer(status: number, body: unknown = {}) {
  const fetch = vi.fn(async () => Response.json(body, { status }))
  vi.stubGlobal('fetch', fetch)
  return fetch
}

afterEach(() => vi.unstubAllGlobals())

describe('readUser', () => {
  it('reads the name with accents and the permissions', () => {
    expect(readUser(fakeToken())).toEqual({
      id: 'user-1',
      name: 'Dueña Ñandú',
      permissions: ['stock.read'],
    })
  })
})

describe('login', () => {
  it('returns the session and when it expires', async () => {
    answer(200, { access_token: fakeToken(), token_type: 'bearer', expires_in: 900 })

    const session = await login('a@example.com', 'contrasena-larga')

    expect(session.user.name).toBe('Dueña Ñandú')
    expect(session.expiresAt).toBeGreaterThan(Date.now() + 899_000)
  })

  it.each([
    [401, MESSAGES.wrongCredentials],
    [422, MESSAGES.invalidData],
    [500, MESSAGES.serverError],
  ])('answers %i with a message in Spanish', async (status, message) => {
    answer(status)

    await expect(login('a@example.com', 'x')).rejects.toThrow(message)
  })

  it('explains when there is no network', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))

    await expect(login('a@example.com', 'x')).rejects.toBeInstanceOf(SessionError)
  })
})

describe('refresh', () => {
  it('without a session cookie there is no session', async () => {
    answer(401)

    expect(await refresh()).toBeNull()
  })

  it('asks auth only once when called twice at the same time', async () => {
    const fetch = answer(200, { access_token: fakeToken(), expires_in: 900 })

    const [first, second] = await Promise.all([refresh(), refresh()])

    expect(fetch).toHaveBeenCalledTimes(1)
    expect(first).toBe(second)
  })
})
