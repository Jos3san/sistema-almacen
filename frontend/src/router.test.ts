/** Tests for the minimal router: which screen each address opens. */
import { describe, expect, it, vi } from 'vitest'

import { matchRoute, navigate } from './router'

describe('matchRoute', () => {
  it.each([
    ['/', { name: 'home' }],
    ['/stock', { name: 'stock' }],
    ['/stock/', { name: 'stock' }],
    ['/pedidos', { name: 'orders' }],
    ['/pedidos/nuevo', { name: 'newOrder' }],
    ['/pedidos/42', { name: 'order', id: 42 }],
    ['/despachos', { name: 'ready' }],
    ['/despachos/42', { name: 'dispatchOrder', id: 42 }],
    ['/entregas', { name: 'deliveries' }],
    ['/entregas/5', { name: 'delivery', id: 5 }],
    ['/por-comprar', { name: 'toBuy' }],
  ])('opens %s', (path, route) => {
    expect(matchRoute(path)).toEqual(route)
  })

  it.each(['/pedidos/abc', '/pedidos/1/x', '/otra', '/pedidos/-1'])(
    'sends %s to "not found"',
    (path) => {
      expect(matchRoute(path)).toEqual({ name: 'notFound' })
    },
  )
})

describe('navigate', () => {
  it('changes the address and tells the app (popstate)', () => {
    const listener = vi.fn()
    window.addEventListener('popstate', listener)
    navigate('/pedidos/7')
    window.removeEventListener('popstate', listener)
    expect(window.location.pathname).toBe('/pedidos/7')
    expect(listener).toHaveBeenCalledOnce()
  })
})
