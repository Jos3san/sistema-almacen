# Modelo físico de la base de datos (D4)

Parte D4 del diseño (docs/06): tablas reales, claves, restricciones e índices de cada módulo. Se diseña **justo antes** de construir cada capa (ADR-0002). docs/03 dice *qué* se guarda y qué reglas se cumplen; este documento dice *cómo* queda en PostgreSQL.

| Módulo | Base | Estado |
| --- | --- | --- |
| auth: usuarios, perfiles, permisos y sesiones | `auth_db` | Hecho (22/11): ver docs/codigo/auth.md |
| catálogo: productos, presentaciones, precios, ubicaciones, clientes, proveedores, auditoría | `core_db` | Hecho (25/11 – 01/12) |
| stock y kardex: saldos, movimientos, ingresos, transferencias, ajustes, inventario inicial | `core_db` | Hecho (02/12 – 03/12) |
| **pedidos y pagos** | `core_db` | **Diseño del 07/12**; API y nota de venta construidas el 07/12 |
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
| Un producto o una ubicación **con stock no se puede desactivar** (422): sus unidades dejarían de verse en las pantallas | Servicio. Pregunta al stock por `catalog/hooks.py`, conectado en `main.py` (dependencia invertida) |
| El **costo** solo se ve y se cambia con `cost.view` (regla 15, RNF-14). Sin ese permiso, la API no lo devuelve; enviarlo da 403 | API |
| Cambios de precio y de costo, y altas o bajas de productos, quedan en `audit_log` con quién, cuándo, antes y después (RF-23) | Servicio, en la misma transacción |
| `user_id` y `user_name` de la auditoría salen del token: core no consulta a auth (docs/06 D1.3) | Servicio |

### API del catálogo (`/api/core/v1/...`)
| Endpoint | Permiso |
| --- | --- |
| `GET /categories`, `GET /brands`, `GET /locations` | Sesión iniciada (lecturas de apoyo, docs/06 D2) |
| `POST`, `PATCH` de categorías y marcas | `catalog.manage` |
| `POST`, `PATCH /locations` | `location.manage` |
| `GET /products` (búsqueda por nombre **sin importar mayúsculas ni tildes**, SKU o código de barras exactos; filtros por categoría y activo; paginado) y `GET /products/{id}` (con presentaciones y precios) | `stock.read` |
| `GET /products/{id}/minimum-stock` (mínimos por ubicación; las que no tienen no aparecen) | `stock.read` |
| `POST /products`, `PATCH /products/{id}`, presentaciones, stock mínimo | `catalog.manage` (y `cost.view` si incluye el costo) |
| `PUT /presentations/{id}/price-tiers` (reemplaza las escalas de una presentación) | `price.edit` |
| `POST /catalog/import` con la plantilla (`dry_run=true` solo valida y devuelve el reporte de errores por fila) | `catalog.import` |
| `GET`, `POST`, `PATCH /customers` | `customer.manage` |
| `GET /suppliers` | `supplier.manage` o `stock.receive` |
| `GET /suppliers/{id}`, `POST`, `PATCH /suppliers` | `supplier.manage` |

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

**Columna nueva (24/12):** `receipts`, `transfers` y `adjustments` tienen `idempotency_key` uuid, única. Un doble toque o un reintento con mala señal devuelve el documento ya guardado (200) y no mueve el stock otra vez. Está vacía en los documentos anteriores y en el inventario inicial, que ya solo se carga una vez.

**Tabla nueva (24/12):** `box_openings` guarda los avisos de cajón abierto (RF-49): `id`, `presentation_id` → presentations, `location_id` → locations, `quantity` (> 0, en cajones), `idempotency_key` uuid única, `opened_at`, `user_id/name`. Solo se agregan filas (`REVOKE UPDATE, DELETE`). **No genera movimiento de stock**: un cajón de 12 docenas y 12 docenas sueltas son las mismas unidades.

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
| `GET /stock` (búsqueda por nombre, SKU o código; por ubicación): físico, reservado, disponible, las presentaciones para mostrarlo en cajones y docenas, y marca de stock bajo (UC-10, RNF-06 < 1 s) | `stock.read` |
| `GET /kardex?product_id=&location_id=` (paginado, del más nuevo al más viejo) | `kardex.read` |
| `POST /receipts` (con `Idempotency-Key`), `GET /receipts` | `stock.receive` |
| `POST /transfers` (con `Idempotency-Key`), `GET /transfers` | `stock.transfer` |
| `POST /adjustments` (con `Idempotency-Key`), `GET /adjustments` | `adjustment.request` |
| `POST /adjustments/{id}/approve`, `POST /adjustments/{id}/reject` | `adjustment.approve` |
| `POST /box-openings` (con `Idempotency-Key`): avisar que se abrió un cajón | `stock.read` |
| `GET /box-openings` (`?today=true`: solo hoy, en Lima) | `kardex.read` |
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

