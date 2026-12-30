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

`2026-12-30.18`: añade la captura de `/developer` `captura-53737bd7-6a5c-4a33-ab9b-771b1d0941d3.webm` (14,343 s, 640×480, guía `48921117494`, 13 perfiles de 13 candidatos); **13 perfiles reales nuevos** y total de **2 270 observaciones reales** (1 783 train / 270 val / 217 test) de veintitrés videos. La versión anterior `2026-12-30.17` añadió `captura-8765678c-4d7d-4e34-8c8e-c640851c9844.webm` (16,473 s, 640×480, guía `48941956856`, 3 perfiles de 3 candidatos), que dejó 2 257 perfiles reales de veintidós videos. Ambas capturas usan el mismo criterio de calidad y bloques de 8 perfiles con patrón alterno 70/15/15 y guarda de vecinos; `raw-material.json` cataloga también sus sidecars. El video principal actual sigue siendo `07-29-19.mp4`.

La versión anterior `2026-12-29.16` añadió la captura de `/developer` `captura-0a4375db-4c16-401e-bb58-b2b73fdd94f4.webm` (15,331 s, grabada a 640×480 con la cámara del navegador, guía `3272113006`, 81 perfiles de 84 candidatos); **81 perfiles reales nuevos** y total de **2 254 observaciones reales** (1 767 train / 270 val / 217 test) de veintiún videos. La captura usa el mismo criterio de calidad y bloques de 8 perfiles con patrón alterno 70/15/15 y guarda de vecinos; `raw-material.json` cataloga también el sidecar de la captura. El video principal actual sigue siendo `07-29-19.mp4`.

La versión anterior `2026-12-27.15` añadió la captura de `/developer` `captura-bd2c9e06-5225-4ab0-bcb7-488cf7763b81.webm` (16,062 s, 640×480, guía `798861009405001`, 44 perfiles), que dejó 2 173 perfiles reales (1 699 train / 264 val / 210 test) en veinte videos.

La versión anterior `2026-12-27.14` añadió la captura de `/developer` `captura-3ffbdc91-bac5-4e41-946c-1c34a34c9ab9.webm` (25,148 s, 640×480, guía `48921117900`, 57 perfiles), que dejó 2 129 perfiles reales (1 661 train / 258 val / 210 test) en diecinueve videos.

La versión anterior `2026-12-26.13` incorporó tres videos OBS (`07-28-18`, `07-28-49`, `07-29-19`) con 251 perfiles reales nuevos y sus tres muestras de cámara.

## Contenido

```text
datasets/escaneo-guias/
├── manifest.json
├── raw-material.json        # catálogo SHA-256 del material crudo en ignored/test_material
├── validar.py
├── real/
│   ├── perfiles.npz          # 2 270 perfiles reales: x_raw, x_norm, y, etiqueta, video, frame, split, geometría, calidad
│   └── muestras/             # cuadros cámara 640×480 de los videos principales
├── synthetic/
│   └── muestra_val.npz       # 128 perfiles sintéticos reproducibles con semilla 411
└── public/123metro/          # 2 imágenes eval/mid + puntos de control + manifiesto de muestra (MIT)
```

### Reales

Los videos de entrada se capturaron con OBS a 1920×1080 y 60 fps; la cámara útil
ocupa `640×480` en `(618, 319)`. El video principal actual es
`ignored/test_material/2026-12-26 07-29-19.mp4` (26,03 s) con la guía
`48886087118` y 116 perfiles; las capturas developer
`captura-3ffbdc91-bac5-4e41-946c-1c34a34c9ab9.webm` (25,148 s, 640×480, guía `48921117900`),
`captura-bd2c9e06-5225-4ab0-bcb7-488cf7763b81.webm` (16,062 s, 640×480, guía `798861009405001`),
`captura-0a4375db-4c16-401e-bb58-b2b73fdd94f4.webm` (15,331 s, 640×480, guía `3272113006`),
`captura-53737bd7-6a5c-4a33-ab9b-771b1d0941d3.webm` (14,343 s, 640×480, guía `48921117494`) y
`captura-8765678c-4d7d-4e34-8c8e-c640851c9844.webm` (16,473 s, 640×480, guía `48941956856`)
aportan 57, 44, 81, 13 y 3 perfiles; los videos anteriores `07-28-49` (98), `07-28-18` (37),
`21-45-49` (83), `21-45-11` (90), `21-39-53` (97), `14-22-46` (169), `14-22-14` (45),
`19-12-39` (151), `22-33-30` (183), `22-07-31` (237), `20-55-16` (284), `17-31-53` (137),
`17-08-34` (91), `16-38-59` (63), `14-39-59` (81), `11-37-41` (74) y `07-25-38` (36)
conservan sus perfiles. Las guías son:

- `48751783997`
- `JTC000272949224`
- `JTC000282490061`
- `48849795524` (video `19-12-39`)
- `48856449971` (video `14-22-14`)
- `48856449945` (video `14-22-46`)
- `48861231231` (video `21-39-53`)
- `48869477736` (video `21-45-11`)
- `JTC000270453477` (video `21-45-49`)
- `6942103171574` (video `07-28-18`)
- `IA0096322190` (video `07-28-49`)
- `48886087118` (video `07-29-19`)
- `48921117900` (captura developer `3ffbdc91-bac5-4e41-946c-1c34a34c9ab9`)
- `798861009405001` (captura developer `bd2c9e06-5225-4ab0-bcb7-488cf7763b81`)
- `3272113006` (captura developer `0a4375db-4c16-401e-bb58-b2b73fdd94f4`)
- `48921117494` (captura developer `53737bd7-6a5c-4a33-ab9b-771b1d0941d3`)
- `48941956856` (captura developer `8765678c-4d7d-4e34-8c8e-c640851c9844`)

