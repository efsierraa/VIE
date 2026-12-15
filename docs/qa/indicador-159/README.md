# QA: indicador verde de la cámara de guías (issue #158)

Comprobación del indicador rojo/verde del visor de guías de `/guarda/paquetes`
(PR #159). El material de prueba usa la guía `JTC000282490061`, la misma de
[`docs/qa/escaneo-barras-157/`](../escaneo-barras-157/).

## Problema observado

En la grabación de pantalla del móvil (576×1280, 26,34 fps), el indicador pasó a verde
durante **152 ms** (4 fotogramas, entre 8,85 s y 9,00 s) cuando el lector encontró el
primer candidato y volvió a rojo al no confirmarlo en la vuelta siguiente. La aceptación
final, a los 19,36 s, cerró la cámara de inmediato con **0 ms** de verde porque el
candidato se confirmó por dos filas en un mismo cuadro. El estado verde era demasiado
breve para indicar al guarda que sostuviera la etiqueta quieta.

La simulación de detección y la simulación visual se ejecutaron en dos workers
independientes con el material de `ignored/indicador-sim/`: la etiqueta
`JTC000282490061` (1200×1600), la captura móvil (575×1280) y el video de 23,8 s. Los
informes y scripts de los workers quedaron en `ignored/indicador-sim/` y no se versionan.

## Cambios comprobados

- El lector propio mantiene el candidato durante **600 ms** (`ESTABILIDAD_CANDIDATO_MS`)
  antes de entregar la guía. La confirmación por dos filas en el mismo cuadro también
  pasa por esa espera; un candidato perdido devuelve el indicador a rojo.
- El indicador verde usa una píldora sólida `#1b5e20` con texto blanco y peso 600, punto
  blanco de 0,8 rem con anillo expansivo y marco del visor verde `#43a047` de 3 px. El
  estado rojo usa `#b71c1c`. El texto cambia entre «Apunta al código» y «Mantén quieto»,
  así que el estado no depende solo del color.
- El pulso se desactiva con `prefers-reduced-motion: reduce`. Al detener la cámara o
  cerrar el escáner, el indicador se oculta y el marco vuelve a blanco.
- `.camara-contenedor` queda limitado a 340 px y centrado, igual que `.camara-vista`,
  para que el botón ✕ quede sobre el video en pantallas anchas.

## Medidas de la simulación visual

Chromium 159 headless, 390×844 y 610×844 CSS px, sobre la captura móvil real.

| Estado | Tamaño (CSS px) | Contraste texto/fondo | Marco |
|---|---:|---:|---|
| Verde «Mantén quieto» | 130,2 × 26,3 | 7,87:1 (`#fff` sobre `#1b5e20`) | Verde `#43a047` de 3 px con halo |
| Rojo «Apunta al código» | 144,0 × 26,3 | 6,57:1 (`#fff` sobre `#b71c1c`) | Blanco de 2 px |

El indicador queda a 6 px del borde izquierdo y superior del marco de lectura, sin
solaparse con ✕ ni con la píldora de zoom (0 px² de intersección en ambos anchos), y no
tapa el código de barras.

## Recorrido de la cámara simulada

En Chromium, con el lector real `EscaneoBarras` y un `<canvas>` que dibuja la captura
móvil de la guía `JTC000282490061` como cámara:

| Instante | Estado | Evidencia |
|---:|---|---|
| 42 ms | Rojo | «Apunta al código» visible |
| 212 ms | Verde | «Mantén quieto», píldora verde y marco verde |
| 802 ms | Oculto | Cámara cerrada; `JTC000282490061` en el campo y acciones visibles |

El verde permaneció visible **590 ms** con la espera configurada de 600 ms. La captura
de pantalla de 390 px y la de 610 px muestran los estados rojo y verde; las cuatro se
tomaron con el motor real sobre la foto de la etiqueta `JTC000282490061`.

| Archivo | Estado |
|---|---|
| `rojo-390.png` | 390×844, cámara abierta, «Apunta al código» |
| `verde-390.png` | 390×844, cámara abierta, «Mantén quieto» y marco verde |
| `rojo-610.png` | 610×844, cámara abierta, «Apunta al código» |
| `verde-610.png` | 610×844, cámara abierta, «Mantén quieto» y marco verde |

## Pruebas automáticas

- `pytest tests/test_escaneo_barras.py tests/test_sintaxis_js.py -q`: 6 passed.
- `node --check` sobre `escaneo_barras.js` y `guarda_paquetes.js`: sin errores.
- Las pruebas de Node cubren la espera de 600 ms, la confirmación directa por dos filas,
  la pérdida del candidato y la decodificación de las capturas de `JTC000282490061`.
