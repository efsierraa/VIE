# Restauración 1D de códigos de barras borrosos

La bitácora de intentos, commits, modelos, adaptaciones, métricas y decisiones de este
frente está en [`experimentos-restauracion.md`](experimentos-restauracion.md).

El lector de guías de `/guarda/paquetes` y los visores de pases y paquetes usan este
respaldo cuando la captura de la webcam llega demasiado borrosa para la binarización
normal. Aplica a la cámara: el lector USB predeterminado lee el código directo sin
restauración de imagen. El objetivo es leer la etiqueta con la cámara quieta y a su
resolución habitual: no pide más resolución, no mueve la etiqueta al foco y no sube
cuadros al servidor.

La entrada es un cuadro gris de la cámara; la salida es un texto Code128 con checksum
válido y evidencia repetida en dos cuadros distintos. El modelo y la inferencia corren en
el navegador. El modelo principal v22 pesa unos 3,7 MB; la cadena de respaldo se carga
una sola vez por página.

## Interruptor de la restauración experimental

La restauración con IA es experimental y se puede desactivar en **Configuración de
cámara** (`#dialogo-config-camara`), en el menú flotante de `/guarda` y
`/guarda/paquetes`. La casilla **Restauración experimental con IA** está desactivada por
defecto; la preferencia es del dispositivo y del navegador, se guarda en `localStorage`
con la clave `vie_restauracion_ia` (`"1"` activada, `"0"` desactivada; ausente equivale a
desactivada) y se aplica a los tres visores.
`RestauracionBarras.restauracionIaActiva()` y `guardarRestauracionIa()` leen y escriben
esa preferencia.

Cuando está desactivada:

- `EscaneoBarras` no llama a `cargarModelo()` ni `cargarModelos()`, y esas funciones
  devuelven `null` antes de hacer `fetch` de `modelo_restauracion*.json/.bin`.
- No se ejecuta la red neuronal ni se crean cuentas de candidatos, votos u
  observaciones de consenso de restauración; el estado de restauración se vacía.
- El lector Code128 por filas, las pasadas de imagen y `mejorarCuadroGris` siguen
  disponibles; la lectura de QR y de códigos de barras nítidos no cambia.
- `/guarda` y `/guarda/paquetes` muestran `#estado-restauracion` con el aviso
  «Restauración experimental con IA desactivada: el lector usa solo procesamiento de
  imágenes.». El aviso no cambia el flujo de escaneo.

Cuando está activada se conserva la ruta actual: carga diferida de los modelos, ruta
rápida con el modelo principal, respaldo y consenso temporal entre cuadros.

## Cómo se forma la señal

```mermaid
flowchart TD
  F[Cuadro gris de la cámara] --> R[Reducir a 640 px de ancho si hace falta]
  R --> B[Puntuar filas por transiciones y elegir bandas candidatas]
  B --> D[Extraer un perfil 1D por banda: recorte 0-78 %, alineación y promedio de filas]
  D --> N[Normalizar el perfil a la rejilla de 640 muestras]
  N --> U[Restaurador v22: U-Net 1D de 32 canales y 918 465 parámetros]
  U --> P[Perfil restaurado a la rejilla de 640 muestras]
  P --> L[Decodificar Code128 con umbral adaptativo, ampliaciones 1x/2x/4x y barrido de radios y factores]
  L --> C[Candidato por perfil con veces y costo]
  C --> V{¿Mismo texto en dos cuadros distintos?}
  V -->|sí| S[Entregar la guía o el pase]
  V -->|no| F
```

La banda horizontal se elige en la zona entre el 22 % y el 78 % del alto. Se prueban
desplazamientos `0`, `±12` y `±6` px alrededor de las dos bandas con más transiciones
suavizadas. El perfil de cada banda toma la franja central de `±16` filas a escala 640,
estima la componente de alta frecuencia de una fila de referencia, alinea cada fila por
correlación cruzada normalizada (`≥ 0,8`) con desplazamientos de `±4` px y promedia las
filas alineadas. El resultado se invierte (barras claras sobre fondo oscuro) y se
normaliza a media cero y desviación estándar uno.

El modelo v22 es una U-Net 1D con cuatro niveles de reducción (`32`, `64`, `128` y
`192` canales), 918 465 parámetros, conexiones de salto y salida sigmoidea por muestra;
la cadena de respaldo conserva v21 y los modelos históricos de 24 canales (`24`, `48`,
`96` y `144`). v22 parte de v21 y añade 12 000 sintéticos con módulos de `0,75–1,3 px`
y 24 copias extra de los perfiles nuevos de train; el generador acepta `w_min`/`w_max`
sin cambiar la muestra determinista por defecto. La etiqueta de entrenamiento es el
patrón binario limpio de Code128 B en la misma rejilla.

## Archivos e interfaz

