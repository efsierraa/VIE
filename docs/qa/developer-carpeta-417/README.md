# QA visual y funcional — ayuda de carpeta local en `/developer` (#417)

- Fecha: 2026-12-28.
- Rama: `efsierraa/developer-carpeta-macos-417`, base `origin/main` `72527471`.
- Entorno: Chromium headless (Chrome Headless Shell 159) sobre SQLite aislada en
  `ignored/qa-417/qa.db`, servidor local `http://127.0.0.1:8799`.
- Datos sintéticos: organización `Organización QA`, conjunto `qadev`, cuenta
  `guarda_qa` (`Jorge Ramírez`, rol `guarda`, `developer_mode=true`, suscripción
  activa). Sin producción, secretos ni PII real.
- Variables del servidor: `VIE_ENFORCE_ADMIN_2FA=0`, `VIE_RATE_LIMIT=0`,
  `VIE_COOKIE_SECURE=0` y notificaciones vacías.
- Límite del entorno: el diálogo nativo de carpetas de macOS no se puede abrir
  desde este host Windows headless. La QA confirma el reporte visual del issue
  #417 (diálogo de Chrome «Can't open this folder… because it contains system
  files» al elegir `Downloads` o `Documents` completos) y sustituye
  `window.showDirectoryPicker` por una promesa rechazada con `AbortError`, que es
  la respuesta documentada por Chromium cuando el usuario elige una carpeta
  conocida bloqueada. El diálogo del sistema operativo y el permiso nativo de
  macOS no se ejercitan aquí.

## Capturas

| Archivo | Vista | Qué demuestra |
|---|---|---|
| `escritorio-1280-inicial.png` | `/developer`, 1280×900 | La ayuda visible bajo el estado de carpeta explica que Chrome y Edge bloquean Descargas, Documentos y Escritorio completos y pide una subcarpeta; el botón queda descrito por `aria-describedby="developer-local-ayuda"` sin desbordes |
| `escritorio-1280-bloqueada.png` | `/developer`, 1280×900 | Tras rechazar el selector con `AbortError`, el error visible reitera que hay que crear y elegir una subcarpeta; la ayuda sigue visible |
| `movil-390-inicial.png` | `/developer`, 390×844, página completa | Ayuda y botón visibles en móvil a 390 px sin scroll horizontal (`scrollWidth = 390`) |
| `movil-390-bloqueada.png` | `/developer`, 390×844, página completa | Error de bloqueo visible en móvil sin desborde |

## Resultados

- En escritorio y móvil, `#developer-local-ayuda` se muestra cuando
  `showDirectoryPicker` está disponible y `#developer-elegir-carpeta` no queda
  oculto; el botón referencia la ayuda con `aria-describedby`.
- Al rechazar el selector con `AbortError`, `#developer-error` se muestra con el
  texto de `developer.carpeta_requerida` («…crea una subcarpeta dentro de
  Descargas, Documentos o Escritorio…»), sin mover el foco ni recargar la página.
- Sin `showDirectoryPicker`, la ayuda y el botón quedan ocultos y el estado usa
  `developer.local_sin_soporte`; la prueba Node
  `test_modo_developer_ayuda_carpeta_solo_con_api_y_error_de_bloqueo` lo cubre.
- E2E `tests/e2e/developer.e2e.ts` recorre login, `/developer` y el clic en
  `Elegir carpeta local` con `AbortError` simulado; pasa junto con el flujo de
  login existente.
- Medidas completas en [`medidas.json`](medidas.json).