## Pedidos y pagos (semana 6)

**Diseño aprobado el 07/12** (falta confirmar H-9 con el dueño). Aplica las reglas 2–6, 9–12 y 17–19 de docs/03. Los despachos (reglas 7, 8 y 14) llegan en la semana 7; aquí solo se deja el lugar para ellos (`dispatched_quantity`).

```mermaid
erDiagram
  orders ||--|{ order_lines : contiene
  orders ||--o{ payments : "se paga con"
  customers ||--o{ orders : pide
  order_lines }o--|| presentations : "precio y factor congelados"
  order_lines }o--o{ stock_balances : "reserva en"
```

### Tablas
| Tabla | Columnas | Restricciones e índices |
| --- | --- | --- |
| `orders` | `id`, `number` integer, `idempotency_key` uuid, `customer_id` → customers, `location_id` → locations (desde dónde se despacha), `delivery_mode` varchar(10), `status` varchar(20), `notes`, `seller_id`, `seller_name`, `created_at`, `updated_at` | Único `number`; único `idempotency_key`; `delivery_mode IN ('PICKUP', 'OWN_DELIVERY', 'AGENCY')`; `status IN ('PENDING', 'PREPARING', 'PARTIALLY_DISPATCHED', 'DISPATCHED', 'ON_THE_WAY', 'DELIVERED', 'CANCELLED')`. Índices en (`status`, `id`), `customer_id` y `seller_id`. El estado **se recalcula** en cada operación (docs/03, "Estados del pedido"); en la semana 6 solo aparecen `PENDING` y `CANCELLED` |
| `order_lines` | `id`, `order_id` → orders, `product_id`, `location_id` (copia del pedido), `presentation_id`, `quantity` (en la presentación), `factor` y `unit_price` (congelados), `price_tiers` JSONB (la escala con que se tarificó, congelada; desde el 08/12), `base_quantity`, `reserved_quantity`, `dispatched_quantity`, `cancelled_quantity` | `quantity >= 1`; `factor >= 1`; `unit_price > 0`; `base_quantity = quantity × factor`; todas las cantidades `>= 0`; **`reserved + dispatched + cancelled <= base_quantity`** (invariante de docs/03). Índice parcial para la asignación de faltantes: (`product_id`, `location_id`, `order_id`) **solo de las líneas con algo por conseguir** |
| `payments` | `id`, `order_id` → orders, `paid_at`, `amount` NUMERIC(12,2), `method` varchar(15), `notes`, `user_id`, `user_name` | `amount <> 0`; `method IN ('CASH', 'YAPE', 'TRANSFER')`. **`core_app` solo INSERT y SELECT**, como el kardex: un pago no se edita ni se borra (ver decisión 5) |
| `document_counters` | `document_type` varchar(20) PK, `last_number` integer | `last_number >= 0`. Una fila por tipo (`ORDER`; `DISPATCH` en la semana 7) |

Lo por conseguir de una línea **no se guarda**: se calcula (`base − reserved − dispatched − cancelled`), igual que el disponible del stock.

### Cómo se reserva (sin romper el orden de bloqueo)
La reserva vive en dos lugares que siempre deben coincidir: `stock_balances.reserved` y la suma de `order_lines.reserved_quantity` de ese producto y ubicación. Un test lo comprueba, como "saldo = suma del kardex".

| Momento | Qué pasa, en una transacción |
| --- | --- |
| **Crear pedido** (UC-16) | 1) Si la `Idempotency-Key` ya existe, devuelve ese pedido (200). 2) Bloquea los saldos de sus productos en orden (regla 11). 3) Cada línea reserva `min(lo pedido, disponible)`; el resto queda por conseguir. 4) Toma el número de `document_counters` (regla 12). 5) Congela precio y factor, guarda y audita. Si dos reintentos llegan a la vez, el `UNIQUE` deja pasar uno y el otro recibe el pedido ya creado |
| **Entra stock** (RF-42, regla 4) | Ingreso, transferencia (destino) y ajuste positivo: con los saldos ya bloqueados por `apply_movements`, se bloquean las líneas por conseguir de ese producto y ubicación **del pedido más antiguo al más nuevo** y se les reserva lo que alcance. La devolución se conecta en la semana 7 |
| **Ajuste negativo por debajo de lo reservado** (decisión 2 del stock) | El ajuste se aprueba y se libera reserva **del pedido más nuevo al más antiguo** hasta que alcance; eso vuelve a "por conseguir" |
| **Modificar, cerrar faltantes, anular** | Se leen los productos del pedido, se bloquean **primero sus saldos** y **después** el pedido y sus líneas. Si mientras tanto el pedido cambió de productos, se responde 409 y el vendedor reintenta |

