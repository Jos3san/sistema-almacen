/**
 * Load data for a screen and keep it with the key that asked for it.
 *
 * - key = null means "nothing to load" (for example, a search with less than 2 letters).
 * - An answer that arrives after the key changed is ignored (the person typed something else).
 * - The state is set only when the answer arrives, never during the render or right
 *   inside the effect, so React does not render twice for nothing.
 */
import { useEffect, useRef, useState } from 'react'

import { CoreError } from '../api/coreClient'

interface Loaded<T> {
  key: string
  version: number
  data?: T
  error?: string
}

export function useLoad<T>(key: string | null, load: () => Promise<T>) {
  const [loaded, setLoaded] = useState<Loaded<T> | null>(null)
  const [version, setVersion] = useState(0)
  const latest = useRef(load)

  useEffect(() => {
    latest.current = load
  })

  useEffect(() => {
    if (key === null) return
    let current = true
    latest.current().then(
      (data) => {
        if (current) setLoaded({ key, version, data })
      },
      (caught: unknown) => {
        const message = caught instanceof CoreError ? caught.message : 'Algo salió mal.'
        if (current) setLoaded({ key, version, error: message })
      },
    )
    return () => {
      current = false
    }
  }, [key, version])

  const same = key !== null && loaded !== null && loaded.key === key
  return {
    data: same ? loaded.data : undefined,
    error: same ? (loaded.error ?? null) : null,
    loading: key !== null && !(same && loaded.version === version),
    /** Ask again (after an action changed the data); the old data stays while it loads. */
    reload: () => setVersion((old) => old + 1),
  }
}