| Archivo | Papel |
|---|---|
| `app/static/modelo_restauracion_v22.json` / `.bin` | Modelo del dataset `2026-12-26.13` afinado con sintéticos de baja resolución; primera pasada de la ruta rápida |
| `app/static/modelo_restauracion_v21.json` / `.bin` | Modelo del dataset `2026-12-26.13` (U-Net 1D de 32 canales, 918 465 parámetros); respaldo de la secuencia |
| `app/static/modelo_restauracion.json` / `.bin` | Modelo base de 517 009 pesos; resuelve los tres casos del video anterior y se conserva como respaldo |
| `app/static/modelo_restauracion_v19.json` / `.bin` | Modelo del dataset `2026-12-16.8` con perfiles de `20-55-16`, `22-07-31` y videos previos; respaldo de la secuencia |
| `app/static/modelo_restauracion_v17.json` / `.bin` | Modelo del video `20-55-16`; respaldo de la secuencia |
| `app/static/modelo_restauracion_v12.json` / `.bin` | Modelo del video `17-31-53`; se conserva como respaldo de la secuencia |
| `app/static/modelo_restauracion_v11.json` / `.bin` | Modelo para la webcam de escritorio (video `17-08-34`), se conserva como respaldo de la secuencia |
| `app/static/modelo_restauracion_v9.json` / `.bin` | Modelo intermedio de respaldo para videos anteriores; se prueba después de v11 y antes del modelo base |
| `app/static/js/restauracion_barras.js` | Inferencia 1D, extracción de perfiles por banda, reducción de cuadros, aceleración WebGPU/workers y API pública. Las plantillas de portería no lo descargan al entrar: se carga al abrir la configuración de cámara o al iniciar una cámara con `vie_restauracion_ia` activa |
| `app/static/js/restauracion_worker.js` | Worker de CPU para inferencia de respaldo y decodificación fuera del hilo principal; recibe las URLs versionadas de los dos módulos que importa |
| `app/static/js/escaneo_barras.js` | Respaldo dentro de `crearLector`: se activa cuando la lectura normal no encuentra candidato |
| `scripts/restauracion/` | Generador sintético, modelo de PyTorch, entrenamiento y exportador al navegador |

La API del módulo es:

```js
const activa = window.RestauracionBarras.restauracionIaActiva();
window.RestauracionBarras.guardarRestauracionIa(false); // guarda "0" en vie_restauracion_ia
const modelo = await window.RestauracionBarras.cargarModelo();
const restaurador = window.RestauracionBarras.crearRestaurador(modelo);
// En la app: carga la cadena y la prueba en orden; el siguiente se usa si el
// anterior no da una lectura fuerte. Cadena v22 → v21 → base → v19 → v17 → v12 → v11 → v9.
const modelos = await window.RestauracionBarras.cargarModelos();
const multiple = window.RestauracionBarras.crearRestauradorMultiple(modelos);
const perfil = window.RestauracionBarras.perfilDeBanda(gris, ancho, alto, yc, {
  detX0: 0,
  detX1: Math.round(ancho * 0.78),
});
const salida = restaurador.cargarPerfil(perfil);
// salida.restaurado: Float32Array de 640 probabilidades de barra
// salida.candidatos: [{ texto, veces, costo }, ...]
```

El navegador usa además la ruta asíncrona del mismo módulo:

```js
const info = await window.RestauracionBarras.prepararAceleracion();
// { backend: "webgpu" | "workers" | "js", gpu, workers, razon, gpuInfo }
const restaurados = await window.RestauracionBarras.restaurarPerfilesAsync(modelo, perfiles);
const blando = await window.RestauracionBarras.decodificarBlandoAsync(restaurados[0], {
  umbral: window.RestauracionBarras.umbralesResiduo.aceptable,
});
const cadena = await window.RestauracionBarras.restaurarCadenaAsync(modelos, perfil);
window.RestauracionBarras.liberarAceleracion();
```

`prepararAceleracion()` elige el backend y calienta sus recursos; `restaurarPerfilesAsync()`
restaura un lote de perfiles; `decodificarBlandoAsync()` y `decodificarLegadoAsync()`
decodifican fuera del hilo principal; `restaurarCadenaAsync()` recorre la cadena de
respaldo con la misma regla de parada que `crearRestauradorMultiple`; e
`informacionAceleracion()` devuelve el estado vigente. Si WebGPU o los workers no están
disponibles, cada función cae a la inferencia síncrona de arriba sin cambiar el resultado.

`procesarCuadro(modelo, gris, ancho, alto, opciones)` agrupa la selección de bandas, la
extracción, la restauración y el ranking. `reducirCuadroGris(gris, W, H, 640)` interpola
bilinealmente un cuadro mayor para que el modelo siempre reciba la escala para la que fue
entrenado. `bandasConDesplazamiento(gris, W, H, { maxBandas: 2 })` devuelve las bandas
con sus desplazamientos.

El respaldo de `escaneo_barras.js` se ejecuta como máximo cada `400 ms`
(`INTERVALO_RESTAURACION_MS`). En cada intento procesa hasta cuatro bandas rotativas,
actualiza una cuenta por texto y solo devuelve un texto cuando aparece en dos cuadros
distintos. Un resultado de una sola banda o de un solo cuadro no se entrega. El texto
sigue pasando por el validador de la guía (`[A-Za-z0-9-]{6,40}`) antes de llegar a la
página.

