# Guía del código: servicio `core`

Explicación en español de cada archivo y función de `services/core`. Se actualiza **en el mismo Pull Request** que cambia el código (convención en CLAUDE.md). En el código, los comentarios y *docstrings* van en inglés.

Última actualización: 08/12/2026 · Semana 6 (pedidos: reservas, faltantes, caja abierta, pagos y nota de venta; arreglos de la revisión del 08/12).

## Qué es `core`
El servicio principal del sistema: catálogo, stock, pedidos y despachos (docs/06 D1.2, ADR-0003). Hoy tiene el catálogo (semana 4) y el stock (semana 5); pedidos y despachos llegan en las semanas 6 y 7.

## Estructura
```
services/core/
├── pyproject.toml      ficha del proyecto: nombre, versión de Python, dependencias
├── uv.lock             versiones exactas de todas las librerías (build reproducible)
├── .python-version     fija Python 3.13 para esta carpeta
├── README.md           descripción corta y enlace a esta guía
├── Dockerfile          receta de la imagen Docker (se construye desde la raíz del repo)
├── alembic.ini         configuración de Alembic (sin la URL de la base)
├── migrations/         migraciones de la base de datos
│   ├── env.py          cómo se conectan y corren las migraciones
│   ├── script.py.mako  plantilla de cada migración nueva
│   └── versions/       una migración por archivo, ordenadas por fecha
├── src/
│   └── core/           el paquete de Python "core" (el código de la aplicación)
│       ├── __init__.py marca la carpeta como paquete
│       ├── clock.py    qué día es "hoy" en Lima, sin importar la hora del servidor
│       ├── config.py   lee la configuración de las variables de entorno
│       ├── db.py       conexión a PostgreSQL, Base de las tablas, sesión por petición y reintento ante deadlock
│       ├── numbering.py  numeración sin saltos (tabla contador, regla 12)
│       ├── errors.py   errores del dominio (404, 409, 422)
│       ├── excel.py    lectura de archivos Excel, compartida por catálogo y stock
│       ├── audit/      registro de auditoría (solo inserciones)
│       ├── catalog/    catálogo: models, schemas, repository, service, api y public (fachada)
│       ├── stock/      stock: saldos, kardex, ingresos, transferencias, ajustes y public (fachada)
│       ├── orders/     pedidos: reservas, faltantes, caja abierta, pagos y por conseguir
│       ├── logging_config.py  logs en JSON por la salida estándar
│       ├── security.py  validador de tokens y guardia de endpoints (usa libs/security)
│       ├── openapi.py  imprime la descripción de la API para los tipos del frontend (DT-7)
│       └── main.py     crea la aplicación FastAPI y sus rutas
└── tests/
    ├── test_health.py        pruebas de /health
    ├── test_health_ready.py  pruebas de /health/ready contra un PostgreSQL real
    ├── conftest.py           fixtures compartidas: un PostgreSQL migrado para toda la sesión, cliente como core_app, tokens de prueba
    ├── test_logging.py       pruebas de los logs: JSON, request id y datos sensibles
    ├── test_catalog.py       pruebas del catálogo contra PostgreSQL real (42: clientes, proveedores, importación y búsquedas)
    ├── test_stock.py         pruebas del stock (12), incluida la de concurrencia
    ├── test_initial_inventory.py  pruebas del inventario inicial (10) con la plantilla real
    ├── test_orders.py        pruebas de pedidos (27), incluidas la de concurrencia y la nota de venta
    ├── test_dispatch.py      pruebas de despachos (28), incluidas las de concurrencia
    ├── test_home.py          fecha de entrega, resumen del inicio y stock bajo (13)
    ├── test_me.py            pruebas de GET /v1/me con tokens reales (T-11)
    └── test_migrations.py    pruebas de los usuarios de la base y de las migraciones
```
Carpetas que se generan solas y **no** se suben a Git: `.venv/` (librerías instaladas), `__pycache__/` (caché de Python), `.pytest_cache/` (caché de pytest).

¿Por qué `src/core/` y no un `main.py` suelto? Con la carpeta `src/`, los tests importan el código **instalado** como paquete (`from core.main import app`), igual que en producción. Evita que un test funcione "por casualidad" solo porque el archivo estaba en la misma carpeta.

## `pyproject.toml`
| Sección | Qué dice |
| --- | --- |
| `[project]` | Nombre `core`, versión `0.1.0`, requiere Python ≥ 3.13 |
| `dependencies` | Lo que necesita **en producción**: `fastapi`, el servidor `uvicorn[standard]`, `sqlalchemy` (hablar con la base desde Python), `psycopg[binary]` (el *driver* que conecta con PostgreSQL), `pydantic-settings` (leer la configuración) y `alembic` (migraciones; va en producción porque el contenedor `migrate` usa la misma imagen) |
| `[dependency-groups] dev` | Lo que solo se usa **al desarrollar**: `fastapi[standard]` (comando `fastapi dev` y cliente de tests), `pytest`, `ruff` y `testcontainers[postgres]` (PostgreSQL desechable para los tests). La imagen de producción no los instala |
| `[build-system]` | Cómo uv empaqueta el código como paquete instalable (`uv_build`) |
| `[tool.ruff]` | Ruff revisa pensando en Python 3.13, con líneas de hasta 100 caracteres |
| `[tool.ruff.lint.per-file-ignores]` | En `migrations/versions/` se permite F401: la plantilla de Alembic siempre importa `op` y `sa`, aunque una migración no los use. En `tests/` se permiten `assert` (S101) y claves de prueba (S105, S106) |
| `[tool.ruff.lint.mccabe] max-complexity = 10` | Una función con más de 10 caminos posibles (if, for, try…) es un error: hay que partirla (docs/06 D1.11) |
| `[tool.ruff.lint] select` | Familias de reglas activas: **E** estilo, **F** errores reales (imports sin usar, variables no definidas), **I** orden de imports, **B** errores típicos, **UP** sintaxis moderna, **S** seguridad (Bandit) y **C90** complejidad |

## `src/core/main.py`
| Elemento | Qué es | Para qué |
| --- | --- | --- |
| `app = FastAPI(title="core")` | La aplicación | Objeto central al que se le agregan todas las rutas. El título aparece en `/docs` |
| `health()` | Endpoint `GET /health` | Responde `{"status": "ok"}` con código 200 si el proceso está vivo. **No** revisa la base de datos |
| `health_ready()` | Endpoint `GET /health/ready` | Hace `SELECT 1` en la base. 200 `{"status": "ok"}` si responde; si no, **503** `{"status": "unavailable"}` sin detalles internos (OWASP A10, docs/06 D1.10), y la causa va al log. Lo usan el healthcheck de Compose y el monitor externo |
| `engine: Annotated[Engine, Depends(get_engine)]` | Inyección de dependencias | FastAPI llama a `get_engine()` y le pasa el resultado al endpoint. En los tests se reemplaza por otra base (`app.dependency_overrides`) sin tocar el código |

¿Por qué dos *health*? `/health` dice "el proceso vive"; `/health/ready` dice "puedo trabajar". Si la base se cae, core sigue vivo pero no listo: así el monitor distingue "reiniciar core" de "revisar la base".

La *docstring* de cada endpoint (el texto entre `"""` debajo del `def`) aparece como descripción en la documentación automática `/docs`.

## Logs (`src/core/logging_config.py` y middleware de `main.py`)
Cada log es **una línea de JSON** por la salida estándar; Docker la recoge (docs/06 D1.7). Se ven con `docker compose -f infra/compose.yaml logs core`.

