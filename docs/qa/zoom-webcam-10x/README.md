# QA: zoom digital hasta 10× con realce de imagen

Comprobación funcional en Chromium del zoom de cámara de los tres visores de portería
hasta `10×` y del realce visible al acercar. La implementación está en
[`app/static/js/porteria.js`](../../../app/static/js/porteria.js),
[`app/static/js/escaneo_barras.js`](../../../app/static/js/escaneo_barras.js),
[`app/static/style.css`](../../../app/static/style.css) y
[`app/templates/base.html`](../../../app/templates/base.html); la documentación de
producto está en [`docs/zoom-camara.md`](../../zoom-camara.md).

Fecha: 2026-12-16.

## Entorno y método

- App local en `http://127.0.0.1:8131` sobre una copia de `vie_qa.db`; sesión
  `norte / guarda_norte` con login real. No se tocó la base original.
- HeadlessChrome controlado por CDP, ventanas de `390 × 844` (móvil) y `1100 × 900`
  (escritorio), `deviceScaleFactor: 1`.
- Cámara simulada con `canvas.captureStream(15)` y la guía
  `ignored/test_material/zoom-digital/guia-1x.jpg` (`1200 × 1600`), sin zoom nativo
  (`getCapabilities().zoom` ausente). Las capturas con imagen muestran la guía a `10×`;
  las capturas de interacción usan el fondo gris para que el lector no cierre la cámara.
- Recorrido: `ignored/qa-zoom10/run_qa.py`; resultados en
  `ignored/qa-zoom10/resultados.json` (no versionados).

## Resultados

| Comprobación | `#reader-guia` | `#reader-pkg` | `#reader` |
|---|---|---|---|
| Niveles publicados | `[1, 1.5, 2, 3, 4, 5, 6, 7, 8, 9, 10]` | igual | igual |
| Etiqueta inicial / `−` deshabilitado | `1×` / sí | `1×` / sí | `1×` / sí |
| Diez clics en `+` llegan a `10×` | sí | sí | sí |
| En `10×`: `+` deshabilitado / `−` habilitado | sí / sí | sí / sí | sí / sí |
| Transformación del video en `10×` | `matrix(10, 0, 0, 10, 0, 0)` | igual | igual |
| `data-zoom-nivel` / `--zoom-digital` en `10×` | `10` / `10` | `10` / `10` | `10` / `10` |
| `data-zoom-mejora` en `10×` | `1` | `1` | `1` |
| Filtro calculado en `10×` | `contrast(1.08) brightness(1.03) url("#zoom-mejora-nitidez")` | igual | igual |
| `−` desde `10×` | baja a `9×` | — | — |
| Doble clic en el video desde `9×` | vuelve a `1×`, quita `data-zoom-mejora` y deja `filter: none` | — | — |
| Cierre con `✕` | píldora oculta; se limpian `data-zoom-modo`, `data-zoom-nivel`, `data-zoom-mejora` y `--zoom-digital` | — | — |
| `overflow` del visor | `hidden` | `hidden` | `hidden` |
| Errores de consola / excepciones | 0 | 0 | 0 |

La propiedad `overflow: hidden` del contenedor recorta la vista escalada; el marco de
guía, el indicador y la píldora quedan en coordenadas del visor y no se escalan.

## Capturas

Todas son PNG reales del viewport capturados por CDP.

| Archivo | Pantalla / estado |
|---|---|
| `guia-1x-390.png` | `/guarda/paquetes`, `#reader-guia`, móvil, `1×` sin realce. |
| `guia-10x-390.png` | `#reader-guia`, móvil, `10×` con la guía visible y el filtro de realce aplicado. |
| `guia-10x-1100.png` | `#reader-guia`, escritorio, `10×` con la guía visible y el filtro aplicado. |
| `pkg-10x-390.png` | `/guarda/paquetes`, `#reader-pkg`, móvil, `10×`. |
| `guarda-10x-390.png` | `/guarda`, `#reader`, móvil, `10×`. |

## Lecturas y límites

La lectura real del lector de guías con el realce activo se probó en Chromium con la
guía `JTC000282490061`: sigue leyendo en `1×`, `1.5×`, `2×` y `3×` con el encuadre del
QA histórico (`docs/qa/zoom-digital-162/`), y rechaza los falsos positivos que aparecían
al alejar la etiqueta y recortar `4×`–`6×`. A `10×` una guía Code128 larga que ocupa la
décima parte del cuadro no se lee en una cámara de `1200 × 1600`: el recorte no tiene
suficientes píxeles por módulo; bajar el zoom o acercar la etiqueta es la acción correcta.
El detalle de esos experimentos está en [`docs/experimentos-zoom.md`](../../experimentos-zoom.md).

La cámara de esta QA es simulada con un canvas; no se probó una webcam física ni el
camino de zoom nativo (cubierto por `docs/qa/zoom-camara-150/`). En `#reader` y
`#reader-pkg`, `html5-qrcode` sigue analizando el cuadro completo; el zoom digital y su
realce cambian la vista, no el recorte que entrega esa librería.
