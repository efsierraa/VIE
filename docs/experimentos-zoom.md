# Bitácora de experimentos: zoom de cámara hasta 10× y realce de imagen

Esta bitácora registra lo que se probó para ampliar el zoom de cámara de VIE hasta `10×`
y aplicar un realce al acercar. Sirve para distinguir una mejora medida de una suposición:
una lectura que dejó de funcionar o un falso positivo que apareció se conserva aquí aunque
el cambio final no lo use.

Base de partida: `main` en `7ee46c4` (zoom digital hasta `3×`, sin realce). Cambio:
rama `efsierraa/zoom-webcam-10x`. El comportamiento vigente está en
[docs/zoom-camara.md](zoom-camara.md) y [docs/escaneo-barras.md](escaneo-barras.md).

## Regla de mantenimiento

1. Cada intento se anota en el mismo commit que cambia código, pruebas o documentación.
2. Cada entrada incluye fecha, hipótesis, adaptación, métricas, resultado y decisión
   (`keep`, `descartado` o `bloqueado`).
3. Los experimentos se repiten con los mismos cuadros de prueba antes de dar por buena una
   mejora; una regresión en `1×`, `1.5×`, `2×` o `3×` descarta el cambio.

## E1. Revisión de literatura (2026-12-16)

Pregunta: ¿cómo acercar hasta `10×` una imagen de webcam sin degradar la lectura de
códigos y qué realce es razonable en el navegador sin dependencias ni envío de cuadros?

Hallazgos que guiaron el diseño:

- En **webcams y cámaras sin zoom nativo**, el zoom digital amplía píxeles ya capturados.
  El límite de información lo pone la resolución del recorte: si un Code128 tiene menos de
  ~2 píxeles por módulo en el cuadro original, el remuestreo no puede reconstruir las
  barras. La superresolución multi-cuadro (burst) sí puede recuperar detalle cuando hay
  movimiento subpíxel entre cuadros, pero no es un filtro instantáneo de un solo cuadro
  (Lafenetre, Facciolo y Eboli, 2023, DOI 10.5201/ipol.2023.460; Aouam et al., 2025,
  DOI 10.1109/cist65886.2025.11224180).
- La literatura de lectura de códigos de baja resolución combina **escalado, contraste y
  nitidez** como candidatos sucesivos y se detiene en el primero que decodifica; conviene
  no aplicar todos los filtros a ciegas porque el costo y las lecturas espurias crecen
  (Wang, 2026, DOI 10.70267/cai.v3n6.297313). El pipeline de preprocesamiento de códigos
  también separa normalización de iluminación y restauración de bordes (Zlobin et al.,
  2025, DOI 10.18287/coj1759).
- La restauración de códigos se evalúa por **tasa de lectura y falsos positivos**, no solo
  por nitidez visual; el desenfoque fuerte requiere deconvolución o modelos guiados por
  bordes y validación de secuencia (Lou et al., 2014, DOI 10.1137/130931254; Rioux et al.,
  2021, DOI 10.1109/TPAMI.2019.2927311; Shi et al., 2025,
  DOI 10.3390/electronics14071298).
- En el navegador, el realce visible puede apoyarse en filtros CSS/SVG sobre el `<video>`
  sin subir cuadros ni agregar librerías; el filtro no altera los píxeles que recibe el
  decodificador, por lo que el lector necesita su propio realce si se quiere mejorar la
  lectura.

Decisión: aplicar un realce **visible** económico en la vista (contraste y brillo) y un
realce **1D anti-halo** en las filas del lector de guías cuando hay zoom digital; no
prometer recuperación de resolución perdida con un solo cuadro. El brief con las fuentes
está en `outputs/deep-research-zoom-webcam-10x-2026-12-16.md`.

## E2. Banco sintético de filas (2026-12-16)

- **Hipótesis**: un unsharp 1D suave con límite local mejora filas borrosas de Code128
  sin crear halos que rompan la binarización adaptativa.
- **Adaptación**: `realzarFila()` en `app/static/js/escaneo_barras.js`; fuerza `0.35`,
  vecinos izquierda/centro/derecha, salida dentro del mínimo y máximo de los tres.
- **Banco local**: `ignored/exp/synth_bench.js` (no versionado), 60 filas sintéticas por
  ancho de módulo (`2.0`, `2.5`, `3.0`, `4.0`, `6.0` px), con desenfoque gaussiano de
  `0.3`, `0.5` y `0.8` módulos, contraste `0.5` y `0.8`, ruido `0` y `6`, cinco
  repeticiones; configuraciones del lector para `1.5×`/`2×`.
- **Resultado**:

