/** The auth service for the screens (for example, the list of couriers), with the session's token. */
import createClient from 'openapi-fetch'
import { useMemo } from 'react'

import { useSession } from '../auth/context'
import type { paths } from './auth'
import { sessionMiddleware } from './coreClient'

export function useAuthApi() {
  const { state, renewToken } = useSession()
  const token = state.status === 'signedIn' ? state.session.accessToken : null
  return useMemo(() => {
    const client = createClient<paths>({
      baseUrl: new URL('/api/auth', window.location.origin).href,
      fetch: (request) => globalThis.fetch(request),
    })
    client.use(sessionMiddleware(() => token, renewToken))
    return client
  }, [token, renewToken])
}
