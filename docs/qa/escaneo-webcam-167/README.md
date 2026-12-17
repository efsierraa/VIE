# QA: lector de guías con webcam estándar, restauración 1D y formato de códigos generados

Comprobación del lector de guías con condiciones de webcam de portería (Logitech Brio
100) y del formato de códigos generados por usuario (**QR** o **código de barras**) para
pases de visita y reclamos de paquete. La implementación está en
`app/static/js/escaneo_barras.js`, `app/static/js/porteria.js`,
`app/static/js/guarda_paquetes.js`, `app/static/js/guarda_ingresos.js`,
`app/codigos.py` y `app/routers/api.py`; la documentación de producto está en
[`docs/escaneo-barras.md`](../../escaneo-barras.md),
[`docs/codigos-generados.md`](../../codigos-generados.md) y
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
| Versión final | 23/25 (92 %) | 0 | 16,8 / 32,8 | consenso, verificación, subpíxel, promedio, enfoque, 180°/90° |
| Límite restante 1 | no lee | — | — | `muyborrosa_b`: blur 2,6 px sobre módulo de 4,1 px |
| Límite restante 2 | no lee | — | — | `mov_b`: barrido horizontal de 9 px |

`zxing-cpp` tampoco lee esos dos fotogramas límite. El banco completo y el generador
están en `ignored/research167/` (material de trabajo no rastreado).

## QA real en Chromium

- App local en `http://127.0.0.1:8130` con `VIE_DATABASE_URL=sqlite:///./ignored/qa167/vie_qa_167.db`
  (copia de `vie_qa.db`), `VIE_SECRET=qa-167-secret`, `VIE_ENFORCE_ADMIN_2FA=0`,
  `VIE_COOKIE_SECURE=0`, `VIE_RATE_LIMIT=0`. La base de la copia se migró al arrancar:
  recibió la columna `users.formato_codigo` (en esa corrida con `qr` por defecto; el
  código actual usa `barras` por defecto y restringe la elección a administración).
- Navegador: **HeadlessChrome 159.0.8154.59** en Windows, controlado por CDP en el
  puerto 9352, perfil propio `ignored/qa167/chrome-perfil-qa`, `deviceScaleFactor: 1`.
  Viewports 390×844 y 1100×900 CSS px. En este Chrome `'BarcodeDetector' in window` es
  `false`, así que el lector usó su respaldo Code128 propio.
- Sesión: conjunto `norte`, usuario `guarda_norte` (clave `clave123`), login real por
  `/login`. Clics con `Input.dispatchMouseEvent` de CDP sobre las coordenadas reales de
  los botones. Las peticiones al CDN de `html5-qrcode` se sirvieron en la QA desde la
  copia local del mismo archivo para no depender de la red.
- Registro completo de medidas en [`resultados.json`](resultados.json). El recorrido está
  en `ignored/qa167/run_qa.py`.
- Errores de consola y excepciones al final del recorrido: `0`.

### Qué fue real y qué fue simulado

**Real:**

- Chromium con la app FastAPI real y la copia de la base QA; login real.
- HTML, CSS y JavaScript de producción, incluidos `escaneo_barras.js`, `porteria.js`,
  los tres visores, `/cuenta` y la migración de base.
- DOM, atributos `data-*`, estilos calculados, `getUserMedia` y `applyConstraints`
  observados en el navegador; `PATCH /api/perfil` y la generación real del pase con el
  generador de `app/codigos.py`.
- Decodificación real de los fotogramas de la guía `JTC000282490061` y de los códigos
  de barras/QR con los tokens y códigos cortos de la base QA.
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

### Mi perfil: formato de códigos generados

El formato solo lo elige una cuenta con rol `admin`: la sección **Formato de mis
códigos** aparece en `/cuenta` con el selector para administración, con **Código de
barras** marcado por defecto. Residentes y guardas ven **Formato de los códigos** con el
aviso de que sus códigos se emiten siempre como código de barras y sin radios ni botón;
reciben `403` si envían `formato_codigo` a `PATCH /api/perfil`. Piscina y la
superadministración de plataforma leen en esa sección que no generan pases ni reclamos.

Comprobación en Chromium con la copia QA y el código actual:

