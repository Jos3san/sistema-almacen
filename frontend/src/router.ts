/**
 * A minimal router for the few screens of the app, without a library.
 *
 * Each screen has its own address (/pedidos/12), so the phone's back button,
 * reloading and sharing a link work. The gateway answers index.html for any
 * of these paths (SPA fallback, docs/codigo/frontend.md).
 */
import { useEffect, useState } from 'react'

export type Route =
  | { name: 'home' }
  | { name: 'stock' }
  | { name: 'orders' }
  | { name: 'newOrder' }
  | { name: 'order'; id: number }
  | { name: 'ready' }
  | { name: 'dispatchOrder'; id: number }
  | { name: 'deliveries' }
  | { name: 'delivery'; id: number }
  | { name: 'toBuy' }
  | { name: 'customers' }
  | { name: 'customer'; id: number | null } // null = a new one
  | { name: 'suppliers' }
  | { name: 'supplier'; id: number | null }
  | { name: 'users' }
  | { name: 'user'; id: string | null }
  | { name: 'myPassword' }
  | { name: 'notFound' }

/** Turn an address into a screen. */
export function matchRoute(path: string): Route {
  const clean = path.replace(/\/+$/, '') || '/'
  if (clean === '/') return { name: 'home' }
  if (clean === '/stock') return { name: 'stock' }
  if (clean === '/pedidos') return { name: 'orders' }
  if (clean === '/pedidos/nuevo') return { name: 'newOrder' }
  if (clean === '/despachos') return { name: 'ready' }
  if (clean === '/entregas') return { name: 'deliveries' }
  if (clean === '/por-comprar') return { name: 'toBuy' }
  if (clean === '/clientes') return { name: 'customers' }
  if (clean === '/clientes/nuevo') return { name: 'customer', id: null }
  if (clean === '/proveedores') return { name: 'suppliers' }
  if (clean === '/proveedores/nuevo') return { name: 'supplier', id: null }
  if (clean === '/mi-contrasena') return { name: 'myPassword' }
  if (clean === '/usuarios') return { name: 'users' }
  if (clean === '/usuarios/nuevo') return { name: 'user', id: null }
  const user = /^\/usuarios\/([0-9a-f-]{36})$/.exec(clean) // users have a UUID, not a number
  if (user) return { name: 'user', id: user[1] }
  const withId = /^\/(pedidos|despachos|entregas|clientes|proveedores)\/(\d+)$/.exec(clean)
  if (withId) {
    const id = Number(withId[2])
    if (withId[1] === 'pedidos') return { name: 'order', id }
    if (withId[1] === 'clientes') return { name: 'customer', id }
    if (withId[1] === 'proveedores') return { name: 'supplier', id }
    // /despachos/12 is the ORDER 12, to dispatch it; /entregas/5 is the dispatch 5.
    if (withId[1] === 'despachos') return { name: 'dispatchOrder', id }
    return { name: 'delivery', id }
  }
  return { name: 'notFound' }
}

/** A screen with unsaved work asks before leaving it (see useLeaveGuard). */
let leaveGuard: { path: string; message: string } | null = null

/** True if there is nothing to lose, or the person accepts losing it. */
function mayLeave(): boolean {
  if (!leaveGuard) return true
  if (!window.confirm(leaveGuard.message)) return false
  leaveGuard = null
  return true
}

/**
 * Go to another screen, adding it to the browser's history.
 * force skips the leave guard (for example, after the work was saved).
 */
export function navigate(path: string, options: { force?: boolean } = {}) {
  if (!options.force && !mayLeave()) return
  leaveGuard = null
  window.history.pushState(null, '', path)
  window.dispatchEvent(new PopStateEvent('popstate'))
}

/** The current screen; changes with navigate() and with the back button. */
export function useRoute(): Route {
  const [route, setRoute] = useState(() => matchRoute(window.location.pathname))
  useEffect(() => {
    const onChange = () => {
      // The phone's back button already changed the address: if the person wants to
      // stay, put the screen's address back.
      if (leaveGuard && window.location.pathname !== leaveGuard.path && !mayLeave()) {
        window.history.pushState(null, '', leaveGuard.path)
        return
      }
      setRoute(matchRoute(window.location.pathname))
      window.scrollTo(0, 0)
    }
    window.addEventListener('popstate', onChange)
    return () => window.removeEventListener('popstate', onChange)
  }, [])
  return route
}

/**
 * While message is not null, leaving this screen asks first: the back button of the
 * screen and of the phone, and closing or reloading the page.
 */
export function useLeaveGuard(message: string | null) {
  useEffect(() => {
    if (message === null) return
    leaveGuard = { path: window.location.pathname, message }
    const onBeforeUnload = (event: BeforeUnloadEvent) => event.preventDefault()
    window.addEventListener('beforeunload', onBeforeUnload)
    return () => {
      leaveGuard = null
      window.removeEventListener('beforeunload', onBeforeUnload)
    }
  }, [message])
}
