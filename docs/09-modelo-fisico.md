# Modelo físico de la base de datos (D4)

Parte D4 del diseño (docs/06): tablas reales, claves, restricciones e índices de cada módulo. Se diseña **justo antes** de construir cada capa (ADR-0002). docs/03 dice *qué* se guarda y qué reglas se cumplen; este documento dice *cómo* queda en PostgreSQL.

| Módulo | Base | Estado |
| --- | --- | --- |
| auth: usuarios, perfiles, permisos y sesiones | `auth_db` | Hecho (22/11): ver docs/codigo/auth.md |
| catálogo: productos, presentaciones, precios, ubicaciones, clientes, proveedores, auditoría | `core_db` | Hecho (25/11 – 01/12) |
| **stock y kardex**: saldos, movimientos, ingresos, transferencias, ajustes, inventario inicial | `core_db` | **Diseño del 02/12** |
| pedidos y pagos | `core_db` | Semana 6 |
| despachos | `core_db` | Semana 7 |

## Convenciones de todas las tablas
- **Nombres en inglés** (convención del código); la tabla de equivalencias con docs/03 está al final.
- Claves primarias `bigint GENERATED ALWAYS AS IDENTITY` en el catálogo: números cortos y legibles, y el orden de bloqueo "por `product_id`" de la regla 11 es natural. (auth usa UUID porque sus ids viajan en tokens.)
- Montos `NUMERIC(12,2)`, nunca `float`. Cantidades `integer` en unidad base.
- Fechas `timestamptz` (UTC; se muestran en America/Lima).
- Textos únicos sin importar mayúsculas: índice único sobre `lower(...)` (ej. no pueden existir "Escritura" y "escritura").
- Nada se borra: los registros se **desactivan** (`active = false`). Así los pedidos viejos siguen apuntando a productos válidos.
- Las reglas que la base puede garantizar se escriben como `CHECK` o `UNIQUE`, además de validarse en el código: si el código tiene un error, la base igual las cumple.

## Catálogo (semana 4)

```mermaid
erDiagram
  categories ||--o{ products : agrupa
  brands |o--o{ products : marca
  products ||--|{ presentations : "se vende en"
  presentations ||--|{ price_tiers : "precio por cantidad"
  products ||--o{ minimum_stock : "mínimo por"
  locations ||--o{ minimum_stock : ubicación
```
`customers`, `suppliers` y `audit_log` no tienen relaciones dentro del catálogo; las usan pedidos, ingresos y todos los módulos, respectivamente.

### Tablas
| Tabla | Columnas | Restricciones e índices |
| --- | --- | --- |
| `categories` | `id`, `name` varchar(60), `active` | Único `lower(name)` |
| `brands` | `id`, `name` varchar(60), `active` | Único `lower(name)` |
| `products` | `id`, `sku` varchar(40), `barcode` varchar(32) NULL, `name` varchar(200), `category_id` → categories, `brand_id` → brands NULL, `base_unit` varchar(20), `cost` NUMERIC(12,2) NULL, `active`, `created_at`, `updated_at` | Único `lower(sku)`; único `barcode` cuando no es NULL; `cost >= 0`; `base_unit = upper(base_unit)`; índice en `category_id`; índice para buscar por nombre (`lower(name)` con `text_pattern_ops`) |
| `presentations` | `id`, `product_id` → products, `name` varchar(30), `factor` integer, `barcode` varchar(32) NULL, `active` | `factor >= 1`; único (`product_id`, `name`); único `barcode` cuando no es NULL; `name = upper(name)` |
| `price_tiers` | `id`, `presentation_id` → presentations, `min_quantity` integer, `price` NUMERIC(12,2) | `min_quantity >= 1`; `price > 0`; único (`presentation_id`, `min_quantity`) |
| `locations` | `id`, `name` varchar(60), `type` varchar(10), `address` varchar(200) NULL, `active` | Único `lower(name)`; `type IN ('STORE', 'WAREHOUSE')` |
| `minimum_stock` | `product_id` → products, `location_id` → locations, `quantity` integer | PK (`product_id`, `location_id`); `quantity >= 0` |
| `customers` | `id`, `document_type` varchar(3) NULL, `document_number` varchar(15) NULL, `name` varchar(200), `address` varchar(250) NULL, `phone` varchar(20) NULL, `active`, `created_at` | `document_type IN ('DNI', 'RUC', 'CE')`; tipo y número van juntos (los dos o ninguno); único (`document_type`, `document_number`); DNI = 8 dígitos, RUC = 11 dígitos; índice para buscar por nombre |
| `suppliers` | `id`, `ruc` varchar(11), `business_name` varchar(200), `contact` varchar(120) NULL, `phone` varchar(20) NULL, `active` | Único `ruc`; `ruc` de 11 dígitos; el RUC no cambia después de creado; índice para buscar por razón social |
| `audit_log` | `id`, `occurred_at`, `user_id`, `user_name`, `action` varchar(40), `entity` varchar(40), `entity_id` varchar(40), `before` jsonb NULL, `after` jsonb NULL | Índices en (`entity`, `entity_id`) y en `occurred_at`. **`core_app` solo puede INSERT y SELECT** (RNF-05): se le quitan UPDATE y DELETE en la misma migración |