| Elemento | Qué es | Para qué |
| --- | --- | --- |
| `request_id_var` | `ContextVar`: variable propia de cada petición | Guarda el id de la petición actual. Dos peticiones simultáneas no se mezclan |
| `JsonFormatter` | Formateador de logging | Arma la línea: `timestamp`, `level`, `logger`, `message`, `request_id`, los campos extra y la excepción si la hay |
| `configure_logging()` | Configuración única | Envía todo, también lo de Uvicorn, a la salida estándar como JSON. Silencia el log de accesos de Uvicorn, porque el middleware lo reemplaza |
| `log_requests()` | Middleware: envuelve **todas** las peticiones | Toma `X-Request-ID` del gateway (o crea uno si no hay gateway) y, al terminar, registra método, ruta, estado, duración e IP. `finally` asegura el registro aunque el endpoint falle |
| `is_quiet` | Regla del middleware | Los `/health` exitosos van a DEBUG (no se muestran): corren cada 10 s y taparían lo demás. Si fallan, sí se ven |
| `hide_parameters=True` (en `db.py`) | Opción de SQLAlchemy | Los valores de las consultas no aparecen en los mensajes de error |

**Nunca se registran** tokens, cookies, el cuerpo de la petición ni los parámetros de la URL (pueden traer datos personales, como `?dni=...`). Lo comprueban los tests.

Para investigar un error: el navegador (F12 → Network) da el `X-Request-Id`, y con ese valor se filtran todas las líneas de esa petición en los logs.

## Catálogo (`src/core/catalog/`, semana 4)
Primer módulo con lógica de negocio. Diseño completo (tablas, reglas, API y permisos) en **docs/09-modelo-fisico.md**. Sigue las capas de docs/06 D1.11:

| Archivo | Capa | Qué hace |
| --- | --- | --- |
| `models.py` | Tablas | `Category`, `Brand`, `Location`, `Product`, `Presentation`, `PriceTier`, `MinimumStock` (SQLAlchemy) |
| `schemas.py` | Entrada y salida | Pydantic. Los cuerpos de petición (`_In`) **rechazan campos desconocidos**: enviar `factor` al editar una presentación da 422 en vez de ignorarse en silencio (evita la *asignación masiva*) |
| `repository.py` | Consultas | Búsquedas, "¿ya existe este nombre/SKU/código?", carga de presentaciones y precios en 2 consultas (no una por producto) |
| `service.py` | Reglas | Presentación base automática; factor inmutable; códigos de barras únicos entre productos **y** presentaciones; la presentación base no se desactiva; cada cambio + su auditoría en **una** transacción |
| `api.py` | HTTP | Endpoints y permisos. El costo solo sale en la respuesta con `cost.view`, y enviarlo sin ese permiso da 403 |

**Clientes y proveedores** (HU-12, HU-13), en el mismo módulo y con el mismo patrón:

| Pieza | Clientes | Proveedores |
| --- | --- | --- |
| Tabla | `customers`: documento **opcional** (cliente genérico, confirmado el 25/11); tipo y número van juntos; DNI de 8 dígitos y RUC de 11; documento único | `suppliers`: RUC de 11 dígitos, único y **no se puede cambiar** después |
| Validación amable | `@model_validator` en `CustomerCreate` y `CustomerUpdate`: revisa varios campos a la vez y da mensajes claros (*"A DNI has exactly 8 digits"*). En el update solo revisa el documento si se envió (`model_fields_set`) | El RUC se valida con un patrón; enviar `ruc` al editar da 422 |
| Búsqueda | Nombre (contiene, **sin importar tildes**) o número de documento (exacto), paginada | Razón social (contiene, sin importar tildes) o RUC (exacto), paginada |
| Abrir una ficha (23/12) | `GET /v1/customers/{id}`, aunque esté inactivo; 404 si no existe | `GET /v1/suppliers/{id}`, solo con `supplier.manage` |
| Permisos | `customer.manage` (Dueño y Vendedor) | Crear y editar: `supplier.manage`. Listar: `supplier.manage` **o** `stock.receive` (para registrar un ingreso, docs/06 D2) |
| Auditoría | Alta y cambios, con el antes y el después | Igual |

La base repite las reglas como `CHECK`/`UNIQUE` (ADR-0010): si el código fallara, los datos igual quedan válidos.

