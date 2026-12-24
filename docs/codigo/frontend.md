# Guía del código: `frontend`

Explicación en español de la aplicación web (T-13, HU-06; docs/06 D1.2 y D1.3). Se actualiza **en el mismo Pull Request** que cambia `frontend/`.

Última actualización: 23/12/2026 · Semana 7 (despachos, menú por módulos y pantallas de Personas).

## Qué es
La página que usan el dueño, los vendedores y los repartidores, primero en el celular. Es una **SPA** (*single page application*): el navegador descarga una sola vez el HTML, el JavaScript y el CSS, y después solo habla con la API.

| Herramienta | Para qué |
| --- | --- |
| **React** | Arma la pantalla a partir del estado ("si hay sesión, muestra el inicio") |
| **TypeScript** | JavaScript con tipos: muchos errores aparecen al compilar, no en el celular de un vendedor |
| **Vite** | Servidor de desarrollo con recarga instantánea y el *build* de producción (archivos minificados) |
| **Tailwind** | Estilos con clases cortas (`rounded-lg`, `p-4`) en el mismo componente |
| **openapi-fetch** + tipos generados | Llamadas a la API con los tipos de auth y de core (DT-7, ver abajo) |
| **oxlint** | Revisa el código (equivale a ESLint, mucho más rápido; es lo que trae hoy la plantilla oficial de Vite) |
| **Prettier** | Formato automático (como `ruff format`) |
| **Vitest** | Tests (como pytest) |