Orden único de bloqueo en todo core: **saldos → contador → pedido → líneas** (del más antiguo al más nuevo). Si aun así hay un *deadlock*, se reintenta una vez (como en el stock).

### Operaciones
| Operación (UC) | Reglas |
| --- | --- |
| **Crear** (UC-16) | Cliente activo; ubicación activa; producto y presentación activos con precio desde 1 (si no, 422). Precio = escala con mayor `min_quantity ≤ quantity` (regla 6). Una presentación no se repite en el mismo pedido |
| **Modificar** (UC-17) | Agregar una línea o cambiar la cantidad de una línea, mientras el pedido no esté entregado ni anulado. Subir: reserva lo disponible y el resto queda por conseguir. Bajar: primero sale de lo por conseguir y después se libera reserva; nunca por debajo de lo despachado. Ver decisión 2 sobre el precio |
| **Cerrar faltantes** (UC-17, RF-43, regla 17) | De una línea o de todas: lo por conseguir pasa a `cancelled_quantity`. Si lo que se lleva no completa la presentación de la línea, se aplica la **caja abierta** (decisión 2) |
| **Anular** (UC-18, regla 9) | Solo si no se despachó nada (después de un despacho se cierra lo que falta, no se anula). Libera la reserva y lo por conseguir pasa a anulado. El número no se reutiliza |
| **Pagos** (UC-20, regla 10) | Estado de pago calculado: `PENDING` (sin pagos), `PARTIAL` (adelanto) o `PAID`; si lo pagado supera el total, se muestra el **saldo a favor** del cliente |
| **Por conseguir** (UC-30, RF-41) | Suma por producto y ubicación de lo por conseguir de los pedidos abiertos, con cuántos pedidos esperan y desde cuándo |
| **Nota de venta** (UC-19, regla 19) | PDF A4 generado al pedirlo con las cantidades vigentes: lo cerrado o anulado ya no se cobra. Los datos del negocio (nombre, RUC, logo) salen de la configuración (`.env` y un archivo montado), **nunca del repo** |

Total estimado del pedido = suma por línea de `unit_price × (base_quantity − cancelled_quantity) / factor`, redondeado a 2 decimales (reglas 6 y 18).

### API de pedidos (`/api/core/v1/...`)
| Endpoint | Permiso |
| --- | --- |
| `POST /orders` (encabezado `Idempotency-Key` obligatorio) | `order.create` |
| `GET /orders` (filtros: estado, vendedor, cliente, número, atrasados; paginado) y `GET /orders/{id}` | `order.read` |
| `POST /orders/{id}/lines`, `PATCH /orders/{id}/lines/{line_id}` | `order.update` |
| `POST /orders/{id}/close-shortages` (una línea o todas) | `order.close_shortage` |
| `POST /orders/{id}/cancel` | `order.cancel` |
| `GET /orders/{id}/sale-note.pdf` | `order.read` |
| `POST /orders/{id}/payments`, `GET /orders/{id}/payments` | `payment.register`; un monto negativo exige además `payment.correct` (solo el dueño). El alcance del repartidor llega con despachos, semana 7 |
| `GET /shortages?location_id=` | `report.view` |

### Límites entre módulos
Nace `core.orders`. Pedidos usa el catálogo por `catalog/public.py` y el stock por un `stock/public.py` nuevo; ni el catálogo ni el stock importan pedidos (import-linter). Pero el stock **sí necesita** avisar a pedidos (entra stock → asignar faltantes; ajuste negativo → liberar reservas). Se resuelve **invirtiendo la dependencia**: el stock define qué necesita (una interfaz con dos funciones) y pedidos la cumple; `main.py` las conecta al arrancar. Así el stock sigue sin conocer a pedidos y se podrían separar.

