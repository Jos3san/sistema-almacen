/** Tests for the core client: the token on each call and the Spanish error messages. */
import { afterEach, describe, expect, it, vi } from 'vitest'

import { CoreError, createCoreClient, mayHaveBeenSaved, messageFor, unwrap } from './coreClient'

afterEach(() => vi.unstubAllGlobals())

function answer(status: number, body: unknown = {}) {
  const fetch = vi.fn(async (_request: Request) => Response.json(body, { status }))
  vi.stubGlobal('fetch', fetch)
  return fetch
}

describe('createCoreClient', () => {
  it('sends the current token and goes through the gateway', async () => {
    const fetch = answer(200, [])
    let token = 'first'
    const core = createCoreClient(() => token)
    await core.GET('/v1/locations')
    token = 'renewed'
    await core.GET('/v1/locations')
    const [first, second] = fetch.mock.calls.map(([request]) => request)
    expect(new URL(first.url).pathname).toBe('/api/core/v1/locations')
    expect(first.headers.get('Authorization')).toBe('Bearer first')
    expect(second.headers.get('Authorization')).toBe('Bearer renewed')
  })

  it('sends no Authorization header without a session', async () => {
    const fetch = answer(401)
    await createCoreClient(() => null).GET('/v1/locations')
    expect(fetch.mock.calls[0][0].headers.has('Authorization')).toBe(false)
  })
})

describe('unwrap', () => {
  it('returns the data of a good answer', async () => {
    answer(200, [{ id: 1 }])
    const core = createCoreClient(() => 'token')
    await expect(unwrap(core.GET('/v1/locations'))).resolves.toEqual([{ id: 1 }])
  })

  it('accepts an answer without content (204)', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response(null, { status: 204 })),
    )
    const core = createCoreClient(() => 'token')
    await expect(unwrap(core.GET('/v1/locations'))).resolves.toBeUndefined()
  })

  it.each([401, 403, 404, 409, 422, 500])('turns %i into a Spanish message', async (status) => {
    answer(status, { detail: 'english detail for developers' })
    const core = createCoreClient(() => 'token')
    const error = await unwrap(core.GET('/v1/locations')).catch((caught: CoreError) => caught)
    expect(error).toBeInstanceOf(CoreError)
    expect(error).toMatchObject({ status, message: messageFor(status) })
  })

  it('explains a network failure', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => {
        throw new TypeError('Failed to fetch')
      }),
    )
    const error = await unwrap(createCoreClient(() => null).GET('/v1/locations')).catch(
      (caught: CoreError) => caught,
    )
    expect(error).toMatchObject({ status: 0, message: messageFor(0) })
  })
})

describe('an expired token', () => {
  it('is renewed once and the request is sent again, body included', async () => {
    const seen: { auth: string | null; body: string }[] = []
    vi.stubGlobal(
      'fetch',
      vi.fn(async (request: Request) => {
        seen.push({ auth: request.headers.get('Authorization'), body: await request.text() })
        return seen.length === 1
          ? Response.json({}, { status: 401 })
          : Response.json({ id: 7 }, { status: 201 })
      }),
    )
    const renew = vi.fn(async () => 'renewed')
    const core = createCoreClient(() => 'expired', renew)

    const created = await unwrap(core.POST('/v1/customers', { body: { name: 'Cliente' } }))

    expect(created).toEqual({ id: 7 })
    expect(renew).toHaveBeenCalledOnce()
    expect(seen.map((call) => call.auth)).toEqual(['Bearer expired', 'Bearer renewed'])
    expect(JSON.parse(seen[1].body)).toEqual({ name: 'Cliente' })
  })

  it('gives up when the session ended, and never loops', async () => {
    const fetch = answer(401)
    const ended = createCoreClient(() => 'expired', async () => null)
    await expect(unwrap(ended.GET('/v1/locations'))).rejects.toMatchObject({ status: 401 })
    expect(fetch).toHaveBeenCalledOnce()

    fetch.mockClear()
    const stillRefused = createCoreClient(() => 'expired', async () => 'renewed')
    await expect(unwrap(stillRefused.GET('/v1/locations'))).rejects.toMatchObject({ status: 401 })
    expect(fetch).toHaveBeenCalledTimes(2)
  })
})

describe('mayHaveBeenSaved', () => {
  it('is true without an answer or with a server failure, false when it was refused', () => {
    expect(mayHaveBeenSaved(new CoreError(0, ''))).toBe(true)
    expect(mayHaveBeenSaved(new CoreError(502, ''))).toBe(true)
    expect(mayHaveBeenSaved(new CoreError(422, ''))).toBe(false)
    expect(mayHaveBeenSaved(new CoreError(409, ''))).toBe(false)
  })
})