### Reglas del catálogo (además de las restricciones)
| Regla | Dónde se cumple |
| --- | --- |
| Al crear un producto se crea **sola** su presentación base (nombre = unidad base, factor 1). Sin ella no se podría vender por unidad | Servicio |
| La presentación base (factor 1) no se puede desactivar mientras el producto esté activo | Servicio |
| Una presentación solo se puede vender si tiene precio **desde 1** (regla 6 de docs/03: siempre hay una escala que aplica) | Servicio de pedidos (semana 6); la importación lo exige |
| El factor de una presentación **no cambia** una vez creada: los pedidos guardan su propio factor congelado, pero cambiarlo confundiría el stock mostrado. Si hay un error, se desactiva y se crea otra | Servicio |
| El **costo** solo se ve y se cambia con `cost.view` (regla 15, RNF-14). Sin ese permiso, la API no lo devuelve; enviarlo da 403 | API |
| Cambios de precio y de costo, y altas o bajas de productos, quedan en `audit_log` con quién, cuándo, antes y después (RF-23) | Servicio, en la misma transacción |
| `user_id` y `user_name` de la auditoría salen del token: core no consulta a auth (docs/06 D1.3) | Servicio |

### API del catálogo (`/api/core/v1/...`)
| Endpoint | Permiso |
| --- | --- |
| `GET /categories`, `GET /brands`, `GET /locations` | Sesión iniciada (lecturas de apoyo, docs/06 D2) |
| `POST`, `PATCH` de categorías y marcas | `catalog.manage` |
| `POST`, `PATCH /locations` | `location.manage` |
| `GET /products` (búsqueda por nombre, SKU o código de barras; filtros por categoría y activo; paginado) y `GET /products/{id}` (con presentaciones y precios) | `stock.read` |
| `POST /products`, `PATCH /products/{id}`, presentaciones, stock mínimo | `catalog.manage` (y `cost.view` si incluye el costo) |
| `PUT /presentations/{id}/price-tiers` (reemplaza las escalas de una presentación) | `price.edit` |
| `POST /catalog/import` con la plantilla (`dry_run=true` solo valida y devuelve el reporte de errores por fila) | `catalog.import` |
| `GET`, `POST`, `PATCH /customers` | `customer.manage` |
| `GET /suppliers` | `supplier.manage` o `stock.receive` |
| `POST`, `PATCH /suppliers` | `supplier.manage` |

Cada endpoint protegido tiene tests de 401 (sin token) y 403 (sin permiso) (convención de CLAUDE.md).

