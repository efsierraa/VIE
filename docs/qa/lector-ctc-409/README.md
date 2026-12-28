# QA del lector directo CTC 1D (issue #409)

Evidencia de la rama directa `LectorCTC` (modelos B2 y D2) en el navegador y en JS puro.
No hay cambios de texto o de interfaz visibles: la casilla **Restauración experimental
con IA** y su aviso no cambian, y la superficie de escaneo es la ya cubierta por la QA de
restauración. Esta pasada verifica inferencia, política de acuerdo y latencia.

## Entorno

- Windows, Chrome headless con `--enable-unsafe-webgpu --enable-gpu
  --ignore-gpu-blocklist` y remote debugging (`--remote-debugging-port=9222`) para
  esperar las promesas de WebGPU; `navigator.gpu` informa GPU disponible.
- Python 3.15.3 + `torch 2.14.0+cu130` para entrenamiento/exportación; Node v24.21.0
  para la ruta JS pura; los tres perfiles reales de
  `tests/fixtures/restauracion/perfiles_principal.f32` (`48751783997`,
  `JTC000272949224`, `JTC000282490061`).
- Modelos exportados: `modelo_lector_ctc_b.{json,bin}` (406 140 parámetros) y
  `modelo_lector_ctc_d.{json,bin}` (409 693 parámetros).

## Medidas

| Ruta | Medida | Valor |
|---|---|---:|
| WebGPU (Chrome headless, CDP) | `prepararGpu()` | `true` |
| WebGPU | primera inferencia de un modelo (incluye compilación de grafo) | 11,9 ms |
| WebGPU | 3 perfiles completos (2 modelos + beam + política) | 164,2 ms (54,7 ms/perfil) |
| WebGPU vs CPU JS | diferencia máxima de log-probabilidad | 6,1e-5 |
| WebGPU | lecturas de los 3 perfiles (`perfiles_principal.f32`) | 3/3 exactas |
| JS puro (Node) | val 264 (2 modelos + beam + política; desde x_raw) | 106,9 s (≈ 405 ms/perfil); 179 exactos, 5 FP |
| JS puro (Node) | test 210 (desde x_raw) | 88,1 s; 119 exactos, 10 FP (Python sobre x_norm: 117/9) |
| JS puro (Node) | nuevos held-out 65 | 27,2 s; 38 exactos, 1 FP |

El JSON de la corrida WebGPU está en `resultados-webgpu.json`; la salida de la corrida
JS pura está en `ignored/inferencia-directa/eval_js_salida.json` (no versionada).
`ms_gpu` mide solo la primera inferencia de un modelo; `ms_tres_perfiles_gpu` incluye
carga de pesos por `fetch` local, dos modelos, beam y política en cada perfil.

## Límites

- La corrida headless no mide la cámara real ni la lectura en video continuo; las
  métricas de lectura y FP vienen del dataset `2026-12-27.15` (E30–E32).
- En un dispositivo sin WebGPU, la ruta JS pura tarda ~0,4 s por perfil en el
  escritorio; el respaldo de workers de CPU de la cadena anterior no se reutilizó en
  esta pasada y queda como optimización pendiente.
- `requestAdapter()` puede tardar en algunos navegadores; `prepararGpu()` corta a los
  3 s y cae a la ruta JS sin bloquear el lector.