**Búsquedas sin tildes** (08/12): en el celular casi nadie escribe tildes, y "lapiz" no encontraba "Lápiz". `repository.py` compara el nombre "doblado": `_folded(columna)` = `lower(translate(columna, 'ÁÉÍÓÚÜÑáéíóúüñ', 'AEIOUUNaeiouun'))` en PostgreSQL, y `_contains(texto)` hace lo mismo con lo que se escribió en Python. `translate()` viene con PostgreSQL: no hace falta la extensión `unaccent` (que exige permisos extra). Con unos cientos de productos no hace falta un índice para esto; si el catálogo creciera mucho, se agregaría un índice sobre esa expresión. Aplica a productos (y por eso a `GET /v1/stock`), clientes y proveedores. El SKU y el código de barras siguen siendo exactos. `%`, `_` y `\` se buscan tal cual (se "escapan"): "50%" no encuentra todo.

**Cantidades absurdas** (08/12): `catalog.public.base_units(cantidad, factor)` calcula las unidades base y rechaza con 422 más de `MAX_LINE_UNITS` (10 millones) por línea. Sin esto, un error de tipeo (101 de una presentación de factor 100.000) desbordaba la columna `INTEGER` y daba un error 500. Lo usan los ingresos y las líneas de pedido.

**Importación desde Excel** (HU-10): el dueño sube la plantilla de `docs/plantillas` y se cargan ubicaciones, productos, presentaciones, precios y stock mínimo de una vez.

| Archivo | Qué hace |
| --- | --- |
| `core/excel.py` | Lo **genérico**, que también usa el inventario inicial: recibe el archivo (`.xlsx` de hasta 10 MB), revisa hojas y encabezados, lee textos y enteros y **junta todos los errores** con hoja y fila, en español, para corregir el archivo de una vez. Detecta las filas de ejemplo. Usa `defusedxml`: un archivo manipulado no puede agotar la memoria con trucos de XML |
| `importer.py` | Lo **propio de esta plantilla**: qué columnas tiene cada hoja y cómo se convierte cada fila (montos con 2 decimales, TIENDA/ALMACEN, SI/NO) |
| `import_service.py` | **Aplica** lo leído en **una sola transacción**: crea o actualiza por SKU (decisión del 01/12), crea las categorías y marcas que falten, reemplaza los precios de cada presentación, exige un precio desde 1, y no deja cambiar la unidad base ni el factor. **Todo o nada**: si hay un solo error, se deshace todo. Con `dry_run` revisa todo, incluidas las reglas de la base, y deshace al final |
| `api.py` → `POST /v1/catalog/import` | Permiso `catalog.import`. Solo `.xlsx` de hasta 10 MB. **Por defecto solo revisa** (`dry_run=true`): para guardar hay que pedirlo con `dry_run=false`. Responde 200 con lo creado y actualizado, o 422 con la lista de problemas |

Los tests usan **la plantilla real del repositorio**: si la plantilla y el importador dejan de coincidir, la CI lo detecta.

**Errores del dominio** (`errors.py`): el servicio lanza `NotFoundError` (404), `ConflictError` (409, p. ej. SKU repetido) o `BusinessRuleError` (422, p. ej. desactivar la presentación base), y `main.py` los convierte en respuestas HTTP. Así el servicio no sabe nada de HTTP y se puede probar solo.

**Auditoría** (`audit/`): `audit.record(...)` agrega una entrada en la transacción de quien llama: si el cambio se deshace, la entrada también. Quién la hizo sale del token (core no le pregunta a auth). La migración le quita a `core_app` UPDATE, DELETE y TRUNCATE sobre `audit_log`: aunque el código tuviera un error, la auditoría no se puede alterar (lo prueba un test).

**Migración** `20261125_b7c1d2e3f4a5_catalog_and_audit_log.py`: crea las tablas con todas sus restricciones (`factor >= 1`, `price > 0`, SKU único sin importar mayúsculas…), índices para buscar por nombre y el `REVOKE` de la auditoría.

## Stock (`src/core/stock/`, semana 5)
Diseño completo y decisiones del 02/12 en **docs/09-modelo-fisico.md** (sección "Stock"). La idea central: **hay una sola forma de cambiar el stock**, la función `apply_movements()`. Ingresos, transferencias y ajustes aprobados (y después despachos y devoluciones) pasan todos por ella.

| Archivo | Capa | Qué hace |
| --- | --- | --- |
| `models.py` | Tablas | `StockBalance` (saldo por producto y ubicación: físico y reservado; `available` = físico − reservado), `StockMovement` (el kardex), `Receipt`/`ReceiptLine`, `Transfer`/`TransferLine`, `Adjustment`/`AdjustmentLine` |
| `repository.py` | Consultas | `lock_balances` crea el saldo si no existe y lo **bloquea** con `SELECT ... FOR UPDATE`, siempre ordenado por (producto, ubicación); kardex paginado (lo más nuevo primero); suma de movimientos; listas de documentos |
| `service.py` | Reglas | `apply_movements`, `create_receipt`, `create_transfer`, `request_adjustment`, `decide_adjustment`, `notify_opening` y `stock_view` |
| `schemas.py` | Entrada y salida | Cantidades enteras; la transferencia exige ubicaciones distintas; el ajuste no acepta 0; el motivo es `LOSS`, `DAMAGE` o `COUNT` |
| `api.py` | HTTP | Endpoints y permisos (ver "Rutas disponibles") |

**Qué hace `apply_movements()`, paso a paso:**
1. **Bloquea** los saldos involucrados, siempre en el mismo orden. Si dos personas tocan el mismo producto a la vez, la segunda **espera** a que la primera termine (regla 11). El orden fijo evita que dos operaciones se esperen mutuamente para siempre (*deadlock*); si PostgreSQL igual detecta uno, `retry_once_on_deadlock` reintenta una vez.
2. **Revisa las reglas**: el físico nunca baja de 0, nunca baja de lo reservado para pedidos, y una transferencia solo mueve lo **disponible** (regla 2). Si algo falla lanza `BusinessRuleError` (422) y **nada** se guarda.
3. **Actualiza** el saldo y escribe el movimiento en el kardex con el saldo resultante (`balance_after`).

Debe correr dentro de la transacción de quien la llama: el documento (ingreso, transferencia…), sus movimientos y la auditoría se guardan juntos o no se guarda nada.

| Operación | Efecto en el stock |
| --- | --- |
| Ingreso (UC-11) | + cantidad × factor de la presentación, en unidad base. El factor queda **congelado** en la línea (3 CAJA de 12 = 36) |
| Transferencia (UC-12) | − en el origen y + en el destino, en el acto (en el MVP no hay "en tránsito") |
| Ajuste (UC-13, UC-14) | Al pedirlo **no mueve nada** (`PENDING`). Solo al aprobarlo (`adjustment.approve`, el dueño). Se decide una sola vez: aprobar o rechazar de nuevo da 409 |

**Tres defensas contra un stock negativo:** el código (`apply_movements`), los `CHECK` de la base (`physical >= 0`, `reserved <= physical`…) y los permisos de la base: `core_app` **no puede** modificar ni borrar `stock_movements` (solo insertar). El kardex es un historial que nadie reescribe (regla 1, ADR-0009).

**El saldo es un caché del kardex** (decisión 6): `stock_balances` existe para leer rápido, pero la verdad es la suma de los movimientos. Un test lo comprueba.

**Fachada del catálogo** (`catalog/public.py`): el stock necesita saber si un producto, una presentación o una ubicación existen, pero **no** debe usar las tablas ni el servicio del catálogo directamente. `public.py` le entrega solo lo necesario (datos simples, `dataclass`) con funciones como `get_presentation`, `search_products` o `minimum_stock`. Así el catálogo puede cambiar por dentro sin romper el stock, y si un día el stock se separa en otro servicio, esas funciones se vuelven llamadas HTTP.

**Límites entre módulos con import-linter** (DT-1, disparado el 02/12): en `pyproject.toml`, `[tool.importlinter]` define los contratos que la CI revisa:
1. El catálogo **no** importa nada del stock.
2. El stock usa el catálogo **solo** a través de `core.catalog.public`.
3. Ni el catálogo ni el stock importan pedidos (semana 6).
4. Pedidos usa el catálogo y el stock **solo** por `catalog/public.py` y `stock/public.py`.
5. Nada depende de los despachos.
6. Los despachos usan los demás módulos **solo** por sus `public.py`.

Si alguien rompe un límite, `uv run lint-imports` falla y el PR no se puede fusionar. Se probó rompiéndolo a propósito.

**Migración** `20261202_fda01c9ce615_stock.py`: crea las tablas con sus `CHECK`, el índice del kardex, el `REVOKE` sobre `stock_movements` y un índice único parcial que permite **un solo conteo inicial por ubicación** (UC-09).

**Inventario inicial** (`initial_inventory.py`, HU-14): el dueño sube el conteo físico de **una** ubicación con `docs/plantillas/Plantilla_Inventario_Inicial.xlsx` (código y cantidad). Por defecto solo revisa (`dry_run=true`); con `dry_run=false` guarda todo o nada. Termina en un ajuste `INITIAL_COUNT` ya aprobado, que mueve el stock por `apply_movements()` como todo lo demás.

| Situación | Respuesta | Por qué |
| --- | --- | --- |
| La ubicación ya tiene inventario inicial | 409 | Regla 16: se carga una sola vez; después se usan ajustes |
| La ubicación ya tiene stock (por ejemplo, un ingreso) | 409 | El conteo ya incluye esa mercadería: se contaría dos veces |
| Código de barras de una caja | Error en la fila | Escribir "3" por 3 cajas de 12 cargaría 3 unidades en vez de 36 |
| Código que corresponde a dos productos | Error en la fila | El sistema no adivina |
| Producto repetido, inexistente o inactivo; cantidad negativa o con decimales | Error en la fila | Se reportan todas las filas con problemas a la vez |
| Dos cargas al mismo tiempo (doble clic) | Solo entra una | Bloqueo de saldos e índice único de la base |

**Tests** (`tests/test_stock.py`; los del inventario inicial están en `tests/test_initial_inventory.py`):

| Test | Qué comprueba |
| --- | --- |
| `test_stock_endpoints_need_their_permissions` | 401 sin token; 403 sin el permiso |
| `test_receipt_adds_quantity_times_factor` | 3 CAJA + 5 UNIDAD = 41, las presentaciones para mostrarlo y una línea en el kardex |
| `test_transfer_moves_available_stock_between_locations` | Origen baja, destino sube, ambos en el kardex |
| `test_transfer_cannot_move_more_than_available` | Mover más de lo disponible da 422 y nada cambia |
| `test_adjustment_moves_stock_only_when_approved` | Pedir no mueve, aprobar sí, decidir dos veces da 409 |
| `test_rejected_adjustment_does_not_move_stock` | Rechazar no mueve |
| `test_adjustment_cannot_leave_negative_stock` | Un ajuste que dejaría negativo da 422 y sigue pendiente |
| `test_low_stock_is_marked` | Bajo el mínimo de esa ubicación se marca (RF-11) |
| `test_balance_equals_the_sum_of_the_kardex` | Saldo = suma de movimientos (decisión 6) |
| `test_the_kardex_cannot_be_edited_or_deleted` | `core_app` no puede hacer UPDATE ni DELETE en el kardex |
| `test_the_database_rejects_negative_stock_even_without_the_code` | El `CHECK` de la base rechaza un saldo negativo |
| `test_the_same_receipt_sent_at_once_enters_only_once` | 5 envíos idénticos **a la vez** con la misma clave: entra un solo ingreso y el stock sube una vez |
| `test_opening_a_box_tells_the_owner_and_does_not_move_stock` | Avisar que se abrió un cajón deja el nombre de quien avisa y **no toca** ni el saldo ni el kardex |
| `test_concurrent_transfers_never_oversell` | 10 transferencias de 1 unidad **a la vez** con solo 5 disponibles: exactamente 5 pasan y el saldo final es exacto |

**Por qué importa el test de concurrencia:** sin el bloqueo, dos vendedores podrían ver "queda 1" al mismo tiempo y llevarse los dos esa misma unidad. El test usa 10 hilos (`ThreadPoolExecutor`), cada uno con su propia conexión, contra un PostgreSQL real: si alguien quitara el `FOR UPDATE`, fallaría.

## Pedidos (`src/core/orders/`, semana 6)
Diseño y decisiones del 07/12 en **docs/09-modelo-fisico.md** (sección "Pedidos y pagos"). La idea central: un pedido **reserva lo disponible** y el resto queda **por conseguir**; cuando entra stock, se reserva solo para los pedidos que esperan, del más antiguo al más nuevo.

| Archivo | Capa | Qué hace |
| --- | --- | --- |
| `models.py` | Tablas | `Order`, `OrderLine` (precio, factor y **escala de precios** congelados; `shortage` = por conseguir, `kept_quantity` = lo que se lleva, `amount` = importe) y `Payment` |
| `repository.py` | Consultas | Bloquear el pedido y sus líneas; bloquear las líneas que esperan un producto (de la más antigua a la más nueva) o que tienen reserva; sumas de pagos; reporte de por conseguir |
| `service.py` | Reglas | `create_order`, `add_line`, `change_line`, `close_shortages` (con la caja abierta), `cancel_order`, `add_payment`, `payment_summary` y las lecturas |
| `reservations.py` | Enganche con el stock | `fill_shortages` y `release_newest`: lo que hace pedidos cuando el stock cambia |
| `sale_note.py` | PDF | `render()` arma la nota de venta A4 |
| `schemas.py` | Entrada y salida | Una presentación no se repite en un pedido; el pago negativo exige nota |
| `api.py` | HTTP | Endpoints y permisos (ver "Rutas disponibles") |

Fuera del módulo: `core/numbering.py` (la tabla contador de la regla 12, la usan también los despachos) y `retry_once_on_deadlock`, que pasó del stock a `core/db.py` porque ahora la usan los dos módulos.

**Crear un pedido, paso a paso** (todo en una transacción):
1. Si la `Idempotency-Key` ya existe, devuelve **ese** pedido (200). Si la usó otro usuario, 409.
2. Revisa que el cliente, la ubicación y cada presentación estén activos y que la presentación tenga precio desde 1.
3. **Bloquea los saldos** de sus productos (regla 11).
4. Toma el número de `document_counters` con un `UPDATE ... RETURNING`: ese `UPDATE` bloquea la fila del contador hasta el final, así dos pedidos simultáneos reciben números seguidos. Si algo falla después, el número **no se consume**.
5. Cada línea congela precio (escala según la cantidad), factor y **la escala completa** de su presentación (`price_tiers`), y reserva `min(lo pedido, disponible)`.
6. Guarda y audita. Si dos reintentos llegan a la vez, el `UNIQUE` de la clave deja pasar uno y el otro recibe el pedido ya creado.

**El orden de los bloqueos**, en todo core: **saldos → contador → pedido → líneas**. La regla que lo hace seguro: *quien toca las líneas de un producto en una ubicación tiene antes el saldo de ese producto*. Por eso modificar, cerrar o anular un pedido primero lee sus productos sin bloquear, bloquea sus saldos y **después** el pedido. Si entre medio alguien le agregó otro producto, responde 409 y el vendedor reintenta.

**Dependencia invertida (stock ↔ pedidos):** cuando entra stock, el stock tiene que avisar a pedidos; pero pedidos ya usa el stock, y si el stock importara pedidos habría un ciclo. Entonces el stock **define lo que necesita** (`ReservationHooks` en `stock/public.py`: dos funciones) y pedidos lo cumple en `reservations.py`. `main.py` los conecta al arrancar con `register_reservation_hooks(reservations)`. El stock sigue sin conocer a pedidos: import-linter lo comprueba.

**Un documento, una sola vez** (24/12): `_once()` en `stock/service.py` envuelve la creación de ingresos, transferencias y ajustes. Busca la `Idempotency-Key`; si ya existe, devuelve ese documento. Si dos envíos llegan juntos, el `UNIQUE` de la base deja pasar uno y el otro recibe el mismo documento. Las listas devuelven también los **nombres** (`receipt_views` y similares), pedidos al catálogo en pocas consultas y no una por línea.

**Cajón abierto** (24/12, RF-49): `notify_opening()` solo guarda el aviso. No compara con el stock: si el saldo está mal, el aviso le sirve todavía más al dueño. Rechaza la unidad base, porque no hay nada que abrir.

**Lo mismo entre catálogo y stock** (23/12): antes de desactivar un producto o una ubicación, el catálogo pregunta si queda stock. Declara la pregunta en `catalog/hooks.py` (`StockReader`) y `main.py` conecta el stock. Si nadie la conectara, falla con un error en vez de esconder unidades en silencio.

| Cuándo | Qué pasa con las reservas |
| --- | --- |
| Entra stock (ingreso, transferencia de llegada, ajuste positivo) | `apply_movements` llama a `fill_shortages`: las líneas que esperan reciben, **del pedido más antiguo al más nuevo** (RF-42) |
| Un ajuste deja el físico por debajo de lo reservado | `release_newest`: pierde la reserva primero el pedido **más nuevo** (decisión 2 del stock) |
| Se baja una línea, se cierra un faltante o se anula | Lo liberado vuelve al stock y **se reasigna** en el acto a los pedidos que esperan |

**Caja abierta** (decisión 2 de pedidos): se cobra según lo que el cliente se lleva. Al cerrar faltantes, si lo que se lleva no completa la presentación de la línea, `_open_box` mueve ese resto a las presentaciones más chicas que se venden, de la más grande a la más chica (`split_in_presentations`), cada una con su precio. Ejemplo con precios ficticios: 1 cajón de 4 docenas a S/ 100, solo hay 2 docenas → el cajón queda cerrado y se cobran 2 docenas a S/ 30 = S/ 60. Lo que no completa ni la presentación más chica que se vende (un producto que no se vende por unidad) vuelve al stock. `_reprice` aplica la escala de lo que se lleva: si el dueño responde H-9 de otra forma, **solo cambia esa función**.

**Precios congelados** (regla 6, arreglado el 08/12): `_reprice` busca el precio en la escala que la línea **guardó** (`order_lines.price_tiers`), no en el catálogo de hoy. Antes, si el dueño subía los precios entre el pedido y el cierre de faltantes, el cliente pagaba el precio nuevo. Qué usa cada operación:

| Operación | Escala usada | Por qué |
| --- | --- | --- |
| Crear, agregar línea, cambiar cantidad | La **de hoy**, y la congela de nuevo | Decisión 2 de pedidos: "se toma la escala vigente" |
| Cerrar faltantes (misma presentación) | La **congelada** | Regla 6: lo pactado no cambia porque cambió el catálogo |
| Caja abierta: presentación más chica que **no estaba** en el pedido | La de hoy (no hay una pactada) | Se pregunta al dueño junto con H-9 |
| Líneas creadas antes de esta columna | Conservan su precio | La columna empieza vacía (`[]`) |

**Presentación que ya no se vende** (08/12): si el dueño desactiva una presentación con pedidos abiertos, `change_line` deja **bajar** la cantidad (el cliente se lleva menos, con la escala congelada) pero no subirla (422). Antes no dejaba ni bajarla.

**Pagos:** solo se agregan (`core_app` no puede editarlos ni borrarlos). `add_payment` **bloquea la fila del pedido** (08/12, `lock_order_only`): si alguien lo anula en el mismo instante, uno espera al otro y nunca entra un pago a un pedido que se anuló mientras se guardaba. No bloquea las líneas, porque solo puede bloquear las líneas de un producto quien tiene antes su saldo (regla 11), y un pago no toca el stock. Un error o una devolución es un **pago negativo** con nota, y exige el permiso `payment.correct` (solo el dueño, migración de auth del 07/12). El estado de pago se calcula: `PENDING`, `PARTIAL` (adelanto) o `PAID`, con lo que falta pagar (`balance_due`) y el saldo a favor (`balance_in_favor`).

**Nota de venta** (`sale_note.py`, HU-25, UC-19): `GET /v1/orders/{id}/sale-note.pdf` devuelve un PDF A4 hecho con **fpdf2** (Python puro: la imagen no necesita paquetes del sistema operativo, decisión 6). `render()` es una función pura: recibe el pedido, el cliente y los datos del negocio y devuelve los bytes del PDF, así se prueba sin base de datos.

| Detalle | Por qué |
| --- | --- |
| Lleva el número del pedido (`000123`) | Decisión 1: la nota es el pedido impreso |
| Muestra las cantidades **vigentes**; una línea cerrada del todo no aparece | Regla 19: lo cerrado o rechazado ya no se cobra. Tras una caja abierta, la nota muestra las docenas, no el cajón |
| Datos del negocio desde `BusinessSettings` (`BUSINESS_NAME`, `BUSINESS_RUC`, `BUSINESS_ADDRESS`, `BUSINESS_PHONE`, `BUSINESS_LOGO_PATH`) | El repo es público: los datos **reales** van solo en `infra/.env`. Nombre y RUC son obligatorios: si faltan, la nota falla con un error claro, nunca sale un "ejemplo" a un cliente. Es una clase aparte de `Settings` para que solo la nota dependa de ella |
| Fecha en hora de Lima con un desfase fijo (UTC−5) | Lima no tiene horario de verano; así no depende de los archivos de zonas horarias de la imagen |
| Letra Helvetica del propio PDF (Latin-1) | Las letras del español funcionan; un emoji en un nombre se cambia por `?` en vez de romper el PDF (hay un test) |
| `Cache-Control: no-store` | Tiene datos personales del cliente: ni el navegador ni un proxy la guardan |
| Pie "Este documento no es un comprobante de pago" | La boleta o factura se emite en el otro sistema del negocio |

Para revisar cómo queda sin levantar nada, los tests leen el texto del PDF con **pypdf** (solo en desarrollo).

**Migración** `20261207_9a1b2c3d4e5f_orders.py`: crea `document_counters` (con la fila `ORDER`), `orders`, `order_lines` y `payments`, con sus `CHECK` (la invariante `reservado + despachado + anulado ≤ pedido`), un índice parcial para encontrar rápido las líneas que esperan y el `REVOKE` sobre `payments`.

**Migración** `20261208_b7c8d9e0f1a2_order_line_price_tiers.py`: agrega `order_lines.price_tiers` (JSONB, `[]` por defecto): la escala con la que se tarificó cada línea, como `[[cantidad mínima, "precio"], ...]`. El precio va como texto para no perder decimales (nunca float).

**Tests** (`tests/test_orders.py`, 27):

| Test | Qué comprueba |
| --- | --- |
| `test_order_endpoints_need_their_permissions` | 401 sin token; 403 sin permiso, también el pago negativo de un vendedor |
| `test_an_order_needs_the_idempotency_key` | Sin la clave, 422 |
| `test_order_reserves_what_is_available_and_the_rest_is_to_get` | 30 en stock, 3 docenas pedidas: 30 reservadas, 6 por conseguir, número 1 |
| `test_price_follows_the_tier_of_the_quantity` | 24 unidades toman la escala desde 24 |
| `test_a_presentation_without_price_from_one_cannot_be_sold` | 422 y no se guarda nada |
| `test_the_same_idempotency_key_returns_the_same_order` | El reintento devuelve el mismo pedido (200); otro usuario con la clave, 409 |
| `test_numbers_have_no_gaps_when_an_order_fails` | 1, (falla), 2 |
| `test_incoming_stock_goes_to_the_oldest_order_first` | Llegan 15 para dos pedidos de 10: 10 y 5 |
| `test_a_transfer_in_also_fills_shortages` | La transferencia de llegada también reserva |
| `test_a_loss_below_reserved_takes_from_the_newest_order` | La merma le quita al pedido más nuevo |
| `test_lowering_a_line_gives_its_units_to_the_waiting_order` | Lo liberado pasa al pedido que espera |
| `test_adding_a_line_reserves_and_reprices` | Agregar reserva; subir la cantidad cambia de escala |
| `test_open_box_charges_the_smaller_presentation` | El cajón abierto se cobra como 2 docenas |
| `test_closing_shortages_uses_the_prices_agreed_in_the_order` | El dueño sube precios después del pedido: el cierre cobra con la escala del pedido |
| `test_a_presentation_no_longer_sold_can_only_go_down` | Presentación desactivada: bajar sí (precio congelado), subir 422 |
| `test_absurd_quantities_are_refused_not_a_server_error` | 101 × 100.000 unidades: 422 en el pedido y en el ingreso, nunca 500 |
| `test_open_box_does_not_sell_loose_what_fits_no_presentation` | Lo que no completa un paquete vuelve al stock |
| `test_cancelling_releases_the_reservation_to_the_waiting_order` | Anular libera y reasigna; un anulado no cambia ni recibe pagos |
| `test_payment_status_and_balance_in_favor` | Adelanto, pagado, saldo a favor y devolución con pago negativo |
| `test_a_repeated_payment_is_saved_once` | El reintento de un pago devuelve el mismo; la misma clave con otro monto se rechaza (DT-9) |
| `test_payments_cannot_be_edited_or_deleted` | `core_app` no puede hacer UPDATE ni DELETE en `payments` |
| `test_shortages_list_what_orders_wait_for` | El reporte suma lo que esperan los pedidos |
| `test_concurrent_orders_never_reserve_twice` | 10 pedidos a la vez con 5 disponibles: 5 reservadas y números 1 a 10 sin saltos |
| `test_split_in_presentations_uses_the_largest_first` | 30 = 2 docenas + 6 unidades; sin precio por unidad, sobran 6 |
| `test_sale_note_shows_the_current_quantities` | PDF con el número, el negocio, el cliente y las docenas de la caja abierta (sin el cajón); `no-store` |
| `test_sale_note_needs_order_read` | 401, 403 y 404 |
| `test_sale_note_survives_characters_the_font_cannot_print` | Un emoji se vuelve `?`; observaciones y "por conseguir" al final |

Varios tests comprueban además que **lo reservado en el saldo = la suma de lo reservado por las líneas** (`assert_reservations_match`): la reserva vive en dos lugares y nunca deben diferir.

## Módulo de despachos (`core/dispatch`, 23/12)

Diseño en `docs/09` ("Despachos"). Qué hace: saca del almacén lo reservado, dice quién lo lleva y registra qué se entregó y qué volvió.

| Archivo | Para qué |
| --- | --- |
| `models.py`, `schemas.py`, `repository.py`, `api.py` | Como en los demás módulos |
| `service.py` | `list_ready` y `prepare` (bandeja), `create_dispatch`, `update_dispatch`, `mark_on_the_way`, `deliver` |
| `orders/public.py` | Lo único de pedidos que los despachos pueden usar: bloquear el pedido, cerrar el resto, marcar lo despachado o rechazado |
| `orders/hooks.py` | Lo que pedidos necesita saber de los despachos: sus estados y quién reparte |
| `stock/public.py` | `take_out` (sale lo reservado) y `take_back` (vuelve lo rechazado). Las dos pasan por `apply_movements`, el único camino que cambia el stock |

**Despachar, paso a paso** (todo en una transacción: o pasa todo o nada):
1. Se bloquean los saldos, el pedido y sus líneas (regla 11).
2. Si el cliente no espera, se cierra lo que falta; si había una caja a medias, se abre en docenas.
3. Se calcula qué sale: solo presentaciones completas y nunca más de lo reservado.
4. Se crea el despacho con su número, la línea pasa de reservado a despachado y el stock baja.
5. El pedido recalcula su estado (`order_status`).

**El estado del pedido no se escribe a mano:** `order_status` lo deduce de las líneas y de los despachos.

**Lo rechazado se guarda aparte** (`rejected_quantity`). Antes, cambiar la cantidad de una línea ponía lo anulado en 0; con rechazos eso habría vuelto a cobrar lo que el cliente devolvió. También sirve para no cambiar el precio: `priced_quantity` cuenta lo que se queda **más** lo rechazado.

**El repartidor** no tiene `order.read`. Ve sus despachos con cliente, dirección, teléfono y saldo, y registra pagos solo de esos pedidos. Si pide otro, recibe 404 y no 403, para no revelar que existe.

**Migración** `20261223_c8d9e0f1a2b3_dispatches.py`: las dos tablas, el contador `DISPATCH`, `order_lines.rejected_quantity` y `payments.idempotency_key`.

**Tests** (`tests/test_dispatch.py`, 28): permisos y alcance del repartidor, bandeja, kardex, despacho parcial, presentaciones completas, cerrar el resto, recojo, agencia, doble toque, cuatro reintentos simultáneos, despachos con pedidos e ingresos a la vez, comprobante y cambio de repartidor, y los casos de rechazo.

### Fecha de entrega y resumen del inicio (23/12)
- **"Hoy" es el día de Lima** (`core/clock.py`). El servidor trabaja en UTC, y desde las 7 p. m. de Lima allá ya es mañana: sin esto, un pedido de hoy saldría como atrasado cada noche.
- **Cambiar la fecha** (`reschedule`) bloquea solo la fila del pedido: no toca el stock ni las líneas. Queda en la auditoría.
- **Por cobrar** (`total_balance_due`) lo suma la base de datos y no Python: traer todos los pedidos para sumarlos sería más lento cada mes. Un test comprueba que da lo mismo que el saldo de cada pedido.
- **Lo pagado de más no resta:** si un cliente tiene S/ 3 a favor, eso no reduce lo que deben los demás.
- **Los montos del negocio son solo del dueño:** sin `report.view` llegan como `null`. La API no los envía; no basta con esconderlos en la pantalla.
- **Migración** `20261223_d9e0f1a2b3c4_delivery_date.py`.

## Seguridad (`src/core/security.py` y `GET /v1/me`, T-11)
| Elemento | Qué es | Para qué |
| --- | --- | --- |
| `get_token_validator()` | Función con `@lru_cache` | Crea **una vez** el `TokenValidator` de `libs/security` con la clave pública (`JWT_PUBLIC_KEY_PATH`), el emisor `auth` y el destinatario `almacen` |
| `guard` | `TokenGuard` | Lo usan los endpoints: `guard.current_user()` (cualquier token válido) o `guard.require("perm.code")` (además, un permiso) |
| `me()` | Endpoint `GET /v1/me` | Devuelve quién llama, **según su token**: core no le pregunta a auth (ADR-0007). Sin token o con token inválido → 401 |

Las reglas de 401/403 se prueban en `libs/security` (ver docs/codigo/security.md); `test_me.py` comprueba que core está conectado a ellas con su configuración. Los tests reemplazan `get_token_validator` con `app.dependency_overrides`, usando una clave de prueba.

## `src/core/config.py` y `src/core/db.py`
| Elemento | Qué es | Para qué |
| --- | --- | --- |
| `BusinessSettings` | Clase aparte con prefijo `BUSINESS_` (nombre, RUC, dirección, teléfono, logo) | Los datos del negocio para la nota de venta; los reales solo en `infra/.env` |
| `Settings` | Clase de `pydantic-settings` (`DATABASE_URL`, `JWT_PUBLIC_KEY_PATH`; `JWT_ISSUER` y `JWT_AUDIENCE` tienen valor por defecto) | Cada campo se lee de la variable de entorno con el mismo nombre en mayúsculas: `database_url` ← `DATABASE_URL`. Si falta, falla con un error que la nombra. Así no hay contraseñas en el código (docs/06 D1.6) |
| `get_settings()` | Función con `@lru_cache` | Lee la configuración una sola vez y la reutiliza |
| `get_engine()` | Función con `@lru_cache` | Crea **una vez** el *pool* de conexiones de SQLAlchemy. Abrir una conexión cuesta, el pool las reutiliza |
| `pool_pre_ping=True` | Opción del pool | Antes de usar una conexión, comprueba que sigue viva. Por eso core se recupera solo cuando la base vuelve |
| `connect_timeout=3` | Opción del driver | Si la base no responde en 3 s, se rinde en vez de dejar la petición colgada |

La URL de conexión tiene la forma `postgresql+psycopg://usuario:clave@host:5432/base`: `+psycopg` indica a SQLAlchemy qué driver usar. Dentro de Compose, el host es `db`, el nombre del servicio.

