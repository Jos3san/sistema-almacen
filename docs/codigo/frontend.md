# Guía del código: `frontend`

Explicación en español de la aplicación web (T-13, HU-06; docs/06 D1.2 y D1.3). Se actualiza **en el mismo Pull Request** que cambia `frontend/`.

Última actualización: 07/12/2026 · Semana 5 (base del frontend y pantalla de inicio de sesión).

## Qué es
La página que usan el dueño, los vendedores y los repartidores, primero en el celular. Es una **SPA** (*single page application*): el navegador descarga una sola vez el HTML, el JavaScript y el CSS, y después solo habla con la API.

| Herramienta | Para qué |
| --- | --- |
| **React** | Arma la pantalla a partir del estado ("si hay sesión, muestra el inicio") |
| **TypeScript** | JavaScript con tipos: muchos errores aparecen al compilar, no en el celular de un vendedor |
| **Vite** | Servidor de desarrollo con recarga instantánea y el *build* de producción (archivos minificados) |
| **Tailwind** | Estilos con clases cortas (`rounded-lg`, `p-4`) en el mismo componente |
| **openapi-fetch** + tipos generados | Llamadas a la API con los tipos de auth (DT-7, ver abajo) |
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
    ├── App.tsx         elige la pantalla: cargando, iniciar sesión o inicio
    ├── index.css       carga Tailwind
    ├── api/
    │   ├── auth.openapi.json  descripción de la API de auth (la genera auth, no se edita)
    │   └── auth.d.ts          tipos TypeScript generados desde ese JSON (no se edita)
    ├── auth/
    │   ├── session.ts          la lógica de la sesión, sin React (se prueba sola)
    │   ├── session.test.ts     8 tests de esa lógica
    │   ├── context.ts          el estado de la sesión y el hook useSession()
    │   └── SessionProvider.tsx mantiene viva la sesión y la comparte con las pantallas
    └── pages/
        ├── LoginPage.tsx  iniciar sesión (HU-06)
        └── HomePage.tsx   nombre del usuario y "Cerrar sesión"
```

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
1. auth describe su API: `uv run python -m auth.openapi` (en `services/auth`) escribe `src/api/auth.openapi.json`.
2. `npm run api:types` convierte ese JSON en tipos TypeScript (`auth.d.ts`).
3. `session.ts` usa esos tipos: si auth cambia un campo, **el frontend no compila**.

La CI revisa que los dos archivos estén al día: si alguien cambia la API y no los regenera, el PR falla.

`openapi-typescript` se ejecuta con `npx` en una versión fija y no está en `package.json`: todavía no funciona con TypeScript 7, que es el que usa el proyecto. Como solo genera un archivo que se guarda en el repo, no hace falta instalarlo.

## Pantallas
- **Iniciar sesión**: usable a 360 px de ancho (se probó así). Teclado de correo en el celular (`inputMode="email"`), el administrador de contraseñas la reconoce (`autoComplete`), botón **Ver** para revisar la contraseña, el botón se desactiva mientras envía.
- **Inicio**: nombre del usuario y **Cerrar sesión**. Las opciones de cada perfil llegan con pedidos y despachos.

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
| `npm run api:types` | Regenera los tipos después de cambiar la API de auth |

**Rutina antes de cada commit:** `npm run format` → `npm run lint` → `npm test` → `npm run build`.
