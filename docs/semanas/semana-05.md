# Semana 5 (30/11 – 06/12) · Capa 4: Stock

Objetivo: el stock en core (saldos, kardex, ingresos, transferencias, ajustes con aprobación, inventario inicial) y el primer despliegue a staging.
Marca `[x]` cada punto al terminarlo y anota en "Notas" lo que te costó o aprendiste.
Acuerdo de trabajo (01/12): Claude escribe el código y lo explica; Jossan maneja Git (rama, commits, push, PR, merge) y revisa.

Diseño: `docs/09-modelo-fisico.md` (sección "Stock"). Historias: `docs/07-backlog.md`. Guía del código: `docs/codigo/core.md` (sección "Stock").

## D4 · Modelo físico del stock
- [x] Tablas, restricciones, reglas, API y permisos (02/12)
- [x] Decisiones aprobadas el 02/12: códigos de movimiento en inglés; un ajuste negativo por debajo de lo reservado se aprueba y **el pedido más nuevo pierde su reserva primero** (se implementa en la semana 6); import-linter; **sin outbox** (el aviso de WhatsApp es un resumen 3 veces al día); plantilla mínima de inventario inicial; el saldo es un caché del kardex
- [ ] Pregunta al dueño: horas exactas del resumen de WhatsApp (inicio del día, mediodía y tarde-noche)

## Stock, parte 1 (HU-15 a HU-20)
- [x] Fachada `catalog/public.py` y contratos de import-linter en la CI (DT-1)
- [x] Una sola forma de cambiar el stock: `apply_movements()` con `SELECT ... FOR UPDATE` en orden fijo y reintento ante *deadlock*
- [x] Ingresos (HU-16), transferencias de lo disponible (HU-17), ajustes que solo mueven al aprobarse (HU-18, HU-19)
- [x] Consulta de stock con equivalencias y stock bajo (HU-15) y kardex (HU-20)
- [x] `core_app` no puede modificar ni borrar el kardex; `CHECK` contra negativos
- [x] 12 tests, incluido el de concurrencia (10 a la vez con 5 disponibles: pasan exactamente 5) y saldo = suma del kardex; 66 en core, 22 en auth y 15 en libs, todos en verde
- [x] PR fusionado (#40, 03/12)

## Stock, parte 2 (HU-14)
- [x] Inventario inicial desde Excel: plantilla mínima (SKU o código de barras + cantidad contada), `dry_run`, todo o nada, uno por ubicación
- [x] Lectura de Excel compartida en `core/excel.py`; corregido un error 500 de la importación del catálogo con números imposibles (`Infinity`)
- [x] 11 tests nuevos; 77 en core
- [ ] Entregar `Plantilla_Inventario_Inicial.xlsx` al dueño para el conteo de diciembre (N-07)
- [x] PR fusionado (#42, 03/12)

## Staging (T-14)
- [ ] Bloqueado: el dueño debe aprobar servidor y dominio (N-03)

## Pendientes que vienen de la semana 3
- [x] HU-04 Gestionar usuarios y permisos (#23): API en auth con auditoría; 19 tests nuevos, 41 en auth (03/12)
- [ ] PR de HU-04 fusionado
- [x] HU-06 Pantalla de login y T-13 Base del frontend (#25, #28): React + TypeScript + Tailwind, sesión con renovación automática, tipos generados desde la API (DT-7), CSP; probado en el navegador a 360 px (07/12)
- [ ] PR del frontend fusionado
- [ ] Agregar `frontend / lint, tests and build` y `gateway / Docker image` al ruleset `proteger-main`

## Riesgos abiertos
- Regla 14 ("un despacho tardío se registra igual") choca con físico ≥ 0: se resuelve en la semana 7 con despachos.

## Notas
