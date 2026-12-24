# Sistema de Almacén, Pedidos y Despachos (Librería)

## Contexto
- Sistema web a medida para una librería real (cliente; sus datos reales no se publican): almacén, stock, pedidos de vendedores y despachos, **hasta la nota de venta**.
- **No incluye facturación electrónica** (boletas/facturas SUNAT): el negocio ya tiene un sistema aparte para eso.
- Es también un **proyecto de portafolio** del desarrollador (Jossan, perfil Infra TI → Cloud → Platform/MLOps). Debe mostrar buena arquitectura, DevOps, tests y documentación.
- Debe ser accesible desde cualquier lugar (web, responsive; vendedores usan el celular).
- Se construye **por capas** (ver `docs/04-arquitectura-y-roadmap.md`).

## Estado actual (23/12/2026)
- Entrevista respondida, consolidada y evaluada: `docs/entrevista/resultados.md`. Docs 01–05 actualizados con sus resultados. No inventar datos del negocio que no estén ahí: preguntar.
- Negocio: varias ubicaciones de stock (tiendas y almacenes), unos cientos de productos, un equipo pequeño (dueño, vendedores, repartidores), decenas de pedidos al día y unas 4 veces más en campaña. **Cifras reales solo en `D:/proyectoLibreria-privado`** (fuera del repo); los docs del repo usan valores genéricos o ficticios.
- **Plazo: MVP listo ≈ 19/12/2026**; el negocio carga datos la última semana de diciembre; producción en enero 2027. Calendario semanal en docs/04, **replanificado el 14/11 (opción A)**: se mantiene el 19/12, los reportes pasan a enero y la semana 7 junta despachos y producción. Ante atrasos se recorta alcance, no calidad.
- Desarrollo con productos de prueba (los datos reales los carga el negocio).
- Semana 1 cerrada el 05/11 (B5, tablero, movido a la semana 3): `services/core` con `GET /health`, test y Ruff, fusionado por el PR #1. Flujo de trabajo: rama → PR → merge con rebase (`main` protegida). Semana 2: T-05 (imagen Docker de core) fusionada por el PR #2 el 07/11. Seguridad (OWASP + DevSecOps, T-20) y principios de código en docs/06 D1.10–D1.11. T-06 (Compose + PostgreSQL 18 + `/health/ready`) fusionada por el PR #4. T-07 (gateway Caddy en `http://localhost/api/core/`) fusionada por el PR #5. T-08 (CI con GitHub Actions) fusionada por el PR #6: el ruleset exige la CI y solo permite rebase. T-09 (logs JSON) fusionada por el PR #8. T-10 (Alembic + usuarios `core_owner`/`core_app` + contenedor `migrate`) fusionada por el PR #9: **semana 2 cerrada el 14/11**. Semana 3 (`docs/semanas/semana-03.md`): T-20 fusionada (PR #10); plantilla Excel lista (PR #17, se entrega el 23/11); tablero en GitHub Projects (issues #20–#28); T-11 `libs/security` + `GET /v1/me` en core (PR #29). Servicio auth (login, refresh, logout, primer dueño, T-12) fusionado (PR #32); HU-04, HU-06 y T-13 pasan a la semana 5. Semana 4 (`docs/semanas/semana-04.md`): D4 del catálogo en `docs/09-modelo-fisico.md` y módulo catálogo parte 1 en core (categorías, marcas, ubicaciones, productos, presentaciones, precios, stock mínimo, `audit_log` inmutable). Documento del cliente opcional (confirmado 25/11). Catálogo parte 2: clientes y proveedores (PR #38). Importación desde Excel (HU-10, 01/12): todo o nada, el SKU existente se actualiza, `dry_run` por defecto. Semana 5 (`docs/semanas/semana-05.md`): D4 del stock aprobado el 02/12 (sin outbox: el aviso de WhatsApp es un resumen 3 veces al día); stock parte 1 en core (saldos, kardex, ingresos, transferencias, ajustes con aprobación, una sola vía `apply_movements` con `FOR UPDATE`, test de concurrencia) e import-linter en la CI (DT-1). Stock parte 1 fusionada (PR #40). Inventario inicial desde Excel (HU-14, 03/12): una vez por ubicación y solo si no tiene stock. Fusionado (PR #42). Gestión de usuarios en auth (HU-04, 03/12) con auditoría (PR #43). Frontend (T-13, HU-06, 07/12): React + TS + Tailwind servido por el gateway con CSP, login con sesión renovada y tipos generados de la API. Frontend fusionado (PR #44). Semana 6 (`docs/semanas/semana-06.md`): D4 de pedidos aprobado el 07/12 (nota de venta = número del pedido; **caja abierta**: se cobra según lo que se lleva, de la presentación más grande a la más chica; pagos solo se agregan, el negativo exige `payment.correct`; pantallas críticas primero). Pedidos parte 1 en core (reserva, faltantes FIFO por dependencia invertida stock → pedidos, modificar, cerrar, anular, pagos, por conseguir). Pedidos parte 1 fusionada (PR #55). Nota de venta PDF (HU-25, fpdf2; datos del negocio en `BUSINESS_*` de `infra/.env`), fusionada (PR #56). Pantallas del celular (08/12): consultar stock, nuevo pedido, lista y detalle con pagos y nota de venta; router propio y `useLoad`, sin TanStack Query/RHF/Zod (DT-10); tipos de core generados y revisados por la CI. Revisión del 08/12 con 12 arreglos: búsqueda sin tildes, escala de precios congelada por línea (`order_lines.price_tiers`, regla 6), renovación del token ante 401, Enter no confirma, nota en dos toques (iPhone), pedido sin respuesta se bloquea. Pantallas del celular fusionadas (PR #58). **El 19/12 pasó sin despachos ni producción: falta acordar fecha nueva con el dueño.** Semana 7 (`docs/semanas/semana-07.md`): Caddy se compila con librerías corregidas; despachos parte 1 en core (23/12): bandeja, despacho en presentaciones completas, en camino, entrega con rechazo (mantiene el precio pactado), agencia con repartidor obligatorio, `GET /v1/couriers` en auth, DT-9 resuelto. Colores azul y amarillo; **el logo identifica al negocio: solo en `infra/brand/` (ignorado por Git), nunca en el repo**. Pantallas de despachos y entregas, menú por módulos tipo ERP (`frontend/src/modules.ts`), inicio con resumen, fecha de entrega opcional y "Por comprar" (23/12). Despachos fusionados (PR #67). Etapa 2: pantallas de Personas (clientes, proveedores, usuarios; 23/12). Personas fusionada con "Mi contraseña" (PR #68). Almacén parte 1 (23/12): productos, presentaciones, precios, mínimos, categorías, marcas y ubicaciones; lo que tiene stock no se desactiva. Almacén parte 2 (24/12): ingresos, transferencias y ajustes con aprobación; `Idempotency-Key` obligatoria en los tres. **Venta al por mayor (respuestas del dueño, 24/12):** basta el total; docenas sueltas valen igual que el cajón; las cantidades se muestran y se cuentan en cajones y docenas; abrir un cajón solo se avisa (`box_openings`, no mueve stock); la UNIDAD sin precio no se vende. Siguiente: carga desde Excel; luego producción, y al final Finanzas y reportes. Staging bloqueado por N-03.
- Repo público (portafolio): el dueño aceptó publicar el trabajo **sin ninguna información relevante del negocio** (nombre, dominio, direcciones, clientes, proveedores, precios, cifras reales): solo datos ficticios. Lo real va en `.env` o fuera del repo. La entrevista respondida no se sube.

