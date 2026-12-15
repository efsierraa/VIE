# QA: zoom digital en los tres visores (issue #162)

Comprobación real en Chromium del zoom digital cuando la cámara no expone zoom
nativo, sobre la rama `efsierraa/zoom-digital`. La implementación está en
[`app/static/js/porteria.js`](../../../app/static/js/porteria.js) y
[`app/static/js/escaneo_barras.js`](../../../app/static/js/escaneo_barras.js);
la documentación de producto está en [`docs/zoom-camara.md`](../../zoom-camara.md).

Fecha: 2026-12-15. Incluye la ampliación a `3×` verificada con la misma guía el mismo
día. La ejecución de QA no modificó archivos rastreados; el resto de esta rama contiene
el cambio de producto descrito en el issue #162.

## Entorno

- App local en `http://127.0.0.1:8129` con `VIE_DATABASE_URL=sqlite:///./ignored/qa162/vie_qa_zoom162.db`,
  copia de `vie_qa.db`. La base original `vie_qa.db` no se tocó. También se usaron
  `VIE_SECRET=qa-zoom-162`, `VIE_ENFORCE_ADMIN_2FA=0`, `VIE_COOKIE_SECURE=0` y
  `VIE_RATE_LIMIT=0`.
- El servidor `vie-qa-wifi` del puerto 8443 y otros procesos no se interrumpieron.
- Sesión: conjunto `norte`, usuario `guarda_norte` (clave `clave123`), login real
  por `/login`.
- Navegador: **HeadlessChrome/159.0.0.0** en Windows, controlado por CDP en el
  puerto 9341, perfil propio `ignored/qa162/chrome-perfil`, `deviceScaleFactor: 1`.
  Viewports: **390 × 844** y **1100 × 900** CSS px.
- En este Chrome `'BarcodeDetector' in window` fue `false`; el escáner de guías
  usó el respaldo Code128 real de `escaneo_barras.js` (sin detector).

### Comandos principales

```bash
mkdir -p ignored/qa162
cp vie_qa.db ignored/qa162/vie_qa_zoom162.db

VIE_DATABASE_URL="sqlite:///./ignored/qa162/vie_qa_zoom162.db" \
VIE_SECRET="qa-zoom-162" VIE_ENFORCE_ADMIN_2FA=0 VIE_COOKIE_SECURE=0 VIE_RATE_LIMIT=0 \
.venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 8129

.venv/Scripts/python ignored/qa162/run_qa.py
```

El recorrido completo, las medidas y los errores de consola quedaron en
`ignored/qa162/resultados.json`; el script es `ignored/qa162/run_qa.py`.

## Qué fue real y qué fue simulado

**Real (sin modificar el código de la app):**

- Chromium real con la app FastAPI real y la copia de la base QA; login real.
- HTML, CSS y JavaScript de producción de la rama, incluidos `porteria.js`,
  `escaneo_barras.js`, `_zoom_camara.html` y el fallback Code128.
- Clics, pulsaciones de `+`/`−`, doble clic y botón `✕` enviados con
  `Input.dispatchMouseEvent` de CDP sobre las coordenadas reales de los elementos.
- Lecturas de DOM, atributos `data-*`, `--zoom-digital`, `getComputedStyle`,
  `getBoundingClientRect` y `scrollWidth/clientWidth` en el navegador.
- Capturas con `Page.captureScreenshot` (PNG 1:1 del viewport).
- Vigilancia de `Runtime.exceptionThrown`, `Runtime.consoleAPICalled` y
  `Log.entryAdded` por CDP.
- Lectura de la guía `JTC000282490061` con el lector real de barras del navegador
  sobre imágenes reales de `ignored/test_material/zoom-digital/`.

**Simulado:**

- **Cámara sin zoom nativo:** tras cargar la página se sustituyó
  `navigator.mediaDevices.getUserMedia` para devolver un
  `canvas.captureStream(15)` con la imagen de ensayo dibujada en un canvas de
  1200 × 1600 (guía) o 640 × 480 (visores `html5-qrcode`). La pista es un
  `CanvasCaptureMediaStreamTrack` real de Chrome, con `getCapabilities()`
  devolviendo `{}` (`zoom` ausente) y `getSettings()` con tamaño y 15 fps. Antes de
  mostrar la imagen, el canvas pinta un fondo gris sin código para que el visor no
  se cierre mientras se prepara el nivel.