| Usuario | Sección de formato en `/cuenta` | Radios | Capturas |
|---|---|---|---|
| `admin_qa` | Selector visible | `qr` sin marcar, `barras` marcada | [`cuenta-formato-admin-390.png`](cuenta-formato-admin-390.png), [`cuenta-formato-admin-1100.png`](cuenta-formato-admin-1100.png) |
| `guarda_qa` | **Formato de los códigos** con aviso de formato fijo | Ninguno | [`cuenta-sin-formato-guarda-390.png`](cuenta-sin-formato-guarda-390.png), [`cuenta-sin-formato-guarda-1100.png`](cuenta-sin-formato-guarda-1100.png) |
| `residente_qa` | **Formato de los códigos** con aviso de formato fijo | Ninguno | [`cuenta-sin-formato-residente-390.png`](cuenta-sin-formato-residente-390.png) |

La generación de códigos de barras para visitas y paquetes, la restricción del selector a
administración, su decodificación con el lector propio y el rechazo de timestamps viejos o
futuros se verifican en `tests/test_codigos_generados.py`.

### Visor de guías (sin selector de modo)

La cámara de ensayo mostró `guia-1x.jpg` (1200×1600) al abrir el visor. El indicador
verde se observó antes de entregar la guía. El visor lee siempre igual; ya no tiene un
modo de código configurable.

| Nivel | Encuadre de la cámara | Guía leída | Tiempo | Verde |
|---|---|---|---|---|
| `1×` | foto completa | `JTC000282490061` | 0,89 s | 0,15 s |
| `1,5×` | foto completa | `JTC000282490061` | 1,04 s | 0,31 s |
| `2×` | foto completa | `JTC000282490061` | 0,73 s | 0,16 s |
| `3×` | foto centrada y alejada a 0,75× alrededor de la guía | `JTC000282490061` | 0,75 s | 0,18 s |

En escritorio (1100×900) la guía también se leyó con verde (0,96 s). Medidas del estado
verde en el viewport móvil: fondo `rgb(27, 94, 32)`, texto blanco «Mantén quieto», marco
de `3 px` color `rgb(67, 160, 71)`, máscara exterior `rgba(0, 0, 0, 0.28) 0 0 0 999px`.
El indicador queda por encima del marco.

La captura del nivel `3×` verde está en
[`guia-zoom-3_centrada075-verde-390.png`](guia-zoom-3_centrada075-verde-390.png); las del
nivel `1×` en [`guia-verde-390.png`](guia-verde-390.png) y
[`guia-leido-390.png`](guia-leido-390.png); la de escritorio en
[`guia-escritorio-verde-1100.png`](guia-escritorio-verde-1100.png). A `3×` la foto
completa no cabe en el tercio central (el código mide ~420 px y el tercio ~400 px): el
guardia debe centrar el código y alejar un poco la etiqueta, como en el caso ensayado.

### Cámara seleccionada, respaldo y controles

| Comprobación | Resultado |
|---|---|
| Cámara guardada `camara-prueba` | `getUserMedia` recibe `deviceId: {exact: "camara-prueba"}`, `width: {ideal: 1920}`, `height: {ideal: 1080}`; lee `JTC000282490061` en 0,94 s |
| Cámara guardada ausente `camara-mala` | primer intento con `deviceId: {exact: "camara-mala"}` rechazado con `NotFoundError`; segundo intento con `facingMode: "environment"` y 1920×1080; aviso `La cámara guardada no está disponible. Se usó la cámara automática.`; lee la guía en 0,42 s |
| Pista con `focusMode`, `exposureMode` y `whiteBalanceMode` | tres llamadas a `applyConstraints`: `{advanced: [{focusMode: "continuous"}]}`, `{advanced: [{exposureMode: "continuous"}]}` y `{advanced: [{whiteBalanceMode: "continuous"}]}`; lee la guía sin errores |
| Pista sin esas capacidades (`{}`) | la cámara abre y lee normalmente; no se registran errores |

### Visores de visitas y paquetes

Los visores aceptan QR y códigos de barras sin configuración de modo. El código de
barras de prueba se generó con el formato real de la app: `Z55BPG-<timestamp base36>`
(código corto del paquete QA en portería y milisegundos UTC actuales), renderizado con
`app/codigos.py`. El QR de prueba es el token firmado del mismo paquete. No se pulsó
**Entregar** ni se cambió el estado de un paquete.