## Datos, sesgo y sobreajuste

El entrenamiento combina la base sintética general, una ampliación sintética de
desenfoque fuerte y perfiles reales de los dos videos de cámara:

- Sintéticos: `32 000` perfiles de la base original y `16 000` de la base fuerte
  (`sigma` hasta `8 px`, módulos de `0,95` a `3,6 px`, disco y movimiento mayores).
- El dataset versionado vive en [`datasets/escaneo-guias/`](../datasets/escaneo-guias/README.md):
  `1 821` perfiles reales curados de quince videos con splits `1 412 train / 219 val / 190 test`,
  `40` cuadros cámara de muestra, `128` perfiles sintéticos reproducibles y una muestra
  pública MIT con su manifiesto. El validador y las pruebas detectan cambios de hashes,
  fuga entre splits o una muestra sintética no reproducible.
- El modelo v8 parte de la familia v3/v7 y se ajusta con los `48 000` sintéticos, los
  perfiles reales de `train` y augmentation solo de entrenamiento (96 copias con
  desplazamiento, escala `0.92–1.08`, ruido, desenfoque leve y contraste). La
  validación real no se aumenta; el checkpoint se elige por la suma de pérdida real y
  sintética para no premiar memoria del conjunto de entrenamiento.
- Como control de no regresión se conservan los tres perfiles reales del video
  anterior y se añadió un perfil real del video nuevo; `tests/test_restauracion_barras.py`
  carga ambos modelos y exige los cuatro textos.