| Módulo (px) | Filas base con lectura correcta | Filas con realce | Lecturas incorrectas base / realce |
|---|---|---|---|
| 2.0 | 21/60 | 21/60 | 0 / 0 |
| 2.5 | 13/60 | 13/60 | 0 / 0 |
| 3.0 | 15/60 | 15/60 | 0 / 0 |
| 4.0 | 10/60 | 10/60 | 0 / 0 |
| 6.0 | 0/60 | 0/60 | 0 / 0 |

- **Decisión**: `keep` del realce suave. No aumenta ni disminuye la tasa de lectura en
  este banco, pero mueve los bordes borrosos sin halos; la tasa depende del desenfoque y
  la fase del muestreo, no solo del ancho del módulo. El banco también confirma que el
  realce no rescata filas por debajo del límite de muestreo.

## E3. Lecturas en Chromium con la guía JTC000282490061 (2026-12-16)

- **Hipótesis**: al exponer niveles `4×` a `10×` aparecen lecturas espurias al alejar la
  etiqueta y acercar el recorte central; hay que medir si el realce las evita o si falta
  una validación geométrica.
- **Montaje**: página local `ignored/exp/bench_reader.html` cargada en HeadlessChrome con
  el lector real `crearLector()`; cámara simulada con `canvas.captureStream()` y la guía
  `guia-1x.jpg` (`1200×1600`). Para cada zoom se escaló la foto alrededor del centro de la
  guía (536,5; 803) con `escala = 0.75 × 3 / zoom × k`, con `k = 0.75, 0.85, 1.0 y 1.15`,
  de modo que el código ocupa una fracción parecida del recorte.
- **Medidas antes de la validación geométrica** (lector con realce activo):
  - `1×`, `1.5×` y `2×` con la foto completa: `JTC000282490061` en 5 llamadas.
  - `3×` con escala `0.75`: `JTC000282490061`; `2×` con escala `0.9`:
    `JTC000282490061`.
  - `4×` escala `0.4219`: falso positivo `6952820332317319` (2 votos, costo `0.0866`).
  - `5×` escala `0.45`: falso positivo `283024275401343719` (1 voto, costo `0.0979`).
  - `6×` escala `0.375`: falso positivo `427235220520192100240906064708`.
  - `10×` en todas las escalas probadas (`0.1688` a `0.2587`): sin lectura. El código
    queda por debajo de ~1 píxel por módulo en la fuente después de reducirlo; ningún
    filtro de un cuadro puede reconstruir ese detalle.
- **Validación añadida**: `desvioModulo()` exige que cada símbolo Code128 mida `11`
  módulos y la parada `13` con desviación máxima `0.30` respecto del módulo estimado al
  inicio. Las lecturas verdaderas de la tabla tienen desviación `0.09`–`0.13`; los falsos
  positivos de `4×`, `5×` y `6×` tenían `0.51` o más.
- **Medidas después**:
  - Mismos casos `1×`, `1.5×`, `2×`, `3×` centrada `0.75` y `2×` centrada `0.9`:
    lectura correcta de `JTC000282490061`. La validación de geometría se aplica solo con
    zoom digital mayor que `1×`, de modo que `1×` y nativo conservan su camino histórico.
  - `4×`, `5×` y `6×` con las escalas que antes daban falso positivo: sin lectura,
    motivo `sin-lectura`.
  - `10×`: sin lectura y sin falsos positivos.
- **Decisión**: `keep` de `desvioModulo()` con umbral `0.30` y del realce 1D. El límite
  de lectura a `10×` se documenta como límite de resolución de la cámara, no como fallo
  del lector.

## E4. QA funcional en Chromium (2026-12-16)

- **Hipótesis**: la píldora, el estado `data-*`, el realce CSS y la limpieza funcionan en
  los tres visores hasta `10×` en móvil (`390×844`) y escritorio (`1100×900`).
- **Montaje**: app local en `127.0.0.1:8131` con copia de `vie_qa.db`; cámara simulada
  con `canvas.captureStream()` (sin zoom nativo) y la guía `guia-1x.jpg`; recorrido
  `ignored/qa-zoom10/run_qa.py`.