## Decisiones tomadas
- Backend: **Python 3.13 + FastAPI** (ADR-0006): SQLAlchemy 2, Pydantic, Alembic, pytest + Testcontainers, Ruff, uv.
- Frontend: libre; propuesta React + TypeScript (Vite) + Tailwind.
- Base de datos: PostgreSQL.
- Arquitectura: el usuario quiere **microservicios** para que la falla de uno no detenga la operación y el sistema pueda crecer. Propuesta acordada como base (ver docs/04):
  - Un **servicio núcleo** Inventario + Pedidos + Despachos (comparten la transacción de stock), con módulos de límites estrictos.
  - Servicios separados para lo que puede fallar sin parar la operación: Auth, Notificaciones, Reportes, Integraciones.
  - Comunicación asíncrona por eventos (RabbitMQ o Redis Streams) con **patrón outbox**.
  - MVP solo con gateway + auth + core (ADR-0005); el resto después de salir a producción.
- Infra: Docker Compose, Caddy (HTTPS automático) como gateway, GitHub Actions, VPS al inicio; luego cloud (AWS/Azure) con Terraform. Una instancia PostgreSQL con una base por servicio.
- Seguridad: JWT RS256 firmado por auth y validado en cada servicio con la clave pública como archivo; access 15 min, refresh rotado 7 días (ADR-0007, docs/06).

## Reglas de negocio no negociables
1. El stock **nunca se edita**: todo cambio es un movimiento (kardex, solo inserciones).
2. Stock físico, reservado y disponible (= físico − reservado).
3. Confirmar pedido → reserva lo disponible (no hay aprobación); el resto queda por conseguir y se reserva al entrar stock (FIFO por pedido). Despachar → descuenta físico y reserva. Rechazo en la entrega → DEVOLUCION al stock.
4. Despachos parciales permitidos. Stock siempre en unidad base (presentaciones con factor).
5. Concurrencia: `SELECT ... FOR UPDATE` en orden por producto_id; CHECK en BD contra negativos.
6. Precios congelados en el pedido; numeración correlativa sin saltos (tabla contador en la misma transacción, no secuencias). Cantidades enteras en unidad base. Orden único de bloqueo: stock primero, luego líneas de pedido.
Detalle en `docs/03-modelo-datos-y-reglas.md`.