| Visor | Entrada | Resultado | Tiempo |
|---|---|---|---|
| `#reader` (`/guarda`) | código de barras `Z55BPG-<timestamp>` | muestra el paquete | 0,85 s |
| `#reader` (`/guarda`) | QR del token del paquete | muestra el paquete | 0,09 s |
| `#reader-pkg` (`/guarda/paquetes`) | código de barras `Z55BPG-<timestamp>` | muestra el paquete | 0,84 s |
| `#reader-pkg` (`/guarda/paquetes`) | QR del token del paquete | muestra el paquete | 0,08 s |

Captura de `/guarda` tras leer el código de barras:
[`guarda-codigo-barras-390.png`](guarda-codigo-barras-390.png).

## Capturas

| Archivo | Qué muestra |
|---|---|
| [`guia-verde-390.png`](guia-verde-390.png) | Guía en móvil, indicador y marco verdes encima del código |
| [`guia-leido-390.png`](guia-leido-390.png) | Panel de acciones tras leer la guía en móvil |
| [`guia-escritorio-verde-1100.png`](guia-escritorio-verde-1100.png) | El mismo estado verde en 1100×900 |
| [`guia-zoom-3_centrada075-verde-390.png`](guia-zoom-3_centrada075-verde-390.png) | Nivel 3× con la guía centrada y alejada; marco e indicador verdes |
| [`guarda-codigo-barras-390.png`](guarda-codigo-barras-390.png) | `/guarda` tras validar un código de barras generado con código corto y timestamp |
| [`cuenta-formato-admin-390.png`](cuenta-formato-admin-390.png) | **Mi perfil** de administración con el selector visible y **Código de barras** marcado, móvil |
| [`cuenta-formato-admin-1100.png`](cuenta-formato-admin-1100.png) | El mismo selector en escritorio |
| [`cuenta-sin-formato-guarda-390.png`](cuenta-sin-formato-guarda-390.png) | **Mi perfil** de guarda con el aviso de formato fijo y sin selector, móvil |
| [`cuenta-sin-formato-guarda-1100.png`](cuenta-sin-formato-guarda-1100.png) | **Mi perfil** de guarda con el aviso de formato fijo y sin selector, escritorio |
| [`cuenta-sin-formato-residente-390.png`](cuenta-sin-formato-residente-390.png) | **Mi perfil** de residente con el aviso de formato fijo y sin selector, móvil |

## Dónde vive la evidencia

- Fotogramas de regresión: `docs/qa/escaneo-webcam-167/*.jpg`, `token-code128.png`,
  `tests/test_escaneo_barras.py` y `tests/test_codigos_generados.py`.
- Resultados de QA: [`resultados.json`](resultados.json); script de ejecución:
  `ignored/qa167/run_qa.py`.
- Banco de experimentos: `ignored/research167/autoresearch.md`,
  `autoresearch.sh` y `autoresearch.jsonl`.
- Verificación local:

```powershell
.venv\Scripts\python -m pytest tests/test_escaneo_barras.py tests/test_codigos_generados.py tests/test_configuracion_camara.py tests/test_sintaxis_js.py
node --check app/static/js/escaneo_barras.js
node --check app/static/js/porteria.js
node --check app/static/js/guarda_paquetes.js
node --check app/static/js/guarda_ingresos.js
node --check app/static/js/cuenta.js
```


## Respaldo de restauración 1D

La segunda entrega de esta QA agrega el restaurador 1D descrito en
[`docs/restauracion-barras.md`](../../restauracion-barras.md). El video de cámara
`ignored/test_material/2026-12-16 07-25-38.mp4` contiene la fuente útil de `640×480` en
`(618, 319)`; se muestrearon cuadros a 10 fps y se evaluó el mismo módulo JavaScript que
carga la app (`app/static/js/restauracion_barras.js`) con los pesos
`app/static/modelo_restauracion.bin`.

El detalle por cuadro está en [`restauracion-video-167.json`](restauracion-video-167.json).
Resumen de la votación por segmento:

| Texto verdadero | Cuadros probados | Cuadros con lectura correcta | Candidato más votado |
|---|---:|---:|---|
| `48751783997` | 8 | 4 | `48751783997` (4) |
| `JTC000272949224` | 11 | 6 | `JTC000272949224` (6) |
| `JTC000282490061` | 8 | 6 | `JTC000282490061` (6) |

