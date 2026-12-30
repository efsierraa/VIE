# Lector directo de códigos Code128 con red neuronal

La bitácora de intentos, commits, modelos, datos, métricas y decisiones de este frente
está en [`experimentos-restauracion.md`](experimentos-restauracion.md). El resumen de
literatura que motivó la rama directa está en
[`../outputs/deep-research-inferencia-directa-2026-12-27.md`](../outputs/deep-research-inferencia-directa-2026-12-27.md).

El lector de guías de `/guarda/paquetes` y los visores de pases y paquetes usan esta
rama cuando la binarización normal no encuentra la lectura. Aplica a la cámara: el
lector USB predeterminado lee el código directo sin red neuronal. El objetivo es leer
la etiqueta con la cámara quieta y a su resolución habitual: no pide más resolución, no
mueve la etiqueta al foco y no sube cuadros al servidor.

La entrada es un perfil 1D crudo de 640 muestras extraído de una banda del cuadro; la
salida es un texto Code128 válido por checksum que se repite en dos cuadros distintos y
supera el patrón de guía `[A-Za-z0-9-]{6,40}`. Los modelos y la inferencia corren en el
navegador.

## Interruptor de la restauración experimental

La rama con IA es experimental y se activa o desactiva en **Configuración de cámara**
(`#dialogo-config-camara`), en el menú flotante de `/guarda` y `/guarda/paquetes`. La
casilla **Restauración experimental con IA** está desactivada por defecto; la
preferencia es del dispositivo y del navegador, se guarda en `localStorage` con la clave
`vie_restauracion_ia` (`"1"` activada, `"0"` desactivada; ausente equivale a
desactivada) y se aplica a los tres visores.
`RestauracionBarras.restauracionIaActiva()` y `guardarRestauracionIa()` leen y escriben
esa preferencia.

Cuando está desactivada:

- `EscaneoBarras` no pide `modelo_lector_ctc_b.json/.bin` ni
  `modelo_lector_ctc_d.json/.bin`, no carga los modelos y no ejecuta las redes.
- No se crean cuentas de candidatos, votos ni observaciones de consenso; el estado se
  vacía y `LectorCTC.liberar()` suelta los modelos.
- El lector Code128 por filas, las pasadas de imagen y `mejorarCuadroGris` siguen
  disponibles; la lectura de QR y de códigos nítidos no cambia.
- `/guarda` y `/guarda/paquetes` muestran `#estado-restauracion` con el aviso
  «Restauración experimental con IA desactivada: el lector usa solo procesamiento de
  imágenes.».

Cuando está activada, `escaneo_barras.js` llama a `window.LectorCTC.leerPerfilAsync()`
para cada perfil de banda y alimenta el mismo consenso temporal por texto.

## Cómo se forma la señal

```mermaid
flowchart TD
  F[Cuadro gris de la cámara] --> R[Reducir a 640 px de ancho si hace falta]
  R --> B[Puntuar filas por transiciones y elegir bandas candidatas]
  B --> P[Extraer un perfil 1D por banda: recorte 0-78 %, alineación y promedio de filas]
  P --> N[Normalizar el perfil a 640 muestras, percentiles 2-98]
  N --> M1[Red B: CNN 1D y logits CTC sobre 320 pasos y 108 clases]
  N --> M2[Red D: misma CNN y logits CTC con cabeza auxiliar de módulo/fase]
  M1 --> B1[Beam CTC restringido por gramática Code128B, checksum y parada]
  M2 --> B2[Beam CTC restringido por gramática Code128B, checksum y parada]
  B1 --> A[Acuerdo B + D: mismo texto si coinciden]
  B2 --> A
  A --> U{¿Sin acuerdo, un texto supera el umbral -0,316?}
  U -->|sí| C[Candidato por perfil con veces y calidad]
  U -->|no| V[Abstenerse]
  C --> S{¿Mismo texto en dos cuadros distintos?}
  S -->|sí| E[Entregar la guía o el pase]
  S -->|no| F
```

La banda horizontal se elige en la zona entre el 22 % y el 78 % del alto. El perfil de
cada banda se normaliza con los percentiles 2 y 98 igual que en la extracción del
dataset; el modelo se entrenó sobre esa misma normalización. `escaneo_barras.js` prueba
dos bandas rotativas por intento cada `400 ms` y solo devuelve un texto cuando aparece
en dos cuadros distintos con al menos `600 ms` de estabilidad.