En `2026-12-30.18` se admitió la captura developer `53737bd7-6a5c-4a33-ab9b-771b1d0941d3`:
13 perfiles de 13 candidatos (13 train / 0 val / 0 test), tres muestras nuevas y el
sidecar en `raw-material.json`. En `2026-12-30.17` se admitió la captura developer
`8765678c-4d7d-4e34-8c8e-c640851c9844`: 3 perfiles de 3 candidatos (3 train / 0 val /
0 test), con tres muestras y sidecar catalogado. Ambas usan el criterio
(`width >= 100 px`, `filas >= 5`, `corr_hp >= 0.36`, `corr_xy >= 0.30`, `w >= 0.8`).

En `2026-12-29.16` se admitió la captura developer `0a4375db-4c16-401e-bb58-b2b73fdd94f4`:
84 candidatos extraídos y 81 curados (68 train / 6 val / 7 test) con el mismo criterio
(`width >= 100 px`, `filas >= 5`, `corr_hp >= 0.36`, `corr_xy >= 0.30`, `w >= 0.8`)
y muestreo a 10 fps del video de 640×480; tres muestras nuevas y el sidecar en
`raw-material.json`.
En `2026-12-27.15` se admitió la captura developer `bd2c9e06-5225-4ab0-bcb7-488cf7763b81`:
46 candidatos extraídos y 44 curados (38 train / 6 val / 0 test) con el mismo criterio
(`width >= 100 px`, `filas >= 5`, `corr_hp >= 0.36`, `corr_xy >= 0.30`, `w >= 0.8`)
y muestreo a 10 fps del video de 640×480; tres muestras nuevas y el sidecar en
`raw-material.json`.
En `2026-12-27.14` se admitió la captura developer con el mismo criterio
(`width >= 100 px`, `filas >= 5`, `corr_hp >= 0.36`, `corr_xy >= 0.30`, `w >= 0.8`)
y muestreo a 10 fps del video de 640×480; se descartó un perfil vecino en el borde
de val para evitar fuga entre splits. El sidecar JSON queda catalogado en
`raw-material.json` junto al video, sin bytes de video en la base.
En `2026-12-26.13` se admitieron perfiles de los tres videos nuevos con criterio
propio para códigos pequeños y de baja resolución (`width >= 100 px`, `filas >= 5`,
`corr_hp >= 0.36`, `corr_xy >= 0.30`, `w >= 0.8`), porque sus módulos miden
0,8–1,0 px y solo se alinean 5–9 filas por cuadro.
En `2026-12-16.9` se añadieron perfiles de `22-33-30` con el mismo criterio relajado
(`w >= 0.8`, `width >= 120`, `filas >= 10`, `corr_hp >= 0.36`, `corr_xy >= 0.30`).
En `2026-12-16.6`/`.7` se admitieron perfiles del video `20-55-16` con criterio
propio (`width >= 120 px`, `filas >= 10`, `corr_hp >= 0.36`, `corr_xy` como máximo
entre perfil completo y zona del código >= 0.30, `w >= 0.8`) para incluir las guías
borrosas y los primeros cuadros del video; los videos previos mantienen su criterio. Los videos fuente no se versionan en el repo (pesan decenas de MB);
su ruta y SHA-256 quedan en el manifiesto y en `raw-material.json`.

Las entradas de `videos` de videos OBS históricos usan `role: "secundario"` o
`"principal"` y solo `source_path`/`source_sha256`. Las capturas de `/developer`
usan `role: "developer"` y añaden `capture_uuid`, `sidecar_path` y
`sidecar_sha256`; el sidecar también queda catalogado en `raw-material.json`
como `type: "sidecar"`. El `id` de esas capturas es el nombre canónico
`captura-<uuid>.<ext>` del archivo de video.

Cada perfil real del `.npz` tiene 640 muestras:

- `x_raw`: perfil de tinta tal como sale de la extracción (rango aproximado 0–255).
- `x_norm`: `x_raw` normalizado con percentiles 2/98 a `[0, 1.3]`, usado por el modelo.
- `y`: patrón Code128B limpio suavizado (`sigma = 0.45 px`) en la misma rejilla.
- `text`, `video_id`, `frame`, `yc`, `nr`: verdad, video, cuadro, fila central y filas
  alineadas.
- `g`: geometría ajustada `[x0, w, sigma]`; `quality`: `[corr_hp, corr_ls, corr_xy, score]`.
- `split`: `train` (1 767), `val` (270) o `test` (217); en videos previos por bloques
temporales y en los videos nuevos y la captura developer por bloques alternos con
guarda de vecinos, descritos en `manifest.json`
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
python scripts\curar_captura_developer.py --json <sidecar> --video <video> --aplicar --etiqueta-confirmada <etiqueta>
python scripts\restauracion\dataset_publico.py --bucket mid --muestras 5
```