- No hubo cámara física ni hardware de zoom nativo; el camino de zoom nativo no se
  repitió aquí (está cubierto en `docs/qa/zoom-camara-150/README.md`).
- **Cámara centrada a 2× (`centrada_0.9`):** para ese caso la foto de ensayo se
  dibujó escalada al 90 % y centrada alrededor del código en el canvas de
  1200 × 1600, simulando que el operador centra y aleja ligeramente la cámara.
  Es la misma foto de ensayo con otro encuadre, no una imagen distinta.
- En `#reader` y `#reader-pkg` (`html5-qrcode`) solo se verificaron la píldora,
  botones, doble clic, limpieza y consola con cámara gris; no se probó la
  decodificación de un QR en esos dos visores.

## Resultados de interacción

Los tres visores abrieron con cámara digital sin zoom nativo (`pistaZoom: null`).

| Comprobación | `#reader-guia` (`/guarda/paquetes`) | `#reader-pkg` (`/guarda/paquetes`) | `#reader` (`/guarda`) |
|---|---|---|---|
| Píldora visible al abrir cámara | Sí | Sí | Sí |
| `data-modo` / `data-zoom-camara` | `digital` | `digital` | `digital` |
| `data-niveles` | `[1,1.5,2,3]` | `[1,1.5,2,3]` | `[1,1.5,2,3]` |
| Etiqueta inicial / `data-indice` | `1×` / `0` | `1×` / `0` | `1×` / `0` |
| `−` deshabilitado en 1× / `+` habilitado | Sí / Sí | Sí / Sí | Sí / Sí |
| Caja: `data-zoom-modo` / `data-zoom-nivel` / `data-zoom-niveles` / `--zoom-digital` en 1× | `digital` / `1` / `[1,1.5,2,3]` / `1` | igual | igual |
| Video: `data-zoom-digital` | Ausente (la caja es la única fuente) | Ausente | Ausente |
| `.camara-contenedor` `overflow` | `hidden` | `hidden` | `hidden` |
| Video: `transform` en 1× | `matrix(1, 0, 0, 1, 0, 0)` | `matrix(1, 0, 0, 1, 0, 0)` | `matrix(1, 0, 0, 1, 0, 0)` |
| `+` una vez: etiqueta / índice / caja / transform | `1,5×` / `1` / `1.5` / `matrix(1.5, 0, 0, 1.5, 0, 0)` | igual | igual |
| `+` dos veces: etiqueta / índice / caja / transform | `2×` / `2` / `2` / `matrix(2, 0, 0, 2, 0, 0)` | igual | igual |
| En 2×: `+` y `−` habilitados | Sí / Sí | Sí / Sí | Sí / Sí |
| `+` tres veces: etiqueta / índice / caja / transform | `3×` / `3` / `3` / `matrix(3, 0, 0, 3, 0, 0)` | igual | igual |
| En 3×: `+` deshabilitado / `−` habilitado | Sí / Sí | Sí / Sí | Sí / Sí |
| `−` desde 1,5× vuelve a `1×` y deshabilita `−` | Sí | Sí | Sí |
| Doble clic en video desde 2× o 3× | Pasa a `1×` (índice `0`) | Pasa a `1×` | Pasa a `1×` |
| Doble clic en video desde 1× | Pasa a `1,5×` (índice `1`) | Pasa a `1,5×` | Pasa a `1,5×` |
| Objetivo del doble clic | `<video>` | `<video>` | `<video>` |
| Cierre con `✕`: control oculto (`hidden`, clase `hidden`, `display: none`) | Sí | Sí | Sí |
| Cierre con `✕`: se borran `data-modo`, `data-niveles`, `data-indice`, caja `data-zoom-modo`/`data-zoom-nivel`/`data-zoom-niveles` y `--zoom-digital` | Sí | Sí | Sí |
| Cierre con `✕`: video eliminado y estado de zoom limpio | Sí (`0` videos) | Sí (`0` videos) | Sí (`0` videos) |
| Cierre con `✕`: botón «Iniciar cámara» reabilitado | Sí | Sí | Sí |
| ARIA en digital (`control`, `−`, `+`) | «Zoom digital de la cámara», «Alejar zoom digital», «Acercar zoom digital» | igual | igual |
| ARIA al cerrar | «Zoom de la cámara», «Alejar cámara», «Acercar cámara» | igual | igual |
| Errores de consola / excepciones | 0 | 0 | 0 |