## Modelos

Los dos modelos son `LectorCTC1D`, una CNN 1D con tallo de convoluciones `k=7` y `k=5`
de 48 canales, cuatro bloques residuales dilatados (`1, 2, 4, 8`) a 640 muestras, una
convolución stride 2 a 320 pasos, cuatro bloques residuales a 320 pasos y una cabeza
lineal a 108 clases (107 símbolos Code128: valores 0–102, inicio 104, parada 106, y
`blank` 107). **D** añade durante el entrenamiento una cabeza auxiliar que predice el
perfil limpio por píxel; en inferencia solo se usa la cabeza CTC.

| Archivo | Papel |
|---|---|
| `app/static/modelo_lector_ctc_b.json` / `.bin` | Red B (406 140 parámetros, 1,62 MB) entrenada solo con pérdida CTC; 24 épocas (B → B2) |
| `app/static/modelo_lector_ctc_d.json` / `.bin` | Red D (409 693 parámetros, 1,64 MB) con cabeza auxiliar de módulo; 24 épocas (D → D2) |
| `app/static/js/lector_ctc.js` | Carga de pesos, normalización, CNN 1D en JS y WebGPU (`WGSL_CTC` con stride), beam CTC con gramática Code128B, política de acuerdo/umbral y API pública |
| `app/static/js/escaneo_barras.js` | Respaldo dentro de `crearLector`: `intentarRestauracionCTC()` usa `LectorCTC` cuando el módulo está presente y respeta `vie_restauracion_ia` |
| `app/templates/guarda.html`, `guarda_paquetes.html`, `developer.html` | Cargan `lector_ctc.js` versionado con `estatico()` después de `escaneo_barras.js` |
| `app/static/modelo_restauracion_v22.json/.bin` y `modelo_restauracion*.json/.bin` | Cadena anterior (U-Net 32 v22 → v21 → base → v19 → v17 → v12 → v11 → v9). No se carga en runtime en la ruta nueva; se conserva para la bandera de reversión de una release y para las pruebas históricas |

`restauracion_barras.js` sigue siendo el módulo que expone la API de preferencia
(`restauracionIaActiva`, `guardarRestauracionIa`) y la extracción de perfiles por banda
(`reducirCuadroGris`, `puntajeFilas`, `perfilDeBanda`); `configuracion_camara.js` lo
carga al abrir el diálogo. El lector de la rama nueva vive en `lector_ctc.js`.

La política calibrada en `val` (264 perfiles) maximiza lecturas exactas con FP ≤ 5/264,
el mismo límite que la cadena anterior en `val`; el umbral resultante es `-0,316`
sobre el logaritmo de la ruta ganadora dividido por la longitud del texto. Si B y D
coinciden se acepta el texto común; si no coinciden se acepta el de mayor puntaje solo
si supera el umbral. El acuerdo reduce los falsos positivos a 0–1 por conjunto.

## API pública

```js
const lector = window.LectorCTC;
await lector.cargar(); // pide los dos JSON/bin y deja los modelos en memoria
const lectura = await lector.leerPerfilAsync(perfilCrudo, {
  validador: (texto) => /^[A-Za-z0-9-]{6,40}$/.test(texto),
});
// lectura es null o { texto, puntaje, acuerdo }
lector.liberar(); // suelta los modelos (al apagar la casilla)
const lecturaSync = lector.leerPerfil(perfilCrudo, { validador });
```

`leerPerfilAsync()` usa WebGPU si `navigator.gpu` está disponible y el shader pasa la
validación; si no hay WebGPU o falla, cae a inferencia JS en el hilo principal sin
cambiar el resultado. `leerPerfil()` es la ruta síncrona pura. `cargar()` y
`prepararGpu()` tienen tiempo límite para no dejar colgado el lector en navegadores sin
GPU; la primera llamada a `requestAdapter()` no bloquea más de 3 s.

## Datos y entrenamiento

- **Dataset:** `datasets/escaneo-guias/` versión `2026-12-30.18`, 2 270 perfiles reales
  de 23 videos (`1 783 train / 270 val / 217 test`), 449 de ellos de los ocho videos
  posteriores a `.12` (tres del 2026-12-26 y cinco capturas de `/developer`); 78 son
  held-out (val/test de los seis videos que tienen perfiles de validación o test). Ver
  [`datasets/escaneo-guias/README.md`](../datasets/escaneo-guias/README.md). Las
  métricas y tablas de resultados siguientes se midieron sobre `2026-12-27.15` y quedan
  provisionales hasta reentrenar con `.18`.
