# Receta del restaurador Code128

Estos archivos reproducen el modelo que usa el navegador en
[`docs/restauracion-barras.md`](../../docs/restauracion-barras.md).

| Archivo | Función |
|---|---|
| `dataset.py` | Genera perfiles 1D Code128 B sintéticos y degradados de forma determinista |
| `modelo.py` | Define `Restaurador1D`, la U-Net 1D de 517 009 parámetros |
| `entrenar.py` | Entrena con la base sintética y, opcionalmente, con pares reales |
| `exportar_web.py` | Convierte el checkpoint `.pt` a los archivos JSON y bin que carga el navegador |
| `dataset_publico.py` | Descarga una muestra del dataset público MIT `123metro/barcode-datasets` para contraste |

## Datos

La base sintética se crea con las tablas Code128 B de la app. Para añadir capturas
reales del video de cámara, prepara archivos `.npz` con arreglos `X` (perfiles de
entrada), `Y` (patrón limpio) y, si existe, `F` (número de cuadro). Cada perfil debe
tener 640 muestras o rellenarse con ceros en los extremos. Los archivos locales usados
en la investigación están en `ignored/restauracion_proto/`.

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


## Dataset público de contraste

`dataset_publico.py` descarga una muestra pequeña de `synthetic/v1/eval` del dataset
MIT [123metro/barcode-datasets](https://huggingface.co/datasets/123metro/barcode-datasets),
que incluye texto esperado y puntos de control de Code128 con curvatura y reflejos.
Su README indica no entrenar con `eval`; el script lo usa como referencia externa y no
se versiona. Otras fuentes públicas útiles: `mapo80/barcodes` (CC-BY-SA-4.0),
[BenSouchet/barcode-datasets](https://github.com/BenSouchet/barcode-datasets) y
[ArteLab Medium Barcode 1D](https://artelab.dista.uninsubria.it/downloads/datasets/barcode/medium_barcode_1d/medium_barcode_1d.html).
