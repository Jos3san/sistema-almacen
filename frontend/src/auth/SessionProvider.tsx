/**
 * Shares the session with every screen and keeps it alive (renews the token
 * one minute before it expires, and when a phone comes back from the background).
 */
import { type ReactNode, useCallback, useEffect, useState } from 'react'

import { SessionContext, type SessionState } from './context'
import {
  MESSAGES,
  type Session,
  SessionError,
  changePassword as changeInAuth,
  login,
  logout,
  refresh,
} from './session'

const RENEW_BEFORE_MS = 60_000
const RETRY_MS = 30_000

export function SessionProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<SessionState>({ status: 'loading' })

  /** Ask auth for a new token; returns it, or null if the session is over. */
  const renew = useCallback(async (): Promise<string | null> => {
    try {
      const session = await refresh()
      setState(
        session
          ? { status: 'signedIn', session }
          : { status: 'signedOut', notice: MESSAGES.expired },
      )
      return session?.accessToken ?? null
    } catch (error) {
      // Keep the current token; the next attempt comes in RETRY_MS.
      setState((current) =>
        current.status === 'signedIn'
          ? { ...current, session: { ...current.session } }
          : { status: 'signedOut', notice: (error as Error).message },
      )
      return null
    }
  }, [])

  // On opening the page: is there a session cookie from before?
  useEffect(() => {
    refresh()
      .then((session) =>
        setState(session ? { status: 'signedIn', session } : { status: 'signedOut' }),
      )
      .catch((error: Error) => setState({ status: 'signedOut', notice: error.message }))
  }, [])

  const session = state.status === 'signedIn' ? state.session : null

  // Renew before it expires (or retry soon if the last attempt failed).
  useEffect(() => {
    if (!session) return
    const wait = Math.max(session.expiresAt - Date.now() - RENEW_BEFORE_MS, RETRY_MS)
    const timer = window.setTimeout(() => void renew(), wait)
    return () => window.clearTimeout(timer)
  }, [session, renew])

  // A phone puts timers to sleep: check again when the page is visible.
  useEffect(() => {
    if (!session) return
    const onVisible = () => {
      if (document.visibilityState === 'visible' && expiresSoon(session)) void renew()
    }
    document.addEventListener('visibilitychange', onVisible)
    return () => document.removeEventListener('visibilitychange', onVisible)
  }, [session, renew])

  const signIn = useCallback(async (email: string, password: string) => {
    setState({ status: 'signedIn', session: await login(email, password) })
  }, [])

  const signOut = useCallback(async () => {
    await logout()
    setState({ status: 'signedOut' })
  }, [])

  const changePassword = useCallback(
    async (current: string, next: string) => {
      const token = session && !expiresSoon(session) ? session.accessToken : await renew()
      if (!token) throw new SessionError(MESSAGES.expired)
      setState({ status: 'signedIn', session: await changeInAuth(token, current, next) })
    },
    [session, renew],
  )

  return (
    <SessionContext.Provider value={{ state, signIn, signOut, changePassword, renewToken: renew }}>
      {children}
    </SessionContext.Provider>
  )
}

function expiresSoon(session: Session): boolean {
  return session.expiresAt - Date.now() < RENEW_BEFORE_MS
}
