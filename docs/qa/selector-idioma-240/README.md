# QA: selector de idioma de la cabecera (issue #240)

Capturas y medidas del selector segmentado de `app/templates/base.html` en Chrome
159.0.8154.113 headless sobre `GET /login` local (Python 3.15, FastAPI/uvicorn, SQLite).
Las capturas y `medidas.json` se generaron con Chrome DevTools Protocol; `medidas.json`
conserva las medidas completas, con metadatos de fecha, commit (`32d1c18`), rama,
navegador, herramienta y página. Las claves están en inglés en minúsculas con guion bajo
(los identificadores HTML y CSS conservan su nombre técnico). Las ventanas se agrupan por
resolución e idioma (`windows.<resolucion>.<language>`); el hover del botón inactivo se
anida en `windows.390x844.es.inactive_hover`, el escenario sin JavaScript en
`no_js_scenario.buttons` y el recorrido de foco en `keyboard_focus`. El hover se midió una
sola vez en 390×844 en español como muestra representativa: sus colores no dependen del
ancho de ventana ni del idioma.

## Capturas

La bandera de `ES` es la de Colombia, referencia visual del español neutral de
Latinoamérica (LATAM), no la de España; `EN` usa la del Reino Unido.

- `selector-idioma-390.png`: 390×844 CSS px, español por defecto (`ES` activo).
- `selector-idioma-390-en.png`: 390×844 CSS px con cookie `vie_idioma=en` (`EN` activo).
- `selector-idioma-610.png`: 610×844 CSS px, español (`ES` activo).
- `selector-idioma-610-en.png`: 610×844 CSS px con cookie `vie_idioma=en` (`EN` activo).
- `selector-idioma-1100.png`: 1100×844 CSS px, español (`ES` activo).
- `selector-idioma-1100-en.png`: 1100×844 CSS px con cookie `vie_idioma=en` (`EN` activo).
- `selector-idioma-390-foco.png`: foco de teclado en `ES` tras tabular.

## Medidas

| Vista | Grupo (x, y · ancho×alto) | Botón ES | Botón EN | Banderas | scrollWidth / viewport |
|---|---|---|---|---|---|
| 390×844 | 12,8; 58,4 · 146,9×52 | 65,9×44 | 68,9×44 | 24×16 | 390 / 390 |
| 390×844 (`en`) | 12,8; 58,4 · 146,9×52 | 65,9×44 | 68,9×44 | 24×16 | 390 / 390 |
| 610×844 | 12,8; 58,4 · 146,9×52 | 65,9×44 | 68,9×44 | 24×16 | 610 / 610 |
| 610×844 (`en`) | 12,8; 58,4 · 146,9×52 | 65,9×44 | 68,9×44 | 24×16 | 610 / 610 |
| 1100×844 | 937,1; 11,2 · 146,9×52 | 65,9×44 | 68,9×44 | 24×16 | 1100 / 1100 |
| 1100×844 (`en`) | 937,1; 11,2 · 146,9×52 | 65,9×44 | 68,9×44 | 24×16 | 1100 / 1100 |

No hay desbordamiento horizontal en ninguno de los tres anchos: `scrollWidth` coincide
con el viewport. Los dos botones miden al menos 44×44 CSS px y las banderas cargan a
24×16 px sin deformarse (SVG local de 3:2). En 390 y 610 px la cabecera ocupa dos líneas
y el selector queda bajo la marca; en 1100 px queda alineado a la derecha.

## Contraste y estado activo

| Superficie | Colores | Contraste |
|---|---|---:|
| Texto activo | `#fff` sobre `#1b5e20` | 7,87:1 |
| Texto inactivo | `#1b5e20` sobre `#fff` | 7,87:1 |
| Hover inactivo | `#1b5e20` sobre `#e8f5e9` | 7,00:1 |
| Anillo de foco | `#1b5e20` sobre `#fff` | 7,87:1 |
| Activo pulsado | `#fff` sobre `#2e7d32` | 5,16:1 |

El anillo de foco (`outline-offset: 1px`) ocupa el padding blanco de 4 px del grupo: deja
1 px de blanco entre el relleno y el anillo, 2 px de anillo y 1 px de blanco hasta el borde
del grupo; el hueco de 4 px entre botones también evita tocar al vecino. El idioma activo
combina fondo verde oscuro, texto blanco, anillo interior blanco de 2 px y
`aria-current="true"`; no depende solo del color. Durante `:active`
el botón activo pasa a `--verde` (`#2e7d32`) conservando el anillo blanco interior, y el
inactivo a `--verde-suave`; el hover no se aplica al botón activo y en táctil solo queda el
estado pulsado.

## Teclado y sin JavaScript

- Al tabular hasta `ES`, `document.activeElement` es `BUTTON.idioma-opcion` con
  `aria-label="Español (Latinoamérica)"` y `aria-current="true"`, `outline: 2px solid
  rgb(27, 94, 32)` con `outline-offset: 1px`,
  anillo interior blanco de 2 px, halo exterior blanco de 1 px y 65,9×44 px. El recorrido
  de `medidas.json` omite el nodo `BODY` (foco fuera del documento), registra `type`,
  `name` e `id` de cada control y no duplica la última entrada.
- Con el puntero sobre `EN` inactivo, el fondo calculado es `rgb(232, 245, 233)` y el
  texto `rgb(27, 94, 32)`: la regla de hover del selector gana a `button:hover`.
- Los dos pesos de fuente son 600; el estado activo no cambia de peso ni de ancho al
  cambiar de idioma.
- Con `Emulation.setScriptExecutionDisabled(true)`, un clic real en `EN` envió
  `POST /idioma`, volvió a `/login` con `lang="en"` y cookie `vie_idioma=en`; el marcado
  quedó con `ES` sin `aria-current` y `EN` con `aria-current="true"`.
- Las banderas llevan `alt=""` y `aria-hidden="true"`; el grupo tiene `aria-label`
  «Idioma»/«Language» y cada botón tiene el nombre del idioma como `aria-label`
  (`Español (Latinoamérica)`, `Spanish (Latin America)`, `English`); la sigla visible
  `ES`/`EN` está oculta a lectores de pantalla.
