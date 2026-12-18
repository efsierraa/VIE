# QA: semáforo de foco del visor de guías (issue #186)

Comprobación del indicador de foco de tres estados del visor de guías de
`/guarda/paquetes`. Reemplaza el indicador rojo/verde que dependía de una lectura ya
decodificada; el nuevo semáforo se calcula sobre la imagen del marco de guía y puede
ponerse amarillo o verde antes de que el decodificador entregue la guía.

El cambio está en `app/static/js/escaneo_barras.js`, `app/static/js/guarda_paquetes.js`,
`app/templates/guarda_paquetes.html` y `app/static/style.css`. La documentación de
producto está en [`README.md`](../../../README.md),
[`docs/escaneo-barras.md`](../../escaneo-barras.md) y
[`docs/configuracion-camara.md`](../../configuracion-camara.md).

## Problema y decisión

En la QA de webcam anterior el indicador permaneció rojo durante toda la sesión con la
Brio 100: el verde exigía una lectura decodificada con calidad `≥ 0,48` y escena estable.
El guardia no recibía señal de progreso mientras acomodaba la etiqueta.

El semáforo nuevo mide el foco de la imagen del marco:

- **Rojo, «Apunta al código»**: no hay un código reconocible en el marco o la imagen no
  tiene contraste suficiente.
- **Amarillo, «Sostén, acerca o aleja»**: hay barras de código en el marco, pero la nitidez aún
  no alcanza el óptimo.
- **Verde, «Mantén quieto»**: las barras están enfocadas; el guardia sostiene la etiqueta
  mientras se cumplen los `600 ms` de confirmación.

```mermaid
stateDiagram-v2
  [*] --> Rojo
  Rojo --> Verde: 2 vueltas con S >= 2,0 y compuerta
  Rojo --> Amarillo: 2 vueltas con 0,8 <= S < 2,0
  Verde --> Amarillo: 2 vueltas con 0,6 <= S < 1,4
  Verde --> Rojo: compuerta fallida (inmediato) o 2 vueltas con S < 0,6
  Amarillo --> Verde: 2 vueltas con S >= 2,0
  Amarillo --> Rojo: compuerta fallida (inmediato) o 2 vueltas con S < 0,6
```

La métrica vive en `medirFoco()` y `clasificarFoco()` de
`app/static/js/escaneo_barras.js`. Sobre el ROI del marco
(`x: 6 %`, `y: 22 %`, ancho `88 %`, alto `56 %`) normalizado a `640` px de ancho:

- `R`: contraste robusto `P95 - P5` de los píxeles grises.
- `T = max(2,5; 0,03 · R)`: umbral de transición horizontal.
- `F`: percentil 75 de las transiciones de signo por fila con `|gx| > T`.
- `C`: fracción de columnas con una racha vertical de al menos `40` filas del mismo
  signo con `|gx| > 2,5`.
- `G`: gradiente horizontal medio `|gx|` en los píxeles de esas rachas.
- Compuerta: `R ≥ 25` y `C ≥ 0,18`.
- Puntaje: `S = F · G / max(R, 1)`.
- Umbrales: verde `S ≥ 2,0`, amarillo `0,8 ≤ S < 2,0`, rojo `S < 0,8` o compuerta
  fallida. Verde se sostiene con `S ≥ 1,4` y amarillo con `S ≥ 0,6`.

Cada cambio de estado exige dos vueltas consecutivas de `150 ms`, salvo que la compuerta
se cierre (sin código o sin contraste), que devuelve a rojo en la misma vuelta. El estado
no usa la calidad del decodificador ni del restaurador, y no depende de que haya una
lectura exitosa.

## Simulación de la métrica

Datos completos en [`simulacion.json`](simulacion.json). Se evaluó el lector real en Node
sobre las 22 muestras reales de `datasets/escaneo-guias/real/muestras/`, los tres
fotogramas de la QA de webcam y variantes con desenfoque gaussiano y fondo plano.

### Muestras reales de cámara (640×480)

| Estado | Muestras | Ejemplos |
|---|---:|---|
| Verde | 9 de 22 | `cuadro-038-48751783997.png` (`S=4,13`), `v8-cuadro-080-48751783997.png` (`S=4,99`), `v9-cuadro-292-JTC000272949224.png` (`S=2,56`) |
| Amarillo | 2 de 22 | `v10-cuadro-520-JTC000282490061.png` (`S=0,84`), `v8-cuadro-460-JTC000282490061.png` (`S=0,86`) |
| Rojo | 11 de 22 | `cuadro-240-JTC000282490061.png` (compuerta `C=0,08`), `v11-cuadro-500-JTC000282490061.png` (barras pequeñas o inclinadas) |

El verde es alcanzable en las muestras reales donde las barras tienen altura y nitidez
suficientes, sin requerir una lectura previa. Las muestras con código pequeño o
inclinado se quedan en rojo o amarillo de forma conservadora.

### Fotogramas de regresión de webcam

