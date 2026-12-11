/** The core client for the screens, always with the session's current token. */
import { useMemo } from 'react'

import { useSession } from '../auth/context'
import { createCoreClient } from './coreClient'

export function useCore() {
  const { state, renewToken } = useSession()
  const token = state.status === 'signedIn' ? state.session.accessToken : null
  // A new client only when the token is renewed (every ~15 min). Screens load through
  // useLoad, which does not reload when the client changes.
  return useMemo(() => createCoreClient(() => token, renewToken), [token, renewToken])
}

/** Tell whether the signed-in user has a permission (only to show or hide buttons). */
export function useCan(): (permission: string) => boolean {
  const { state } = useSession()
  const permissions = state.status === 'signedIn' ? state.session.user.permissions : []
  return (permission) => permissions.includes(permission)
}
