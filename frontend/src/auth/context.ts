/** The session as the screens see it, and the hook to read it. */
import { createContext, useContext } from 'react'

import type { Session } from './session'

export type SessionState =
  | { status: 'loading' }
  | { status: 'signedOut'; notice?: string }
  | { status: 'signedIn'; session: Session }

interface SessionContextValue {
  state: SessionState
  /** Throws SessionError with a message for the screen. */
  signIn: (email: string, password: string) => Promise<void>
  signOut: () => Promise<void>
}

export const SessionContext = createContext<SessionContextValue | null>(null)

export function useSession(): SessionContextValue {
  const value = useContext(SessionContext)
  if (!value) throw new Error('useSession must be used inside <SessionProvider>')
  return value
}