- **Sintéticos:** 52 000 perfiles etiquetados con el generador determinista de
  `scripts/restauracion/dataset.py`: 24 000 con `w` 1,15–3,0, 24 000 subpíxel con `w`
  0,7–1,6 y 4 000 con etiquetas ASCII imprimible aleatorias. Más 40 776 copias
  aumentadas de los 1 699 perfiles reales de train (desplazamiento, escala, desenfoque
  leve, contraste y ruido). Total 94 475 entradas de train; validación con 264 reales y
  3 000 sintéticos fijos.
- **Objetivo y pérdida:** CTC sobre la secuencia de símbolos Code128B completa
  `[104, datos…, checksum módulo 103, 106]`; en D se suma `0,5 × (BCE + 0,3 × L1)` de la
  cabeza auxiliar contra el perfil limpio.
- **Entrenamiento:** AdamW, lr `1e-3` coseno, lote 128, 12 épocas iniciales; B2 y D2
  continúan desde B/D con lr `4e-4` otras 12 épocas. Semilla 20270110. Python 3.15.3 con
  `torch 2.14.0+cu130` sobre RTX 5070 Ti Laptop.
- **Decodificación:** beam CTC de ancho 24 y top-12 por paso, con gramática Code128B
  estricta: inicio 104, datos 0–102, checksum igual a `(104 + Σ i·dᵢ) mod 103`, parada
  106 y texto resultante de 6 a 40 caracteres `[A-Za-z0-9-]`.

## Resultados y controles

Detalle completo en E30–E32 y E36 de
[`experimentos-restauracion.md`](experimentos-restauracion.md). Sobre el dataset vigente
`2026-12-30.18`, el par congelado B2+D2 con umbral calibrado en val (`-0,2018`) lee
169/270 (FP 4), 111/217 (FP 4) y 36/78 held-out (FP 5); B2 lee 172/270, 108/217 y
35/78, y D2 lee 171/270, 121/217 y 38/78. Los reintentos D3, D3b y D3c no superaron
validación y se descartaron: no se cambiaron los pesos desplegados. En la medición
histórica `.15`, la política leía 179/264 (FP 5), 117/210 (FP 9) y 38/65 (FP 1), y la
cadena anterior leía 102/264, 64/210 y 11/65 (FP 5/8/2).

Controles obligatorios históricos (E32): con etiquetas aleatorias del alfabeto de la app la
política acierta 12/600 (2,0 %) y no produce FP (B2: 16/600 con 60 FP; D2: 16/600 con
83 FP); con 600 entradas vacías o sin código acepta 1 (0,17 %; B2 34, D2 87); la
permutación de etiquetas coincide con el azar; y sin verificar checksum los FP de B2 en
test pasan de 23 a 137 (106 → 73 exactos). El límite conocido es `07-28-18`: la rama
lee 1/5 en held-out y no alcanza todavía a `07-29-19` ni a la captura `bd2c9e06`.

## Aceleración y validación en navegador

`lector_ctc.js` implementa el mismo grafo en JS puro y en WebGPU con el shader
`WGSL_CTC` (conv 1D con stride, GELU, residuo y suma). El beam corre en la misma hebra
(para GPU) o en la ruta JS; el resultado de GPU coincide con CPU a `6,1e-5` en
log-probabilidad en la QA de Chromium headless. Evidencia y medidas: 
[`docs/qa/lector-ctc-409/README.md`](qa/lector-ctc-409/README.md). La prueba de paridad
JS contra Python está en `tests/test_lector_ctc.py`; la prueba de la cadena anterior se
conserva en `tests/test_restauracion_barras.py`.

## Referencias

- Brief de métodos y candidatos: `outputs/deep-research-inferencia-directa-2026-12-27.md`
  con su procedencia en `.provenance.md`.
- Comparación de familias decodificadoras directas y selección de D2:
  `outputs/deep-research-restauracion-ctc-2026-12-30.md` con su procedencia en
  `.provenance.md`.
- Dataset: `datasets/escaneo-guias/README.md` y `manifest.json`.
- Textos de guía y lector general: [`escaneo-barras.md`](escaneo-barras.md).
- Preferencia de cámara y casilla: [`configuracion-camara.md`](configuracion-camara.md).