## Estructura
```
frontend/
├── Dockerfile          imagen del gateway: compila con Node y la sirve con Caddy
├── package.json        dependencias y comandos (npm run ...)
├── package-lock.json   versiones exactas (como uv.lock)
├── vite.config.ts      plugins, proxy de desarrollo y entorno de tests
├── index.html          la única página HTML
└── src/
    ├── main.tsx        arranca React dentro de <SessionProvider>
    ├── App.tsx         elige la pantalla: cargando, iniciar sesión o la de la dirección actual
    ├── modules.ts      los módulos del menú y el permiso que abre cada opción
    ├── router.ts       el router mínimo (direcciones → pantallas) y el aviso al salir de un borrador
    ├── index.css       carga Tailwind
    ├── api/
    │   ├── auth.openapi.json · auth.d.ts   API de auth y sus tipos generados (no se editan)
    │   ├── core.openapi.json · core.d.ts   API de core y sus tipos generados (no se editan)
    │   ├── coreClient.ts   cliente de core: token, renovación ante un 401 y mensajes en español
    │   ├── useAuthApi.ts   cliente de auth con la sesión (lista de repartidores)
    │   └── useCore.ts      hooks useCore() (el cliente) y useCan() (¿tiene este permiso?)
    ├── auth/
    │   ├── session.ts          la lógica de la sesión, sin React (se prueba sola)
    │   ├── context.ts          el estado de la sesión y el hook useSession()
    │   └── SessionProvider.tsx mantiene viva la sesión y la comparte con las pantallas
    ├── components/
    │   ├── Screen.tsx          marco de cada pantalla (encabezado con "volver"), tarjeta, error y estilos
    │   ├── Menu.tsx            módulos: tarjetas en el celular, barra lateral en la computadora
    │   ├── Logo.tsx            logo del negocio, o "Almacén" si no hay archivo
    │   ├── PaymentForm.tsx     registrar un pago (en el pedido y en la entrega)
    │   ├── CourierSelect.tsx · ReceiptFields.tsx   repartidor y comprobante
    │   ├── Pager.tsx           botones de página de una lista larga
    │   ├── Directory.tsx       lista con buscador, filtro, páginas e inactivos (clientes, proveedores, productos)
    │   ├── OpenedBox.tsx       avisar que se abrió un cajón, desde Consultar stock
    │   ├── OneTimeForm.tsx     formulario que mueve stock una sola vez: clave, confirmación y reintento
    │   ├── StockLines.tsx · StockSelects.tsx   productos y cantidades; elegir ubicación y proveedor
    │   ├── DocumentList.tsx    historial de ingresos, transferencias y ajustes
    │   ├── Presentations.tsx · PriceTiers.tsx · MinimumStock.tsx   presentaciones, precios y mínimos de un producto
    │   ├── CustomerFields.tsx  los datos de un cliente (en su ficha y dentro de un pedido)
    │   ├── AccessFields.tsx    perfiles y permisos adicionales de un usuario
    │   ├── PasswordField.tsx   contraseña escrita o generada
    │   ├── ActiveSwitch.tsx · Field.tsx   desactivar un registro; etiqueta sobre su campo
    │   ├── CustomerPicker.tsx  buscar el cliente o crearlo ahí mismo
    │   └── ProductPicker.tsx   buscar un producto para agregarlo al pedido
    ├── lib/
    │   ├── orders.ts       reglas de la vista previa del pedido: escala de precio, reserva, montos
    │   ├── delivery.ts     día de Lima, grupos por urgencia y enlace a Google Maps
    │   ├── receipt.ts      boleta o factura: completa, vacía o a medias
    │   ├── people.ts       reglas de los formularios de clientes y proveedores, y enviar solo lo que cambió
    │   ├── products.ts     reglas de los formularios de productos, presentaciones y precios
    │   ├── units.ts        mostrar y leer cantidades en cajones y docenas
    │   ├── stock.ts        reglas de ingresos, transferencias y ajustes (unidades, disponible, conteo)
    │   ├── users.ts        reglas del formulario de usuarios (perfiles y permisos)
    │   ├── password.ts     contraseña inicial al azar
    │   ├── useLoad.ts      cargar datos de una pantalla (ver abajo)
    │   ├── useDebounced.ts esperar a que la persona deje de escribir antes de buscar
    │   ├── forms.ts        Enter en un campo no envía el formulario
    │   └── uuid.ts         la Idempotency-Key del pedido
    └── pages/
        ├── LoginPage.tsx     iniciar sesión (HU-06)
        ├── HomePage.tsx      resumen del día y módulos, según los permisos (RF-47)
        ├── ReadyOrdersPage.tsx · DispatchOrderPage.tsx   por despachar, y despachar un pedido
        ├── DeliveriesPage.tsx · DeliveryPage.tsx         entregas, y una entrega
        ├── ProductsPage.tsx · ProductPage.tsx            productos, y la ficha de uno
        ├── ReceiptsPage.tsx · NewReceiptPage.tsx         ingresos
        ├── TransfersPage.tsx · NewTransferPage.tsx       transferencias
        ├── AdjustmentsPage.tsx · NewAdjustmentPage.tsx   ajustes, y aprobarlos
        ├── BoxOpeningsPage.tsx                          avisos de cajón abierto
        ├── CategoriesPage.tsx · LocationsPage.tsx        categorías y marcas; tiendas y almacenes
        ├── ToBuyPage.tsx     faltantes de pedidos y stock bajo
        ├── StockPage.tsx     consultar stock (UC-10)
        ├── NewOrderPage.tsx  crear pedido (UC-16)
        ├── OrdersPage.tsx    lista de pedidos (UC-18)
        └── OrderPage.tsx     detalle: líneas, pagos, cerrar faltantes, anular y nota de venta
```
Los tests están junto a lo que prueban (`*.test.ts`). `npm test` muestra cuántos son.

## Cómo funciona la sesión (`auth/session.ts`)
| Decisión | Por qué |
| --- | --- |
| El access token vive **solo en memoria** | Un script malicioso no lo encuentra en `localStorage`. Se comprobó en el navegador: `localStorage` y `sessionStorage` quedan vacíos |
| El refresh token va en la cookie `HttpOnly` | JavaScript no la puede leer (`document.cookie` queda vacío); el navegador la envía solo a `/api/auth/v1` |
| Al abrir la página se llama a `/refresh` | Si hay cookie, la sesión sigue: recargar no obliga a entrar de nuevo |
| Se renueva **un minuto antes** de vencer | El token dura 15 minutos; el usuario no nota nada |
| Al volver a la pestaña se revisa | El celular duerme los temporizadores cuando la app está en segundo plano |
| **Una pestaña a la vez** renueva (Web Locks) | Cada `/refresh` cambia la cookie. Si dos pestañas la usaran a la vez, auth vería la misma cookie dos veces, lo tomaría como un robo y **cerraría todas las sesiones**. Con el candado del navegador, la segunda pestaña espera y usa la cookie nueva |
| Dos llamadas seguidas comparten la respuesta | React, en desarrollo, ejecuta los efectos dos veces a propósito |
| `readUser` lee el nombre del token sin verificarlo | Solo es para mostrarlo; quien verifica la firma es cada servicio. Si alguien lo alterara, el backend lo rechazaría |
| Mensajes en español | 401: correo o contraseña incorrectos (con el aviso del bloqueo); 422: datos inválidos; sin red; servidor caído |

