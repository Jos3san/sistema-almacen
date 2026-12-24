/** Tests for the menu: each profile of docs/06 D2 sees its own modules. */
import { describe, expect, it } from 'vitest'

import { visibleModules } from './modules'
import { matchRoute } from './router'
import { MODULES } from './modules'

function menuOf(permissions: string[]) {
  return visibleModules((permission) => permissions.includes(permission)).map((module) => [
    module.name,
    module.options.map((option) => option.label),
  ])
}

describe('visibleModules', () => {
  it('a seller sees orders, the stock and the customers', () => {
    expect(menuOf(['order.create', 'order.read', 'stock.read', 'customer.manage'])).toEqual([
      ['Pedidos', ['Nuevo pedido', 'Lista de pedidos']],
      ['Almacén', ['Consultar stock']],
      ['Personas', ['Clientes']],
    ])
  })

  it('the warehouse dispatches, and reads orders without creating them', () => {
    expect(menuOf(['order.read', 'stock.read', 'dispatch.prepare', 'dispatch.create'])).toEqual([
      ['Pedidos', ['Lista de pedidos']],
      ['Despachos', ['Por despachar', 'Entregas']],
      ['Almacén', ['Consultar stock']],
    ])
  })

  it('a courier sees the deliveries, not the orders', () => {
    expect(menuOf(['stock.read', 'payment.register', 'dispatch.deliver'])).toEqual([
      ['Despachos', ['Entregas']],
      ['Almacén', ['Consultar stock']],
    ])
  })

  it('the owner manages every kind of person', () => {
    expect(menuOf(['customer.manage', 'supplier.manage', 'user.manage'])).toEqual([
      ['Personas', ['Clientes', 'Proveedores', 'Usuarios']],
    ])
  })

  it('the owner manages the catalog and the locations', () => {
    expect(menuOf(['catalog.manage', 'location.manage'])).toEqual([
      ['Almacén', ['Productos y precios', 'Categorías y marcas', 'Ubicaciones']],
    ])
  })

  it('the warehouse receives, moves and corrects stock', () => {
    expect(
      menuOf([
        'stock.read',
        'stock.receive',
        'stock.transfer',
        'adjustment.request',
        'kardex.read',
      ]),
    ).toEqual([
      ['Almacén', ['Consultar stock', 'Ingresos', 'Transferencias', 'Ajustes', 'Cajones abiertos']],
    ])
  })

  it('without permissions there is no module', () => {
    expect(menuOf([])).toEqual([])
  })

  it('every option opens an existing screen', () => {
    for (const option of MODULES.flatMap((module) => module.options)) {
      expect(matchRoute(option.path).name).not.toBe('notFound')
    }
  })
})
