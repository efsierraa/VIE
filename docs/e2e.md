# Pruebas E2E con `e2e`

VIE usa [`e2e-inc/e2e`](https://github.com/e2e-inc/e2e) para pruebas end-to-end web
deterministas. La skill está en `.agents/skills/e2e/`, fijada en `skills-lock.json`, y se
carga con `skill://e2e`. La documentación completa de la versión instalada está en
`node_modules/e2e/docs/`; la regla del repo está en `AGENTS.md`.

## Qué se versiona

| Ruta | Contenido |
|---|---|
| `e2e.config.ts` | Target web Chromium, servidor local aislado y credenciales de prueba. |
| `tests/e2e/fixture_server.py` | Prepara un SQLite temporal `ignored/e2e-vie-*.db` por ejecución, crea un administrador de prueba con modo developer y levanta uvicorn. |
| `tests/e2e/vie.e2e.ts` | Flujo de inicio de sesión de administración con localizadores y aserciones. |
| `tests/e2e/developer.e2e.ts` | Ayuda de carpeta local en `/developer` y error tras un `showDirectoryPicker` rechazado con `AbortError`. |
| `package.json`, `bun.lock` y `bunfig.toml` | Dependencias `e2e`, `@e2e-dev/web` y `@e2e-dev/core`, scripts de Bun (`test`, `test:e2e`, `lint`, `check`, `fmt`) y configuración de lint, formato y pruebas. |

`node_modules/` y `.e2e/` están ignorados. Las pruebas no usan pasos de agente ni
llamadas a un modelo: son localizadores y aserciones que pueden ejecutarse en CI. La
telemetría se desactiva con `E2E_TELEMETRY_DISABLED=1`.

## Ejecutar

```txt
bun install
E2E_TELEMETRY_DISABLED=1 bun run test:e2e
```

El runner se ejecuta con Bun (`bunx --no-install e2e run` equivale a `bun run test:e2e`).

`e2e.config.ts` arranca el servidor en un puerto libre con
`python tests/e2e/fixture_server.py --port {port}` y espera a que responda. El fixture
crea un SQLite temporal `ignored/e2e-vie-*.db` por ejecución, registra su borrado al
terminar y lo deja bajo `ignored/` (ignorado por Git) si el proceso se corta antes,
vacía las variables de correo, WhatsApp y asistente, y usa `VIE_SECRET`,
`VIE_ENFORCE_ADMIN_2FA=0`, `VIE_COOKIE_SECURE=0` y `VIE_RATE_LIMIT=0` solo para la prueba.
No lee `.env` ni toca `vie.db` o producción.

La credencial de prueba se declara en `credentials.admin` de `e2e.config.ts` y se pasa al
fixture por `VIE_E2E_ADMIN_PASSWORD`; el valor por defecto es de prueba y no es un secreto
real. Para cambiar la contraseña en una ejecución local se define
`VIE_E2E_ADMIN_PASSWORD`. La cuenta de prueba tiene `developer_mode=True` para cubrir
`/developer`; el test de esa pantalla sustituye `showDirectoryPicker` por una promesa
rechazada con `AbortError` y no abre el diálogo nativo del sistema operativo.

En la primera ejecución, `e2e` descarga Chrome Headless Shell en la caché local del
usuario. La guía de `e2e` recomienda WSL en Windows; la prueba también se ejecutó en este
host Windows con Chrome Headless Shell 159.

## Resultado inicial

El 2026-12-28 se ejecutó `E2E_TELEMETRY_DISABLED=1 npx e2e run`:

- Target `web` arrancó el fixture en 1,86 s.
- `un administrador inicia sesión y llega al inicio de administración`: **1 passed** en
  3,04 s (6,47 s totales; ejecución posterior al arreglo de validación de origen del
  login).
- El primer intento falló porque el lector accesible de la clave incluye el botón
  «Mostrar clave»; el localizador se ajustó a `/^Clave/` y la segunda ejecución pasó.

## Cómo agregar una prueba

1. Carga `skill://e2e` y lee la página correspondiente de `node_modules/e2e/docs/`.
2. Prepara el estado con el fixture o con APIs de prueba; no dependas del estado que dejó
   otra prueba.
3. Usa localizadores estables (`getByRole`, `getByLabel`) y assertions al final del flujo.
4. Si la prueba necesita un usuario o datos nuevos, amplía `tests/e2e/fixture_server.py`
   con datos sintéticos y limpieza en la base aislada, nunca con datos reales.
5. Ejecuta `bun run test:e2e` y registra el resultado en la PR.
