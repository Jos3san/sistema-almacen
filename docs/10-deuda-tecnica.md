# Deuda técnica y mejoras diferidas (con disparadores)

Mejoras que **sabemos** que harán falta, pero que **todavía no** se justifican. Hacerlas antes de tiempo suma complejidad que hay que entender y mantener sin necesitarla (YAGNI, docs/06 D1.11); olvidarlas la hace más cara después.

Por eso cada una tiene un **disparador**: la señal concreta de que llegó su momento. En cada retrospectiva (docs/00, sección 7) se revisa esta tabla: si un disparador se encendió, la mejora entra al backlog de esa semana.

Origen: auditoría del 25/11/2026.

## Mejoras con disparador
| # | Mejora | Por qué hará falta | Disparador | Estado |
| --- | --- | --- | --- | --- |
| DT-1 | Límites entre módulos de core verificados en la CI (*import-linter*) | ADR-0003 promete poder separar catálogo, stock, pedidos y despachos en servicios; sin una regla automática, un módulo puede terminar usando las tablas de otro | Nace el **segundo módulo de negocio** de core (stock, semana 5) | **Disparado el 02/12**: en curso con el stock |
| DT-2 | Tabla `outbox_event` (ADR-0004) | Notificaciones, reportes e integraciones escucharán eventos ("stock bajo", "pedido entregado") sin tocar la lógica de negocio | Cuando exista el **primer servicio que necesite reaccionar a un hecho en el momento** (por ejemplo, integraciones). El aviso de stock mínimo por WhatsApp **no** lo necesita: es un resumen programado 3 veces al día que consulta el stock actual (aclaración del 02/12) | Pendiente |
| DT-3 | Librería de observabilidad (logs JSON y middleware) | Hoy hay 2 copias (core y auth); mantener más copias a mano termina en diferencias | **Regla de tres**: aparece un **tercer servicio** | Pendiente |
| DT-4 | Un solo PostgreSQL por sesión de tests | Cada archivo de tests de core levanta su contenedor; con más módulos la CI se alarga | La CI pasa de **~5 minutos** | Pendiente |
| DT-5 | Imágenes publicadas en GHCR con versión (`core:0.4.0`) | Desplegar exactamente lo probado y volver a la versión anterior en segundos | **Primer despliegue a staging** (T-14, semana 5) | Pendiente |
| DT-6 | Límite de intentos de login por IP en el gateway | Hoy se bloquea por usuario; un atacante puede probar una contraseña en muchos usuarios | **Antes de exponer** el sistema a internet (staging) | Pendiente |
| DT-7 | Cliente TypeScript generado desde OpenAPI | Si cambia un campo de la API, el frontend no compila en vez de fallar en el celular | **Primera pantalla** del frontend (T-13) | **Hecha el 07/12** con auth (`openapi-fetch` + tipos generados); core se sumó el 08/12 con las pantallas del celular (la CI revisa los dos) |
| DT-8 | Versiones escritas dentro de comandos de la CI (`aquasec/trivy:0.76.2`, `pip-audit@2.10.1`) | Dependabot no las ve | **Cada retrospectiva**: revisarlas a mano | Recurrente |
| DT-9 | ~~Los pagos no llevan `Idempotency-Key`~~ | **Resuelto el 23/12** con los despachos: el pago exige la clave; un reintento devuelve el mismo pago | Hecho |
| DT-10 | Sin TanStack Query, React Hook Form ni Zod en el frontend (docs/04 los proponía) | Con 6 pantallas, `useLoad` y `useState` alcanzan; sumar librerías sería más que aprender y mantener | Caché compartida entre pantallas o formularios largos con muchas validaciones | Diferida (08/12) |
| DT-11 | Al desactivar un producto o una ubicación se revisa solo el stock físico | Si hay un despacho en camino y el cliente rechaza algo, vuelve a un producto inactivo, que no sale en "Consultar stock". Tampoco avisa si hay pedidos esperando ese producto. No se pierde nada: al reactivarlo reaparece | Ocurre una vez, o el negocio empieza a desactivar productos seguido | Pendiente (23/12) |

## Riesgos que no son técnicos (auditoría del 25/11)
| # | Riesgo | Acción |
| --- | --- | --- |
| R-1 | Alcance sin firmar (N-01 venció el 08/11) | Jossan pide la confirmación del dueño, aunque sea por escrito informal |
| R-2 | Jossan debe poder mantener el sistema, no solo usarlo | 25/11: él escribe lo que repite un patrón (hizo clientes guiado). **01/12: decide que Claude escriba el código y él maneje Git**, por el calendario. Riesgo aceptado conscientemente; se revisa después de producción. Mitigación: guías en `docs/codigo/` |
| R-3 | El calendario supone más horas de las disponibles | Revisar en cada retrospectiva; recortar alcance antes que calidad (docs/04) |

## Cómo se usa
- Al cerrar cada semana: revisar los disparadores y mover a "En curso" lo que corresponda.
- Una mejora hecha pasa a "Hecha (PR #N)" y, si cambió una decisión, tiene su ADR.
- Cualquier atajo que tomemos a propósito (por ejemplo, copiar código para no adelantar una abstracción) se anota aquí con su disparador.
