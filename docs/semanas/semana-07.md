# Semana 7 (desde el 23/12) · Capa 6: Despachos

Objetivo: sacar del almacén lo reservado, entregarlo y registrar lo rechazado. Después, producción.
El plazo del 19/12 pasó sin despachos ni producción: **falta acordar la fecha nueva con el dueño**.

Diseño: `docs/09-modelo-fisico.md` (sección "Despachos"). Historias: `docs/07-backlog.md` (HU-28 a HU-32).

## CI
- [x] Caddy compilado con librerías corregidas; sin excepciones de Trivy (23/12)
- [ ] PR fusionado

## Despachos, parte 1 (API)
- [x] Diseño y decisiones aprobadas (23/12): el rechazo mantiene el precio; agencia exige repartidor
- [x] Bandeja y en preparación (HU-28); despachar total, parcial o cerrando el resto (HU-29)
- [x] En camino (HU-31); entrega con rechazo (HU-32)
- [x] Lista de repartidores en auth; el repartidor solo ve lo suyo
- [x] DT-9: pagos con `Idempotency-Key`
- [x] Colores azul y amarillo, y logo fuera del repo
- [x] Menú por módulos, inicio con resumen (RF-47) y pantalla "Por comprar" (RF-24, RF-41)
- [x] Fecha de entrega opcional (RF-44)
- [x] Pantallas: por despachar, despachar, entregas y entrega con Google Maps (RF-45), probadas a 360 px y en computadora con datos ficticios
- [ ] PR fusionado

## Pendiente
- [x] Pantallas de Personas (etapa 2): clientes, proveedores y usuarios, probadas a 360 px y en computadora con datos ficticios
- [x] Cada usuario cambia su propia contraseña ("Mi contraseña"); cambiarla ya no cierra por error la sesión nueva
- [x] Almacén, parte 1 (etapa 2): productos, presentaciones, precios, stock mínimo, categorías, marcas y ubicaciones. No se puede desactivar algo que tiene stock
- [x] Almacén, parte 2 (24/12): ingresos, transferencias y ajustes con aprobación. Un reintento ya no puede mover el stock dos veces
- [x] Venta al por mayor (24/12, respuestas del dueño): stock y conteo en cajones y docenas, y aviso de cajón abierto
- [ ] Pantalla del kardex (historial de movimientos de un producto): la API ya existe
- [ ] Almacén, parte 3: carga desde Excel
- [ ] Forma de subir los Excel del negocio
- [ ] Decidir HU-30 (registro de despachos en papel): propuesta, después de producción
- [ ] Preguntas al dueño: N-03 (servidor y dominio), H-9, y si devuelve parte de una docena se cobra en proporción
- [ ] Servidor, HTTPS, backups y monitor (T-14 a T-18)

## Módulos y vistas por usuario (pedido de Jossan, 23/12) · PROPUESTA, por aprobar
La aplicación se organiza como un ERP: el menú muestra módulos, y cada usuario ve solo los que sus permisos le abren. Ocultar es comodidad; **quien protege es la API**, que revisa el permiso en cada llamada.

| Módulo | Qué contiene | Quién lo ve (perfil inicial) |
| --- | --- | --- |
| Personas | Clientes, proveedores y usuarios | Dueño: todo. Vendedor: solo clientes |
| Pedidos | Nuevo pedido, lista, nota de venta y registrar el pago de cada pedido | Dueño y vendedor. Almacén: solo consultar |
| Almacén | Stock, productos, ingresos, transferencias, ajustes y "Faltantes por comprar" | Dueño y almacén. Vendedor: solo consultar stock. "Faltantes por comprar": hoy solo el dueño (`report.view`) |
| Despachos | Pedidos por despachar, despachos en curso, entrega, rechazo y cobro al entregar | Dueño: todo. Almacén: prepara y despacha. Repartidor: solo los suyos |
| Finanzas | Ventas, todos los pagos juntos, por cobrar y compras aproximadas | Solo el dueño |

Son módulos de la **pantalla**. No cambian los servicios: usuarios sigue en auth y clientes en core; "Personas" los junta en el menú.

**Finanzas necesita un dato que hoy no existe:** el ingreso de mercadería guarda cantidades, no costos. Propuesta: costo opcional por línea del ingreso; si falta, se usa el costo del producto y el total se marca como aproximado. Ese costo solo lo ve quien tiene `cost.view`. Los costos estaban fuera de la versión 1 (docs/entrevista/resultados.md): confirmar el cambio con el dueño.

### Funciones agregadas (23/12)
| Etapa | Qué entra |
| --- | --- |
| 1. Menú y despachos | Menú por módulos; inicio con resumen (RF-47); pantallas de despachos con fecha de entrega (RF-44) y Google Maps (RF-45). **Hecha el 23/12** |
| 2. Personas y Almacén | Pantallas necesarias para que el negocio cargue sus datos. **Personas hecha el 23/12** |
| 3. Producción | Servidor, HTTPS, backups y monitor |
| 4. Finanzas y reportes | Dashboard del dueño (RF-48), más vendidos y sugerencia de compra (RF-27) |

- **Google Maps:** un enlace con la dirección del cliente, sin clave ni costo. Google recibe esa dirección al abrirlo, nunca el nombre ni el teléfono.
- **Sugerencia de compra:** al inicio usa el stock mínimo y los faltantes de pedidos; las ventas pasadas se suman cuando haya algunas semanas de historia.
