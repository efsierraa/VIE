# QA: lector de guías con webcam estándar y tipo de código global (issue #167)

Comprobación del lector de guías con condiciones de webcam de portería (Logitech Brio
100) y del selector global **QR / código de barras / ambos** en los tres visores. La
implementación está en `app/static/js/escaneo_barras.js`, `app/static/js/porteria.js`,
`app/static/js/guarda_paquetes.js`, `app/static/js/guarda_ingresos.js` y
`app/static/js/escaneo_barras.js`; la documentación de producto está en
[`docs/escaneo-barras.md`](../../escaneo-barras.md) y
[`docs/configuracion-camara.md`](../../configuracion-camara.md).

Fecha: 2026-12-15. La QA no modificó archivos rastreados durante la ejecución.

## Condiciones medidas en el video de la Brio 100

El material aportado `ignored/test_material/2026-12-15 17-47-39.mp4` es una grabación de
pantalla de 1920×1080, 60 fps y 56,43 s del visor de guías abierto en el computador de
portería. El video de la webcam se dibuja en el preview del visor de ~508×280 px físicos
(339 CSS px a DPR 1,5), no en un archivo de cámara aparte.

| Medida | Valor observado |
|---|---|
| Barcode de la guía `48751783997` en frames 25–34 s | 42–55 % del ancho del preview (~215–280 px) y 23–28 % del alto (~65–78 px) |
| Ancho de barras en el preview grabado | ~1,6–2,5 px/módulo |
| Indicador durante todo el tiempo con cámara abierta | rojo, «Apunta al código»; nunca pasó a verde |
| Etiqueta | brillo especular sobre la etiqueta, etiqueta curva en el sobre, leve inclinación y desenfoque con foco fijo |
| Cámara | Logitech Brio 100: 1080p30, foco fijo, sin zoom nativo (especificaciones del fabricante) |

El preview de la grabación está reescalado a ~0,265× respecto del stream crudo de la
cámara; por eso el video no se puede usar directamente como entrada de decodificación.
`zxing-cpp` no leyó ningún cuadro muestreado cada 0,1 s en 24–36 s ni 43–52 s, con varios
binarizadores, inversión y escalas. Para el banco de pruebas se generaron fotogramas
sintéticos a resolución cruda (640×360, 1280×720 y 1920×1080) con el código
`48751783997` en Code128 B y C y `JTC000282490061` en Code128 A, variando desenfoque,
ruido, rotación, perspectiva, brillo, compresión JPEG y posición.

Fotogramas de regresión versionados en esta carpeta:

| Archivo | Resolución | Texto / modo | Módulo | Blur | Rotación | Ruido / brillo / contraste |
|---|---|---|---|---|---|---|
| `webcam-720p-cerca-48751783997.jpg` | 1280×720 | `48751783997` Code128 B | 3,69 px | 1,8 px | 1,5° | ruido σ=4, brillo 0,15, contraste 0,8 |
| `webcam-1080p-media-48751783997.jpg` | 1920×1080 | `48751783997` Code128 B | 3,69 px | 1,6 px | 0° | ruido σ=3, sin brillo, contraste 1,0 |
| `webcam-720p-cerca-JTC000282490061.jpg` | 1280×720 | `JTC000282490061` Code128 A | 3,20 px | 1,8 px | 1° | ruido σ=4, brillo 0,12 |
| `token-code128.png` | 1800×600 | token de prueba de 77 caracteres Code128 B | 2,00 px | 0 | 0° | texto libre de pase |

Las pruebas de `tests/test_escaneo_barras.py` leen los tres fotogramas de webcam y el
token con el lector propio. Esa prueba falla si el pipeline deja de leer el caso de
webcam.

## Banco de experimentos

`ignored/research167/autoresearch.sh` ejecuta `bench.js` sobre 25 fotogramas sintéticos
con 1,4–5,5 px/módulo, blur 0,7–2,6 px, rotaciones, 180°/90°, ruido, JPEG, brillo
especular, perspectiva, movimiento y posiciones fuera del recorte central. El bucle
`/autoresearch` registró cada iteración en `ignored/research167/autoresearch.jsonl`:

| Versión | Leídas | Falsas | ms/vuelta prom. / peor | Nota |
|---|---|---|---|---|
| Línea base `main` 7ee46c4 | 9/25 (36 %) | 4 | 20,1 / 48,1 | 24 filas, un recorte, sin subpíxel |
| Lector nuevo | 23/25 (92 %) | 0 | 16,8 / 30,7 | consenso, verificación, subpíxel, promedio, enfoque, 180°/90° |
| Límite restante 1 | no lee | — | — | `muyborrosa_b`: blur 2,6 px sobre módulo de 4,1 px |
| Límite restante 2 | no lee | — | — | `mov_b`: barrido horizontal de 9 px |

`zxing-cpp` tampoco lee esos dos fotogramas límite. El banco completo y el generador
están en `ignored/research167/` (material de trabajo no rastreado).

## QA real en Chromium