Riesgo conocido: si se corta la señal justo después de que auth rotó la cookie, el celular se queda con la cookie vieja y el siguiente `/refresh` cierra la sesión. El usuario vuelve a entrar; no se pierde nada.

## Tipos generados desde la API (DT-7)
1. Cada servicio describe su API: `uv run python -m auth.openapi` (en `services/auth`) y `uv run python -m core.openapi` (en `services/core`) escriben `src/api/auth.openapi.json` y `src/api/core.openapi.json`.
2. `npm run api:types` convierte esos JSON en tipos TypeScript (`auth.d.ts`, `core.d.ts`).
3. `session.ts` y `coreClient.ts` usan esos tipos: si un servicio cambia un campo, **el frontend no compila**.

Ojo con los nombres: el cliente se llama `coreClient.ts` y no `core.ts`, porque `import ... from './core'` buscaría primero `core.ts` y nunca llegaría a los tipos de `core.d.ts`.

`GET /v1/products/{id}` no tiene tipo en el OpenAPI (oculta el costo según el permiso, así que devuelve un diccionario); las pantallas lo tratan como `ProductOut`.

La CI revisa que los dos archivos estén al día: si alguien cambia la API y no los regenera, el PR falla.

`openapi-typescript` se ejecuta con `npx` en una versión fija y no está en `package.json`: todavía no funciona con TypeScript 7, que es el que usa el proyecto. Como solo genera un archivo que se guarda en el repo, no hace falta instalarlo.

## Pantallas
- **Iniciar sesión**: usable a 360 px de ancho (se probó así). Teclado de correo en el celular (`inputMode="email"`), el administrador de contraseñas la reconoce (`autoComplete`), botón **Ver** para revisar la contraseña, el botón se desactiva mientras envía.
- **Inicio**: un menú con lo que el usuario puede hacer según sus permisos (`order.create` → Nuevo pedido; `order.read` → Pedidos; `stock.read` → Consultar stock) y **Cerrar sesión**.
- **Consultar stock** (`/stock`): busca por nombre (sin importar tildes), SKU o código, y muestra por ubicación lo disponible **en cajones y docenas** en grande ("3 cajones + 2 docenas"), las unidades, lo reservado y el aviso de stock bajo.
- **Nuevo pedido** (`/pedidos/nuevo`): cliente (buscar o crear), ubicación, entrega, productos y notas. Cada línea muestra el precio de la escala, su importe y **cuánto se reservaría y cuánto quedaría por conseguir** con el stock de esa ubicación. Es solo una vista previa: core recalcula todo al guardar.
- **Pedidos** (`/pedidos`): de a 30, del más nuevo al más antiguo, con filtros por número y estado.
- **Detalle** (`/pedidos/12`): líneas con lo reservado, lo despachado, lo cerrado y lo por conseguir; total, pagado y por cobrar; registrar un pago; cerrar lo que falta; anular; y la nota de venta.

Todas se probaron en el navegador a 360 px con un usuario y datos ficticios (08/12).

