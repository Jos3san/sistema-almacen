# Semana 6 (07/12 – 13/12) · Capa 5: Pedidos

Objetivo: los pedidos en core (crear con reserva, faltantes que se asignan solos al entrar stock, modificar, cerrar faltantes, anular, pagos, nota de venta en PDF, por conseguir) y **las primeras pantallas del celular**.
Marca `[x]` cada punto al terminarlo y anota en "Notas" lo que te costó o aprendiste.
Acuerdo de trabajo (01/12): Claude escribe el código y lo explica; Jossan maneja Git (rama, commits, push, PR, merge) y revisa.

Diseño: `docs/09-modelo-fisico.md` (sección "Pedidos y pagos"). Historias: `docs/07-backlog.md` (HU-21 a HU-27).

## D4 · Modelo físico de pedidos
- [x] Tablas, reserva sin romper el orden de bloqueo, operaciones, API y permisos (07/12)
- [x] Decisiones aprobadas el 07/12: la nota de venta lleva el número del pedido; se cobra según lo que el cliente se lleva (**caja abierta**: lo que no completa la presentación se expresa de la presentación más grande a la más chica, cada una con su precio; 12 lápices se cobran como 1 docena); los pagos solo se agregan y un error se corrige con un pago negativo
- [ ] Pregunta al dueño: H-9 (misma presentación que baja de escala al cerrar faltantes; propuesta: recalcular)
- [ ] Pregunta al dueño: qué más lleva la nota de venta (dirección, teléfono, cuenta de Yape) y su logo; confirmar el pie "Este documento no es un comprobante de pago"

## Riesgo de calendario (07/12)
Hasta hoy solo existe la pantalla de login: catálogo, stock y pedidos tienen API pero no pantallas, y docs/04 dice que el frontend "se construye junto con cada capa". Decisión de Jossan (07/12): **pantallas críticas primero**.

| Cuándo | Pantallas |
| --- | --- |
| Semana 6 | Celular del vendedor: consultar stock (UC-10), crear pedido (UC-16), lista y detalle de pedidos con la nota de venta |
| Semana 7 | Despachos (almacén y repartidor); subir los Excel del catálogo y del inventario inicial (los necesita la carga del 21/12); formularios simples para el dueño y almacén (ingresos, ajustes, usuarios) |

Si no alcanza, se recorta en el orden de docs/04 (transferencias, luego pagos detallados), no la calidad.

## Pedidos, parte 1 (API)
- [x] Módulo `core.orders` y `stock/public.py`; contratos de import-linter (el stock no conoce a pedidos: dependencia invertida)
- [x] Crear pedido idempotente con reserva y número sin saltos (HU-21)
- [x] Asignación de faltantes al entrar stock, del más antiguo al más nuevo (HU-22), y liberación del más nuevo ante un ajuste negativo (decisión 2 del stock)
- [x] Modificar, cerrar faltantes con caja abierta y anular (HU-23, HU-24)
- [x] Pagos y estado de pago (HU-26), con el permiso nuevo `payment.correct` para el pago negativo; productos por conseguir (HU-27)
- [x] Tests: 20 nuevos, incluidos concurrencia, reserva = suma de las líneas y numeración sin saltos; 97 en core y 41 en auth, todos en verde (07/12)
- [x] PR fusionado (#55)

## Pedidos, parte 2
- [x] Nota de venta en PDF A4 (HU-25), con los datos del negocio desde `infra/.env` (`BUSINESS_*`; en el repo solo valores ficticios); 3 tests nuevos, 100 en core (07/12)
- [ ] Cuando el dueño los entregue: poner sus datos reales y su logo en `infra/.env` (nunca en el repo)
- [x] PR de la nota de venta fusionado (#56)

## Pantallas del celular y revisión del 08/12
- [x] Consultar stock, nuevo pedido, lista de pedidos y detalle con pagos, cerrar faltantes, anular y nota de venta (UC-10, UC-16, UC-18, HU-25); probadas a 360 px con datos ficticios
- [x] Tipos de core generados desde su OpenAPI y revisados por la CI (DT-7)
- [x] Revisión de lo hecho (08/12), todo arreglado con tests:
  - [x] Enter en un campo confirmaba el pedido a medias
  - [x] Compartir la nota en iPhone: ahora en dos toques (preparar y compartir o descargar)
  - [x] Un pago que fallaba borraba el monto escrito
  - [x] La búsqueda no encontraba "Lápiz" escribiendo "lapiz" (productos, clientes y proveedores)
  - [x] El mismo producto dos veces con la misma presentación daba un error genérico
  - [x] Con el token vencido (celular dormido) decía "Tu sesión terminó": ahora renueva y reintenta
  - [x] Sin respuesta al confirmar, editar y reenviar perdía los cambios: ahora se bloquea y solo se reintenta igual
  - [x] Cerrar faltantes cobraba con los precios del día, no con los del pedido (regla 6): migración `price_tiers`
  - [x] Una presentación desactivada no dejaba bajar la cantidad de un pedido abierto
  - [x] Un pago y una anulación simultáneos: ahora el pago bloquea el pedido
  - [x] Cantidad × factor gigante daba error 500: ahora 422
  - [x] "Solo mis pedidos" se recuerda por celular; lista paginada; aviso antes de perder un borrador
- [x] Tests: 105 en core (5 nuevos) y 52 en el frontend (44 nuevos), todos en verde (08/12)
- [x] Segunda verificación (08/12): el pago bloquea solo la fila del pedido (regla 11), la búsqueda trata `%`, `_` y `\` como texto, un rechazo (4xx) desbloquea el pedido sin respuesta, y "Descargar" crea el enlace del PDF solo al tocarlo
- [x] PR fusionado (#58)
- [ ] Pregunta al dueño (junto con H-9): al pasar a una presentación más chica que no estaba en el pedido, ¿precio del día o del pedido?
- [x] DT-9: `Idempotency-Key` en los pagos, antes de producción (23/12, con los despachos)

## Pendientes que vienen de la semana 5
- [ ] Staging (T-14): bloqueado por N-03
- [ ] Entregar `Plantilla_Inventario_Inicial.xlsx` al dueño (N-07)
- [ ] Pregunta al dueño: horas del resumen de WhatsApp

## Notas