### Marco de guía e indicador

En `#reader-guia`, el marco es el pseudo-elemento `::after` de `#reader-guia`
(`inset: var(--marco-guia-y) var(--marco-guia-x)`, es decir 22 % / 6 %) y el
indicador se ancla con un hueco de 6 px. Las posiciones se mantuvieron al cambiar
de nivel porque el marco vive en el contenedor y el video se transforma dentro:

| Viewport / nivel | Marco relativo al visor | Indicador relativo al marco | Fracción visible del video (`visor / video`) | Centro del video respecto al visor |
|---|---|---|---|---|
| 390 / 1× | `left 18,53`, `top 90,62`, `271,94 × 230,75` px | `left 6,00`, `top 6,00` px | `1,00` | `dx 0,00`, `dy 0,00` |
| 390 / 1,5× | `left 18,53`, `top 90,62`, `271,94 × 230,75` px | `left 6,00`, `top 6,00` px | `0,667` | `dx 0,00`, `dy 0,00` |
| 390 / 2× | `left 18,53`, `top 90,62`, `271,94 × 230,75` px | `left 6,00`, `top 6,00` px | `0,50` | `dx 0,00`, `dy 0,00` |
| 1100 / 1,5× | `left 20,39`, `top 99,71`, `299,22 × 253,89` px | `left 6,00`, `top 6,00` px | `0,667` | `dx 0,00`, `dy -0,01` |

No hubo desborde horizontal en ningún estado: `scrollWidth == clientWidth`
(375 px con scrollbar en viewport de 390; 1085 px en viewport de 1100).

## Lectura real de la guía `JTC000282490061`

El lector fallback de `escaneo_barras.js` exige 600 ms de estabilidad y muestra el
indicador verde «Mantén quieto» mientras confirma. La imagen de entrada fue
`ignored/test_material/zoom-digital/guia-1x.jpg` (1200 × 1600) salvo el caso
centrado indicado.

| Nivel | Alimentación de cámara | Resultado | Tiempo hasta leer | Indicador verde |
|---|---|---|---|---|
| 1× | Foto completa 1200 × 1600 | ✅ `JTC000282490061` | 0,74 s | Sí, capturado |
| 1,5× | Foto completa 1200 × 1600 | ✅ `JTC000282490061` | 0,62 s | Sí, capturado |
| 2× | Foto completa 1200 × 1600 | ✅ `JTC000282490061` | 0,67 s | Sí, capturado |
| 2× | Cámara centrada y 10 % más lejos (`centrada_0.9`) | ✅ `JTC000282490061` | 0,66 s | Sí, capturado |
| 3× | Foto completa 1200 × 1600 | ❌ No lee: las barras (~420 px) superan el tercio central (400 px) | — | No |
| 3× | Cámara centrada 0,75× (`centrada_0.75`) | ✅ `JTC000282490061` | 0,78–0,80 s | Sí, capturado |
| 3× | Cámara centrada 0,9× (`centrada_0.9`) | ❌ No lee: la zona de silencio no cabe (márgenes 41/35 px; requiere ~56 px por lado) | — | No |

Tras cada lectura el visor detuvo la cámara, ocultó y limpió el control, y mostró
el panel con la guía en `#pkg-guia` y las acciones «Registrar paquete»/«Entregar
paquete». No se pulsó ninguna acción ni se llamó al backend de paquetes.

### Corrección para 3× (radios de binarización)

El recorte central de `3×` cambia la escala de las barras dentro del canvas del lector.
Con las configuraciones que servían para `2×`, los radios probados a `3×` eran `[24, 18,
72, 54]`; sobre el canvas real de `centrada_0.75` la fila `y=768` decodifica
`JTC000282490061` con radios `44–48` y factor `0.98`.

`configuraciones("ampliado", zoomRecorte)` añade ahora una sola combinación para
`zoomRecorte > 2`: `[round(base * 4 * 2), 0.97]`. Se eligió `48` con `0.97` porque
`48` con `0.94`, `0.96` o `0.98` agrega lecturas erróneas en `centrada_0.45`. En
Chromium real sobre el código actual, `centrada_0.75` a `3×` leyó
`JTC000282490061` en 3 de 3 intentos (0,78 / 0,80 / 0,79 s) con indicador verde
capturado; `1×`, `1,5×`, `2×` y `2× centrada 0.9` siguieron leyendo sin cambios.