### Decisiones de este diseño
| Decisión | Por qué |
| --- | --- |
| Marcas en su propia tabla (no texto libre en el producto) | RF-02 pide gestionarlas; evita "Faber", "faber" y "Faber " como marcas distintas, y permite filtrar |
| Stock mínimo en su propia tabla `minimum_stock`, del módulo catálogo, y no como columna de `stock` (docs/03) | El mínimo es configuración (catálogo) y el stock son cantidades (módulo stock, semana 5): así cada módulo es dueño de sus tablas (ADR-0003). Además, configurar un mínimo no obliga a crear filas de stock en 0 |
| Clientes con documento **opcional** | Confirmado el 25/11: un pedido no necesita DNI ni RUC; puede usarse un cliente genérico (ej. "Clientes varios"). Cuándo pedir documento lo decide el dueño al capacitar a su equipo: el sistema no lo impone. Si se registra, se valida (DNI 8 dígitos, RUC 11) y no se repite |

### Importación desde la plantilla (HU-10, decidido el 01/12)
- **Todo o nada:** si una fila tiene un problema, no se guarda nada y se informan todos los problemas con hoja y fila.
- **Un SKU existente se actualiza** (nombre, categoría, marca, código de barras, costo, estado y precios). La unidad base y el factor de una presentación no cambian: si el archivo los cambia, es un error.
- Las categorías y marcas que no existan se crean. Una ubicación existente conserva su tipo.
- Cada presentación activa de los productos importados debe terminar con precio desde 1.
- Por defecto solo se revisa (`dry_run`); guardar se pide explícitamente.
- En la plantilla, SKU y códigos de barras son columnas de **texto**, para que Excel no borre los ceros a la izquierda.

### Preguntas para el dueño (no se inventan datos del negocio)
- ¿El **costo** de la plantilla incluye IGV?

## Stock (semana 5)

El corazón del sistema. Aquí se aplican las reglas no negociables de CLAUDE.md: el stock **nunca se edita** (todo cambio es un movimiento), físico/reservado/disponible, cantidades enteras en unidad base, `FOR UPDATE` en orden y `CHECK` contra negativos.

```mermaid
erDiagram
  stock_balances ||--o{ stock_movements : "saldo de"
  receipts ||--|{ receipt_lines : contiene
  transfers ||--|{ transfer_lines : contiene
  adjustments ||--|{ adjustment_lines : contiene
  receipt_lines }o--|| stock_movements : "genera RECEIPT"
  transfer_lines }o--|| stock_movements : "genera TRANSFER_OUT + TRANSFER_IN"
  adjustment_lines }o--|| stock_movements : "genera ADJUSTMENT (al aprobar)"
```

### Tablas
| Tabla | Columnas | Restricciones e índices |
| --- | --- | --- |
| `stock_balances` | `product_id` → products, `location_id` → locations, `physical` integer, `reserved` integer, `updated_at` | PK (`product_id`, `location_id`). **`physical >= 0`, `reserved >= 0`, `reserved <= physical`** (regla 11). Es un saldo **calculado**: solo lo cambia el servicio de stock, en la misma transacción que el movimiento. El disponible (`physical − reserved`) no se guarda: se calcula |
| `stock_movements` (kardex) | `id`, `occurred_at`, `product_id`, `location_id`, `type`, `quantity` integer (con signo), `balance_after` integer, `document_type`, `document_id`, `user_id`, `user_name` | `type IN ('RECEIPT', 'DISPATCH', 'ADJUSTMENT', 'TRANSFER_OUT', 'TRANSFER_IN', 'RETURN')`; `quantity <> 0`; `balance_after >= 0`. Índice (`product_id`, `location_id`, `id`) para el kardex. **`core_app` solo INSERT y SELECT** (ADR-0009): la historia no se puede alterar |
| `receipts` + `receipt_lines` | Ingreso: `id`, `location_id`, `supplier_id`, `document_number` (factura o guía), `received_at`, `user_id`, `user_name`, `notes`. Línea: `receipt_id`, `product_id`, `presentation_id`, `quantity`, `factor` (congelado), `base_quantity` | `quantity >= 1`; `base_quantity = quantity × factor` (CHECK) |
| `transfers` + `transfer_lines` | `id`, `from_location_id`, `to_location_id`, `transferred_at`, `user_id`, `user_name`, `notes`. Línea: `transfer_id`, `product_id`, `base_quantity` | `from_location_id <> to_location_id`; `base_quantity >= 1` |
| `adjustments` + `adjustment_lines` | `id`, `location_id`, `reason`, `status`, `requested_by_id`, `requested_by_name`, `requested_at`, `decided_by_id`, `decided_by_name`, `decided_at`, `notes`. Línea: `adjustment_id`, `product_id`, `quantity` (con signo) | `reason IN ('LOSS', 'DAMAGE', 'COUNT', 'INITIAL_COUNT')`; `status IN ('PENDING', 'APPROVED', 'REJECTED')`; `quantity <> 0`. **Un solo inventario inicial aprobado por ubicación** (índice único parcial sobre `location_id` donde `reason = 'INITIAL_COUNT' AND status = 'APPROVED'`, regla 16) |

