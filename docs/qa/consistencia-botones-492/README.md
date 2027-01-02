# QA: consistencia de botones de secciones entre administración y Plataforma

Comprobación funcional y visual de #492. La implementación está solo en
[`app/static/style.css`](../../../app/static/style.css): los bloques de
`.plataforma-saltos`, `.indice-secciones` y `.seccion-anclas` comparten declaraciones.
No cambian plantillas, marcado, backend ni claves i18n.

Fecha: 2027-01-02. Acta de la asamblea: comentario de #492.

## Alcance

- Se unificaron con la familia visual de `.plataforma-saltos` el índice de secciones
  de `/admin/historial` y `/guarda/paquetes` y la barra de secciones de
  `/admin/asistente`.
- Quedaron fuera, según la asamblea: `.tipo-links` (pestañas de Historial y filtros de
  Disputas), `.disputas-pills`, `.disputas-rango`, `.resumen-disputas` y
  `.modo-developer-tabs`.

## Escenario y método

- App local en `http://127.0.0.1:8765` con `tests/e2e/fixture_server.py` (SQLite aislada
  en `ignored/`, sin datos reales ni secretos) y un servidor temporal en `8766` con el
  mismo fixture más una clave propia cifrada de ejemplo y eventos de uso para renderizar
  el panel de `/admin/asistente` con su barra de secciones.
- Navegador Chromium headless. Escritorio `1365×768` y `1280×900` (capturas de wiki),
  móvil `390×844` y `320×720`, `deviceScaleFactor: 1`.
- Se midieron estilos computados, caja de la barra, alto de chips, `:focus-visible`,
  `scrollWidth`/`innerWidth` y la diferencia píxel a píxel de `/plataforma` antes y
  después del cambio.

## Resultados

| Comprobación | Resultado |
|---|---|
| Escritorio (Historial, Paquetes de portería y asistente) | Barra blanca `rgb(255, 255, 255)`, borde `1px solid rgb(215, 219, 221)`, radio `10px`, padding `8px 10.4px`, alto `46px`; chips `rgb(232, 245, 233)` con texto `rgb(27, 94, 32)`, radio `6px` y `28px` de alto. Igual que `.plataforma-saltos`. |
| Móvil | Chips de `44px` de alto en los tres controles; `scrollWidth == innerWidth` a `390` y `320` px (`docScroll` 390/390 y 320/320). |
| Índice de Historial y Paquetes en móvil | Los enlaces se reparten en dos o tres filas dentro de la barra blanca en `390` y `320` px (francés incluido), sin ocultar enlaces ni desbordar la página. |
| Barra del asistente en móvil | Envuelve en varias filas (dos en `390` px, altura `112px`; tres en `320` px francés, altura `163px`) y deja visibles los cinco enlaces con `44px` de alto, sin scroll horizontal ni desbordamiento de página (`docScroll 390/390` y `320/320`). |
| Foco de teclado | `:focus-visible` verdadero con `outline: 2px solid rgb(27, 94, 32)` y `outline-offset: 2px` en los tres controles a `1365`, `390` y `320` px en francés. El enlace enfocado queda dentro de la caja blanca, sin recorte. Captura: `mobile320-admin-historial-fr-foco.webp`. |
| Revisión UI/UX | Sin bloqueantes. El hallazgo menor (la barra del asistente cortaba chips sin indicación de scroll) se corrigió haciendo que `.seccion-anclas` envuelva en varias filas, igual que los índices de Historial y Paquetes; `/plataforma` conserva su carril horizontal. |
| Francés a 320 px | Etiquetas largas («Contrôle des modifications», «En attente de livraison», «Configuration des coûts») con `44px` de alto y sin desbordar la página. |
| `/plataforma` sin cambios | Comparación píxel a píxel de capturas antes/después en `1280×900` y `390×844`: `max diff 0`, `0` píxeles cambiados. |
| Semántica y accesibilidad | Se conservan `<nav class="seccion-anclas" aria-label="Secciones de esta página">`, los destinos `#id` y las etiquetas en es/en/pt/fr. `.tipo-links` mantiene sus pastillas grises con activo verde sólido y `aria-current` en Disputas. |
| Consola y red | Sin errores de JavaScript ni peticiones nuevas: el cambio es solo CSS. |