## Convenciones
- Código, nombres de API y commits en inglés; interfaz de usuario en español; moneda PEN; zona horaria America/Lima.
- Montos `NUMERIC(12,2)`, nunca float.
- Cada regla de negocio con su test automático.
- **Documentar el código**: cada módulo, función y test con *docstring* en inglés (qué hace y para qué; los endpoints la muestran en `/docs`). La explicación en español para aprender va en `docs/codigo/<servicio>.md` y se actualiza **en el mismo PR** que cambia el código.
- Decisiones de arquitectura en `docs/adr/`.
- Código por capas en cada módulo: `api` → `service` → `repository` (docs/06 D1.11); KISS y YAGNI antes que abstracciones.
- Seguridad: cada cambio respeta la tabla OWASP de docs/06 D1.10; cada endpoint protegido con tests 401/403.
- Secretos solo en `.env` (nunca en el repo).

## Cómo trabajar con el usuario
- Responder en español.
- Objetivo de aprendizaje: **DevOps y microservicios**. El proyecto sigue un ciclo de vida explícito (`docs/00-ciclo-de-vida.md`); explicar el "por qué" de cada práctica DevOps al aplicarla.
- Nivel: conoce el ciclo de vida del software en teoría, pero es **principiante en programación y DevOps**. Guiarlo paso a paso: explicar el concepto, que él ejecute el paso, verificar juntos el resultado. No generar grandes bloques de código sin explicarlos.
- Aprende haciendo: avanzar en pasos concretos y funcionales, una capa a la vez.
- Ser honesto con los trade-offs (p. ej. costo operativo de microservicios).
- **Acuerdo de trabajo (actualizado el 01/12):** prioridad = entregar a tiempo **sin desastres**. Desde el 01/12, por decisión de Jossan y por el calendario, **Claude escribe todo el código** (explicando qué hace y por qué) y **Jossan maneja Git** (ramas, commits, push, PR, merge) y revisa. Jossan escribió guiado el CRUD de clientes (25/11–27/11). Riesgo aceptado (auditoría R-2): Jossan depende de Claude para mantener el código; se mitiga con las guías de `docs/codigo/` y explicaciones en cada cambio. Revisar este acuerdo después de salir a producción.
- Mejoras diferidas y riesgos: `docs/10-deuda-tecnica.md`, con el disparador de cada una. No adelantar una mejora antes de su disparador (crecimiento orgánico); revisarlo en cada retrospectiva.

## Documentos
- `docs/00-ciclo-de-vida.md` — ciclo de vida (SDLC), flujo de trabajo y plan de aprendizaje DevOps
- `docs/01-resumen-y-alcance.md` — objetivos, alcance, roles
- `docs/02-requerimientos.md` — RF y RNF
- `docs/03-modelo-datos-y-reglas.md` — entidades y reglas
- `docs/04-arquitectura-y-roadmap.md` — stack, microservicios, calendario MVP, infra
- `docs/05-casos-de-uso.md` — actores, catálogo de casos de uso, hallazgos y detalle de los críticos
- `docs/06-diseno-tecnico.md` — ruta del diseño (D1–D7), arquitectura C4, seguridad, flujos, estructura del repo, seguridad OWASP y DevSecOps (D1.10), principios de código (D1.11), catálogo de permisos (D2)
- `docs/07-backlog.md` — backlog del MVP (D3): historias HU y técnicas T por semana; detalle completo hasta la semana 3
- `docs/08-glosario.md` — términos del negocio y siglas (agregar aquí toda sigla nueva)
- `docs/09-modelo-fisico.md` — modelo físico de la BD por módulo (D4): tablas, restricciones, reglas, API y permisos
- `docs/10-deuda-tecnica.md` — mejoras diferidas con su disparador y riesgos no técnicos (auditoría del 25/11)
- `docs/codigo/` — guía en español del código de cada servicio (estructura, archivos, funciones, comandos); `core.md` desde el 05/11, `infra.md` (Compose, Caddy y CI) desde el 07/11, `security.md` (libs/security) y `auth.md` desde el 21–22/11, `frontend.md` desde el 07/12
- `docs/entrevista/resultados.md` — resumen de la entrevista, decisiones, riesgos y pendientes
- `D:/proyectoLibreria-privado/Guia_Entrevista_Sistema_Almacen.xlsx` (**privado, fuera del repo**) — **entrevista respondida**: col. G = respuesta original; col. J–N = respuesta consolidada, decisión, RF/RNF, UC y alcance (fuente para generar documentos)
- `D:/proyectoLibreria-privado/docs-reales/` y `CLAUDE-real.md` — copia de los docs con las cifras reales del negocio (31/10/2026). Si un doc público cambia una decisión, actualizar también la copia privada si afecta a cifras reales.
- `docs/entrevista/Guia_Entrevista_Sistema_Almacen.xlsx` — plantilla en blanco generada por `build_guia.py`
- `docs/adr/` — decisiones de arquitectura (0001–0012)
- `docs/semanas/` — checklist de seguimiento por semana (qué está hecho, qué hace el usuario y qué se le muestra)
