# QA visual: etiquetas de torre y apartamento en Configuración del conjunto (issue #245)

Revisión de la tarjeta **Configuración del conjunto** en `/admin` tras el reporte de
desalineación a 390 px. La app corre en `/admin` con un conjunto de prueba (`qa245`) y
la cuenta `admin_qa`; la configuración de torre está activada y las etiquetas tienen sus
valores por defecto «Torre» y «Apartamento».

- **Antes:** copia del contenido de `main` en el commit base `a43cef6`, servida en
  `http://127.0.0.1:8155` con base SQLite `vie_antes.db`.
- **Después:** worktree de la rama `efsierraa/feat-campos-configuracion-245`, servida en
  `http://127.0.0.1:8156` con base SQLite `vie_despues.db`.
- **Entorno común:** `VIE_ENFORCE_ADMIN_2FA=0`, `VIE_RATE_LIMIT=0`, `VIE_DEV=1` y
  `VIE_SECRET` propio de QA. No se usaron bases ni credenciales reales.
- **Navegador:** Chrome 159 headless por CDP, DPR 1. Se midió en español e inglés a
  390 × 844, 610 × 900 y 1100 × 900.
- **Capturas:** 390, 610 y 1100 px en español, más el foco en el campo de torre a 390 px.
  Las cifras crudas de ambos idiomas están en `medidas.json`.

## Antes y después

| Captura | Qué muestra |
|---|---|
| `antes-configuracion-390.png` | Antes a 390 px: «Etiqueta para apartamento» ocupa dos líneas y su input queda 10 px más abajo que el de torre. |
| `antes-configuracion-610.png`, `antes-configuracion-1100.png` | Antes a 610 y 1100 px: dos columnas alineadas; «Etiqueta para apartamento» cabe en una línea. |
| `despues-configuracion-390.png` | Después a 390 px: los dos campos se apilan a ancho completo, cada etiqueta en una línea y ambos inputs con 309 px de ancho. |
| `despues-configuracion-610.png`, `despues-configuracion-1100.png` | Después a 610 y 1100 px: dos columnas de igual ancho con los inputs a la misma altura. |
| `despues-configuracion-390-foco.png` | Después a 390 px con foco en el campo de torre: borde y contorno verdes de 2 px. |

## Medidas de alineación

`getBoundingClientRect().top` de `#config-etiqueta-torre` menos el de
`#config-etiqueta-apartamento` (0 px significa misma línea; un valor negativo indica que
el campo de torre queda más arriba):

| Ancho | Idioma | Antes | Después | Disposición después | Ancho de cada input | Alto del input |
|---|---|---|---|---|---|---|
| 390 px | Español | −10 px | −83,2 px (apilados) | Una columna | 309 px | 44 px |
| 390 px | Inglés | 0 px | −83,2 px (apilados) | Una columna | 309 px | 44 px |
| 610 px | Español | 0 px | 0 px | Dos columnas de 259,7 px | 259,7 px | 44 px |
| 610 px | Inglés | 0 px | 0 px | Dos columnas de 259,7 px | 259,7 px | 44 px |
| 1100 px | Español | 0 px | 0 px | Dos columnas de 342,2 px | 342,2 px | 37,6 px |
| 1100 px | Inglés | 0 px | 0 px | Dos columnas de 342,2 px | 342,2 px | 37,6 px |

Detalles medidos en los seis casos después:

- **Sin desbordamiento horizontal:** `document.documentElement.scrollWidth` igual a
  `clientWidth` en 390, 610 y 1100 px, en ambos idiomas.
- **Etiquetas en una línea:** las dos etiquetas miden una sola línea en los tres anchos
  y en ambos idiomas; en 390 px el apilado evita el salto de línea que causaba el
  desfase.
- **Misma línea visual:** en 610 y 1100 px la diferencia de borde superior e inferior
  entre ambos inputs es 0 px y la de ancho es 0 px.
- **Espaciado etiqueta-input:** 6,4 px en torre y 6,3–6,4 px en apartamento.
- **Foco visible:** con foco en `#config-etiqueta-torre`, `outline-style: solid`,
  `outline-width: 2px`, `outline-color: rgb(46, 125, 50)` y borde
  `rgb(46, 125, 50)`, igual que antes.
- **Objetivos táctiles:** los inputs miden 44 px de alto a 390 y 610 px; a 1100 px
  conservan la densidad de escritorio de 37,6 px.

## Alcance

El cambio solo agrega la clase `.campos-etiquetas` a la fila de esos dos campos y su
regla CSS; `.row` y los demás formularios no cambian. La prueba
`tests/test_torre_configurable.py::test_campos_de_etiquetas_alineados_en_rejilla`
comprueba la rejilla y el apilado en render; las capturas y medidas se tomaron sobre
las dos copias descritas arriba.