## Capturas

| Archivo | Pantalla |
|---|---|
| `desktop-admin-historial.webp` | `/admin/historial?tipo=ambos`, escritorio: barra blanca con chips verde suave sobre la tarjeta de filtros. |
| `desktop-guarda-paquetes.webp` | `/guarda/paquetes`, escritorio: escáner, barra de secciones y pendientes. |
| `desktop-admin-asistente.webp` | `/admin/asistente`, escritorio: barra de secciones y panel de uso y costos. |
| `mobile-admin-historial.webp` | Historial, móvil `390×844`: índice en una fila de chips de 44 px. |
| `mobile320-admin-historial-fr.webp` | Historial en francés, `320×720`: índice en dos filas. |
| `mobile320-admin-historial-fr-foco.webp` | Historial en francés, `320×720`: foco visible en «Contrôle des modifications». |
| `mobile-guarda-paquetes-indice.webp` | `/guarda/paquetes`, móvil `390×844`: índice tras desplazarse hasta él. |
| `mobile320-guarda-paquetes-fr.webp` | `/guarda/paquetes` en francés, `320×720`: índice en dos filas. |
| `mobile-admin-asistente.webp` | `/admin/asistente`, móvil `390×844`: barra en dos filas con los cinco enlaces visibles. |
| `mobile320-admin-asistente-fr.webp` | `/admin/asistente` en francés, `320×720`: barra en varias filas sin desbordar la página. |

Las capturas de wiki actualizadas en esta PR son
`docs/wiki/admin-historial-{es,en,pt,fr}.webp`,
`docs/wiki/guarda-paquetes-{es,en,pt,fr}.webp` y
`docs/wiki/admin-asistente-{es,en,pt,fr}.webp`, a `1280×900`, en el idioma de cada
página.

## Automatización ejecutada

- `uv run --frozen python -m pytest -q tests/test_indice_secciones.py tests/test_historial.py tests/test_wiki.py tests/test_idiomas.py tests/test_plataforma_escala.py`:
  130 passed en 12.66 s.
- `E2E_TELEMETRY_DISABLED=1 PYTHON=.venv/Scripts/python.exe bun run test:e2e`: 15 passed
  en 22.02 s; incluye los saltos del índice en Historial y Paquetes de portería.
- `bun run fmt:check`, `bun run lint`, `bun run check`, `bun test`: OK (59 archivos
  formateados, 0 problemas de lint/tipos, 19 pruebas JS).
- Suite completa `uv run --frozen python -m pytest -q --durations=20 --durations-min=0.5`
  sobre el árbol final: **1649 passed, 1 failed** en **103.69 s**. El único fallo es el
  preexistente `tests/test_estaticos.py::test_librerias_qr_locales_se_sirven_con_la_version_fijada`
  por CRLF de `jsQR.js` en Windows. Línea base de `main` de la sesión anterior:
  1649 passed, 1 failed en 97.79 s; esta PR no toca pruebas ni código Python, así que
  no se aplicó optimización de tests.

## Límites

- QA visual en Chromium headless; no se probó en dispositivo móvil físico ni con lector
  de pantalla (NVDA/VoiceOver).
- El panel de `/admin/asistente` se capturó en un servidor temporal aislado con clave
  propia cifrada de ejemplo; no se usó producción ni datos reales.
- La guía Modern Web Guidance se consultó en su copia versionada
  (`.agents/skills/modern-web-guidance/guides/ui-components/tabs.md` y
  `guides/accessibility/accessibility.md`); el CLI no respondió por red y no se añadió
  ninguna dependencia.
