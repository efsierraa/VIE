# QA: selector de idioma de la cabecera (issue #240)

Capturas y medidas del selector segmentado de `app/templates/base.html` en Chrome
159.0.8154.113 headless sobre `GET /login` local (Python 3.15, FastAPI/uvicorn, SQLite).
Las capturas y `medidas.json` se generaron con Chrome DevTools Protocol; `medidas.json`
conserva las medidas completas.

## Capturas

- `selector-idioma-390.png`: 390×844 CSS px, español por defecto (`ES` activo).
- `selector-idioma-610.png`: 610×844 CSS px, español (`ES` activo).
- `selector-idioma-1100.png`: 1100×844 CSS px, español (`ES` activo).
- `selector-idioma-390-en.png`: 390×844 CSS px con cookie `vie_idioma=en` (`EN` activo).
- `selector-idioma-390-foco.png`: foco de teclado en `ES` tras tabular.

## Medidas

| Vista | Grupo (x, y · ancho×alto) | Botón ES | Botón EN | Banderas | scrollWidth / viewport |
|---|---|---|---|---|---|
| 390×844 | 12,8; 58,4 · 146×48 | 69,6×44 | 70,4×44 | 24×16 | 390 / 390 |
| 610×844 | 12,8; 58,4 · 146×48 | 69,6×44 | 70,4×44 | 24×16 | 610 / 610 |
| 1100×844 | 938; 11,2 · 146×48 | 69,6×44 | 70,4×44 | 24×16 | 1100 / 1100 |
| 390×844 (`en`) | 12,8; 58,4 · 146×48 | 69,6×44 | 70,4×44 | 24×16 | 390 / 390 |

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

El anillo de foco (`outline-offset: 0`) ocupa el padding blanco de 2 px del grupo y el
espacio entre botones, sin salir sobre la cabecera verde. El idioma activo combina fondo
verde oscuro, texto blanco, peso 700 frente a 600, anillo interior blanco de 2 px y
`aria-pressed="true"`; no depende solo del color.

## Teclado y sin JavaScript

- Al tabular hasta `ES`, `document.activeElement` es `BUTTON.idioma-opcion` con
  `aria-label="Idioma: Español"`, `outline: 2px solid rgb(27, 94, 32)` con
  `outline-offset: 0px` y 69,6×44 px.
- Con `Emulation.setScriptExecutionDisabled(true)`, un clic real en `EN` envió
  `POST /idioma`, volvió a `/login` con `lang="en"` y cookie `vie_idioma=en`; el marcado
  quedó con `ES` en `aria-pressed="false"` y `EN` en `aria-pressed="true"`.
- Las banderas llevan `alt=""` y `aria-hidden="true"`; cada botón tiene `aria-label` con
  la etiqueta del grupo y el nombre del idioma (`Idioma: Español`, `Language: English`), y
  la sigla visible `ES`/`EN` está oculta a lectores de pantalla.