La prueba automatizada `tests/test_restauracion_barras.py` decodifica tres perfiles
reales extraídos de esos segmentos y falla si el modelo o el decodificador dejan de
entregar alguno de los tres textos. Los visores siguen cargando `restauracion_barras.js`
antes de `escaneo_barras.js`; la ruta de lectura normal de QR no cambió.


### Prueba en Chromium del respaldo

`ignored/qa167/qa_restauracion.py` abrió `/guarda/paquetes` en HeadlessChrome 159 con
sesión de `guarda_norte`, interceptó el CDN de `html5-qrcode` con la copia local y
comprobó el registro en [`restauracion-qa-chromium.json`](restauracion-qa-chromium.json):

- Los scripts quedaron en orden `restauracion_barras.js` y después `escaneo_barras.js`.
- `RestauracionBarras.cargarModelo()` cargó los pesos reales en el navegador y los tres
  perfiles reales de `tests/fixtures/restauracion/perfiles.f32` decodificaron
  `48751783997`, `JTC000272949224` y `JTC000282490061`.
- Con una cámara simulada de `640×480` mostrando el cuadro 162 del video
  (`ignored/qa167/frame162.png`), el visor de guías leyó `JTC000272949224` en 1,71 s.
  La captura está en [`restauracion-guia-frame162-390.png`](restauracion-guia-frame162-390.png).
- Errores de consola y excepciones: `0`.


## Video nuevo 2026-12-16 11-37-41.mp4 y restaurador v3

El video nuevo (`ignored/test_material/2026-12-16 11-37-41.mp4`) fue capturado en OBS
1920×1080 a 60 fps durante 20,88 s; la fuente útil de cámara sigue siendo 640×480 en
`(618, 319)` y contiene la guía `JTC000282490061`. Se prepararon 167 perfiles reales
válidos; el modelo v3 se entrenó con 21 cuadros nuevos y 5 reservados para validación,
y un ajuste posterior con los 167 se descartó porque perdió perfiles anteriores. El
lector compuesto conserva el modelo base para no perder los tres casos anteriores.

- `restauracion-v3-qa-chromium.json`: QA en Chromium 159 real de `/guarda/paquetes`
  con cámara simulada mostrando el cuadro 42 (`ignored/qa167/frame42.png`): dos
  modelos cargados, cuatro perfiles reales (tres del video anterior y uno del nuevo)
  decodificados y **guía `JTC000282490061` leída en 2,84 s**, con indicador verde
  observado y **0 errores de consola**.
- `restauracion-v3-guia-frame42-390.png`: captura móvil del resultado.
- Pruebas automatizadas: `tests/test_restauracion_barras.py` exige los cuatro perfiles
  con `crearRestauradorMultiple`; falla si falta el modelo base, el v3 o la lectura
  del texto nuevo.
- El dataset público Code128 MIT `123metro/barcode-datasets` quedó incorporado como
  fuente externa opcional mediante `scripts/restauracion/dataset_publico.py`; no se
  mezcla con entrenamiento porque su README pide reservar `eval`.


## Video principal 2026-12-16 14-39-59.mp4 y modelo v8

El video principal tiene 30,50 s, fuente de cámara `640×480` en `(618, 319)` y las tres
guías en orden: `48751783997`, `JTC000272949224` y `JTC000282490061`. La curaduría
robusta de perfiles, el dataset versionado y los splits quedaron en
`datasets/escaneo-guias/`.

`restauracion-v8-qa-chromium.json` registra la QA real en Chromium 159 de
`/guarda/paquetes` con cámara simulada mostrando cuadros del video principal:

| Cuadro | Guía leída | Tiempo | Verde visto |
|---|---|---|---:|
| 38 | `48751783997` | 3,71 s | sí |
| 160 | `JTC000272949224` | 3,11 s | sí |
| 240 | `JTC000282490061` | 3,05 s | sí |

Errores de consola: `0`. Capturas:
[`restauracion-v8-guia-frame38-390.png`](restauracion-v8-guia-frame38-390.png),
[`restauracion-v8-guia-frame160-390.png`](restauracion-v8-guia-frame160-390.png) y
[`restauracion-v8-guia-frame240-390.png`](restauracion-v8-guia-frame240-390.png).
`tests/test_restauracion_barras.py` exige los tres perfiles del cuadro principal
(cuadros 38, 160 y 240) además de los tres casos históricos y el perfil de
`2026-12-16 11-37-41.mp4`.