| Archivo | Resolución | `S` canonical 640 | Estado |
|---|---|---:|---|
| `webcam-1080p-media-48751783997.jpg` | 1920×1080 | 51,70 | verde |
| `webcam-720p-cerca-48751783997.jpg` | 1280×720 | 40,61 | verde |
| `webcam-720p-cerca-JTC000282490061.jpg` | 1280×720 | 38,38 | verde |

La normalización a `640` px de ancho mantiene los umbrales estables frente a cámaras de
720p y 1080p; las transiciones se cuentan sobre el ROI ya normalizado (~`563 × 202` px
en 16:9), no sobre la resolución nativa. Los recuentos altos de estos fotogramas
corresponden a códigos con muchas barras nítidas en el cuadro.

### Desenfoque y fondo plano sobre `cuadro-038`

| Variante | `S` | Estado |
|---|---:|---|
| Sin desenfoque | 4,13 | verde |
| Desenfoque σ = 0,8 px | 3,45 | verde |
| Desenfoque σ = 1,5 px | 2,22 | verde |
| Desenfoque σ = 2,5 px | 1,37 | amarillo |
| Desenfoque σ = 4,0 px | 0,63 | rojo (bajo umbral; si venía de amarillo cae a rojo con `S < 0,6` o dos vueltas bajo umbral) |
| Desenfoque σ = 5,0 px | 0,56 | rojo |
| Fondo plano | 0,00 | rojo |

La prueba automática
`test_semaforo_de_foco_clasifica_tres_estados_con_histeresis` verifica además la
secuencia `rojo → verde → rojo → amarillo → rojo` con la caída inmediata al cerrar la
compuerta y sin ninguna lectura del decodificador.

## QA visual en Chromium

- App FastAPI local en `http://127.0.0.1:8146` con base SQLite de QA
  (`ignored/qa-foco-186/vie_qa.db`, no versionada), login real con el conjunto `norte` y
  el usuario `guarda_norte`.
- Navegador: Chromium headless administrado, viewports `390×844` y `1100×900`.
- La cámara se simuló con un `<canvas>` de `640×480` que dibuja la muestra real
  `cuadro-038-48751783997.png` en verde, la misma imagen con `filter: blur(2.5px)` en
  amarillo y un fondo gris en rojo. La pista es un `CanvasCaptureMediaStreamTrack` real
  de Chromium; no se usó una webcam física.
- El lector real `EscaneoBarras`, la plantilla, el CSS y `guarda_paquetes.js` corrieron
  sin cambios. Se esperó el estado en el DOM y `250 ms` para que terminara la transición
  CSS antes de medir y capturar.

Medidas completas en [`resultado-visual.json`](resultado-visual.json). Resumen:

| Estado | Texto | Fondo / texto | Punto y marco | Contraste texto/fondo |
|---|---|---|---|---:|
| Rojo | «Apunta al código» | `#b71c1c` / `#ffffff` | Anillo hueco; marco blanco de 2 px | 6,57:1 |
| Amarillo | «Sostén, acerca o aleja» | `#f9a825` / `#111111` | Cuadrado oscuro; marco ámbar discontinuo de 3 px | 9,58:1 |
| Verde | «Mantén quieto» | `#1b5e20` / `#ffffff` | Punto blanco con pulso; marco verde de 3 px | 7,87:1 |

En ambos viewports la píldora mide entre `130,2` y `166,7` px de ancho y `26,3` px de
alto (`390×844`: `x=58,4`, `y=465,5`; `1100×900`: `x=406,4`, `y=280,9`). No se solapa
con el botón ✕ ni con la píldora de zoom en ninguno de los tres estados.

Capturas de la app real:

| Archivo | Estado |
|---|---|
| [`rojo-390.png`](rojo-390.png) | Móvil, cámara abierta sin código, «Apunta al código» |
| [`amarillo-390.png`](amarillo-390.png) | Móvil, código desenfocado, «Sostén, acerca o aleja» y marco discontinuo |
| [`verde-390.png`](verde-390.png) | Móvil, código enfocado, «Mantén quieto» y marco verde |
| [`rojo-1100.png`](rojo-1100.png) | Escritorio, cámara abierta sin código |
| [`amarillo-1100.png`](amarillo-1100.png) | Escritorio, código desenfocado |
| [`verde-1100.png`](verde-1100.png) | Escritorio, código enfocado |

La ayuda bajo el visor explica los tres estados y qué hacer si el semáforo se queda en
amarillo; en móvil reserva la franja derecha del botón flotante para que no tape el
texto. El indicador conserva `role="status"` y `aria-live="polite"`, y el pulso se
desactiva con `prefers-reduced-motion: reduce`.

## Pruebas automáticas

```powershell
python -m pytest tests/test_escaneo_barras.py tests/test_restauracion_barras.py tests/test_codigos_generados.py tests/test_configuracion_camara.py tests/test_sintaxis_js.py -q
```

Cubren la espera de `600 ms`, los tres estados con histéresis de dos vueltas, la
independencia de la lectura previa, el desenfoque creciente, el fondo plano, el verde en
fotogramas de webcam, la sintaxis de todos los JS y las pruebas existentes de restauración
y códigos generados.