### Cómo cambia el stock (un solo camino)
Todo cambio pasa por **una única función del servicio de stock**, que en la misma transacción:
1. Bloquea las filas de `stock_balances` involucradas con `SELECT ... FOR UPDATE`, **siempre en orden** (`product_id`, `location_id`) (regla 11). Si la fila no existe, la crea con 0 y la bloquea.
2. Revisa la regla del caso (por ejemplo, que una transferencia no saque más que el **disponible** del origen).
3. Actualiza el saldo. Si quedara negativo, la base lo rechaza por los `CHECK`, aunque el código fallara.
4. Inserta el movimiento en el kardex con el saldo resultante.

Si PostgreSQL detecta un bloqueo mutuo (*deadlock*, error `40P01`), la operación se reintenta **una vez** (regla 11). Un test lanza operaciones simultáneas sobre el mismo producto y comprueba que el saldo final es exacto y nunca negativo.

### Operaciones
| Operación (UC) | Movimientos | Reglas |
| --- | --- | --- |
| **Ingreso** (UC-11) | `RECEIPT` +cantidad × factor por línea | Proveedor activo; factor congelado. La **asignación de faltantes** (RF-42) se conecta en la semana 6, cuando existan los pedidos: el servicio de stock ya deja el punto de enganche en la misma transacción |
| **Transferencia** (UC-12) | `TRANSFER_OUT` −n en el origen y `TRANSFER_IN` +n en el destino, en la misma transacción | **Inmediata** en el MVP; solo se transfiere lo **disponible** (lo reservado es de otros pedidos) |
| **Ajuste** (UC-13, UC-14) | `ADJUSTMENT` ±n por línea, **recién al aprobarse** | Cualquiera con `adjustment.request` propone con motivo; el dueño (`adjustment.approve`) aprueba o rechaza. Un ajuste negativo no puede dejar el físico por debajo de lo reservado (ver decisión 2) |
| **Inventario inicial** (UC-09) | Un ajuste `INITIAL_COUNT` aprobado de una vez: `ADJUSTMENT` +n por producto | Una sola vez por ubicación (índice único); se sube con una plantilla simple (SKU o código de barras, cantidad), con `dry_run` por defecto y todo o nada, como la importación del catálogo. Se rechaza (409) si la ubicación **ya tiene stock**: se contaría dos veces. No acepta el código de barras de una caja: la cantidad va en unidades base |
| **Despacho y devolución** | `DISPATCH` y `RETURN` | Llegan en la semana 7, con despachos |

### API del stock (`/api/core/v1/...`)
| Endpoint | Permiso |
| --- | --- |
| `GET /stock` (búsqueda por nombre, SKU o código; por ubicación): físico, reservado, disponible, equivalencias (ej. 3 cajas + 5 unidades) y marca de stock bajo (UC-10, RNF-06 < 1 s) | `stock.read` |
| `GET /kardex?product_id=&location_id=` (paginado, del más nuevo al más viejo) | `kardex.read` |
| `POST /receipts`, `GET /receipts` | `stock.receive` |
| `POST /transfers`, `GET /transfers` | `stock.transfer` |
| `POST /adjustments`, `GET /adjustments` | `adjustment.request` |
| `POST /adjustments/{id}/approve`, `POST /adjustments/{id}/reject` | `adjustment.approve` |
| `POST /locations/{id}/initial-inventory` (archivo `.xlsx`, `dry_run=true` por defecto) | `inventory.initial_load` |

