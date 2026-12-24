/** Tests for the session logic, with a fake fetch instead of the real auth service. */
import { afterEach, describe, expect, it, vi } from 'vitest'

import { MESSAGES, SessionError, changePassword, login, readUser, refresh } from './session'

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

describe('changePassword', () => {
  it('sends the token and returns the new session', async () => {
    const seen: Request[] = []
    vi.stubGlobal(
      'fetch',
      vi.fn(async (request: Request) => {
        seen.push(request.clone())
        return Response.json({ access_token: fakeToken(), expires_in: 900 })
      }),
    )

    const session = await changePassword('token', 'actual', 'una-frase-larga')

    expect(session.user.id).toBe('user-1')
    expect(seen[0].method).toBe('PUT')
    expect(seen[0].headers.get('Authorization')).toBe('Bearer token')
    expect(await seen[0].json()).toEqual({
      current_password: 'actual',
      new_password: 'una-frase-larga',
    })
  })

  it.each([
    [403, MESSAGES.wrongCurrent],
    [422, MESSAGES.invalidNew],
    [401, MESSAGES.expired],
    [502, MESSAGES.changeUnknown],
  ])('answers %i with a message in Spanish', async (status, message) => {
    answer(status)
    await expect(changePassword('token', 'a', 'b')).rejects.toThrow(message)
  })

  it('warns that it may have changed when the answer is lost', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    await expect(changePassword('token', 'a', 'b')).rejects.toThrow(MESSAGES.changeUnknown)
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
