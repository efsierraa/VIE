# QA: selección múltiple de secciones en el historial de administración

Comprobación funcional y visual de #494. La implementación cambia el filtro de
`/admin/historial` de cuatro pastillas exclusivas (Ingresos, Paquetes, Ambos, Piscina) a
tres pastillas conmutadoras (Ingresos, Paquetes, Piscina) con selección múltiple en
`tipo`, Ingresos y Paquetes activos por defecto, aviso de estado entre dominios y
exportación derivada de las secciones visibles. La decisión y sus condiciones están en el
acta de asamblea del issue #494.

Fecha: 2027-01-02.

## Alcance

- Plantilla `app/templates/admin_historial.html`: pastillas conmutadoras, ayuda visible,
  aviso de estado, selector de estado agrupado por dominio, «Limpiar» que conserva la
  selección y casillas de exportación derivadas de las secciones visibles.
- Ruta `/admin/historial` en `app/routers/web.py`: canonicalización de `tipo`, alias
  `tipo=ambos`, normalización de `estado`, aviso de secciones ocultas por estado y URLs de
  las pastillas, del aviso y de «Limpiar».
- Estilos `app/static/style.css`: `.tipo-links-seleccion`, `.tipo-links-ayuda` y
  `.aviso-estado`, sin cambios en `.disputas-pills` ni `.disputas-rango`.
- Catálogos `app/i18n/{es,en,pt,fr}.json` y wiki `docs/wiki/{administracion,visitas,piscina}*.md`.

## Escenario y método

- Servidor local aislado en `http://127.0.0.1:8765` con el fixture E2E (SQLite bajo
  `ignored/`, sin datos reales ni secretos) más tres paquetes y tres registros de piscina
  sintéticos para mostrar las tres secciones con filas.
- Navegador Chromium headless. Escritorio `1365×768` y `1280×900`; móvil `390×844` y
  `320×720`; español y francés; `deviceScaleFactor: 1`.
- Se midieron estilos computados, alturas de pastillas, filas, `scrollWidth` frente a
  `innerWidth`, desbordamiento del aviso, foco `:focus-visible` y errores de consola.
- Flujos interactivos recorridos con clic y teclado: activar Piscina, apagar Ingresos y
  Paquetes hasta dejar una sola sección, volver a activarlas, filtrar por texto, elegir
  estado y recuperar con el enlace del aviso, y usar «Limpiar» con una selección no
  predeterminada.

## Resultados

| Comprobación | Resultado |
|---|---|
| Pastillas de escritorio | Tres pastillas de `44 px`, radio `999 px`; activas con fondo `rgb(46, 125, 50)`, texto blanco, `✓` decorativo (`aria-hidden`) y `aria-current="true"`; inactivas grises `rgb(236, 239, 241)` con texto oscuro. |
| Semántica y ayuda | Contenedor `role="group"`, `aria-label="Secciones"`, `aria-describedby="secciones-ayuda"` y texto visible «Activa una o varias secciones. Al menos una debe quedar activa.» en los cuatro idiomas. |
| Una sola sección | La última sección activa se muestra como `<span>` inerte con `aria-current="true"`, sin enlace para apagarla; las otras dos siguen siendo enlaces que la acompañan. |
| Selección múltiple | Ingresos + Paquetes + Piscina se muestran a la vez; la URL usa `tipo=ingresos%2Cpaquetes%2Cpiscina`; el orden es canónico y los duplicados o valores desconocidos se descartan. `tipo=ambos` sigue equivaliendo a Ingresos + Paquetes. |
| Conservación | La selección viaja en el input oculto del formulario, en los enlaces conmutadores, en el aviso y en los paginadores; tras enviar el filtro de texto se mantienen las tres secciones. «Limpiar» con `tipo=ingresos,piscina&q=algo` navega a `/admin/historial?tipo=ingresos%2Cpiscina`. |
| Aviso de estado | Con `estado=pendiente` y las tres secciones activas se muestra solo Ingresos y un aviso `role="status"`: «El estado «pendiente» solo aplica a Ingresos. Se ocultan: Paquetes, Piscina. Quitar filtro de estado». El enlace conserva `tipo` y `q` y quita `estado`. |
| Estado sin salida | `tipo=ingresos&estado=entregado` ya no queda como pantalla vacía sin explicación: muestra el aviso «El estado «entregado» aplica a Paquetes, que no está activo. Se ocultan: Ingresos. Quitar filtro de estado», el estado «entregado» seleccionado en el campo y el enlace de recuperación. Con `tipo=piscina&estado=pendiente` el aviso dice que el estado aplica a Ingresos, que no está activo, y se oculta Piscina. |
| Selector de estado | Con solo Ingresos ofrece estados de visita; con solo Paquetes, de paquete; con ambos, dos `optgroup`; con solo Piscina el campo no se muestra. |
| Fecha coherente | Con Paquetes visible por `estado=entregado` el campo dice «Fecha de registro»; con Ingresos o Piscina visibles dice «Fecha de entrada». |
| Exportación | Con las tres secciones visibles se marcan `ingresos`, `paquetes` y `piscina`; con `estado=pendiente` y las tres seleccionadas solo queda marcada `ingresos`. |
| Móvil | `390×844`: pastillas de `44 px` en dos filas, `scrollWidth == innerWidth` (390). `320×720` en francés: «Entrées», «Colis», «Piscine» en dos filas, `scrollWidth == innerWidth` (320), aviso sin desbordamiento (`252` de `254` px de contenido). |
| Foco de teclado | Al recorrer con `Tab`, la pastilla enfocada cumple `:focus-visible` con `outline: 2px solid rgb(27, 94, 32)` y `outline-offset: 2px`. Captura: `mobile-320-foco-fr.webp`. |
| `/admin/disputas` sin cambios | Las cuatro pastillas de Disputas conservan `44 px`, radio `999 px` y sus colores; las reglas nuevas están acotadas a `.tipo-links-seleccion`, `.tipo-links-ayuda` y `.aviso-estado`. Captura: `disputas-sin-cambios-es.webp`. |
| Consola y red | Sin errores de JavaScript durante los recorridos; no hay peticiones ni scripts nuevos. |
| Revisión UI/UX | Sin bloqueantes. Se resolvieron las observaciones no bloqueantes: etiqueta de fecha según secciones visibles, estado de otro dominio seleccionado en el campo, pie de captura de wiki con las tres secciones activas y este README. |