- **Resultado**:
  - `#reader-guia`, `#reader-pkg` y `#reader` abren con niveles
    `[1, 1.5, 2, 3, 4, 5, 6, 7, 8, 9, 10]` y etiqueta `1×`.
  - En `#reader-guia`, diez clics en `+` recorren `1.5×` a `10×`; en `10×`, `+` queda
    deshabilitado, `−` habilitado, `transform: matrix(10, 0, 0, 10, 0, 0)`,
    `data-zoom-nivel="10"`, `--zoom-digital: 10` y el filtro calculado es
    `contrast(1.08) brightness(1.03)`.
  - `−` baja a `9×`; doble clic en el video vuelve a `1×`, elimina
    `data-zoom-mejora` y deja `filter: none`.
  - Al cerrar con `✕` la píldora se oculta y se limpian `data-zoom-modo`,
    `data-zoom-nivel`, `data-zoom-mejora` y `--zoom-digital`.
  - En `#reader-pkg` y `#reader`, diez clics llegan a `10×` con el mismo filtro y
    `overflow: hidden` en el visor.
  - Sin errores de consola ni excepciones en el recorrido.
- **Capturas**: `docs/qa/zoom-webcam-10x/guia-1x-390.png`, `guia-10x-390.png`,
  `guia-10x-1100.png`, `pkg-10x-390.png`, `guarda-10x-390.png`.
- **Decisión**: `keep`; el detalle está en
  [docs/qa/zoom-webcam-10x/README.md](qa/zoom-webcam-10x/README.md).

## E5. Ajustes tras revisión de OpenCodeReview (2026-12-17)

- **Cambios**: la validación `desvioModulo()` se activa solo con zoom digital mayor que
  `1×` para no tocar lecturas nativas; la opción del lector pasó a llamarse `realceFilas`;
  se validan longitudes, fuerzas y entradas de las utilidades públicas; los niveles
  nativos derivan del tope único y conservan `max` como respaldo cuando el `step` no deja
  un nivel alineado (salvo cuando el tope es `base × 10`); se retiró el filtro SVG
  `feConvolveMatrix` del `<video>` por costo/dom y la vista usa `contrast(1.08)
  brightness(1.03)`; la nitidez de lectura queda en `realzarFila()`.
- **Verificación**: `pytest -q` 391 passed; banco Chromium: lecturas correctas en `1×`,
  `2×`, `3×` centrada `0.75`, y sin lectura ni falsos positivos en `4×`, `5×` y `10×`;
  QA de los tres visores repetida con 0 errores de consola.
- **Decisión**: `keep`; el cambio visible es menor y el lector conserva la mejora 1D.

## Límites actuales y siguientes ideas

- `10×` es útil para acercar la vista y para QR o códigos cortos cuando la cámara entrega
  detalle suficiente. En una webcam de `1200×1600`, una guía Code128 larga que ocupa la
  décima parte del cuadro no tiene módulos resolubles; el usuario debe bajar el zoom o
  acercar la etiqueta.
- Pendiente evaluar en hardware real: latencia del realce de vista y del lector con
  `getUserMedia` de enfoque continuo y lecturas de QR en `html5-qrcode` a `10×` (en esos
  dos visores el zoom digital solo cambia la vista; la librería sigue leyendo el cuadro
  completo).
- Ideas para una siguiente iteración: promediar varios cuadros estables (burst) con
  alineación subpíxel antes de realzar, incorporar detección de código con datos de foco y
  medir falsos positivos en videos reales; el límite de Nyquist no se supera con un solo
  fotograma.

## Referencias

- Lafenetre, J., Facciolo, G. y Eboli, T. (2023). *Implementing Handheld Burst
  Super-Resolution*. Image Processing On Line, 13, 227–257.
  https://doi.org/10.5201/ipol.2023.460 (OpenAlex W4384470560).
- Wang, L. (2026). *Marginal-Gain Candidate Scheduling for Low-Resolution QR Code Decoding
  Enhancement*. DOI https://doi.org/10.70267/cai.v3n6.297313.
- Zlobin, P. et al. (2025). *Lightweight neural network-based pipeline for barcode image
  preprocessing*. DOI https://doi.org/10.18287/coj1759.
- Aouam, A. et al. (2025). *Video Super-Resolution Using Multi-Frame CNNs: A Lightweight
  Approach for Real-Time Enhancement*. IEEE CiSt. DOI
  https://doi.org/10.1109/cist65886.2025.11224180.
- Lou, Y., Esser, P., Zhao, Z. y Xin, J. (2014). *Partially Blind Deblurring of Barcode
  from Out-of-Focus Blur*. SIAM Journal on Imaging Sciences. DOI
  https://doi.org/10.1137/130931254.
- Rioux, G. et al. (2021). *Blind Deblurring of Barcodes via Kullback–Leibler Divergence*.
  IEEE TPAMI. DOI https://doi.org/10.1109/TPAMI.2019.2927311.
- Shi, X. et al. (2025). *Real-Time Multi-Scale Barcode Image Deblurring Based on Edge
  Feature Guidance*. Electronics, 14(7), 1298. DOI
  https://doi.org/10.3390/electronics14071298.