### Decisiones de este diseño (aprobadas el 07/12)
| # | Decisión | Por qué |
| --- | --- | --- |
| 1 | **Una nota de venta por pedido, con el número del pedido** (un solo contador; aprobado) | La nota es el pedido impreso; dos números para lo mismo confunden al cliente y al vendedor. La regla 19 ya dice que se reimprime con las cantidades vigentes |
| 2 | **Se cobra según lo que el cliente realmente se lleva.** Al crear, agregar o cambiar la cantidad de una línea se toma la escala vigente. **Caja abierta**: si lo que se lleva no completa la presentación de la línea (pidió 1 cajón de 4 docenas y solo hay 2 docenas), las presentaciones completas conservan su precio y el resto se expresa **de la presentación más grande a la más chica** que se venden (cajón → docena → unidad), cada una con su precio: 2 docenas a precio de docena. Así también, 12 lápices sueltos se cobran como **1 docena** si la docena sale más barata que 12 unidades. Si un resto no completa ni la presentación vendible más chica (hay productos que no se venden por unidad), no se vende suelto: queda por conseguir o se cierra | Respuestas de Jossan del 07/12: "una vez que un cajón se abre, cambia a su versión menor" y "conviene venderle la docena completa en lugar de unidades". Las escalas están pensadas para mayoristas y suelen ir por docena o caja. Falta confirmar H-9 (misma presentación que baja de escala): la propuesta es recalcular, por el mismo principio |
| 3 | Estados y códigos en inglés (`PENDING`, `PICKUP`, `CASH`...); la interfaz en español | Convención del código, como en el stock |
| 4 | La `Idempotency-Key` es un UUID que genera el frontend por pedido. Si la usa otro usuario, 409 | Evita duplicados con mala señal (UC-16 4b) sin mostrar pedidos ajenos por accidente |
| 5 | **Pagos solo se agregan**. Un error o una devolución de dinero se registra como **pago negativo** con nota, con el permiso nuevo `payment.correct` (solo el perfil Dueño). Nada se borra (aprobado) | Igual que el kardex: el dinero necesita historia completa |
| 6 | La nota de venta se genera con una librería de PDF en Python puro, sin dependencias del sistema operativo | La imagen Docker sigue pequeña y Trivy revisa menos paquetes |

### Preguntas para el dueño
- H-9: si al cerrar faltantes la cantidad baja de la escala **en la misma presentación** (pidió 24 lápices a precio de 24 y se lleva 10), ¿se cobra con la escala de 10? (propuesta: sí, como la caja abierta)
- ¿Qué datos lleva la nota de venta además de logo, RUC, cliente y productos? (dirección, teléfono, cuenta para Yape)
- Saldo a favor (decisión 5): ¿se devuelve el dinero o queda como crédito?

## Despachos (semana 7)

**Diseño aprobado el 23/12.** Aplica las reglas 4, 7, 8, 11, 12, 17 y 18 de docs/03. El registro de despachos hechos en papel (regla 14, HU-30) no está incluido: se propuso dejarlo para después de salir a producción.

### Tablas
| Tabla | Columnas | Restricciones e índices |
| --- | --- | --- |
| `dispatches` | `id`, `number`, `idempotency_key` uuid, `order_id` → orders, `location_id` → locations, `status`, `prepared_by_id/name`, `courier_id/name`, `receipt_type`, `receipt_number`, `created_at`, `on_the_way_at`, `delivered_at` | Únicos `number` e `idempotency_key`; `status IN ('DISPATCHED', 'ON_THE_WAY', 'DELIVERED')`; `receipt_type IN ('BOLETA', 'FACTURA')`; comprobante completo o vacío; **sin repartidor solo si ya está entregado** (recojo en tienda); `delivered_at` solo en los entregados |
| `dispatch_lines` | `id`, `dispatch_id`, `order_line_id`, `product_id`, `quantity`, `rejected_quantity` (unidad base) | `quantity >= 1`; `rejected_quantity` entre 0 y `quantity`; una línea de pedido una vez por despacho |
| `order_lines` (columna nueva) | `rejected_quantity` | Entre 0 y `cancelled_quantity`: es la parte de lo anulado que devolvió el cliente |
| `orders` (columna nueva) | `delivery_date` date | Opcional (RF-44): vacía significa "lo antes posible". No puede ser un día pasado, en hora de Lima |
| `payments` (columna nueva) | `idempotency_key` uuid | Único; vacío solo en pagos anteriores (DT-9) |