- App local en `http://127.0.0.1:8130` con `VIE_DATABASE_URL=sqlite:///./ignored/qa167/vie_qa_167.db`
  (copia de `vie_qa.db`), `VIE_SECRET=qa-167-secret`, `VIE_ENFORCE_ADMIN_2FA=0`,
  `VIE_COOKIE_SECURE=0`, `VIE_RATE_LIMIT=0`.
- Navegador: **HeadlessChrome 159.0.8154.59** en Windows, controlado por CDP en el
  puerto 9352, perfil propio `ignored/qa167/chrome-perfil-qa`, `deviceScaleFactor: 1`.
  Viewports 390×844 y 1100×900 CSS px. En este Chrome `'BarcodeDetector' in window` es
  `false`, así que el lector usó su respaldo Code128 propio.
- Sesión: conjunto `norte`, usuario `guarda_norte` (clave `clave123`), login real por
  `/login`. Clics con `Input.dispatchMouseEvent` de CDP sobre las coordenadas reales de
  los botones.
- Registro completo de medidas en [`resultados.json`](resultados.json). El recorrido está
  en `ignored/qa167/run_qa.py`.
- Errores de consola y excepciones al final del recorrido: `0`.

### Qué fue real y qué fue simulado

**Real:**

- Chromium con la app FastAPI real y la copia de la base QA; login real.
- HTML, CSS y JavaScript de producción, incluidos `escaneo_barras.js`, `porteria.js`,
  los tres visores y el diálogo de configuración.
- DOM, atributos `data-*`, estilos calculados, `getBoundingClientRect`, `getUserMedia` y
  `applyConstraints` observados en el navegador.
- Decodificación real de los fotogramas de la guía `JTC000282490061` y de los códigos
  de barras/QR con los tokens firmados de la base QA.
- Capturas PNG 1:1 del viewport con `Page.captureScreenshot`.

**Simulado:**

- La cámara se sustituyó por `canvas.captureStream(15)` con la imagen de ensayo o con los
  QR y códigos de barras de prueba; la pista es un `CanvasCaptureMediaStreamTrack` real de
  Chrome. `getCapabilities()` devolvía `{}` salvo en la prueba de controles de cámara,
  donde devolvía los modos continuos.
- `getUserMedia` se reemplazó en la página para registrar las restricciones recibidas y
  devolver el stream del canvas. En la prueba de respaldo rechazaba la cámara guardada
  con `NotFoundError`.
- No hubo cámara física en esta pasada de QA; las condiciones de la webcam salen del
  video aportado y de las especificaciones de la Brio 100.

### Configuración de cámara

| Comprobación | Resultado |
|---|---|
| Opciones del grupo **Tipo de código para los visores** | `ambos` (marcada por defecto), `barras`, `qr` |
| Guardar `barras` y cerrar el diálogo | `localStorage.vie_tipo_codigo = "barras"`, diálogo cerrado |
| Captura móvil | [`ajustes-camara-390.png`](ajustes-camara-390.png) |
| Captura escritorio | [`ajustes-camara-1100.png`](ajustes-camara-1100.png) |

### Visor de guías

La cámara de ensayo mostró `guia-1x.jpg` (1200×1600) en el momento de abrir el visor.
El indicador verde se observó antes de entregar la guía.

| Modo | Guía leída | Tiempo hasta leer | Indicador verde | Errores |
|---|---|---|---|---|
| `barras`, móvil | `JTC000282490061` | 0,80 s | sí, a los 0,22 s | 0 |
| `barras`, escritorio | `JTC000282490061` | leyó | sí | 0 |
| `ambos` (por defecto) | `JTC000282490061` | 0,94 s | sí, a los 0,22 s | 0 |
| `qr` con QR que contiene la guía | `JTC000282490061` | 0,06 s | no aplica (QR inmediato) | 0 |

Medidas del estado verde en el viewport móvil:

- Indicador: fondo `rgb(27, 94, 32)`, texto blanco «Mantén quieto», caja en
  `left 57,5`, `top 489,5`, `130,2 × 26,3 px`, por encima del marco (marco del visor en
  `top 431,1`, altura `412 px`, inset superior 22 % → borde superior del marco ~`521,7`).
- Marco de guía: borde `3 px` color `rgb(67, 160, 71)`.
- Máscara exterior: `box-shadow: rgba(0, 0, 0, 0.28) 0 0 0 999px`.

Capturas: [`guia-barras-verde-390.png`](guia-barras-verde-390.png),
[`guia-barras-escritorio-verde-1100.png`](guia-barras-escritorio-verde-1100.png),
[`guia-barras-leido-390.png`](guia-barras-leido-390.png),
[`guia-ambos-verde-390.png`](guia-ambos-verde-390.png),
[`guia-ambos-leido-390.png`](guia-ambos-leido-390.png).

### Zoom digital de la guía

Modo `ambos` (por defecto). La imagen se ocultó hasta dejar el nivel de zoom aplicado, y
luego se mostró; el tiempo se mide desde que aparece la imagen.

