# Receta del restaurador Code128

Estos archivos reproducen el modelo que usa el navegador en
[`docs/restauracion-barras.md`](../../docs/restauracion-barras.md).

| Archivo | Función |
|---|---|
| `dataset.py` | Genera perfiles 1D Code128 B sintéticos y degradados de forma determinista |
| `modelo.py` | Define `Restaurador1D`, la U-Net 1D de 517 009 parámetros |
| `entrenar.py` | Entrena con la base sintética y, opcionalmente, con pares reales |
| `exportar_web.py` | Convierte el checkpoint `.pt` a los archivos JSON y bin que carga el navegador |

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
