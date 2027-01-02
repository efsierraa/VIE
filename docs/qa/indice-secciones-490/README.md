# QA: índice de secciones en Historial y Paquetes de portería

Comprobación funcional y visual del índice de secciones de #490: enlaces superiores a
las secciones visibles de la página, sin JavaScript ni cambios de backend. La
implementación está en [`app/templates/_indice_secciones.html`](../../../app/templates/_indice_secciones.html),
[`app/templates/admin_historial.html`](../../../app/templates/admin_historial.html),
[`app/templates/guarda_paquetes.html`](../../../app/templates/guarda_paquetes.html) y
[`app/static/style.css`](../../../app/static/style.css) (`.indice-secciones`,
`.seccion-anclas a:focus-visible`).

Fecha: 2027-01-01. Acta de la asamblea: comentario de #490.

> Nota de vigencia (2027-01-02): la barra descrita aquí fue unificada con la de
> Plataforma en #492. Los estilos actuales (barra blanca compartida, chips verde
> suave, 28 px en escritorio y 44 px en móvil) y su QA están en
> [`docs/qa/consistencia-botones-492/README.md`](../consistencia-botones-492/README.md).
> Este documento conserva el registro de #490.

## Escenario y método

- App local en `http://127.0.0.1:8765` con `tests/e2e/fixture_server.py` (SQLite aislada
  en `ignored/`, sin datos reales ni secretos).
- Navegador Chromium headless controlado por CDP. Escritorio `1365×768` y `1280×900`
  (capturas de wiki), móvil `390×844` y `320×720`, `deviceScaleFactor: 1`.
- Recorridos: `/admin/historial?tipo=ambos` como administración y `/guarda/paquetes`
  como guarda; para cada uno se mira el primer pantallazo, se pulsa un enlace del índice
  y se comprueba el `hash`, la visibilidad del título y el foco de teclado.
- La auditoría previa cubrió las páginas con varias secciones: `admin_asistente` y
  `plataforma` ya tenían índice; `developer` usa pestañas; `guarda`, `residente` y
  `piscina` quedaron fuera de esta PR por acuerdo de la asamblea (su acción principal
  está arriba y solo tienen dos secciones de lista). `guarda_paquetes` era el caso
  similar con más fricción: tres listas separadas por el escáner y dos formularios.

## Resultados

| Comprobación | Resultado |
|---|---|
| Historial con `tipo=ambos` | Índice «Secciones de esta página» con **Ingresos**, **Paquetes** y **Control de ediciones**; cada enlace apunta a un `id` presente. |
| Historial con `tipo=ingresos`, `paquetes` o `piscina` | El índice muestra solo las dos secciones visibles (la del tipo y Control de ediciones). |
| Historial con estado que filtra un dominio | Se actualiza la lista de enlaces: `tipo=ambos&estado=pendiente` deja Ingresos y Control de ediciones; `tipo=ambos&estado=entregado` deja Paquetes y Control de ediciones. |
| Historial con una sola sección visible | Caso `tipo=ingresos&estado=entregado`: solo queda Control de ediciones y **no se renderiza** el índice ni un contador suelto. |
| Posición en Historial | El índice está desde `y=146 px` en escritorio, fuera de la tarjeta de filtros y encima de `.tipo-links`; separado visualmente de las pestañas que recargan la vista. |
| Salto en Historial | Clic en **Control de ediciones**: URL con `#historial-ediciones-titulo`, título en viewport (`top=16 px`). |
| Guarda de paquetes | Índice después de la tarjeta **Escanear código** y antes de **Pendientes por entregar**, con enlaces a `#pendientes`, `#disputas-abiertas` y `#entregados-hoy`. |
| Acción primaria en guarda | En `1280×900` el escáner ocupa `y=146..577` y el índice queda en `y=625`; en móvil `390×844` el escáner sigue visible en el primer pantallazo y el índice queda debajo (`y=995`). |
| Salto en guarda | Clic en **Pendientes por entregar** deja la sección a `51 px` y su título a `17 px` en `1280`, `390` y `320 px`; clic en **Entregados hoy**: URL con `#entregados-hoy`, sección y título visibles en viewport. |
| Objetivo táctil y foco | Enlaces de `37 px` de alto en escritorio y `44 px` en móvil; con teclado el foco tiene `outline: 2px solid rgb(27, 94, 32)` y `outline-offset: -2px`. Comprobado en francés, el idioma con etiquetas más largas. |
| Desbordamiento horizontal | `scrollWidth <= innerWidth` en Historial y Paquetes a `390` y `320 px`; en móvil los enlaces se reparten en dos líneas en lugar de recortarse. |
| Consola y peticiones | Sin errores de JavaScript; los enlaces son fragmentos `#id` y no añaden peticiones al servidor. |

