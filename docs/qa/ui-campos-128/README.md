# Capturas: campo de cédula en la entrega de paquetes (issue #128)

Comprobación a 390 × 844 y 610 × 844 (CSS) en Chrome 159 headless por CDP, sobre
dos copias de `vie_qa.db` con el conjunto Norte y el usuario `guarda_norte`. La app
corrió en `http://127.0.0.1:8453` (main, antes) y `http://127.0.0.1:8454`
(worktree, después) con `VIE_SECRET=qa-ui-campos-128`, `VIE_ENFORCE_ADMIN_2FA=0`,
`VIE_COOKIE_SECURE=0` y `VIE_RATE_LIMIT=0`.

Las copias tenían un paquete de no registrado `en_porteria`: código `QA128A`,
destinataria «Lucía QA Herrera», «Caja mediana con cinta frágil (QA #128)», torre
T9 y apartamento 903. El panel se abrió escribiendo el código en **Digita el
código que muestra el residente…** y pulsando **Buscar**, el mismo camino que usa
el guarda cuando no escanea con la cámara. Ninguna captura pulsó **Marcar
entregado**.

| Captura | Qué muestra |
|---|---|
| `antes-sin-cedula-390.png` | Antes: el label de la cédula es inline, el input mide 177 × 21 px, sin padding ni radio, y el botón **Marcar entregado** empieza donde termina el input. |
| `antes-sin-cedula-610.png` | Antes a 610 px: el input sigue inline y el botón se superpone 29.6 px sobre él. |
| `antes-con-cedula-390.png`, `antes-con-cedula-610.png` | Antes con la cédula escrita y el foco en el campo: el borde nativo no cambia el problema de flujo. |
| `despues-sin-cedula-390.png` | Después: label en bloque, input de 309 px con padding, borde y radio de 8 px, y 11.2 px entre el input y el botón. |
| `despues-sin-cedula-610.png` | Después a 610 px: el input ocupa 529 px y el botón queda debajo, también a 11.2 px. |
| `despues-con-cedula-390.png`, `despues-con-cedula-610.png` | Después con la cédula escrita: al enfocar, el borde pasa a verde y aparece el contorno de 2 px de `.form input:focus`. |
| `despues-busqueda-nombre-390.png`, `despues-busqueda-nombre-610.png` | El mismo `renderTercero()` pintado en `#tercero-resultados` al buscar por nombre: recibe el mismo `.form` y deja de tener el defecto. |

## Medidas

`getBoundingClientRect` y estilos calculados de `#tercero-cedula` en
`#pkg-entrega`:

| Medida | Antes 390 | Después 390 | Antes 610 | Después 610 |
|---|---|---|---|---|
| Ancho del input | 177 px | 309 px | 177 px | 529 px |
| Alto del input | 21 px | 37.6 px | 21 px | 37.6 px |
| Padding | `1px 2px` | `8.8px 9.6px` | `1px 2px` | `8.8px 9.6px` |
| Borde | `2px inset` | `1px solid rgb(215, 219, 221)` | `2px inset` | `1px solid rgb(215, 219, 221)` |
| Radio | 0 | 8 px | 0 | 8 px |
| `display` del input | `inline-block` | `block` | `inline-block` | `block` |
| `display` del label | `inline` | `block` | `inline` | `block` |
| Separación input → botón | 0 px | 11.2 px | −29.6 px | 11.2 px |
| Alto del panel | 358.5 px | 386.3 px | 314.5 px | 366.3 px |

Con la cédula escrita, el input enfocado mide el mismo alto y ancho, y el borde
pasa de `rgb(215, 219, 221)` a `rgb(46, 125, 50)` con el contorno verde de 2 px.

En las cuatro capturas de 390 px, `document.documentElement.scrollWidth` y
`clientWidth` quedaron en 375 px; a 610 px, en 595 px. El panel no desplaza la
página en horizontal.

## Recorrido

- **Buscar** con el código `QA128A` pinta el paquete y el campo de cédula en
  `#pkg-entrega`; el foco pasa al campo de cédula. El flujo no cambió.
- La búsqueda por nombre en **No registrado (entrega con cédula)** pinta el mismo
  markup en `#tercero-resultados` y ahora también queda estilizado.
- El label envuelve al input, así que pulsar el texto sigue enfocando el campo.
- El espacio nuevo sale de `.form`: no se agregaron textos, validaciones ni
  reglas de CSS.
