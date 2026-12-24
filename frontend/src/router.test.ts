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
    ['/clientes', { name: 'customers' }],
    ['/clientes/nuevo', { name: 'customer', id: null }],
    ['/clientes/7', { name: 'customer', id: 7 }],
    ['/proveedores', { name: 'suppliers' }],
    ['/proveedores/nuevo', { name: 'supplier', id: null }],
    ['/proveedores/3', { name: 'supplier', id: 3 }],
    ['/productos', { name: 'products' }],
    ['/productos/nuevo', { name: 'product', id: null }],
    ['/productos/12', { name: 'product', id: 12 }],
    ['/categorias', { name: 'categories' }],
    ['/ubicaciones', { name: 'locations' }],
    ['/ingresos', { name: 'receipts' }],
    ['/ingresos/nuevo', { name: 'newReceipt' }],
    ['/transferencias', { name: 'transfers' }],
    ['/transferencias/nuevo', { name: 'newTransfer' }],
    ['/ajustes', { name: 'adjustments' }],
    ['/ajustes/nuevo', { name: 'newAdjustment' }],
    ['/cajones', { name: 'boxOpenings' }],
    ['/mi-contrasena', { name: 'myPassword' }],
    ['/usuarios', { name: 'users' }],
    ['/usuarios/nuevo', { name: 'user', id: null }],
    [
      '/usuarios/0b9f6a52-3c1d-4e8f-9a7b-1c2d3e4f5a6b',
      { name: 'user', id: '0b9f6a52-3c1d-4e8f-9a7b-1c2d3e4f5a6b' },
    ],
  ])('opens %s', (path, route) => {
    expect(matchRoute(path)).toEqual(route)
  })

  it.each(['/pedidos/abc', '/pedidos/1/x', '/otra', '/pedidos/-1', '/usuarios/7'])(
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
