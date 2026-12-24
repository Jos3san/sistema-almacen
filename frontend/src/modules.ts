/**
 * The modules of the app, like an ERP: each user sees only what their permissions open.
 * This is comfort, not security: the API checks the permission on every call.
 */

export interface Option {
  label: string
  path: string
  /** Any of these permissions opens it. */
  permissions: string[]
}

export interface Module {
  name: string
  options: Option[]
}

export const MODULES: Module[] = [
  {
    name: 'Pedidos',
    options: [
      { label: 'Nuevo pedido', path: '/pedidos/nuevo', permissions: ['order.create'] },
      { label: 'Lista de pedidos', path: '/pedidos', permissions: ['order.read'] },
    ],
  },
  {
    name: 'Despachos',
    options: [
      { label: 'Por despachar', path: '/despachos', permissions: ['dispatch.prepare'] },
      {
        label: 'Entregas',
        path: '/entregas',
        permissions: ['dispatch.deliver', 'dispatch.prepare'],
      },
    ],
  },
  {
    name: 'Almacén',
    options: [
      { label: 'Consultar stock', path: '/stock', permissions: ['stock.read'] },
      { label: 'Ingresos', path: '/ingresos', permissions: ['stock.receive'] },
      { label: 'Transferencias', path: '/transferencias', permissions: ['stock.transfer'] },
      { label: 'Ajustes', path: '/ajustes', permissions: ['adjustment.request'] },
      { label: 'Cajones abiertos', path: '/cajones', permissions: ['kardex.read'] },
      { label: 'Por comprar', path: '/por-comprar', permissions: ['report.view'] },
      { label: 'Productos y precios', path: '/productos', permissions: ['catalog.manage'] },
      { label: 'Categorías y marcas', path: '/categorias', permissions: ['catalog.manage'] },
      { label: 'Ubicaciones', path: '/ubicaciones', permissions: ['location.manage'] },
    ],
  },
  {
    name: 'Personas',
    options: [
      { label: 'Clientes', path: '/clientes', permissions: ['customer.manage'] },
      { label: 'Proveedores', path: '/proveedores', permissions: ['supplier.manage'] },
      { label: 'Usuarios', path: '/usuarios', permissions: ['user.manage'] },
    ],
  },
]

/** The modules a user can open, without the options (or modules) they cannot. */
export function visibleModules(can: (permission: string) => boolean): Module[] {
  return MODULES.map((module) => ({
    ...module,
    options: module.options.filter((option) => option.permissions.some(can)),
  })).filter((module) => module.options.length > 0)
}