Como referencia pública se añadió `scripts/restauracion/dataset_publico.py`, que
descarga muestras de evaluación del dataset MIT [`123metro/barcode-datasets`](https://huggingface.co/datasets/123metro/barcode-datasets):
Code128 renderizado con curvatura, pliegues y reflejos, con puntos de control y texto
esperado. El README del dataset pide no entrenar con su conjunto `eval`; por eso se usa
solo como banco externo de contraste y no se mezcla con el entrenamiento. Otras
referencias públicas consultadas son [`mapo80/barcodes`](https://huggingface.co/datasets/mapo80/barcodes)
(CC-BY-SA-4.0), la colección [`BenSouchet/barcode-datasets`](https://github.com/BenSouchet/barcode-datasets)
y las imágenes de cámara de [ArteLab Medium Barcode 1D](https://artelab.dista.uninsubria.it/downloads/datasets/barcode/medium_barcode_1d/medium_barcode_1d.html).

## Decodificación soft sobre la salida restaurada

La binarización normal del lector sirve cuando la red reconstruye barras casi
perfectas. Para cuadros con errores de borde se añadió un decodificador soft:
estima el paso de módulo y el origen con la concentración de fases de los bordes
(`0,5`), afina el origen contra el patrón de inicio y decodifica con programación
dinámica sobre el checksum módulo 103 comparando la señal restaurada con los
patrones Code128 suavizados por una PSF gaussiana de `0,8 px`. Cada hipótesis de
longitud se puntúa por error cuadrático por píxel; solo se acepta un texto si el
residuo es menor que `0,045`, además de cumplir el validador de guía y el checksum.

El respaldo del visor prueba cuatro bandas de fila por intento y combina coincidencia
exacta con **consenso por carácter** entre intentos de 8 s (mayoría estricta por
posición, soporte mínimo 0,72 y al menos 3 observaciones) para tolerar lecturas
intermedias con un error. El restaurador puntúa sus lecturas con
`calidadResiduo(resid)`: lleva el umbral fuerte `0,048` a `0,5`, el objetivo `0,04` a `1`
y el aceptable `0,075` a `0`; esa calidad se usa para ordenar candidatos y para el
consenso de entrega. El semáforo de foco del visor no depende de esta calidad ni de que
el restaurador lea: se calcula sobre la imagen del marco de guía y se describe en
[escaneo-barras.md](escaneo-barras.md). El respaldo usa el cuadro promediado cuando hay
varios cuadros quietos.

## Validación

### Base sintética y caso de webcam

La generación sintética no descarga imágenes ni servicios externos: usa las tablas
Code128 B de `app/static/js/escaneo_barras.js` y degrada los perfiles con las condiciones
medidas en los videos aportados. El entrenamiento se hizo en una GPU NVIDIA RTX 5070
(`torch 2.11.0+cu128`) con 45 pasos, lote 192 y semilla fija. El mejor punto de
validación quedó con pérdida `0,1335` y precisión de bits `0,9621` sobre la validación
sintética.

La aceleración de la inferencia en el navegador se registra como E26 en
[`experimentos-restauracion.md`](experimentos-restauracion.md), con el detalle de las
rutas de WebGPU, workers y respaldo síncrono.

### Video de cámara `2026-12-16 07-25-38.mp4`

La fuente útil del video OBS es la cámara de `640×480` en `(618, 319)`. Se muestrearon
cuadros a 10 fps y se probaron los tres textos verdaderos con las bandas y
desplazamientos del módulo. El JSON completo de cada cuadro está en
[`docs/qa/escaneo-webcam-167/restauracion-video-167.json`](qa/escaneo-webcam-167/restauracion-video-167.json).

| Texto verdadero | Cuadros probados | Cuadros con lectura correcta | Mejor candidato global |
|---|---:|---:|---|
| `48751783997` | 8 | 4 | `48751783997` (4 cuadros) |
| `JTC000272949224` | 11 | 6 | `JTC000272949224` (6 cuadros) |
| `JTC000282490061` | 8 | 6 | `JTC000282490061` (6 cuadros) |

Las lecturas correctas aparecen en cuadros distintos y ninguna lectura incorrecta quedó
primero en la votación de su segmento. Algunos cuadros no producen lectura, pero el
mismo texto se repite en varios cuadros del segmento. La prueba automatizada
`tests/test_restauracion_barras.py` usa tres perfiles reales extraídos de esos segmentos
(`tests/fixtures/restauracion/perfiles.f32` y `perfiles.json`): falla si el modelo o el
decodificador dejan de entregar `48751783997`, `JTC000272949224` o `JTC000282490061`.

## Aceleración por hardware y respaldo

La restauración usa todo el hardware que el navegador ofrezca y conserva la inferencia
JavaScript como último respaldo. El orden es:

```mermaid
flowchart LR
  F[Cuadro de cámara] --> B[Extraer hasta 4 perfiles por banda]
  B --> D{¿WebGPU disponible?}
  D -->|sí| G[Inferencia en GPU<br/>convolución, GELU, pooling y concatenación]
  D -->|no| W{¿Web Workers disponibles?}
  W -->|sí| C[Pool de workers de CPU<br/>una banda por núcleo]
  W -->|no| J[Inferencia JS síncrona<br/>respaldo exacto]
  G --> P[Decodificación blanda en workers de CPU]
  C --> R[Resultados por banda]
  J --> R
  P --> R
```

- **WebGPU** ejecuta la U-Net 1D (`Restaurador1D`) y la TCN (`TCN1D`) con shaders de
  cómputo: convolución con dilatación, GELU, sigmoide, max-pooling y concatenación con
  upsampling. Los pesos de cada modelo se suben una sola vez y las memorias de trabajo
  se reutilizan por forma de perfil. Las inferencias de un mismo cuadro se encolan en el
  dispositivo y cada error de validación o pérdida del dispositivo hace caer la ruta a
  los workers sin detener el escáner.
- **Workers de CPU** reparten las bandas entre `min(4, núcleos)` workers (`2` como máximo
  cuando el navegador declara `deviceMemory <= 2`). Cada worker carga el modelo cuando lo
  necesita y conserva solo los pesos que usa; no requiere `SharedArrayBuffer`, WASM ni
  cabeceras de aislamiento. El decodificador blando también corre en los workers cuando
  la inferencia fue por GPU, para usar CPU y GPU a la vez y liberar antes el hilo
  principal.
- **JavaScript síncrono** es el respaldo cuando no hay WebGPU, workers o el navegador no
  los permite. Usa la misma `restaurarPerfil` y el mismo decodificador documentados
  arriba, con salida idéntica.

Las páginas de portería declaran dos URLs versionadas con `estatico()`:
`data-modulo-restauracion` para el módulo principal y `data-worker-restauracion` para el
worker. El worker importa el módulo principal y `escaneo_barras.js` con esas mismas URLs
versionadas, de modo que el service worker y la caché del navegador no mezclan versiones.
El permiso de workers es del mismo origen y no necesita cambios en la CSP.

### Medición en el equipo de desarrollo

Medido en Chrome headless sobre Windows, RTX 5070 Ti Laptop, 24 hilos, con el modelo
v22 (918 465 parámetros) y cuatro perfiles de 640 muestras (tres reales y uno de
regresión). Los tiempos son medianas de varias corridas; no son una promesa para otro
equipo ni para un celular.

| Ruta | Restaurar 1 perfil | Restaurar 4 perfiles | Decodificar 4 perfiles | Cuadro completo (4 bandas) |
|---|---:|---:|---:|---:|
| JS síncrona en el hilo principal | 159 ms | 670 ms | 174 ms | ~844 ms |
| Workers de CPU (4 workers) | 174 ms | 169 ms | 78 ms | 251 ms |
| WebGPU + workers de CPU | 4 ms | 15,6 ms | 56 ms | 77 ms |

Restaurar un solo perfil en un worker no es más rápido que la función síncrona: incluye
el viaje de ida y vuelta y el worker no reparte un solo perfil entre núcleos. La ventaja
de los workers aparece en el lote de cuatro bandas y en liberar el hilo principal; la GPU
es la que reduce el costo de un perfil aislado.

La salida de WebGPU coincide con la síncrona: diferencia máxima absoluta `1,31e-6` en los
perfiles reales y menor que `1e-7` en pruebas sintéticas de U-Net con dos canales de
entrada, dilatación y TCN con residuos. Los workers devuelven diferencia `0` porque usan
la misma función. Con la ruta de GPU el intento completo cabe en una fracción del
intervalo de `400 ms` del escáner; con workers de CPU el hilo principal queda libre y el
mismo intento tarda unos `251 ms` en el equipo medido.

### Dispositivos limitados

El modelo principal v22 pesa unos 3,7 MB y la cadena incluye v22, v21 (3,7 MB cada uno)
y modelos históricos de ~2 MB; la memoria de trabajo se mantiene en unos pocos arrays de
640 muestras por perfil. Si un celular o equipo viejo no expone WebGPU, el pool de
workers usa los núcleos del CPU y la interfaz sigue respondiendo; si tampoco hay workers,
cuenta la cadencia de `400 ms` y el respaldo síncrono puede tardar varios cientos de
milisegundos por intento. En cualquier caso la restauración es una segunda oportunidad:
si el dispositivo es muy lento, la cámara y el lector normal siguen funcionando.

## Reproducir

```powershell
# Entrenar desde cero con la base sintética y los pares reales preparados
ignored\rest-venv\Scripts\python.exe scripts\restauracion\entrenar.py --pasos 45 `
  --datos-video ignored\restauracion_proto\datos_video.npz ignored\restauracion_proto\datos_video2.npz ignored\restauracion_proto\datos_video3.npz

# Exportar el checkpoint al formato del navegador
ignored\rest-venv\Scripts\python.exe scripts\restauracion\exportar_web.py

# Verificar el módulo y las pruebas del lector
.venv\Scripts\python -m pytest -q tests\test_restauracion_barras.py tests\test_escaneo_barras.py tests\test_sintaxis_js.py
node --check app\static\js\restauracion_barras.js
```

Los datos de video y los pares preparados no están versionados; el guion de
`scripts/restauracion/README.md` explica cómo regenerarlos desde una captura local.


### Webcam de escritorio: video `2026-12-16 17-08-34.mp4`

Grabación OBS de 37,73 s; la cámara útil sigue siendo `640×480` en `(618,319)`. El
foco fijo de la webcam produce desenfoque de cerca y algunos cuadros con la etiqueta
rotada o parcialmente fuera. Se añadieron 91 perfiles curados al dataset y el modelo v11.
QA real en Chromium sobre `/guarda/paquetes` con cámara simulada:

| Cuadro | Guía | Tiempo | Verde visto |
|---|---|---|---:|
| 54 | `48751783997` | 4,86 s | sí |
| 140 | `JTC000272949224` | 4,17 s | sí |
| 294 | `JTC000282490061` | 5,23 s | sí |

Errores de consola: `0`. Evidencia:
`docs/qa/escaneo-webcam-167/restauracion-v11-qa-chromium.json` y capturas
`restauracion-v11-guia-frame54-390.png`, `frame140` y `frame294`. El lector prueba en
orden modelo base histórico, v11 y v9; cada uno solo se ejecuta si el anterior no da
una lectura fuerte, para conservar los casos simples y evitar regresiones.

### Inspiración de literatura reciente

La búsqueda de `/autoresearch` y `/deepsearch` priorizó trabajos sobre restauración
guiada por bordes y decodificación con verosimilitud: *An Adaptive Edge-Guided
Dual-Network Framework for Fast QR Code Motion Deblurring* (arXiv:2510.12098), *Smart
Inference for Multidigit Convolutional Neural Network based Barcode Decoding*
(arXiv:2004.06297), *Blur2seq* (arXiv:2510.20539) y el *RealDefocus Benchmark for
Defocus Deblurring* (arXiv:2607.21078). La implementación aplica esa línea con un
modelo 1D ligero, pérdida BCE + L1, decodificador soft por verosimilitud con
restricción de alfabeto y consenso multi-cuadro, y sigue usando datos sintéticos
deterministas más muestras públicas para no depender solo de los videos capturados.

### Video `2026-12-16 16-38-59.mp4`

Video de 29,73 s con las tres guías. El modelo v9 y el lector compuesto leen las tres en
la QA real de Chromium sobre `/guarda/paquetes` con cámara simulada:

| Cuadro | Guía | Tiempo | Verde visto |
|---|---|---|---:|
| 40 | `48751783997` | 2,56 s | sí |
| 160 | `JTC000272949224` | 3,75 s | sí |
| 240 | `JTC000282490061` | 4,16 s | sí |

Errores de consola: `0`. Evidencia:
[`restauracion-v9-qa-chromium.json`](qa/escaneo-webcam-167/restauracion-v9-qa-chromium.json)
y capturas `restauracion-v9-guia-frame40-390.png`, `frame160` y `frame240`.
Además se añadió el catálogo `datasets/escaneo-guias/raw-material.json` con SHA-256 de
todo `ignored/test_material/`.

### Video `2026-12-16 14-39-59.mp4`

El video principal contiene las tres guías. Con el modelo v8 y el decodificador soft
restringido al alfabeto de guías (mayúsculas, dígitos y guion; el decodificador general
queda como respaldo) se leen las tres en la QA real de Chromium sobre
`/guarda/paquetes` con cámara simulada `640×480`:

| Cuadro | Guía | Tiempo | Verde visto |
|---|---|---|---:|
| 38 | `48751783997` | 3,71 s | sí |
| 160 | `JTC000272949224` | 3,11 s | sí |
| 240 | `JTC000282490061` | 3,05 s | sí |

Errores de consola: `0`. Evidencia:
[`restauracion-v8-qa-chromium.json`](qa/escaneo-webcam-167/restauracion-v8-qa-chromium.json)
y capturas `restauracion-v8-guia-frame38-390.png`,
`restauracion-v8-guia-frame160-390.png` y `restauracion-v8-guia-frame240-390.png`. La prueba automatizada exige además los tres
perfiles del video principal y los tres casos históricos.

### Video nuevo `2026-12-16 11-37-41.mp4`

La fuente de cámara es 640×480 en `(618, 319)`. El perfil real de prueba se tomó del
cuadro 42 (`yc = 224`, ventana de detección 0–500 px); el lector compuesto carga los
dos modelos y decodifica `JTC000282490061`. En la QA real en Chromium sobre
`/guarda/paquetes` con cámara simulada mostrando ese cuadro, la guía se leyó en
**2,84 s**, el indicador verde se vio durante la confirmación y la consola quedó con
**0 errores**. La captura está en
[`docs/qa/escaneo-webcam-167/restauracion-v3-guia-frame42-390.png`](qa/escaneo-webcam-167/restauracion-v3-guia-frame42-390.png)
y el registro en
[`restauracion-v3-qa-chromium.json`](qa/escaneo-webcam-167/restauracion-v3-qa-chromium.json).
El barrido automático con el modelo v3 y el decodificador soft leyó 14 de 17 cuadros
muestreados entre los cuadros 39 y 55 (donde el código está completo y el modelo
restaura con precisión suficiente); los cuadros muy degradados restantes siguen
dependiendo de que el guardia acerque/estabilice la etiqueta.


### Video `2026-12-16 17-31-53.mp4`

Video de 54,57 s con las tres guías en un entorno con pantallas, reflejos y etiquetas
inclinadas; la segunda y tercera guía tienen desenfoque y perspectiva que impiden
leerlas con un solo cuadro en la mayoría de los intentos. El dataset
`2026-12-16.5` incorpora **137 perfiles nuevos** del video hasta 482 reales
(`330 train / 73 val / 79 test`) y se entrenó el modelo v12 (517 009 parámetros,
`score 0.3066`, precisión real 0.8257, sintética 0.9435). El lector combina:

- detección de bandas con recorrido horizontal completo y separación de picos ajustada;
- extracción de perfiles con alineación de filas hasta ±24 px para etiquetas giradas;
- ruta rápida v12 con decodificador soft de umbral ampliado (`0.075`) para alimentar
  el consenso por carácter de cuadros consecutivos;
- respaldo de los modelos base/v11/v9 en una banda por intento para no perder los casos
  históricos.

QA Chromium (`docs/qa/escaneo-webcam-167/restauracion-v12-qa-chromium.json`) con los
cuadros 80, 280 y 456 del video: `48751783997` en 2,40 s, `JTC000272949224` en 2,66 s y
`JTC000282490061` en 2,66 s, los tres con indicador verde y 0 errores de consola.
Las capturas están en `restauracion-v12-guia-frame80-390.png`,
`restauracion-v12-guia-frame280-390.png` y `restauracion-v12-guia-frame456-390.png`.
El límite conocido es que cuadros aislados muy degradados de la segunda/tercera guía
siguen dependiendo del consenso temporal; no se declara lectura universal cuadro a
cuadro.


### Video `2026-12-16 20-55-16.mp4` (modelo v17, 2026-12-17)

El video de 53,38 s contiene las tres guías; la primera etiqueta tiene perfiles más
nítidos y las guías segunda y tercera están desenfocadas en casi todos los cuadros
(`sigma/w` ≈ 2–3), por lo que un lector de un solo cuadro puede alucinar cadenas
Code128 incorrectas. El dataset `2026-12-16.7` añade **284 perfiles reales** del video
y el modelo v17 se entrenó con perfiles nuevos, videos previos y sintéticos. El lector
combina:

- bandas con umbral relativo `0.985` y ventana rotatoria sobre las 6 mejores;
- modelo v17 con restauración 1D por banda;
- `decodificarLongitudAutomatica`, que elige la longitud probable con los patrones de
  inicio y parada y luego decodifica con el DP soft;
- consenso por carácter entre cuadros con residuo ≤ `0.075` (mayoría estricta, soporte
  ≥ 2, ratio ≥ `0.72`), y `VIGENCIA_CONSENSO_MS = 14000`;
- respaldo secuencial base → v17 → v12 → v11 → v9.

En simulación de video cada 1 s (`autoresearch.sh`), las guías se leen en 3, 4 y 10
intentos respectivamente, sin lecturas incorrectas previas. QA Chromium con los cuadros
0, 271 y 442 (`restauracion-v13-qa-chromium.json`): `48751783997` en 3,78 s,
`JTC000272949224` en 3,99 s y `JTC000282490061` en 2,32 s, con verde y 0 errores.
La literatura que guía esta iteración está en
[`outputs/deep-research-restauracion-2026-12-17.md`](../outputs/deep-research-restauracion-2026-12-17.md).
El límite conocido es que el desenfoque extremo de un cuadro aislado no se recupera
sin consenso temporal; el siguiente paso es un burst 1D con registro subpíxel de
perfiles antes de decodificar.


### Video `2026-12-16 22-07-31.mp4` (modelo v19, 2026-12-17)

Video de 67,57 s con las tres guías, grabado con mayor duración por guía y con la
tercera especialmente difícil también desde cámara de celular. El dataset
`2026-12-16.8` añade **237 perfiles reales** (127 de la primera guía, 41 de la
segunda y 82 de la tercera antes del filtro de calidad; 237 tras guarda de splits)
y llega a 1 003 perfiles. v18 partió de v17 con los perfiles nuevos; v19 es un ajuste
corto desde v18 ep5 con validación que incluye los videos nuevos y mantiene el
respaldo de los modelos previos. v19 lee las tres guías en la simulación de video
cada 1 s en 2, 7 y 10 intentos respectivamente, sin lecturas incorrectas previas.

QA Chromium (`docs/qa/escaneo-webcam-167/restauracion-v14-qa-chromium.json`) con
cuadros 40, 300 y 515: `48751783997` en 2,22 s, `JTC000272949224` en 2,14 s y
`JTC000282490061` en 3,87 s, verde y 0 errores. La regresión del video `17-08-34`
(`restauracion-v17-old-qa-chromium.json`) sigue en 3/3 con verde y 0 errores.
El límite sigue siendo la lectura de la tercera guía en cuadros aislados: depende
del consenso entre cuadros y la literatura de burst 1D queda como siguiente paso.


### Video `2026-12-16 22-33-30.mp4` y preproceso en tiempo real (2026-12-17)

El dataset `2026-12-16.9` añade **183 perfiles reales** del video (65 de primera
guía, 35 de segunda y 91 de tercera antes de guarda; 61/35/87 en el split versionado)
y llega a 1 186 perfiles. El video muestra la tercera guía más pequeña/desenfocada
(módulos cercanos a 1 px en algunos cuadros), por lo que se añadió
`mejorarCuadroGris` en `restauracion_barras.js`: normalización local de iluminación
tipo Retinex-lite, contraste adaptativo por varianza local, suavizado/unsharp suave
y estirado global por percentiles. En el intento de restauración se usan los
perfiles del cuadro original; si la ruta cruda no produce candidatos, se repite la
detección de bandas sobre el cuadro mejorado como respaldo. Esto evita cambiar la
distribución de entrada del modelo cuando el cuadro original ya funciona (la prueba
de regresión del video `17-08-34` y QA de `22-07-31` siguen 3/3).

El modelo v20 entrenado con el dataset `.9` quedó descartado (no mejoró la lectura
de la tercera guía en el video nuevo; la información de algunos cuadros está por
debajo de lo recuperable con un solo perfil). La siguiente iteración debe combinar
varios cuadros con registro subpíxel/PSF (burst 1D) y usar la mejora en tiempo real
también para el visor de cámara. La velocidad medida de `mejorarCuadroGris` es
~11–24 ms a 640×480 en JS puro. La revisión de literatura de preproceso está en
`outputs/deep-research-restauracion-2026-12-17.md`.


### Video `2026-12-17 19-12-39.mp4` (nueva guía `48849795524`)

Video de 23,52 s con una única etiqueta STI1 y tracking number nuevo
`48849795524` (11 dígitos, Code128B). El dataset `2026-12-17.10` añade **151
perfiles reales** tras el filtro de calidad y guarda de vecinos (163 seleccionados
antes de la guarda; split por bloques 115 train / 18 val / 18 test) y llega a
**1 337 perfiles** de diez videos. `raw-material.json` registra el video original
con SHA-256, `manifest.json` añade la etiqueta a `labels` y las muestras nuevas
están en `real/muestras/v12-cuadro-{010,100,200}-48849795524.png`. No se reentrenó
el modelo en este cambio; validación: `datasets/escaneo-guias/validar.py` OK y
pruebas de dataset en verde.


### Videos `2026-12-18 14-22-14.mp4` y `14-22-46.mp4` (dataset `.11`)

El dataset `2026-12-18.11` añade dos videos con etiquetas STI1 y tracking numbers
nuevos: `14-22-14` (24,35 s, guía `48856449971`, 45 perfiles) y `14-22-46`
(33,18 s, guía `48856449945`, 169 perfiles). En total suma **214 perfiles reales**
y llega a **1 551** de doce videos (`1 190 train / 189 val / 172 test`). El catálogo
`raw-material.json`, el manifiesto, las muestras y las pruebas del dataset quedaron
actualizados; no se reentrenó el modelo en este cambio.


### Videos `2026-12-21 21-39-53.mp4`, `21-45-11.mp4` y `21-45-49.mp4` (dataset `.12`)

El dataset `2026-12-21.12` añade tres videos con tracking numbers nuevos:
`21-39-53` (18,72 s, guía `48861231231`, 97 perfiles), `21-45-11`
(17,93 s, guía `48869477736`, 90 perfiles) y `21-45-49` (25,58 s, guía
`JTC000270453477`, 83 perfiles). En total suma **270 perfiles reales** y llega a
**1 821** de quince videos (`1 412 train / 219 val / 190 test`). El catálogo
`raw-material.json`, el manifiesto, las muestras y las pruebas del dataset quedaron
actualizados; no se reentrenó el modelo en este cambio.


### Videos `2026-12-26 07-28-18.mp4`, `07-28-49.mp4` y `07-29-19.mp4` (dataset `.13`, modelos v21 y v22)

El dataset `2026-12-26.13` añade tres videos con tracking numbers nuevos:
`07-28-18` (18,13 s, guía `6942103171574`, 37 perfiles), `07-28-49` (23,05 s,
guía `IA0096322190`, 98 perfiles) y `07-29-19` (26,03 s, guía `48886087118`,
116 perfiles). En total suma **251 perfiles reales** y llega a **2 072** de
dieciocho videos (`1 613 train / 251 val / 208 test`). Los módulos miden
0,8–1,0 px y solo se alinean 5–9 filas por cuadro; el criterio de curaduría fue
`width >= 100 px`, `filas >= 5`, `corr_hp >= 0.36`, `corr_xy >= 0.30`, `w >= 0.8`.

El benchmark de robustez y generalización (E21–E22 de
[`experimentos-restauracion.md`](experimentos-restauracion.md)) comparó 7
arquitecturas neuronales y un clásico Wiener con 23 corrupciones controladas, peor
grupo por video/etiqueta, dominio nuevo, ECE, AURC y tasa de decodificación real.
El ganador del benchmark fue **U-Net 32** (`modelo_restauracion_v21`), con test
limpio 0.8344, mCA 0.7855, peor corrupción 0.7000, peor video 0.7739, dominio nuevo
0.7998 y DSR limpio 0.521 en el subconjunto estratificado. Después se afinó como
**v22** con 12 000 sintéticos de módulos `0,75–1,3 px` y más peso en los videos
nuevos: mantiene el test casi igual (0.8343 / 0.7851) y mejora la lectura de los
videos nuevos (10/50 held-out con v22 y 11/50 con dos pasadas, frente a 8/50 de v21;
38/251 en los 251 perfiles nuevos frente a 28/251). Todas las lecturas de los videos
nuevos corresponden a `07-28-49` (IA0096322190; 38 de 98 cuadros); `07-28-18` (1005)
y `07-29-19` (STI1) siguen en 0. `cargarModelos` prueba primero
v22 y conserva la cadena `v21 → base → v19 → v17 → v12 → v11 → v9`; `corteFuerte`
bajó a 0,030 y el decodificador intenta una segunda pasada `{wMin: 0,7, umbral:
0,03}` si la primera no devuelve lectura o su residuo supera 0,03, conservando el
candidato de menor residuo. El límite sigue: 11/50 held-out y 38/251
en los videos nuevos; la precisión de bits global incluye el fondo y no equivale a
lectura exacta. El siguiente paso es burst 1D o un decodificador guiado por
plantilla/geometría.

### Captura developer `3ffbdc91-bac5-4e41-946c-1c34a34c9ab9` (dataset `.14`)

El dataset `2026-12-27.14` añade **57 perfiles reales** de la captura de
`/developer` `captura-3ffbdc91-bac5-4e41-946c-1c34a34c9ab9.webm` (25,148 s,
640×480, `video/webm`, guía `48921117900` confirmada por el mantenedor): 58
candidatos extraídos, 57 curados (48 train / 7 val / 2 test) con el filtro
`width >= 100 px`, `filas >= 5`, `corr_hp >= 0.36`, `corr_xy >= 0.30`,
`w >= 0.8` y guarda de vecinos. Total: **2 129** perfiles reales en diecinueve
videos (`1 661 train / 258 val / 210 test`); tres muestras nuevas quedan en
`real/muestras/` y el sidecar se cataloga en `raw-material.json`. El pipeline
está en `scripts/curar_captura_developer.py` y
`scripts/restauracion/captura_developer.py`; la confirmación de etiqueta es
obligatoria antes de `--aplicar`. No se reentrenó ningún modelo y las métricas de
v21/v22 siguen siendo las del dataset `.13`.

### Captura developer `bd2c9e06-5225-4ab0-bcb7-488cf7763b81` (dataset `.15`)

El dataset `2026-12-27.15` añade **44 perfiles reales** de la captura de
`/developer` `captura-bd2c9e06-5225-4ab0-bcb7-488cf7763b81.webm` (16,062 s,
640×480, `video/webm`, guía `798861009405001` confirmada por el mantenedor): 46
candidatos extraídos y 44 curados (38 train / 6 val / 0 test) con el mismo filtro
`width >= 100 px`, `filas >= 5`, `corr_hp >= 0.36`, `corr_xy >= 0.30`,
`w >= 0.8` y guarda de vecinos. Total: **2 173** perfiles reales en veinte videos
(`1 699 train / 264 val / 210 test`); tres muestras nuevas quedan en
`real/muestras/` y el sidecar se cataloga en `raw-material.json`. No se reentrenó
ningún modelo y las métricas de v21/v22 siguen siendo las del dataset `.13`.