### Decisiones de las pantallas
| Decisión | Por qué |
| --- | --- |
| Router propio de ~80 líneas (`router.ts`) en vez de una librería | Son 6 pantallas. Cada una tiene su dirección, así funcionan el botón "atrás" del celular, recargar y compartir un enlace |
| **Sin TanStack Query, React Hook Form ni Zod** (docs/04 los proponía) | Con 6 pantallas y formularios cortos, `useLoad` (≈50 líneas) y `useState` alcanzan, y hay menos que aprender y mantener (KISS/YAGNI). Disparador para sumarlos: cuando haya caché compartida entre pantallas o formularios largos con muchas validaciones (semana 7 o después) |
| `useLoad(clave, cargar)` | Guarda cada respuesta con la clave que la pidió: si la persona escribe otra cosa antes de que llegue, la respuesta vieja se ignora. El estado cambia solo cuando llega la respuesta (no dentro del efecto), como pide el lint de React |
| Enter no envía el formulario del pedido (`blockEnterSubmit`) | En el celular, la tecla "Ir" en el buscador de productos **confirmaba el pedido** a medias. Ahora solo lo confirma el botón |
| Aviso al salir de un borrador (`useLeaveGuard`) | Un pedido a medio escribir no se pierde por tocar "volver" (el de la pantalla o el del celular) o recargar sin querer. Después de guardar, `navigate(..., { force: true })` no pregunta |
| Una presentación por línea | Core acepta cada presentación una sola vez por pedido. Al agregar el mismo producto otra vez se elige la siguiente presentación libre, y las ya usadas aparecen deshabilitadas |
| Si al confirmar **no llega la respuesta** (sin señal, servidor caído), el formulario se bloquea | El pedido pudo guardarse. Reintentar lo envía **igual y con la misma clave**: no se duplica. Si se pudiera editar y reenviar con la misma clave, core devolvería el pedido original y los cambios se perderían sin aviso. Para cambiarlo, primero se revisa en "Pedidos" |
| La nota de venta en **dos toques**: "Nota de venta (PDF)" y luego "Compartir" o "Descargar" | El PDF se pide con el token (no es un enlace público). El iPhone solo deja compartir **justo después de un toque**, no después de esperar una descarga: por eso compartir es un segundo toque. Si el celular no puede compartir archivos, queda "Descargar" |
| El pago no se borra si falla | Así la persona corrige o reintenta sin volver a escribirlo |
| "Solo mis pedidos" se recuerda en el celular (`localStorage`) | La primera vez viene marcado para quien crea pedidos (vendedor, dueño) y desmarcado para el almacén, que si no vería la lista vacía; el dueño lo desmarca una vez. Es lo **único** que se guarda en el navegador (un sí/no); el token sigue solo en memoria |
| Si una llamada a core responde 401, se renueva la sesión y se reintenta **una vez** | Un celular que durmió más de 15 minutos tiene el token vencido; antes la pantalla decía "Tu sesión terminó" aunque la sesión seguía. `coreClient` guarda una copia de cada petición (el cuerpo solo se puede leer una vez) para reenviarla con el token nuevo. Si la sesión de verdad terminó, vuelve a la pantalla de inicio de sesión |

**Pagos sin duplicados (DT-9, 23/12):** cada pago lleva su `Idempotency-Key`. Si no llega la respuesta, la clave se conserva y reintentar es el **mismo** pago; si se guardó o el sistema lo rechazó, el siguiente lleva una clave nueva.

### Módulos, inicio y despachos (23/12)
- **Un solo lugar para el menú:** `modules.ts` dice qué permiso abre cada opción. Agregar una pantalla es agregar una línea ahí y una en `router.ts`. Ocultar una opción es comodidad: **la que protege es la API**.
- **Inicio:** cada cifra se pide solo si el usuario puede verla, y al tocarla abre su pantalla.
- **Por despachar** (`/despachos`) y **Entregas** (`/entregas`) se agrupan en Atrasados, Hoy, Sin fecha, Mañana y Próximos.
- **Despachar** (`/despachos/12`, el número es del pedido): envía las cantidades que la persona ve. Si no llega respuesta, solo permite reintentar igual, con la misma clave.
- **Entrega** (`/entregas/5`, el número es del despacho): salir, registrar la entrega con lo rechazado en unidades, y cobrar.
- **Google Maps** es un enlace: sin clave, sin costo. Google recibe solo la dirección. No aparece en los pedidos por agencia, porque la dirección es la del cliente y no la de la agencia.

### Personas: clientes, proveedores y usuarios (23/12)
| Dirección | Pantalla | Permiso |
| --- | --- | --- |
| `/clientes`, `/clientes/nuevo`, `/clientes/12` | Buscar, crear y editar clientes | `customer.manage` |
| `/proveedores`, `/proveedores/nuevo`, `/proveedores/3` | Igual, para proveedores. El RUC queda fijo después de crear | `supplier.manage` |
| `/usuarios`, `/usuarios/nuevo`, `/usuarios/<uuid>` | Crear usuarios, darles perfiles y permisos, nueva contraseña, desbloquear | `user.manage` |