## Video 2026-12-16 16-38-59.mp4 y modelo v9

Video de 29,73 s con las tres guías. QA real en Chromium 159 sobre `/guarda/paquetes`
con cámara simulada mostrando los cuadros 40, 160 y 240:

| Cuadro | Guía leída | Tiempo | Verde visto |
|---|---|---|---:|
| 40 | `48751783997` | 2,56 s | sí |
| 160 | `JTC000272949224` | 3,75 s | sí |
| 240 | `JTC000282490061` | 4,16 s | sí |

Errores de consola: `0`. Registro en `restauracion-v9-qa-chromium.json`; capturas
`restauracion-v9-guia-frame40-390.png`, `restauracion-v9-guia-frame160-390.png` y
`restauracion-v9-guia-frame240-390.png`. El dataset se amplió a 254 observaciones reales
curadas en `datasets/escaneo-guias/` y se catalogó todo el material crudo de
`ignored/test_material/` en `raw-material.json`.


## Webcam de escritorio: video 2026-12-16 17-08-34.mp4 y modelo v11

Video de 37,73 s, fuente de cámara `640×480`; contiene las tres guías. Se añadieron 91
perfiles curados al dataset (345 perfiles reales en total) y se entrenó el modelo v11
como primera pasada para capturas de webcam con foco fijo, conservando el modelo base y
v9 como respaldos secuenciales.

`restauracion-v11-qa-chromium.json` registra la QA real en Chromium 159 sobre
`/guarda/paquetes` con cámara simulada:

| Cuadro | Guía leída | Tiempo | Verde visto |
|---|---|---|---:|
| 54 | `48751783997` | 4,86 s | sí |
| 140 | `JTC000272949224` | 4,17 s | sí |
| 294 | `JTC000282490061` | 5,23 s | sí |

Errores de consola: `0`. Capturas: `restauracion-v11-guia-frame54-390.png`,
`restauracion-v11-guia-frame140-390.png` y `restauracion-v11-guia-frame294-390.png`.
Las pruebas automatizadas exigen además los 13 perfiles de regresión de todos los
videos (históricos, `11-37-41`, `14-39-59`, `16-38-59` y `17-08-34`).


## Video `2026-12-16 17-31-53.mp4` (modelo v12, 2026-12-16)

Con el modelo v12 y el lector con consenso temporal/soft se probaron los cuadros 80,
280 y 456 del recorte de cámara mediante Chromium y una cámara simulada. Resultado:
`48751783997` en 2,40 s, `JTC000272949224` en 2,66 s y `JTC000282490061` en 2,66 s,
los tres con indicador verde y 0 errores de consola. Evidencia:
`restauracion-v12-qa-chromium.json` y capturas
`restauracion-v12-guia-frame80-390.png`, `restauracion-v12-guia-frame280-390.png`,
`restauracion-v12-guia-frame456-390.png`. La lectura de cuadros aislados muy borrosos
de la segunda y tercera guía sigue dependiendo del consenso entre cuadros.


## Video `2026-12-16 20-55-16.mp4` (modelo v17, 2026-12-17)

Con v17, longitud automática, bandas rotatorias y consenso por carácter, QA Chromium
sobre los cuadros 0, 271 y 442: `48751783997` en 3,78 s, `JTC000272949224` en 3,99 s y
`JTC000282490061` en 2,32 s, todos con indicador verde y 0 errores. Evidencia:
`restauracion-v13-qa-chromium.json` y capturas `restauracion-v13-guia-frame{0,271,442}-390.png`.
La simulación de video cada 1 s (`ignored/research167_v9/autoresearch.sh`) lee las tres
guías en 3, 4 y 10 intentos sin lecturas incorrectas previas. El desenfoque extremo de
un cuadro aislado sigue dependiendo del consenso temporal.


## Video `2026-12-16 22-07-31.mp4` (modelo v19, 2026-12-17)

QA Chromium con v19 sobre los cuadros 40, 300 y 515: `48751783997` en 2,22 s,
`JTC000272949224` en 2,14 s y `JTC000282490061` en 3,87 s, con verde y 0 errores
(`restauracion-v14-qa-chromium.json`, capturas `restauracion-v14-guia-frame{40,300,515}-390.png`).
La regresión del video `17-08-34` se mantuvo 3/3 (`restauracion-v17-old-qa-chromium.json`).