## `tests/test_health.py`
| Elemento | Qué es | Para qué |
| --- | --- | --- |
| `client = TestClient(app)` | "Navegador falso" | Hace peticiones a la app sin encender el servidor |
| `test_health_returns_ok()` | Test | Comprueba que `GET /health` responde 200 y `{"status": "ok"}`. Si alguien rompe `/health`, falla |

Convenciones de pytest: la carpeta se llama `tests/`, los archivos empiezan con `test_` y las funciones también.

## `tests/test_health_ready.py`
| Elemento | Qué es | Para qué |
| --- | --- | --- |
| `postgres_url` | *Fixture* de pytest (`scope="module"`) | Levanta un PostgreSQL **real y desechable** con Testcontainers, de la misma versión que `infra/compose.yaml`, y lo borra al terminar. Se crea una vez para todos los tests del archivo |
| `client_for` | *Fixture* | Devuelve una función que crea un cliente de prueba conectado a la base que le digas. Al terminar el test limpia el reemplazo (`dependency_overrides.clear()`) |
| `test_ready_ok_when_database_reachable` | Test | Base real → 200 `{"status": "ok"}` |
| `test_ready_503_when_database_down` | Test | Base inexistente (puerto 1) → 503 y el cuerpo **no** revela detalles |

Una *fixture* es una preparación que pytest le entrega al test con solo nombrarla como parámetro. Estos tests necesitan **Docker Desktop encendido**.

