# QA: indicador verde estable con calidad de lectura (issue #172)

Comprobación del indicador rojo/verde del visor de guías de `/guarda/paquetes`
cuando el verde depende de la calidad del lector y del restaurador 1D, no solo de
que exista un candidato. El cambio está en `app/static/js/escaneo_barras.js` y
`app/static/js/guarda_paquetes.js`; la documentación de producto está en
[`docs/escaneo-barras.md`](../../escaneo-barras.md) y
[`docs/restauracion-barras.md`](../../restauracion-barras.md).

## Qué cambia el indicador

```mermaid
flowchart LR
  C[Candidato] --> Q[Calidad del mismo lector: costo Code128 o residuo mínimo del restaurador]
  Q -->|calidad >= 0,48 y escena estable| V[Verde: Mantén quieto]
  V -->|calidad >= 0,25 y escena quieta| V
  V -->|450 ms sin lectura confiable o 300 ms de movimiento| R[Rojo: Apunta al código]
  Q -->|calidad menor| R
```

- El lector Code128 usa `calidadCode128(costo, simbolos)`:
  `1 - (costo / (simbolos + 1)) / 0.025`, entre `0` y `1`.
- El restaurador usa `calidadResiduo(resid)`: el umbral fuerte `0,048` vale `0,5`
  y el aceptable `0,075` vale `0`.
- El verde entra con `calidad >= 0,48` y escena estable, se sostiene con
  `calidad >= 0,25` y tolera `450 ms` sin una lectura nueva. Si la escena se mueve
  más de `300 ms`, vuelve a rojo.
- Cuando un intento de restauración rota el lote de bandas y no incluye la del
  código, el candidato reciente sostiene el verde con su última calidad durante
  ese intento fallido. Dos intentos seguidos sin la banda lo sueltan.

## Qué fue real y qué fue simulado

**Real:**

- Aplicación FastAPI del árbol de trabajo con `VIE_DATABASE_URL` apuntando a una
  copia de la base QA `vie_qa.db`; login real con conjunto `norte` y usuario
  `guarda_norte`.
- HTML, CSS y JavaScript de producción, incluidos `escaneo_barras.js`,
  `restauracion_barras.js`, los pesos de los modelos y `guarda_paquetes.js`.
- Sesión de **HeadlessChrome** por CDP en viewport `390×844`, con capturas PNG
  1:1 del viewport y vigilancia de excepciones y errores de consola.
- Tras leer la guía `48751783997`, clic real en **Entregar paquete**: la página
  consultó `/api/packages/scan` contra la base copia y mostró el paquete
  `Z55BPG` (`Ana Rodriguez`, `Caja UI audit`, botón **Marcar entregado**). La copia
  de prueba tenía la guía asignada al paquete 1 para esa consulta.

**Simulado:**

- La cámara se reemplazó por un `<canvas>` de `640×480` con los fotogramas reales
  de `ignored/qa167/v10_frame40.png` y `v10_frame515.png`, expuesto con
  `canvas.captureStream(15)`. La pista devolvía `getCapabilities() = {}` (sin zoom
  nativo). No se usó una webcam física.
- La secuencia de 150 ms por vuelta se simuló en Node sobre cuatro fotogramas
  reales con el lector y el modelo de restauración reales; los tiempos de esa
  simulación son de reloj simulado y no representan la duración de la inferencia
  en el navegador.

## Recorrido real en Chromium

Datos completos en [`resultado.json`](resultado.json).

| Caso | Guía leída | Tiempo hasta leer | Verde visible | Transiciones del indicador |
|---|---|---:|---:|---|
| `v10_frame40.png` | `48751783997` | 2,152 s | 342,5 ms | inactivo → rojo (0,045 s) → verde (1,148 s) → oculto al leer |
| `v10_frame515.png` | `JTC000282490061` | 3,327 s | 1522,7 ms | inactivo → rojo (0,044 s) → verde (1,101 s) → oculto al leer |

En ambos casos el verde fue un solo tramo continuo: no hubo transición a rojo
entre el primer verde y la lectura. El segundo caso es el que antes parpadeaba
mientras la inferencia del modelo tardaba más que el intervalo entre intentos.
Errores de consola y excepciones: `0`.

`db_consulta` en `resultado.json` es el texto visible de la caja de entrega después
de consultar `/api/packages/scan`; vale `null` en el caso donde no se consultó.

Capturas reales del viewport:

| Archivo | Estado |
|---|---|
| [`rojo-frame40-390.png`](rojo-frame40-390.png) | Cámara abierta, «Apunta al código» |
| [`verde-frame40-390.png`](verde-frame40-390.png) | «Mantén quieto», píldora y marco verdes |
| [`rojo-frame515-390.png`](rojo-frame515-390.png) | Búsqueda antes de la lectura |
| [`verde-frame515-390.png`](verde-frame515-390.png) | Verde sostenido durante la confirmación |

## Simulación de la secuencia de 150 ms

Datos completos en [`simulacion.json`](simulacion.json). El detector no tenía
`BarcodeDetector`; el lector usó Code128 propio y el restaurador 1D real.

| Fotograma | Guía entregada | Calidad inicial | Verde simulado |
|---|---|---:|---:|
| `v10_frame40.png` | `48751783997` | 1,000 | 750 ms |
| `v10_frame300.png` | `JTC000272949224` | 0,718 | 750 ms |
| `v10_frame515.png` | `JTC000282490061` | 1,000 | 750 ms |
| `v8_frame280.png` | `JTC000272949224` | 1,000 | 300 ms |

La prueba automatizada de histéresis muestra además que un residuo de `0,06`
no enciende el verde y que, tras entrar con `0,04`, un residuo `0,08` deja caer el
verde sin entregar el texto.

## Pruebas automáticas

```powershell
.venv\Scripts\python -m pytest tests/test_escaneo_barras.py tests/test_restauracion_barras.py tests/test_sintaxis_js.py tests/test_paquetes.py tests/test_configuracion_camara.py tests/test_codigos_generados.py -q
```

Las pruebas de `test_escaneo_barras.py` cubren los umbrales de calidad, la
histéresis con movimiento, la calidad del modelo de restauración con residuos
fuertes y flojos, y los fotogramas sintéticos de la webcam. Las pruebas con base
de datos de `test_paquetes.py` cubren el registro y la consulta de paquetes por
guía.