Las medidas están en `medidas.json`.

## Capturas

| Archivo | Pantalla |
|---|---|
| `desktop-1280-default-es.webp` | Escritorio `1280×900`, estado por defecto: Ingresos y Paquetes activos, Piscina inactiva. |
| `desktop-1365-default-es.webp` | Escritorio `1365×768`, estado por defecto. |
| `desktop-1365-todas-es.webp` | Tres secciones activas y exportación con las tres casillas marcadas. |
| `desktop-1365-una-es.webp` | Solo Piscina activa: pastilla inerte, sin campo Estado y exportación solo con Piscina. |
| `desktop-1365-estado-es.webp` | `estado=pendiente` con las tres seleccionadas: aviso y solo Ingresos visible. |
| `desktop-1365-estado-paquetes-es.webp` | `estado=entregado` con Ingresos y Paquetes: aviso, Paquetes visible y «Fecha de registro». |
| `desktop-1365-estado-sin-salida-es.webp` | `tipo=ingresos&estado=entregado`: aviso con el estado seleccionado y enlace de recuperación. |
| `disputas-sin-cambios-es.webp` | `/admin/disputas`: pastillas compartidas sin cambios visuales. |
| `mobile-390-default-es.webp` | Móvil `390×844`, estado por defecto. |
| `mobile-390-todas-es.webp` | Móvil `390×844`, tres secciones activas. |
| `mobile-390-estado-es.webp` | Móvil `390×844`, aviso de estado con Ingresos visible. |
| `mobile-320-todas-fr.webp` | Móvil `320×720` en francés, tres secciones activas en dos filas. |
| `mobile-320-una-fr.webp` | Móvil `320×720` en francés, solo Piscina activa. |
| `mobile-320-estado-fr.webp` | Móvil `320×720` en francés, aviso de estado completo sin desbordar. |
| `mobile-320-foco-fr.webp` | Móvil `320×720` en francés, foco visible en «Entrées». |

Las capturas de wiki actualizadas en la misma PR son
`docs/wiki/admin-historial-{es,en,pt,fr}.webp` y
`docs/wiki/admin-historial-piscina-{es,en,pt,fr}.webp`, a `1280×900` y en el idioma de
cada página; las primeras muestran las tres secciones activas y las segundas la sección
Piscina con filas.

## Automatización ejecutada

- `uv run --frozen python -m pytest -q tests/test_historial.py tests/test_indice_secciones.py tests/test_paginacion.py tests/test_idiomas.py tests/test_wiki.py`: 139 passed.
- `E2E_TELEMETRY_DISABLED=1 PYTHON=.venv/Scripts/python.exe bun run test:e2e`: 16 passed.
- `bun run fmt:check`, `bun run lint`, `bun run check`, `bun test`: OK.
- Suite completa `uv run --frozen python -m pytest -q --durations=20 --durations-min=0.5`: 1659 passed, 1 failed preexistente (CRLF de `jsQR.js` en Windows), 108.34 s.
- OpenCodeReview: primera ronda con 9 hallazgos, corregidos o justificados en `773ecae9` con respuestas e hilos resueltos; segunda ronda con 0 hallazgos.

## Límites

- QA visual en Chromium headless; no se probó en dispositivo móvil físico ni con lector
  de pantalla (NVDA/VoiceOver). La semántica se verificó en el DOM y con las pruebas.
- El servidor de QA usó el fixture E2E aislado más datos sintéticos; no se tocó
  producción, `.env` ni cuentas reales.
- La guía Modern Web Guidance se consultó en su copia versionada
  (`guides/accessibility/accessibility.md`); el CLI no respondió por red y no se añadió
  ninguna dependencia.