### Verificación de la corrección B1 del lector

En la pasada previa la foto completa a 2× no leía: el recorte central 2× dejaba
al codificador en un caso marginal y el fallback solo probaba radios de
ampliación `base*4` y `base*3`, calculados para el ancho del cuadro sin escalar
por el zoom digital.

La rama actual aplica la corrección B1 en
`configuraciones("ampliado")` de `app/static/js/escaneo_barras.js`: cuando
`zoomDigitalDeVideo(video) > 1` añade también los radios
`Math.round(base * 4 * zoom)` y `Math.round(base * 3 * zoom)`. Con esa versión, el
recorrido completo volvió a ejecutarse y la foto completa **sí lee a 2×**
(`JTC000282490061` en 0,67 s, con indicador verde capturado), además de 1× y 1,5×.
La lectura con cámara centrada 0,9 a 2× también sigue funcionando (0,66 s).

El recorrido se repitió tras los ajustes de revisión (`zoomDigitalAplicable`
capturado una vez por cuadro y paso del `zoomRecorte` a `capturarRoi`/
`configuraciones`; índice inicial correcto cuando los niveles digitales incluyen 1;
lectura del nivel desde `.camara-contenedor[data-zoom-nivel]` validada contra
`data-zoom-niveles` publicado por `porteria.js`, helper de lectura directa de
`BarcodeDetector`, etiquetas ARIA digitales y radio con zoom; encuadre tras
`prepararCuadro()`, `RADIO_MAXIMO=128`, lectura unificada con `detectarEnFuente()`
y canvas capturado antes del `await`, sin trabajo de DOM repetido en zoom digital
ni caja en modo nativo; caja como única fuente de `data-zoom-nivel`/`data-zoom-niveles`
sin `data-zoom-digital` en el video, `.camara-contenedor` con `overflow: hidden`,
`estado.intentos` homogeneizado, errores del detector reportados y validación de
sesión/video al aplicar nivel digital) con los mismos resultados de lectura, píldora,
doble clic, limpieza y cero errores de consola.

En todos los casos el visor detuvo la cámara, ocultó y limpió el control, y mostró
el panel con la guía en `#pkg-guia` y las acciones «Registrar paquete»/«Entregar
paquete». No se pulsó ninguna acción ni se llamó al backend de paquetes. Los
errores de consola y excepciones siguieron en cero.

## Capturas

Todas las capturas son reales del viewport con Chrome headless por CDP, PNG 1:1.
`390` = 390 × 844 px; `1100` = 1100 × 900 px. El fondo gris es la cámara simulada
sin imagen activa.

