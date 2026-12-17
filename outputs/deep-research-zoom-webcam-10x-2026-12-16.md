# Brief: zoom digital hasta 10× con mejora de imagen en webcam

Fecha: 2026-12-16. Pregunta: cómo permitir zoom hasta `10×` en los visores de cámara de
VIE, principalmente en webcams sin zoom nativo, con una mejora de imagen que conserve la
utilidad para escanear sin romper la lectura existente ni agregar dependencias.

## Hallazgos principales

1. **El zoom digital no crea resolución.** Un recorte central de `1/z` ampliado a la vista
   sólo tiene los píxeles que la cámara capturó en esa fracción. Para Code128 hacen falta
   del orden de dos píxeles por módulo; en una webcam de `1200×1600`, a `10×` el recorte
   central mide `120×160` px. Sirve para acercar la vista, para QR o códigos cortos con
   detalle suficiente, pero no para una guía Code128 larga que ocupa una décima parte del
   cuadro. Esto coincide con los límites que describe la literatura de superresolución
   multi-cuadro: recuperar detalle exige registrar varios cuadros con movimiento subpíxel,
   no un simple escalado (Lafenetre et al., 2023; Aouam et al., 2025).
2. **El realce utilizable sin dependencias es acotado.** Los filtros de contraste y
   nitidez (unsharp suave) mejoran la apariencia de bordes borrosos y se pueden aplicar
   en el navegador con CSS/SVG al `<video>` y con un filtro 1D en las filas del lector
   Code128. La literatura de códigos de baja resolución trata el escalado, el contraste y
   la nitidez como candidatos de un pipeline que se detiene al decodificar y mide costo y
   falsos positivos, no como una garantía de lectura (Wang, 2026; Zlobin et al., 2025).
3. **La validación de secuencia importa más que la nitidez visual.** Un realce que solo
   optimiza píxeles puede favorecer coincidencias espurias cuando el recorte es grande y
   la imagen está borrosa. En este trabajo aparecieron guías falsas al recortar `4×`–`6×`
   con el lector previo; se descartaron validando que cada símbolo Code128 mida 11 módulos
   (y la parada 13) con tolerancia `0.30`, además del checksum y la estabilidad temporal.
   La deblurring de códigos también se evalúa por tasa de lectura y falsos positivos (Lou
   et al., 2014; Rioux et al., 2021; Shi et al., 2025).
4. **El zoom nativo debe tener el mismo tope relativo.** Los niveles nativos se generan
   con multiplicadores hasta `10` respecto del nivel base, limitados por `max`, por el
   paso informado por la pista y por `base × 10`. Si la cámara no soporta zoom nativo o
   su máximo es demasiado bajo, se usa el zoom digital hasta `10×`.

## Diseño aplicado en VIE

- **Niveles digitales**: `1×`, `1.5×`, `2×`, `3×`, `4×`, `5×`, `6×`, `7×`, `8×`, `9×` y
  `10×`; el primer nivel no recorta ni aplica filtro.
- **Vista**: al superar el nivel base se marca `data-zoom-mejora="1"` en
  `.camara-contenedor` y el `<video>` recibe
  `filter: contrast(1.08) brightness(1.03)`; el filtro se retira al volver al nivel base y
  al cerrar la cámara. Se descartó un filtro SVG `feConvolveMatrix` por su costo por
  cuadro sobre el video; la nitidez de lectura queda en el realce 1D del lector.
- **Lector de guías**: con zoom digital mayor que `1×`, `realzarFila()` aplica un unsharp
  1D anti-halo sobre la fila en grises antes de binarizar. No reemplaza el umbral
  adaptativo ni la ampliación 4×; convive con ellos. Con zoom digital mayor que `1×`,
  `desvioModulo()` rechaza símbolos con ancho inconsistente y elimina las lecturas falsas
  de `4×`–`6×`; en `1×` y nativo no se aplica para no alterar lecturas existentes.
- **Visores QR (`html5-qrcode`)**: el zoom digital y el filtro amplían y mejoran la vista;
  el decodificador de la librería sigue analizando el cuadro completo. Para `BarcodeDetector`
  en el escáner de guías, el canvas recortado es el que se le entrega.

## Evidencia reproducible

La bitácora `docs/experimentos-zoom.md` registra: banco sintético de filas (sin regresión
de lectura ni falsos positivos), banco en Chromium sobre `guia-1x.jpg` (lecturas
correctas en `1×`–`3×`, falsos positivos `4×`–`6×` antes de `desvioModulo` y cero después,
`10×` sin lectura por límite de resolución) y QA de interfaz en los tres visores a `390` y
`1100` px. Las pruebas automatizadas de `test_escaneo_barras.py` cubren el realce y la
validación geométrica.

## Fuentes consultadas

- Lafenetre, J., Facciolo, G. y Eboli, T. (2023). *Implementing Handheld Burst
  Super-Resolution*. IPOL 13:227–257. https://doi.org/10.5201/ipol.2023.460
  (OpenAlex W4384470560).
- Aouam, A., Aouahchi, H., Laajil, Y. et al. (2025). *Video Super-Resolution Using
  Multi-Frame CNNs: A Lightweight Approach for Real-Time Enhancement*. IEEE CiSt.
  https://doi.org/10.1109/cist65886.2025.11224180
- Wang, L. (2026). *Marginal-Gain Candidate Scheduling for Low-Resolution QR Code Decoding
  Enhancement*. https://doi.org/10.70267/cai.v3n6.297313
- Zlobin, P., Karnaushko, V. A., Ershova, D. M. et al. (2025). *Lightweight neural
  network-based pipeline for barcode image preprocessing*.
  https://doi.org/10.18287/coj1759
- Lou, Y., Esser, P., Zhao, Z. y Xin, J. (2014). *Partially Blind Deblurring of Barcode
  from Out-of-Focus Blur*. SIAM J. Imaging Sciences. https://doi.org/10.1137/130931254
- Rioux, G., Scarvelis, C., Choksi, A., Hoheisel, M. y Maréchal, P. (2021). *Blind
  Deblurring of Barcodes via Kullback–Leibler Divergence*. IEEE TPAMI.
  https://doi.org/10.1109/TPAMI.2019.2927311
- Shi, X. et al. (2025). *Real-Time Multi-Scale Barcode Image Deblurring Based on Edge
  Feature Guidance*. Electronics 14(7):1298. https://doi.org/10.3390/electronics14071298
- MDN Web Docs. *Applying SVG effects to HTML content*.
  https://developer.mozilla.org/en-US/docs/Web/SVG/Guides/Applying_SVG_effects_to_HTML_content