## Migraciones (Alembic)
Una **migración** es un archivo con un cambio a la estructura de la base (crear una tabla, agregar una columna), versionado en Git. Alembic sabe en qué versión está cada base y aplica solo lo que falta: así local, staging y producción tienen siempre la misma estructura, sin cambios a mano.

| Elemento | Qué es | Para qué |
| --- | --- | --- |
| `alembic.ini` | Configuración | Dónde están las migraciones y cómo se nombran (`AAAAMMDD_id_descripcion.py`). La URL **no** está aquí. Un *hook* formatea con Ruff cada migración nueva, para que la CI no la rechace |
| `migrations/env.py` | Entorno de Alembic | Lee la URL de `MIGRATION_DATABASE_URL` (usuario `core_owner`, dueño del esquema), usa los logs JSON y aplica todas las migraciones pendientes en una transacción |
| `migrations/versions/20261114_638f43de08c5_initial_empty_revision.py` | Primera migración, vacía | Deja la base registrada en la versión 1. `upgrade()` aplica el cambio y `downgrade()` lo deshace |
| `alembic_version` | Tabla que crea Alembic | Guarda la versión actual de la base |

En Compose, las migraciones las corre el contenedor de un solo uso `migrate` antes de que arranque core (ver docs/codigo/infra.md). core **nunca** migra al arrancar: así, varias copias de core no compiten por migrar, y si una migración falla, core no arranca con una base a medias.