| Decisión | Por qué |
| --- | --- |
| Se envía **solo lo que cambió** (`changedFields`) | Si dos personas editan al mismo cliente, guardar un teléfono no deshace la dirección que la otra acaba de corregir |
| Nada se borra: se **desactiva** | Los pedidos viejos siguen apuntando a esa persona. Se puede volver a activar |
| La contraseña inicial se **genera al azar** y se muestra una sola vez | El sistema guarda solo su *hash* (una huella que no se puede revertir). No usa letras que se confunden en papel (`0`/`o`, `1`/`l`) |
| Un permiso adicional que el perfil ya incluye deja de ser adicional (`toggleProfile`) | Si no, al quitar el perfil más adelante la persona conservaría ese permiso sin que nadie lo note |
| No puedes desactivarte a ti mismo desde la pantalla | Te quedarías fuera. La API además impide quedarse sin ningún administrador |
| Si no llega la respuesta al **crear**, pide revisar la lista antes de reintentar | Un cliente sin documento podría quedar duplicado. Al editar no hace falta: guardar dos veces deja los mismos datos |
| "Cambiar mi contraseña" (`/mi-contrasena`) está fuera de `modules.ts` | La tienen todos: no depende de un permiso. La contraseña inicial la conoce el dueño, así que cada uno pone la suya |
| Respuestas `204` (sin contenido) | `unwrap` las acepta como éxito: así responden "desbloquear" y "cambiar contraseña" |

Los formularios revisan los datos antes de enviar (DNI de 8 dígitos, RUC de 11, contraseña de 12 caracteres), pero es una ayuda: **quien decide es la API**.

### Almacén, parte 1: productos y precios (23/12)
| Dirección | Pantalla | Permiso |
| --- | --- | --- |
| `/productos`, `/productos/nuevo`, `/productos/12` | Buscar y filtrar por categoría; datos, presentaciones, precios y stock mínimo | `catalog.manage` (precios: `price.edit`; costo: `cost.view`) |
| `/categorias` | Categorías y marcas | `catalog.manage` |
| `/ubicaciones` | Tiendas y almacenes | `location.manage` |

| Decisión | Por qué |
| --- | --- |
| En la ficha, **cada tarjeta guarda por su cuenta** | Cambiar un precio no obliga a revisar todo el producto. El aviso de "cambios sin guardar" acepta varios formularios a la vez (`leaveGuards` en `router.ts`) |
| Al crear un producto se pasa a su ficha | Sin precio no se puede vender, y la pantalla lo avisa |
| Los montos se revisan **como texto** (`amount`) y aceptan coma o punto | Un `float` puede cambiar los céntimos. Quien calcula es la API, con `NUMERIC` |
| Si el precio **sube** al comprar más, avisa pero deja guardar | Casi siempre es un error de tipeo, pero lo decide el dueño |
| SKU, unidad base y las unidades de una caja no se editan | El stock y los pedidos ya se cuentan con ellos. Si están mal: desactivar y crear otro |
| Sin `cost.view`, el costo ni se muestra ni se envía | La API no lo devuelve; enviarlo daría 403 |

### Almacén, parte 2: ingresos, transferencias y ajustes (24/12)
| Dirección | Pantalla | Permiso |
| --- | --- | --- |
| `/ingresos`, `/ingresos/nuevo` | Mercadería de un proveedor: el stock sube al registrar | `stock.receive` |
| `/transferencias`, `/transferencias/nuevo` | Mover lo disponible entre ubicaciones | `stock.transfer` |
| `/ajustes`, `/ajustes/nuevo` | Proponer una corrección; el dueño la aprueba o la rechaza ahí mismo | `adjustment.request` (decidir: `adjustment.approve`) |

