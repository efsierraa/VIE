# Receta del restaurador Code128

Estos archivos reproducen el modelo que usa el navegador en
[`docs/restauracion-barras.md`](../../docs/restauracion-barras.md).

| Archivo | Función |
|---|---|
 | `dataset.py` | Genera perfiles 1D Code128 B sintéticos y degradados de forma determinista |
 | `captura_developer.py` | Extrae perfiles del video de una captura `/developer`, asigna splits con guarda y construye la nueva versión del dataset |
 | `modelo.py` | Define `Restaurador1D`, `TCN1D` y el decodificador directo `LectorCTC1D` |
| `entrenar.py` | Entrena con la base sintética y, opcionalmente, con pares reales |
| `entrenar_lector_ctc.py` | Evalúa y reentrena el decodificador directo CTC sobre `datasets/escaneo-guias/` |
| `exportar_web.py` | Convierte el checkpoint `.pt` a los archivos JSON y bin que carga el navegador |
| `dataset_publico.py` | Descarga una muestra del dataset público MIT `123metro/barcode-datasets` para contraste |

## Datos

La base sintética se crea con las tablas Code128 B de la app. Para añadir capturas
reales del video de cámara, prepara archivos `.npz` con arreglos `X` (perfiles de
entrada), `Y` (patrón limpio) y, si existe, `F` (número de cuadro). Cada perfil debe
tener 640 muestras o rellenarse con ceros en los extremos. Los archivos locales usados
en la investigación están en `ignored/restauracion_proto/`.

## Curación de capturas developer

`scripts/curar_captura_developer.py` exige confirmación explícita de la etiqueta
para aplicar; reutiliza `captura_developer.py`, actualiza
`datasets/escaneo-guias/` y marca la captura en `developer_captures`. No entrena
modelos. El procedimiento operativo está en
[`docs/modo-developer.md`](../../docs/modo-developer.md) y
[`datasets/escaneo-guias/README.md`](../../datasets/escaneo-guias/README.md).

```powershell
 python scripts/curar_captura_developer.py --json <sidecar> --video <video> --aplicar --etiqueta-confirmada <etiqueta>
```

## Comandos

```powershell
ignored\rest-venv\Scripts\python.exe scripts\restauracion\entrenar.py --pasos 45 `
  --datos-video ignored\restauracion_proto\datos_video.npz `
  ignored\restauracion_proto\datos_video2.npz `
  ignored\restauracion_proto\datos_video3.npz

ignored\rest-venv\Scripts\python.exe scripts\restauracion\exportar_web.py
```

Sin `--datos-video`, el entrenamiento usa solo la base sintética. La exportación escribe
`app/static/modelo_restauracion.json` y `app/static/modelo_restauracion.bin`; esos dos
archivos sí se versionan porque los necesita el navegador.


## Lector directo CTC 1D

`entrenar_lector_ctc.py` reproduce la rama vigente de decodificación directa: el perfil
de 640 muestras entra en `LectorCTC1D` y la salida CTC se decodifica con la gramática
Code128B y el checksum. No entrena un restaurador intermedio. El script puede cargar
los pesos exportados del navegador (`app/static/modelo_lector_ctc_{b,d}.json/.bin`),
evaluar B2/D2 sobre el dataset vigente y guardar checkpoints `.pt`; el brief de
selección está en
[`outputs/deep-research-restauracion-ctc-2026-12-30.md`](../../outputs/deep-research-restauracion-ctc-2026-12-30.md).

```powershell
.venv\Scripts\python.exe scripts\restauracion\entrenar_lector_ctc.py --solo-evaluar
.venv\Scripts\python.exe scripts\restauracion\entrenar_lector_ctc.py --entrenar `
  --modelo-inicial app\static\modelo_lector_ctc_d.json --epocas 12
```

El entrenamiento usa solo `train` del dataset real; `val`, `test` y los videos
retenidos nunca se aumentan ni se usan para seleccionar el checkpoint o el umbral. Las
copias aumentadas se renorman con los percentiles 2/98 y clip a `[0, 1.3]`, igual que el
lector JS. `--exportar-json` y `--exportar-bin` permiten exportar el mejor checkpoint
con el mismo formato del navegador.

## Dataset público de contraste

`dataset_publico.py` descarga una muestra pequeña de `synthetic/v1/eval` del dataset
MIT [123metro/barcode-datasets](https://huggingface.co/datasets/123metro/barcode-datasets),
que incluye texto esperado y puntos de control de Code128 con curvatura y reflejos.
Su README indica no entrenar con `eval`; el script lo usa como referencia externa y no
se versiona. Otras fuentes públicas útiles: `mapo80/barcodes` (CC-BY-SA-4.0),
[BenSouchet/barcode-datasets](https://github.com/BenSouchet/barcode-datasets) y
[ArteLab Medium Barcode 1D](https://artelab.dista.uninsubria.it/downloads/datasets/barcode/medium_barcode_1d/medium_barcode_1d.html).

## Benchmark de robustez y generalización

`benchmark_robustez.py` entrena y evalúa los candidatos de
`modelos_candidatos.py` con los mismos datos, épocas y semilla. `comparar_robustez.py`
genera la tabla y la gráfica comparativa de la bitácora; `decode_batch.js` aplica el
decodificador blando real de la app a un lote de perfiles restaurados para medir la
tasa de decodificación (DSR) y los falsos positivos.

`dataset.py` acepta `w_min` y `w_max` (por defecto 1,15 y 3,0; la muestra determinista
del dataset no cambia). El modelo v22 se afinó con `genera_lote(..., w_min=0.75,
w_max=1.3)` y 24 copias extra de los perfiles nuevos de `train`.

El benchmark usa `ignored/research167_v15/bench_data.npz` (48 000 perfiles sintéticos
+ 24 copias aumentadas de los perfiles reales de `train`) y escribe los checkpoints en
`ignored/research167_v15/ckpts/`. Las métricas y resultados se documentan en
`docs/experimentos-restauracion.md` (E21–E22) y en
`outputs/deep-research-restauracion-robustez-2026-12-26.md`.

```powershell
# Entrenar y evaluar un candidato
ignored\rest-venv\Scripts\python.exe scripts\restauracion\benchmark_robustez.py `
  --modo all --modelos unet24

# Generalización a dominio nuevo (videos del 2026-12-26 fuera de train)
ignored\rest-venv\Scripts\python.exe scripts\restauracion\benchmark_robustez.py `
  --modo all --solo-viejos --modelos unet24

# Tabla y gráfica
ignored\rest-venv\Scripts\python.exe scripts\restauracion\comparar_robustez.py
```
