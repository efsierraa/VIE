# QA de aceleración de la restauración (issue #374)

Evidencia de la pasada E26: inferencia WebGPU, workers de CPU y respaldo síncrono del
restaurador 1D. No hay cambios de interfaz; la prueba se hizo con una página local que
carga `escaneo_barras.js` y `restauracion_barras.js` y sirve los modelos y fixtures del
repositorio.

## Entorno

- Windows, Chrome headless con `--enable-unsafe-webgpu --enable-gpu --ignore-gpu-blocklist`.
- CPU: Intel Core Ultra 9 275HX (24 hilos).
- GPU: NVIDIA GeForce RTX 5070 Ti Laptop (WebGPU reporta `vendor: nvidia`,
  `architecture: blackwell`).
- Modelo `modelo_restauracion_v22` (918 465 parámetros), 4 perfiles de 640 muestras
  (`perfiles_principal.f32` y `perfil_v3.f32`).
- Ruta de workers forzada con `navigator.gpu` oculto para medir el respaldo de CPU.

## Medidas

Medianas de las corridas registradas en los JSON; el detalle de cada muestra está en
`resultado.lote_restaurar.ms`, `resultado.individual_restaurar.ms` y
`resultado.total_por_cuadro.ms`.

| Ruta | Backend | Restaurar 1 | Restaurar 4 | Decodificar 4 | Cuadro completo | Diferencia máxima vs JS |
|---|---|---:|---:|---:|---:|---:|
| `resultados-webgpu.json` | `webgpu` + 4 workers de CPU | 4,5 ms | 14,5 ms | 69 ms | 81 ms | `1,31e-6` |
| `resultados-workers.json` | 4 workers de CPU | 225 ms | 243 ms | 72 ms | 332 ms | `0` |
| Referencia síncrona | JS en el hilo principal | 180 ms | 756 ms | 191 ms | ~947 ms | — |

En ambos JSON `ok` es `true`, no hay errores ni advertencias de consola, los tres perfiles
con texto esperado se leen correctamente y los tres modelos sintéticos (U-Net con dos
canales de entrada y dilatación, TCN de un canal y TCN con residuos) coinciden con la
función síncrona. El cuarto perfil (`perfil_v3`) se compara solo contra la función
síncrona porque su lectura blanda con v22 coincide con la de la ruta síncrona.

## Límites

- Las medidas son de un escritorio con GPU dedicada, no de un celular. En un dispositivo
  sin WebGPU la ruta es la de workers; si tampoco hay workers, la síncrona.
- El worker individual no acelera un solo perfil: su ganancia está en repartir las cuatro
  bandas del cuadro y en no bloquear el hilo principal.
- La prueba de paridad compara el arreglo restaurado y el texto decodificado; no mide
  calidad de lectura en video continuo.