| Decisión | Por qué |
| --- | --- |
| Un solo marco para los tres formularios (`OneTimeForm`) | Los tres mueven stock y no se pueden editar: piden confirmación, llevan una `Idempotency-Key` y, si no llega la respuesta, solo dejan **reintentar igual** |
| Ninguna ubicación viene elegida | Registrar en el lugar equivocado es difícil de notar después |
| En un **conteo** se escribe lo contado, no la diferencia | La pantalla calcula `contado − físico`. Pedir un número con signo invita a equivocarse |
| El conteo se compara con el **físico**, no con lo disponible | Lo reservado para pedidos sigue en el estante |
| En una transferencia se suma todo lo del mismo producto (2 docenas + 5 unidades) antes de compararlo con lo disponible | Cada línea por separado podría caber y juntas no |
| "Ajustes por aprobar" en el inicio | Sin ese aviso, el dueño no sabría que alguien espera su decisión |

### Venta al por mayor: cajones y docenas (24/12)
Pedido del dueño: se vende por mayor, y nadie en la tienda cuenta en unidades. El stock **se sigue guardando en unidades** (regla de la unidad base); lo que cambia es cómo se muestra y cómo se escribe.

| Decisión | Por qué |
| --- | --- |
| "3 cajones + 2 docenas" lo arma la pantalla (`packed` en `units.ts`), no la API | Es presentación, no una regla. La API da las unidades y las presentaciones, y la misma función sirve para consultar, contar y transferir |
| Medio cajón y cuarto de docena **se venden, pero no se usan para contar** | Nadie dice "1 cajón + 1 medio cajón + 2 docenas". Se reconocen por el nombre (empiezan con medio, media o cuarto) |
| El conteo tiene una casilla por cajón, docena y unidad | Multiplicar a mano (3 × 144 + 2 × 12) es donde más se falla |
| "Avisar que abrí un cajón" está en Consultar stock (`stock.read`) | Lo puede hacer cualquiera. El dueño y el almacén ven la lista en `/cajones` (`kardex.read`), y el dueño además los de hoy en su inicio |

Para vender solo por mayor, la UNIDAD se deja **sin precio**: existe para contar, pero no aparece al vender.

### Colores y logo (23/12)
Los colores de la tienda están en un solo lugar, `src/index.css`: `brand` (azul: cabecera y botones), `brand-dark` (al presionar) y `accent` (amarillo: franjas y bordes). El amarillo **no se usa para texto**, porque sobre blanco no se lee. Las advertencias siguen en ámbar y los errores en rojo.

**El logo no está en el repo**, porque identifica al negocio y el repo es público. Va en `infra/brand/logo.png`, carpeta que Git ignora; hay que copiarlo a mano en cada servidor. El gateway lo sirve en `/brand/logo.png` y core lo imprime en la nota de venta (`BUSINESS_LOGO_PATH`). Si el archivo no está (desarrollo, CI), `Logo.tsx` muestra "Almacén" y la nota sale sin logo.

## En producción: el gateway sirve el frontend
`frontend/Dockerfile` tiene dos etapas: Node compila (`npm ci` + `npm run build`) y la imagen final es **solo Caddy con los archivos** de `dist/`. Node no viaja a producción.

| Regla de Caddy | Por qué |
| --- | --- |
| `Content-Security-Policy` solo para la página | El navegador solo ejecuta scripts de este mismo sitio: si alguien lograra inyectar HTML, su script no corre (freno al XSS). No se aplica a `/api/*/docs`, que carga Swagger desde un CDN |
| `/assets/*` con caché de un año | Sus nombres llevan un *hash* (`index-CiJJBz4F.js`): un archivo nuevo tiene otro nombre |
| La página con `no-cache` | Siempre se pregunta si hay versión nueva |
| Cualquier otra ruta devuelve `index.html` | `/pedidos` es una pantalla de la app, no un archivo |
| `/api/<desconocido>` responde 404 | Nunca la página por error |

## Comandos (desde `frontend/`)
| Comando | Qué hace |
| --- | --- |
| `npm ci` | Instala exactamente lo de `package-lock.json` (como `uv sync --locked`) |
| `npm run dev` | Servidor de desarrollo en `http://localhost:5173`, con recarga al guardar. Reenvía `/api` al gateway, así que Compose debe estar levantado |
| `npm test` | Tests |
| `npm run lint` · `npm run format` | Revisión y formato |
| `npm run build` | Revisa los tipos y genera `dist/` |
| `npm run api:types` | Regenera los tipos después de cambiar la API de auth o de core |

**Rutina antes de cada commit:** `npm run format` → `npm run lint` → `npm test` → `npm run build`.