Comandos (desde `services/core`):

| Comando | Qué hace |
| --- | --- |
| `uv run alembic revision -m "descripción en inglés"` | Crea una migración nueva y vacía en `migrations/versions/` (no necesita base de datos) |
| `uv run alembic history` | Lista las migraciones en orden |
| `docker compose -f infra/compose.yaml run --rm migrate` (desde la raíz) | Aplica las migraciones pendientes en el entorno local |

## `tests/test_migrations.py`
| Elemento | Qué es | Para qué |
| --- | --- | --- |
| `database_urls` | *Fixture* (`scope="module"`) | Levanta PostgreSQL con el script real de `infra/postgres/init` y entrega una URL por usuario |
| `test_app_role_reads_and_writes_tables_created_by_owner` | Test | `ALTER DEFAULT PRIVILEGES` funciona: `core_app` usa las tablas que crea `core_owner` |
| `test_app_role_cannot_create_tables` | Test | `core_app` no puede crear tablas |
| `test_app_role_cannot_drop_tables` | Test | `core_app` no puede borrar tablas |
| `test_migrations_upgrade_and_downgrade` | Test | Todas las migraciones se aplican desde cero y se pueden deshacer |

## `tests/test_logging.py`
| Elemento | Qué es | Para qué |
| --- | --- | --- |
| `_JsonLinesHandler` | Handler de prueba | Guarda cada log como la línea JSON real, formateada durante la petición, cuando el `request_id` existe |
| `all_logs` / `normal_logs` | *Fixtures* | Capturan los logs a nivel DEBUG o INFO (el de producción) |
| `test_log_line_is_json_with_request_id` | Test | La línea es JSON válido y lleva el `X-Request-ID` recibido |
| `test_request_id_is_generated_when_missing` | Test | Sin gateway, el servicio genera un id |
| `test_logs_never_contain_token_cookie_or_body` | Test | Token, cookie y cuerpo no llegan al log |
| `test_logs_never_contain_query_string` | Test | Los parámetros de la URL no llegan al log |
| `test_successful_health_checks_stay_out_of_normal_logs` | Test | Un `/health` exitoso no aparece a nivel INFO |
| `test_other_requests_appear_in_normal_logs` | Test | Las demás peticiones sí aparecen, aunque fallen |
| `test_database_errors_hide_query_values` | Test | El motor de base de datos oculta los valores de las consultas |