### Operaciones
| Operación (UC) | Reglas |
| --- | --- |
| **Bandeja** (UC-21) | Pedidos con algo reservado, **del más urgente al menos urgente**, sin precios. Un pedido sin fecha cuenta como del día en que se creó: nunca queda detrás de los prometidos para después. "En preparación" solo mientras no se despachó nada |
| **Despachar** (UC-22) | Todo lo reservado o las cantidades indicadas, siempre en **presentaciones completas**. El stock baja en ese momento (`DISPATCH`). Recojo: queda entregado al instante. Reparto y agencia: exigen repartidor |
| **Despachar y cerrar el resto** | Primero se cierra lo que falta (abriendo la caja si hace falta) y después sale todo lo reservado, en una transacción. Exige además `order.close_shortage` |
| **Comprobante y repartidor** | El comprobante se completa cuando sea; el repartidor se cambia solo antes de salir |
| **En camino, entregado** (UC-24, UC-25) | En ese orden. Lo rechazado vuelve al stock (`RETURN`), llena los faltantes más antiguos y sale de la cuenta |

### API de despachos (`/api/core/v1/...`)
| Endpoint | Permiso |
| --- | --- |
| `GET /ready-orders`, `GET /ready-orders/{order_id}`, `POST /orders/{id}/prepare` | `dispatch.prepare` |
| `PATCH /orders/{id}` (fecha de entrega, solo con el pedido abierto) | `order.update` |
| `GET /orders-summary` (cifras del inicio, RF-47) | `order.read`; los montos exigen además `report.view` |
| `GET /low-stock` (bajo el mínimo, por ubicación, RF-24) | `report.view` |
| `POST /orders/{id}/dispatches` (con `Idempotency-Key`), `PATCH /dispatches/{id}` | `dispatch.create` |
| `GET /dispatches` (filtros: estado, pedido, `pending`, `mine`), `GET /dispatches/{id}` | `dispatch.prepare` (todos) o `dispatch.deliver` (solo los asignados) |
| `POST /dispatches/{id}/on-the-way`, `POST /dispatches/{id}/deliver` | `dispatch.deliver`; sin `dispatch.prepare`, solo los asignados |

### Decisiones de este diseño
| # | Decisión | Por qué |
| --- | --- | --- |
| 1 | **El rechazo mantiene el precio pactado** (Jossan, 23/12): 2 docenas, se queda con 1, paga 1 al mismo precio. No se pasa a otra escala. Si devuelve parte de una docena, se cobra en proporción (confirmar con el dueño) | "El precio se mantiene, ya que es el mismo precio e ítem" |
| 2 | **Agencia también exige repartidor** (Jossan, 23/12) | Alguien lleva el pedido hasta la agencia |
| 3 | Solo salen presentaciones completas. Media caja no sale: se cierra el resto y se abre en docenas, o se espera | Si saliera media caja, ya no se podría cobrar como docenas (caja abierta) |
| 4 | `Idempotency-Key` en despachos y en pagos | Un doble toque o la mala señal no descuentan ni cobran dos veces |
| 5 | Un pedido rechazado por completo termina `DELIVERED` con total 0; lo pagado queda a favor del cliente | `CANCELLED` es solo para lo que nunca salió |
| 6 | Cuando algo de una línea ya salió, cambiar su cantidad usa la escala **del pedido**, no la de hoy | Lo que ya se entregó no cambia de precio |
| 7 | El contador `DISPATCH` se bloquea **al final** (saldos → pedido → líneas → despacho → contador) | Solo lo usan los despachos y después no se bloquea nada que otro espere: no forma ciclos |

### Límites entre módulos
`core.dispatch` usa pedidos por `orders/public.py` y el stock por `stock/public.py`. Pedidos necesita saber el estado de sus despachos: declara la interfaz en `orders/hooks.py` y `main.py` la conecta (dependencia invertida, igual que stock ↔ pedidos).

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
| pedido / pedido_detalle | `orders` / `order_lines` |
| modalidad_entrega (RECOJO, REPARTO, AGENCIA) | `delivery_mode` (PICKUP, OWN_DELIVERY, AGENCY) |
| estado_pago (PENDIENTE, ADELANTO, PAGADO) | calculado: PENDING, PARTIAL, PAID |
| pago (EFECTIVO, YAPE, TRANSFERENCIA) | `payments` (CASH, YAPE, TRANSFER) |
| contador de numeración (regla 12) | `document_counters` |
| ingreso / transferencia / ajuste (+ detalle) | `receipts` / `transfers` / `adjustments` (+ `_lines`) |
