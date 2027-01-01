# QA visual — Etiquetas configurables en ayudas y búsqueda (#479)

## Escenario

Conjunto aislado del fixture E2E (`tests/e2e/fixture_server.py`, SQLite temporal en
`ignored/`), con torre activa y etiquetas `Bloque` y `Departamento`. El residente de prueba
`e2e_residente` tiene torre `4` y apartamento `1005`. Se inicia sesión como guarda
(`e2e_guarda`) y como administración (`e2e_admin`) en Chromium headless.

## Resultado

- En `/guarda/paquetes`, **Registrar paquete → Residente** muestra el placeholder
  «Ej: "Pérez" o "Bloque 4 1005"» y la ayuda «Por nombre, apellido, usuario, bloque,
  departamento o palabras del destino: bloque 4, bloque 4 1005, 4-1005 o 4.1005; escribe
  al menos 2 caracteres.». No aparecen `T4 1005`, `T4.1005`, «Torre y apartamento» ni la
  frase de obligatoriedad duplicada.
- En el formulario de **destinatario no registrado**, la ayuda de ubicación aparece una sola
  vez y usa «bloque y departamento»; los campos se rotulan «Bloque» y «Departamento».
- La ayuda de **Entregar paquete** usa «bloque y departamento» en lugar de «torre y
  apartamento».
- En `/admin/paquetes/csv`, las reglas de `usuario` y de tercero dicen «los campos bloque
  y departamento…»; en `/admin/disputas`, el resumen plegado dice «Más filtros bloque y
  departamento, fecha y orden»; en `/admin/cuentas`, el resumen dice «destino escribe
  bloque y departamento juntos: bloque 4 1005, 4-1005».
- Sin errores de consola en escritorio ni en móvil.
- Búsqueda: `Bloque 4` encuentra al residente E2E (E2E); `4-1005`, `4.1005`, `1005` y
  `T4.1005` lo siguen encontrando (pytest); `Blo`, `Tor` y otros fragmentos de la etiqueta
  no listan residentes por tener torre (pytest).

## Capturas

| Vista | Captura |
|---|---|
| Escritorio 1280×900 · `/guarda/paquetes` | [`desktop-guarda.webp`](desktop-guarda.webp) |
| Móvil 390×844 · `/guarda/paquetes` | [`mobile-guarda.webp`](mobile-guarda.webp) |
| Escritorio 1280×900 · `/admin/paquetes/csv` | [`desktop-admin-csv.webp`](desktop-admin-csv.webp) |
| Escritorio 1280×900 · `/admin/disputas` | [`desktop-admin-disputas.webp`](desktop-admin-disputas.webp) |

## Automatización

- `E2E_TELEMETRY_DISABLED=1 PYTHON=.venv/Scripts/python.exe bun run test:e2e`:
  **10 passed** (2 archivos); incluye la aserción de la ayuda con etiquetas configuradas
  en `/guarda/paquetes`.
- `pytest` de los archivos afectados (`test_acerca`, `test_cuentas_editar`,
  `test_disputas_admin_281`, `test_formulario_paquetes`, `test_historial`, `test_idiomas`,
  `test_paquetes`, `test_paquetes_csv_244`, `test_piscina`, `test_torre_configurable`,
  `test_wiki`): **261 passed** en 25,08 s sobre SQLite limpia.
- Suite completa en SQLite: **1629 passed, 2 skipped** en 141,21 s. En el checkout local de
  Windows falla además `test_librerias_qr_locales_se_sirven_con_la_version_fijada` porque
  `jsQR.js` tiene CRLF en disco; el blob LF de `HEAD` coincide con el hash esperado y en CI
  (Linux) no ocurre.
- `bun run fmt:check`, `bun run lint`, `bun run check` y `bun test`: sin errores (18 tests JS).

## Límites

- No se probó con lector USB, cámara ni dispositivo móvil físico; las capturas se tomaron
  en Chromium headless con viewports de 1280×900 y 390×844.
- Las capturas de wiki de portería, administración de cuentas y disputas se regeneraron con
  el fixture aislado, por lo que muestran las cuentas sintéticas `e2e_*` y las etiquetas
  `Bloque`/`Departamento` en lugar de los datos de ejemplo anteriores.