## Comandos (desde `services/core`)
| Comando | Qué hace |
| --- | --- |
| `uv sync` | Instala exactamente lo que dice `uv.lock` (útil al clonar el repo en otra PC) |
| `uv add <librería>` | Agrega una dependencia de producción |
| `uv add --dev <librería>` | Agrega una dependencia solo de desarrollo |
| `uv run fastapi dev src/core/main.py` | Levanta la API en `http://127.0.0.1:8000`, con reinicio automático al guardar |
| `uv run pytest` | Corre todos los tests |
| `uv run ruff format .` | Formatea el código (espacios, comillas, sangrías) |
| `uv run ruff check .` | Revisa errores y estilo; con `--fix` arregla lo que puede solo |
| `uv run lint-imports` | Revisa los límites entre módulos (el stock solo usa `catalog.public`) |
| `uv run python -m core.openapi > ../../frontend/src/api/core.openapi.json` | Escribe la descripción de la API para los tipos del frontend (DT-7). Después, en `frontend/`: `npm run api:types`. La CI falla si el archivo quedó desactualizado |

**Rutina antes de cada commit:** `ruff format .` → `ruff check .` → `lint-imports` → `pytest`. Los tres deben quedar en verde; la CI (semana 2) correrá lo mismo en cada Pull Request.

## Imagen Docker (`Dockerfile` y `/.dockerignore`)
La imagen empaqueta `core` con Python y sus dependencias para que corra igual en tu PC, en la CI y en el servidor (docs/06 D1.5).

**Contexto = raíz del repo.** Se construye desde `D:\proyectoLibreria` con `-f services/core/Dockerfile`, para poder copiar `libs/` desde la semana 3. Por eso el `.dockerignore` está en la raíz: Docker solo lo busca en la raíz del contexto.

**`.dockerignore`** evita que lleguen al build secretos (`.env`, `*.pem`, `*.key`), entornos locales (`.venv`), cachés, `docs/` y `tests/`. Ojo: a diferencia de `.gitignore`, un patrón sin `**/` solo aplica a la raíz; por eso se escribe `**/.env`.

**Dockerfile, en dos etapas (*multi-stage*):**

| Etapa | Paso | Por qué |
| --- | --- | --- |
| `builder` | `FROM python:3.13.15-slim-trixie` | Versión fija: el build de mañana da lo mismo que el de hoy |
| `builder` | Copia `uv` 0.13.6 desde su imagen oficial | Misma herramienta y versión que en local |
| `builder` | Copia `pyproject.toml` + `uv.lock` y corre `uv sync --locked --no-dev --no-install-project` | Instala solo dependencias. Esa capa queda en caché mientras `uv.lock` no cambie, así cambiar código no reinstala nada |
| `builder` | Copia `src/` y corre `uv sync --locked --no-dev --no-editable` | Instala el paquete `core` dentro de `.venv`, sin herramientas de desarrollo |
| `runtime` | Nuevo `FROM` limpio | uv y los archivos temporales no viajan a la imagen final |
| `runtime` | `apt-get upgrade` y `pip uninstall pip` | Aplica los parches de seguridad del sistema que la imagen base aún no trae y quita `pip`, que el servicio no usa y trae librerías vulnerables. Trade-off: la imagen pasó de ~233 MB a ~339 MB, a cambio de quedar sin vulnerabilidades altas o críticas con arreglo (Trivy, T-20) |
| `runtime` | Usuario `app` (uid 10001) y `USER app` | El proceso no es *root* |
| `runtime` | Copia `.venv` **sin** cambiar el dueño | El código queda de *root*: `app` puede leerlo y ejecutarlo, pero no modificarlo |
| `runtime` | Copia `alembic.ini` y `migrations/` | Las migraciones viajan en la misma imagen; las corre el contenedor `migrate` |
| `runtime` | `CMD ["uvicorn", "core.main:app", "--host", "0.0.0.0", "--port", "8000"]` | Arranca la API. `0.0.0.0` acepta conexiones desde fuera del contenedor |

