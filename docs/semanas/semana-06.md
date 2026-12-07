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
- [ ] PR fusionado

## Pedidos, parte 2
- [x] Nota de venta en PDF A4 (HU-25), con los datos del negocio desde `infra/.env` (`BUSINESS_*`; en el repo solo valores ficticios); 3 tests nuevos, 100 en core (07/12)
- [ ] Cuando el dueño los entregue: poner sus datos reales y su logo en `infra/.env` (nunca en el repo)
- [ ] Pantallas del celular: consultar stock, crear pedido, lista y detalle
- [ ] PR fusionado

## Pendientes que vienen de la semana 5
- [ ] Staging (T-14): bloqueado por N-03
- [ ] Entregar `Plantilla_Inventario_Inicial.xlsx` al dueño (N-07)
- [ ] Pregunta al dueño: horas del resumen de WhatsApp

## Notas
