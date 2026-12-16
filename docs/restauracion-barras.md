# Restauración 1D de códigos de barras borrosos

El lector de guías de `/guarda/paquetes` y los visores de pases y paquetes usan este
respaldo cuando la captura de la webcam llega demasiado borrosa para la binarización
normal. El objetivo es leer la etiqueta con la cámara quieta y a su resolución habitual:
no pide más resolución, no mueve la etiqueta al foco y no sube cuadros al servidor.

La entrada es un cuadro gris de la cámara; la salida es un texto Code128 con checksum
válido y evidencia repetida en dos cuadros distintos. El modelo y la inferencia corren en
el navegador. El archivo de pesos pesa unos 2 MB y se carga una sola vez por página.

## Cómo se forma la señal

```mermaid
flowchart TD
  F[Cuadro gris de la cámara] --> R[Reducir a 640 px de ancho si hace falta]
  R --> B[Puntuar filas por transiciones y elegir bandas candidatas]
  B --> D[Extraer un perfil 1D por banda: recorte 0-78 %, alineación y promedio de filas]
  D --> N[Normalizar el perfil a la rejilla de 640 muestras]
  N --> U[Restaurador1D: U-Net 1D de 24 canales y 517 009 parámetros]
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

El modelo es una U-Net 1D con cuatro niveles de reducción (`24`, `48`, `96` y `144`
canales), conexiones de salto y salida sigmoidea por muestra. Se entrenó con perfiles
sintéticos de Code128 B con módulos de `1,15` a `3,0` px, desenfoque gaussiano, de disco,
de movimiento y desalineación local, cambios de iluminación y ruido; además usa pares
reales del video de cámara `ignored/test_material/2026-12-16 07-25-38.mp4` preparados por
el cuaderno de investigación. La etiqueta de entrenamiento es el patrón binario limpio
de Code128 B en la misma rejilla.

## Archivos e interfaz

| Archivo | Papel |
|---|---|
| `app/static/modelo_restauracion.json` | Arquitectura, nombres y formas de las 34 capas |
| `app/static/modelo_restauracion.bin` | 517 009 pesos float32 little-endian en el orden de `named_parameters` |
| `app/static/js/restauracion_barras.js` | Inferencia 1D, extracción de perfiles por banda, reducción de cuadros y API pública |
| `app/static/js/escaneo_barras.js` | Respaldo dentro de `crearLector`: se activa cuando la lectura normal no encuentra candidato |
| `scripts/restauracion/` | Generador sintético, modelo de PyTorch, entrenamiento y exportador al navegador |

La API del módulo es:

```js
const modelo = await window.RestauracionBarras.cargarModelo();
const restaurador = window.RestauracionBarras.crearRestaurador(modelo);
const perfil = window.RestauracionBarras.perfilDeBanda(gris, ancho, alto, yc, {
  detX0: 0,
  detX1: Math.round(ancho * 0.78),
});
const salida = restaurador.cargarPerfil(perfil);
// salida.restaurado: Float32Array de 640 probabilidades de barra
// salida.candidatos: [{ texto, veces, costo }, ...]
```

`procesarCuadro(modelo, gris, ancho, alto, opciones)` agrupa la selección de bandas, la
extracción, la restauración y el ranking. `reducirCuadroGris(gris, W, H, 640)` interpola
bilinealmente un cuadro mayor para que el modelo siempre reciba la escala para la que fue
entrenado. `bandasConDesplazamiento(gris, W, H, { maxBandas: 2 })` devuelve las bandas
con sus desplazamientos.

El respaldo de `escaneo_barras.js` se ejecuta como máximo cada seis llamadas a
`detectar()`. En cada intento procesa dos bandas rotativas, actualiza una cuenta por
texto y solo devuelve un texto cuando aparece en dos cuadros distintos. Un resultado de
una sola banda o de un solo cuadro no se entrega. El texto sigue pasando por el validador
de la guía (`[A-Za-z0-9-]{6,40}`) antes de llegar a la página.

## Validación

### Base sintética y caso de webcam

La generación sintética no descarga imágenes ni servicios externos: usa las tablas
Code128 B de `app/static/js/escaneo_barras.js` y degrada los perfiles con las condiciones
medidas en los videos aportados. El entrenamiento se hizo en una GPU NVIDIA RTX 5070
(`torch 2.11.0+cu128`) con 45 pasos, lote 192 y semilla fija. El mejor punto de
validación quedó con pérdida `0,1335` y precisión de bits `0,9621` sobre la validación
sintética.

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

## Hardware limitado

La inferencia es JavaScript puro con `Float32Array` y `Uint8Array`; no requiere WebGL,
WASM, servidor ni dependencias de red después de descargar los dos archivos del modelo.
El tamaño descargado es unos 2 MB y la memoria de trabajo se mantiene en unos pocos
arrays de 640 muestras por perfil. En el equipo de desarrollo cada perfil tarda unos
`90-110 ms` en Node; en un equipo viejo o un celular el costo puede ser varias veces
mayor, por lo que el respaldo se ejecuta con cadencia reducida y fuera de la primera
lectura normal. Si el dispositivo es muy lento, la interfaz sigue funcionando con la
cámara y el lector normal; la restauración es una segunda oportunidad, no un requisito
para abrir la cámara.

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