El *healthcheck* y la configuración detrás de Caddy no están en la imagen sino en Compose (ver "Cómo se levanta"): la misma imagen sirve para cualquier entorno.

**Comandos (desde la raíz del repo):**

| Comando | Qué hace |
| --- | --- |
| `docker build -f services/core/Dockerfile -t core:dev .` | Construye la imagen. El `.` final es el contexto |
| `docker image ls core` | Lista las imágenes de core y su tamaño |
| `docker run --rm -d -p 8000:8000 --name core-test core:dev` | Arranca un contenedor en segundo plano en el puerto 8000; `--rm` lo borra al detenerlo |
| `docker logs core-test` | Muestra lo que escribió el contenedor |
| `docker stop core-test` | Lo detiene |

Docker Desktop debe estar abierto (*Engine running*); si no, `docker` responde `failed to connect to the docker API`.

## Rutas disponibles
| Método y ruta | Respuesta | Permiso | Desde |
| --- | --- | --- | --- |
| `GET /health` | `200 {"status": "ok"}` | Ninguno | Semana 1 |
| `GET /docs` | Documentación interactiva (OpenAPI) | Ninguno | Semana 1 |
| `GET /health/ready` | `200 {"status": "ok"}` o `503 {"status": "unavailable"}` | Ninguno | Semana 2 |
| `GET /v1/me` | `200 {"user_id", "name", "permissions"}` o `401` | Token válido (sin permiso específico) | Semana 3 |
| Catálogo: `/v1/categories`, `/v1/brands`, `/v1/locations`, `/v1/products`, `/v1/presentations/{id}`, `.../price-tiers`, `.../minimum-stock/{location_id}` | Ver la tabla de API de docs/09 | `catalog.manage`, `price.edit`, `cost.view`, `location.manage`, `stock.read` o solo sesión | Semana 4 |
| `GET`, `POST /v1/customers`, `GET`, `PATCH /v1/customers/{id}` | Búsqueda paginada / cliente | `customer.manage` | Semana 4 |
| `POST /v1/catalog/import?dry_run=true` (archivo `.xlsx`) | Informe: creados, actualizados y errores por hoja y fila (200 o 422) | `catalog.import` (y `cost.view` si el archivo trae costos) | Semana 4 |
| `GET /v1/suppliers` · `POST`, `GET /{id}`, `PATCH /v1/suppliers/{id}` | Búsqueda paginada / proveedor | Listar: `supplier.manage` o `stock.receive`; abrir y escribir: `supplier.manage` | Semana 4 |
| `GET /v1/stock?q=&location_id=` | Físico, reservado, disponible y mínimo por ubicación, y las presentaciones del producto | `stock.read` | Semana 5 |
| `GET /v1/kardex?product_id=&location_id=` | Movimientos, lo más nuevo primero | `kardex.read` | Semana 5 |
| `GET`, `POST /v1/receipts` | Ingresos | `stock.receive` | Semana 5 |
| `GET`, `POST /v1/transfers` | Transferencias | `stock.transfer` | Semana 5 |
| `GET`, `POST /v1/adjustments` (`?status=PENDING`) | Ajustes propuestos | `adjustment.request` | Semana 5 |
| `POST /v1/adjustments/{id}/approve` · `/reject` | El ajuste decidido | `adjustment.approve` | Semana 5 |
| `POST /v1/box-openings` | Aviso de cajón abierto (no mueve stock) | `stock.read` | 24/12 |
| `GET /v1/box-openings?today=` | Quién abrió qué, cuándo y dónde | `kardex.read` | 24/12 |
| `POST /v1/locations/{id}/initial-inventory?dry_run=true` (archivo `.xlsx`) | Productos y unidades, o errores por fila (200, 409 o 422) | `inventory.initial_load` | Semana 5 |
| `POST /v1/orders` (encabezado `Idempotency-Key`) | Pedido creado (201) o el mismo si se repite la clave (200) | `order.create` | Semana 6 |
| `GET /v1/orders?status=&seller_id=&customer_id=&number=` · `GET /v1/orders/{id}` | Pedidos con total y estado de pago / un pedido con sus líneas | `order.read` | Semana 6 |
| `POST /v1/orders/{id}/lines` · `PATCH /v1/orders/{id}/lines/{line_id}` | El pedido modificado | `order.update` | Semana 6 |
| `POST /v1/orders/{id}/close-shortages` | El pedido con los faltantes cerrados (caja abierta) | `order.close_shortage` | Semana 6 |
| `POST /v1/orders/{id}/cancel` | El pedido anulado | `order.cancel` | Semana 6 |
| `GET`, `POST /v1/orders/{id}/payments` | Pagos (el negativo exige `payment.correct`; `Idempotency-Key` desde el 23/12) | `payment.register` | Semana 6 |
| `PATCH /v1/orders/{id}` | Cambiar o quitar la fecha de entrega | `order.update` | 23/12 |
| `GET /v1/orders-summary` | Cifras del inicio (montos solo con `report.view`) | `order.read` | 23/12 |
| `GET /v1/low-stock` | Productos bajo su mínimo | `report.view` | 23/12 |
| `GET /v1/ready-orders`, `GET /v1/ready-orders/{id}`, `POST /v1/orders/{id}/prepare` | Bandeja y "en preparación" | `dispatch.prepare` | 23/12 |
| `POST /v1/orders/{id}/dispatches`, `PATCH /v1/dispatches/{id}` | Despachar; comprobante y repartidor | `dispatch.create` | 23/12 |
| `GET /v1/dispatches`, `GET /v1/dispatches/{id}` | Despachos; el repartidor solo ve los suyos | `dispatch.prepare` o `dispatch.deliver` | 23/12 |
| `POST /v1/dispatches/{id}/on-the-way`, `.../deliver` | En camino; entrega con rechazo | `dispatch.deliver` | 23/12 |
| `GET /v1/shortages?location_id=` | Productos por conseguir | `report.view` | Semana 6 |
| `GET /v1/orders/{id}/sale-note.pdf` | Nota de venta en PDF A4 | `order.read` | Semana 6 |

## Cómo se levanta
core corre dentro del entorno de Docker Compose, detrás del gateway Caddy: se usa en `http://localhost/api/core/...` (por ejemplo `http://localhost/api/core/docs`). Comandos y explicación en [infra.md](infra.md).

Dos variables de entorno que pone Compose y afectan a core:
- `UVICORN_ROOT_PATH=/api/core`: Caddy quita ese prefijo antes de reenviar; con esto FastAPI sabe que vive bajo `/api/core` y `/docs` arma bien sus enlaces. Sin Compose (con `uv run fastapi dev`) no se usa y la API queda en `http://127.0.0.1:8000`.
- `FORWARDED_ALLOW_IPS=*`: core confía en la cabecera `X-Forwarded-For` del gateway para conocer la IP real del cliente. Es seguro solo porque core no publica puertos.