| Nivel | Encuadre de la cámara | Guía leída | Tiempo | Verde |
|---|---|---|---|---|
| `1×` | foto completa | `JTC000282490061` | 0,86 s | 0,17 s |
| `1,5×` | foto completa | `JTC000282490061` | 0,87 s | 0,32 s |
| `2×` | foto completa | `JTC000282490061` | 0,73 s | 0,14 s |
| `3×` | foto centrada y alejada a 0,75× alrededor de la guía | `JTC000282490061` | 0,75 s | 0,17 s |

La captura del nivel `3×` verde está en
[`zoom-3_centrada075-verde-390.png`](zoom-3_centrada075-verde-390.png). A `3×` la foto
completa no cabe en el tercio central (el código mide ~420 px y el tercio ~400 px): el
guardia debe centrar el código y alejar un poco la etiqueta, como en el caso ensayado.

### Cámara seleccionada, respaldo y controles

| Comprobación | Resultado |
|---|---|
| Cámara guardada `camara-prueba` | `getUserMedia` recibe `deviceId: {exact: "camara-prueba"}`, `width: {ideal: 1920}`, `height: {ideal: 1080}`; lee `JTC000282490061` en 0,81 s |
| Cámara guardada ausente `camara-mala` | primer intento con `deviceId: {exact: "camara-mala"}` rechazado con `NotFoundError`; segundo intento con `facingMode: "environment"` y 1920×1080; aviso `La cámara guardada no está disponible. Se usó la cámara automática.`; lee la guía en 0,33 s |
| Pista con `focusMode`, `exposureMode` y `whiteBalanceMode` | tres llamadas a `applyConstraints`: `{advanced: [{focusMode: "continuous"}]}`, `{advanced: [{exposureMode: "continuous"}]}` y `{advanced: [{whiteBalanceMode: "continuous"}]}`; lee la guía sin errores |
| Pista sin esas capacidades (`{}`) | la cámara abre y lee normalmente; no se registran errores |

### Visores de QR en los tres modos

El contenido de los códigos de barras de prueba es el mismo token firmado de un paquete
de la base QA; el servidor lo validó por los mismos endpoints que un QR. No se pulsó
**Entregar** ni se cambió el estado de un paquete.

| Visor | Modo | Entrada | Resultado | Tiempo |
|---|---|---|---|---|
| `#reader` (`/guarda`) | `barras` | barra Code128 del token | muestra el paquete | 0,92 s |
| `#reader` (`/guarda`) | `ambos` | QR del token | muestra el paquete | 0,09 s |
| `#reader` (`/guarda`) | `qr` | QR del token | muestra el paquete | 0,08 s |
| `#reader-pkg` (`/guarda/paquetes`) | `barras` | barra Code128 del token | muestra el paquete | 0,91 s |
| `#reader-pkg` (`/guarda/paquetes`) | `ambos` | QR del token | muestra el paquete | 0,08 s |

Captura de `/guarda` tras leer el token en modo código de barras:
[`guarda-barras-390.png`](guarda-barras-390.png).

## Capturas

| Archivo | Qué muestra |
|---|---|
| [`guia-barras-verde-390.png`](guia-barras-verde-390.png) | Guía en modo barras, móvil, indicador y marco verdes encima del código |
| [`guia-barras-escritorio-verde-1100.png`](guia-barras-escritorio-verde-1100.png) | El mismo estado en 1100×900 |
| [`guia-ambos-verde-390.png`](guia-ambos-verde-390.png) | Modo ambos (html5-qrcode + lector de barras sobre el mismo video) |
| [`zoom-3_centrada075-verde-390.png`](zoom-3_centrada075-verde-390.png) | Nivel 3× con guía centrada y alejada; marco e indicador verdes |
| [`ajustes-camara-390.png`](ajustes-camara-390.png) | Diálogo de configuración con el selector de tipo de código, móvil |
| [`ajustes-camara-1100.png`](ajustes-camara-1100.png) | El mismo diálogo en escritorio |
| [`guarda-barras-390.png`](guarda-barras-390.png) | `/guarda` tras validar el token leído desde un código de barras |

## Dónde vive la evidencia

- Fotogramas de regresión: `docs/qa/escaneo-webcam-167/*.jpg`, `token-code128.png` y
  `tests/test_escaneo_barras.py`.
- Resultados de QA: [`resultados.json`](resultados.json); script de ejecución:
  `ignored/qa167/run_qa.py`.
- Banco de experimentos: `ignored/research167/autoresearch.md`,
  `autoresearch.sh` y `autoresearch.jsonl`.
- Verificación local:

```powershell
.venv\Scripts\python -m pytest tests/test_escaneo_barras.py tests/test_configuracion_camara.py tests/test_sintaxis_js.py
node --check app/static/js/escaneo_barras.js
node --check app/static/js/porteria.js
node --check app/static/js/guarda_paquetes.js
node --check app/static/js/guarda_ingresos.js
```