| Archivo | Pantalla / visor | Estado |
|---|---|---|
| `guia-digital-1x-390.png` | `/guarda/paquetes`, `#reader-guia` | Cámara abierta, píldora digital `1×`, `−` deshabilitado, indicador rojo «Apunta al código», marco guía. |
| `guia-indicador-rojo-390.png` | `/guarda/paquetes`, `#reader-guia` | Mismo estado, captura dedicada al indicador rojo. |
| `guia-digital-1_5x-390.png` | `/guarda/paquetes`, `#reader-guia` | `1,5×` tras pulsar `+`; video escalado y marco/indicador alineados. |
| `guia-digital-2x-390.png` | `/guarda/paquetes`, `#reader-guia` | `2×`; `+` deshabilitado, `−` habilitado. |
| `guia-lectura-verde-1x-390.png` | `/guarda/paquetes`, `#reader-guia` | Foto completa a 1×; indicador verde «Mantén quieto» y marco verde. |
| `guia-lectura-1x-390.png` | `/guarda/paquetes`, `#reader-guia` | Lectura de `JTC000282490061` a 1×; panel de acciones. |
| `guia-lectura-verde-1_5x-390.png` | `/guarda/paquetes`, `#reader-guia` | Foto completa a 1,5×; indicador verde. |
| `guia-lectura-1_5x-390.png` | `/guarda/paquetes`, `#reader-guia` | Lectura de `JTC000282490061` a 1,5×. |
| `guia-lectura-verde-2x-390.png` | `/guarda/paquetes`, `#reader-guia` | Foto completa a 2×; guía dentro del marco, indicador verde. |
| `guia-lectura-2x-390.png` | `/guarda/paquetes`, `#reader-guia` | Lectura de `JTC000282490061` a 2× con la foto completa. |
| `guia-lectura-verde-centrada_0_9_2x-390.png` | `/guarda/paquetes`, `#reader-guia` | Cámara centrada 0,9 a 2×; guía dentro del marco, indicador verde. |
| `guia-lectura-centrada_0_9_2x-390.png` | `/guarda/paquetes`, `#reader-guia` | Lectura de `JTC000282490061` con cámara centrada 0,9 a 2×. |
| `guia-digital-1_5x-1100.png` | `/guarda/paquetes`, `#reader-guia` | Escritorio; `1,5×` con marco e indicador rojo. |
| `guia-digital-3x-390.png` | `/guarda/paquetes`, `#reader-guia` | `3×`; `+` deshabilitado, `−` habilitado. |
| `guia-digital-3x-1100.png` | `/guarda/paquetes`, `#reader-guia` | Escritorio; `3×`. |
| `guia-lectura-verde-3x-centrada_0_75-390.png` | `/guarda/paquetes`, `#reader-guia` | Cámara centrada 0,75 a 3×; indicador verde y marco verde. |
| `guia-lectura-3x-centrada_0_75-390.png` | `/guarda/paquetes`, `#reader-guia` | Lectura de `JTC000282490061` a 3× con cámara centrada 0,75. |
| `pkg-digital-1x-390.png` | `/guarda/paquetes`, `#reader-pkg` | `html5-qrcode` con cámara sin zoom; píldora digital `1×`. |
| `pkg-digital-1_5x-390.png` | `/guarda/paquetes`, `#reader-pkg` | `1,5×`, video escalado. |
| `pkg-digital-2x-390.png` | `/guarda/paquetes`, `#reader-pkg` | `2×`, `+` deshabilitado. |
| `pkg-digital-3x-390.png` | `/guarda/paquetes`, `#reader-pkg` | `3×`, `+` deshabilitado. |
| `pkg-digital-2x-1100.png` | `/guarda/paquetes`, `#reader-pkg` | Escritorio; `2×`. |
| `guarda-digital-1x-390.png` | `/guarda`, `#reader` | Ingresos con cámara sin zoom; píldora digital `1×`. |
| `guarda-digital-2x-390.png` | `/guarda`, `#reader` | `2×`, `+` deshabilitado. |
| `guarda-digital-3x-390.png` | `/guarda`, `#reader` | `3×`, `+` deshabilitado. |
| `guarda-digital-1_5x-1100.png` | `/guarda`, `#reader` | Escritorio; `1,5×`. |

## Limitaciones

- La cámara es simulada con `canvas.captureStream()`; no se probó una webcam física.
  El camino de zoom nativo queda cubierto por la QA de `docs/qa/zoom-camara-150`.
- `html5-qrcode` en `#reader` y `#reader-pkg` solo escala la vista con CSS; en esta
  QA no se probó la decodificación de un QR en esos visores, solo la píldora, los
  botones, el doble clic, la limpieza y la ausencia de errores.
- Las lecturas de esta pasada se hicieron con las correcciones B1 y de `3×` aplicadas
  en `app/static/js/escaneo_barras.js`; verificar que el despliegue incluya esos
  cambios antes de dar por buena la lectura a 2× y 3×.
- A `3×` el código debe caber en el tercio central con su zona de silencio; la foto
  completa de ensayo no lee porque sus barras superan el tercio central, y
  `centrada_0.9` no lee porque los márgenes no alcanzan los 10 módulos de silencio.
- En encuadres muy alejados a `3×` (`centrada_0.5` y `centrada_0.45`) las
  configuraciones previas de binarización pueden producir lecturas espurias
  (`5235712724760164030959`, `283024275401343719`). El añadido `[radio 48, factor 0.97]`
  no las introduce; endurecer el filtro de candidatos queda pendiente.

## Artefactos de QA

- `ignored/qa162/run_qa.py`: recorrido Chromium/CDP completo; genera las capturas y
  `resultados.json`.
- `ignored/qa162/resultados.json`: estados DOM/CSS, medidas, lecturas y consola.
- `ignored/qa162/debug_2x.py`, `debug_filter.py`, `debug_video.py`,
  `search_2x.py`: diagnósticos del caso 2× (no forman parte del recorrido
  principal). El servidor local de la QA se detuvo al terminar.
