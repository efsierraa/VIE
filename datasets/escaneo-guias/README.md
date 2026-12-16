# Dataset `escaneo-guias`

Dataset versionado del lector/restaurador Code128 de VIE. Reúne **perfiles reales de
cámara**, **perfiles sintéticos deterministas** y **una muestra pública de contraste**.
El manifiesto [`manifest.json`](manifest.json) es la fuente de verdad: procedencia,
etiquetas, splits, receta del sintético, licencias y SHA-256 de cada archivo.

## Regla de mantenimiento

El dataset se trata como un activo de primera clase, no como material temporal:

1. Todo cambio de datos actualiza `manifest.json`, incrementa `version` y recalcula los
   SHA-256 de `files`.
2. Ejecutar `.venv/Scripts/python datasets/escaneo-guias/validar.py` y la prueba
   `tests/test_dataset_escaneo.py`; ambos fallan ante archivos alterados, splits con
   fuga, etiquetas fuera del groundtruth o una muestra sintética no reproducible.
3. No se mezclan filas de `public/*/eval` en entrenamiento. Esas muestras son banco de
   contraste y conservan su licencia y atribución.
4. Los datos públicos y sintéticos se documentan y versionan igual que los reales. Los
   conjuntos grandes se regeneran con semilla fija y receta; la muestra de control se
   versiona para detectar cambios silenciosos del generador.

## Versión actual

`2026-12-16.3`: amplía los perfiles reales a **254 observaciones curadas** de los cuatro videos (172 train / 38 val / 44 test), con split temporal contiguo por video/etiqueta para evitar fuga entre cuadros vecinos; incluye el catálogo `raw-material.json` con SHA-256 de todo `ignored/test_material/`.

## Contenido

```text
datasets/escaneo-guias/
├── manifest.json
├── raw-material.json        # catálogo SHA-256 del material crudo en ignored/test_material
├── validar.py
├── real/
│   ├── perfiles.npz          # 254 perfiles reales: x_raw, x_norm, y, etiqueta, video, frame, split, geometría, calidad
│   └── muestras/             # cuadros cámara 640×480 de los videos principales
├── synthetic/
│   └── muestra_val.npz       # 128 perfiles sintéticos reproducibles con semilla 411
└── public/123metro/          # 2 imágenes eval/mid + puntos de control + manifiesto de muestra (MIT)
```

### Reales

Los tres videos de entrada se capturaron con OBS a 1920×1080 y 60 fps; la cámara útil
ocupa `640×480` en `(618, 319)`. El video principal es
`ignored/test_material/2026-12-16 14-39-59.mp4` (30,50 s) con las guías:

- `48751783997`
- `JTC000272949224`
- `JTC000282490061`

El video más reciente es `2026-12-16 16-38-59.mp4` (29,73 s); sus 31 perfiles
curados se incorporaron en la versión `2026-12-16.2`. Los otros videos secundarios son
`2026-12-16 11-37-41.mp4` (20,88 s, guía `JTC000282490061`) y `2026-12-16 07-25-38.mp4`
(32,18 s, las tres guías). Los videos fuente no se versionan en el repo (pesan decenas
de MB); su ruta y SHA-256 quedan en el manifiesto y en `raw-material.json`.

Cada perfil real del `.npz` tiene 640 muestras:

- `x_raw`: perfil de tinta tal como sale de la extracción (rango aproximado 0–255).
- `x_norm`: `x_raw` normalizado con percentiles 2/98 a `[0, 1.3]`, usado por el modelo.
- `y`: patrón Code128B limpio suavizado (`sigma = 0.45 px`) en la misma rejilla.
- `text`, `video_id`, `frame`, `yc`, `nr`: verdad, video, cuadro, fila central y filas
  alineadas.
- `g`: geometría ajustada `[x0, w, sigma]`; `quality`: `[corr_hp, corr_ls, corr_xy, score]`.
- `split`: `train` (172), `val` (38) o `test` (44), asignado por `(video_id, texto)` en
  orden temporal: primeros 70 % train, siguiente 15 % val y último 15 % test. Un cuadro
  nunca aparece en dos splits y no se separan cuadros vecinos inmediatos entre splits.

Se descartan cuadros con geometría fuera de rango, poco ancho de código, menos de 18
filas alineadas o correlación perfil-plantilla baja. Esa curaduría evita enseñar al
modelo una etiqueta limpia desalineada de un perfil borroso.

### Sintéticos

`scripts/restauracion/dataset.py` genera perfiles Code128B con longitudes variables,
módulos de `0,95–3,6 px`, desenfoque gaussiano/disco/movimiento, deformación suave e
iluminación/ruido variables. La receta usada para entrenamiento se documenta en
`manifest.json`: `32 000` muestras base y `16 000` con desenfoque fuerte (`sigma` hasta
`8 px` en la mezcla). `synthetic/muestra_val.npz` fija semilla 411 y 128 muestras; el
validador regenera esas muestras y compara los arreglos para detectar cambios
silenciosos del generador.

### Público

`public/123metro/` contiene dos muestras de `synthetic/v1/eval/mid` del dataset MIT
[`123metro/barcode-datasets`](https://huggingface.co/datasets/123metro/barcode-datasets):
imágenes Code128 con curvatura/pliegues/reflejos, puntos de control `src_norm`/`dst_norm`
y filas de manifiesto con texto esperado. Se incluye como referencia de evaluación; su
README indica no entrenar con `eval`, así que el pipeline no las mezcla con `train`.
Otras fuentes catalogadas: `mapo80/barcodes` (CC-BY-SA-4.0), `BenSouchet/barcode-datasets`
y ArteLab Medium Barcode 1D.

## Entrenamiento y no sobreajuste

- Los splits `val` y `test` nunca se aumentan ni se usan para actualizar pesos.
- El augmentation se aplica solo a `train`: desplazamientos, escala horizontal
  `0.92–1.08`, ruido, desenfoque leve y cambios de contraste.
- La selección de checkpoint usa el error de validación real más el sintético; una
  época que memoriza entrenamiento sin mejorar validación no se guarda.
- El modelo base anterior se conserva como primera pasada para los casos históricos; el
  modelo nuevo solo se ejecuta si el primero no da una lectura fuerte, evitando
  regresiones y gasto innecesario.

## Comandos

```powershell
.venv\Scripts\python datasets\escaneo-guias\validar.py
.venv\Scripts\python -m pytest -q tests\test_dataset_escaneo.py tests\test_restauracion_barras.py
python scripts\restauracion\dataset_publico.py --bucket mid --muestras 5
```