### Límites entre módulos (DT-1, disparado al nacer stock)
`stock` es el segundo módulo de negocio de core: se enciende el disparador DT-1. El módulo `stock` usa el catálogo **solo por funciones públicas** (por ejemplo, obtener un producto y su presentación), nunca sus tablas ni su `repository`, y el catálogo no conoce al stock. Ver decisión 3.

### Decisiones de este diseño (aprobadas el 02/12)
| # | Decisión | Por qué |
| --- | --- | --- |
| 1 | Tipos de movimiento con códigos en inglés: `RECEIPT` (INGRESO), `DISPATCH` (SALIDA), `ADJUSTMENT` (AJUSTE), `TRANSFER_OUT`/`TRANSFER_IN`, `RETURN` (DEVOLUCION). La interfaz los muestra en español | Convención del código (CLAUDE.md), igual que `STORE`/`WAREHOUSE` |
| 2 | Si un ajuste negativo deja el físico **por debajo de lo reservado**, el ajuste se aprueba igual y **los pedidos se quedan con lo que alcance**: pierde su reserva primero **el pedido más nuevo** (al revés que la asignación FIFO de la regla 4, para que quien pidió antes conserve su lugar). Lo que falta vuelve a "por conseguir", y el vendedor decide con el cliente esperar o cerrar lo que falta (regla 17). Se implementa en la **semana 6**, con los pedidos; mientras tanto no hay reservas y el caso no ocurre | Regla de Jossan del 02/12: "se entrega lo que alcance o se rechaza el producto" |
| 3 | Los límites entre módulos se protegen **en el código** con *import-linter* en la CI (DT-1). Los esquemas por módulo en PostgreSQL quedan como opción más fuerte, para cuando un módulo se vaya a separar en un servicio | Cuesta minutos y detecta el error en el PR |
| 4 | **Sin outbox**: primero el core, y el aviso por WhatsApp después del MVP. El aviso **no es instantáneo**: es un **resumen 3 veces al día** (inicio del día, mediodía y tarde-noche) con los productos bajo su mínimo. Un resumen se arma **consultando el stock actual** a esa hora, así que no necesita eventos ni outbox | Aclaración de Jossan del 02/12; lo más simple que cumple |
| 5 | El inventario inicial usa una plantilla mínima propia por ubicación: SKU (o código de barras) y cantidad contada. Los datos reales los produce el conteo físico de la semana de carga (N-07); se prueba con datos ficticios | El conteo es otro momento y otra persona que la carga del catálogo (regla 16) |
| 6 | El saldo `stock_balances` es un **caché** del kardex: siempre se puede recalcular sumando los movimientos. Un test lo comprueba | Encabezado de docs/03: "el stock se calcula a partir de los movimientos" |

### Riesgo anotado para la semana 7
La regla 14 dice que un despacho registrado tarde (contingencia en papel) "se registra igual" aunque el stock no alcance. Con `physical >= 0` en la base, eso no es posible tal cual: se resolverá al diseñar despachos (por ejemplo, registrando primero el ajuste que corrige el error del papel). Queda anotado para no descubrirlo tarde.

## Equivalencias con docs/03
| docs/03 | Tabla |
| --- | --- |
| categoria / marca | `categories` / `brands` |
| producto | `products` |
| presentacion | `presentations` |
| precio_escala | `price_tiers` |
| ubicacion (TIENDA, ALMACEN) | `locations` (STORE, WAREHOUSE) |
| stock.stock_minimo | `minimum_stock` |
| cliente / proveedor | `customers` / `suppliers` |
| auditoria | `audit_log` |
| stock (saldo) | `stock_balances` |
| movimiento_stock (kardex) | `stock_movements` |
| ingreso / transferencia / ajuste (+ detalle) | `receipts` / `transfers` / `adjustments` (+ `_lines`) |