## Capturas

| Archivo | Pantalla |
|---|---|
| `desktop-admin-historial.webp` | Historial de administración, escritorio: índice sobre la tarjeta de filtros y pestañas. |
| `desktop-admin-historial-ediciones.webp` | Historial tras pulsar **Control de ediciones**: título en viewport. |
| `desktop-guarda-paquetes.webp` | `/guarda/paquetes`, escritorio: escáner, índice y Pendientes por entregar. |
| `desktop-foco-indice.webp` | Foco de teclado en el índice de `/guarda/paquetes` en francés. |
| `mobile-admin-historial.webp` | Historial, móvil `390×844`: índice en dos líneas y sin desbordamiento. |
| `mobile320-admin-historial.webp` | Historial, móvil `320×720`. |
| `mobile-guarda-paquetes.webp` | `/guarda/paquetes`, móvil `390×844`: primer pantallazo con el escáner. |
| `mobile-guarda-paquetes-indice.webp` | `/guarda/paquetes`, móvil: índice después del escáner. |
| `mobile320-guarda-paquetes-indice.webp` | `/guarda/paquetes`, móvil `320×720`: índice antes de Pendientes. |

Las capturas de wiki actualizadas para este cambio son `docs/wiki/admin-historial-{es,en,pt,fr}.webp` y
`docs/wiki/guarda-paquetes-{es,en,pt,fr}.webp`, a `1280×900` y en el idioma de cada página.

## Automatización ejecutada

- `uv run --frozen python -m pytest -q tests/test_indice_secciones.py tests/test_idiomas.py tests/test_paginacion.py`:
  90 passed; cubre la matriz de visibilidad del historial, la ausencia de índice con una
  sola sección, que cada `href` tiene su `id`, y la posición del índice en paquetes de
  portería.
- `E2E_TELEMETRY_DISABLED=1 PYTHON=.venv/Scripts/python.exe bun run test:e2e`: 15 passed;
  incluye `admin usa el indice de secciones del historial` y
  `guarda usa el indice de secciones de paquetes sin tapar el escaner`.
- `bun run fmt:check`, `bun run lint`, `bun run check`, `bun test`: OK.
- Suite completa `uv run --frozen python -m pytest -q --durations=20 --durations-min=0.5`:
  **1649 passed, 1 failed** en **97.79 s**. El único fallo es el preexistente
  `tests/test_estaticos.py::test_librerias_qr_locales_se_sirven_con_la_version_fijada`
  por CRLF de `jsQR.js` en Windows. Línea base en `main` (`86a34a39`) en un worktree
  aislado: **1640 passed, 2 failed** en **129.58 s** (el fallo CRLF y el flake
  preexistente `test_combobox_remoto_devuelve_has_more`, que pasa al repetirse).
- `tests/test_wiki.py` y `tests/test_idiomas.py`: incluidos en la corrida anterior; validan
  las capturas actualizadas y la paridad de la clave nueva en es/en/pt/fr.

## Límites

- QA visual en Chromium headless; no se probó en un dispositivo móvil físico ni con
  lector de pantalla (NVDA/VoiceOver).
- `bunx modern-web-guidance@latest search "in-page navigation section links"` agotó el
  tiempo de descarga; se consultó la guía versionada de accesibilidad
  (`.agents/skills/modern-web-guidance/guides/accessibility/accessibility.md`) para
  landmark `nav`, nombre accesible y foco visible, y se mantuvo el patrón SSR sin
  dependencias nuevas.
- El índice de `/guarda`, `/residente` y `/piscina` queda fuera de esta PR según el
  alcance acordado en la asamblea.
