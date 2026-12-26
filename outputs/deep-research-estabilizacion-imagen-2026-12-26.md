# Brief: estabilización de imagen para el lector de cámara de VIE

Fecha: 2026-12-26. Pregunta: qué modo de estabilización conviene añadir al lector
de imágenes de VIE cuando la imagen se mueve por el pulso de quien sostiene la
cámara, qué evidencia hay en la literatura y qué método debe implementarse en el
navegador sin dependencias externas.

## Contexto

VIE lee códigos Code128 y QR desde la cámara. Los tres visores de `/guarda` y
`/guarda/paquetes` comparten `EscaneoBarras`; el lector intenta una lectura cada
`150 ms` sobre el cuadro actual, con un promedio temporal que solo se aplica
cuando la escena está quieta. Cuando la mano tiembla, el promedio no se activa y
el cuadro capturado puede estar movido: el temblor fisiológico normal tiene un
componente de `8–12 Hz` (Elble y Randall, 1976) y la sacudida de la cámara por
pulso se modela con componentes de baja frecuencia (`1–15 Hz`), amplitudes y
fases variables (Gavant et al., 2011). Cada cuadro de una ráfaga puede tener
un desenfoque de movimiento distinto, aunque la escena sea la misma.

La pregunta no es cómo dejar el visor estéticamente quieto, sino qué método
aumenta la lectura exacta y reduce los falsos positivos cuando hay movimiento.
El lector actual ya tiene un respaldo de restauración 1D con IA (v22, apagado
por defecto); este brief evalúa estabilización temporal antes de decodificar.

## Hallazgos principales

1. **La cámara del navegador no ofrece un interruptor estándar de OIS/EIS.**
   Las especificaciones de *Media Capture and Streams* e *Image Capture* no
   definen una restricción `imageStabilization`; sí definen `exposureMode`,
   `exposureTime` e `iso` como capacidades opcionales de la pista, con soporte
   variable por dispositivo y navegador. La estabilización óptica o electrónica
   nativa queda del lado del sistema operativo o del controlador de cámara, no
   del JavaScript de VIE. Un modo de estabilización propio tiene que procesar
   cuadros en el navegador (W3C Image Capture; MDN `MediaTrackConstraints`).

2. **La teoría y los productos móviles usan ráfagas alineadas y fusionadas.**
   La fotografía de ráfaga en móviles captura varias exposiciones, las alinea y
   las combina para reducir ruido y desenfoque (Hasinoff et al., 2016; Liba et
   al., 2019). Wronski et al. (2019) aprovechan el temblor natural de la mano
   para obtener desplazamientos subpíxel entre cuadros, alinean y fusionan la
   ráfaga y reportan ~`100 ms` por cuadro RAW de 12 megapíxeles en móviles;
   Lafenetre et al. (2023) documentan el mismo principio de superresolución
   multi-cuadro. La condición es que los cuadros aporten muestras diferentes y
   que el registro sea fiable.

3. **El promedio sin alinear y la fusión en frecuencia no curan el movimiento.**
   Delbracio y Sapiro (2015) proponen la acumulación de ráfaga de Fourier
   (FBA), un promedio ponderado por magnitud en frecuencia que explota que cada
   cuadro tiene un desenfoque distinto y evita estimar el núcleo de
   desenfoque. Zhang y Carin (2014) comparan seleccionar la mejor foto de una
   ráfaga frente a la alineación y desenfoque conjunta: la selección por sí
   sola no usa toda la información, pero la fusión solo ayuda si la
   alineación/deconvolución es estable. En el banco de VIE, promediar sin
   alinear pierde información cuando hay movimiento y FBA 1D sobre perfiles de
   fila queda muy por debajo de la selección del mejor cuadro; la fase del
   desplazamiento entre cuadros no queda compensada por la ponderación.

4. **En códigos de barras, la métrica que decide es la lectura, no la nitidez
   visual.** El vídeo con cuadros borrosos se ha tratado como filtrado
   secuencial sobre la secuencia (Kim, 2014); los escáneres QR vestibles
   aplican eliminación de desenfoque guiada por el movimiento conocido del
   sensor (Sörös, 2015); los trabajos recientes de códigos usan desenfoque
   guiado por bordes o por parámetros de movimiento y evalúan tasa de
   decodificación y falsos positivos (Li et al., 2026; Shi et al., 2025; Zeng
   et al., 2026). La restauración 1D de VIE (v22) actúa sobre un perfil ya
   extraído y sigue siendo un respaldo independiente.

5. **El registro de cuadros tiene tres familias prácticas en el navegador.**
   La correlación de fase estima traslaciones globales con precisión subpíxel
   (Foroosh et al., 2002); la maximización del coeficiente de correlación
   mejorado (ECC) o los métodos de gradiente tipo Lucas–Kanade ajustan
   parámetros con exactitud subpíxel (Evangelidis y Psarakis, 2008); la
   búsqueda por bloques con SAD es simple y barata para traslaciones pequeñas.
   La estabilización de vídeo por trayectorias suavizadas (Matsushita et al.,
   2006) o por giróscopo (Karpenko et al., 2011; Park y Levoy, 2014) reduce el
   temblor visible o aprovecha el sensor inercial, pero no elimina el
   desenfoque dentro de una exposición ni está disponible como sensor en la
   webcam de escritorio.

6. **La evaluación debe medir lectura exacta e inducir falsos positivos.** En
   el banco propio (abajo) una lectura válida podía ser incorrecta por un
   patrón que el azar o el desenfoque hicieron pasar el checksum; por eso se
   exige consenso de dos filas y se cuenta como falso positivo cualquier
   Code128 válido con texto distinto al esperado. El costo por intento también
   importa: la cámara web debe seguir respondiendo en el hilo principal.

## Comparación de candidatos en VIE

Banco reproducible: `scripts/restauracion/bench_estabilizacion.js` (semilla
fija, 36 configuraciones × 21 evaluaciones = 756 ráfagas). Cada ráfaga tiene 3
cuadros consecutivos a 30 fps (66 ms) de una guía Code128 sintética sobre fondo
liso o texturado, con módulo de `1,6`, `2,0` o `2,4 px`, amplitud de temblor de
`2`, `4` o `6 px`, exposición de `8` o `24 ms`, ruido gaussiano σ=4 y consenso de
≥2 filas de 5. La gráfica está en
`docs/evidencia/estabilizacion-imagen-2026-12-26.png`.

| Candidato | Método | Lectura exacta | Tasa | FP | Fallos | Costo por ráfaga* |
|---|---|---:|---:|---:|---:|---:|
| `alineado_selector` | Alinea y elige la fusión solo si supera en ≥2 % la nitidez del mejor cuadro | 576/756 | 76,2 % | 18 | 162 | ~16,4 ms |
| `nitido` | Selecciona el cuadro más nítido de la ráfaga | 574/756 | 75,9 % | 18 | 164 | ~0,2 ms |
| `alineado_subpixel` | Bloques + gradiente (subpíxel) y promedio ponderado | 532/756 | 70,4 % | 18 | 206 | ~19,0 ms |
| `alineado_top2` | Alinea y promedia los dos cuadros más nítidos | 527/756 | 69,7 % | 14 | 215 | ~14,7 ms |
| `alineado_ponderado` | Alinea por bloques/gradiente y pondera por nitidez | 500/756 | 66,1 % | 14 | 242 | ~16,3 ms |
| `alineado_medio` | Alinea por bloques/gradiente y promedia igual | 468/756 | 61,9 % | 12 | 276 | ~15,9 ms |
| `crudo` | Un solo cuadro (línea base actual) | 410/756 | 54,2 % | 14 | 332 | 0 ms |
| `promedio` | Promedio de los 3 cuadros sin alinear | 46/756 | 6,1 % | 2 | 708 | ~3,6 ms |
| `fba` | Acumulación de ráfaga de Fourier 1D por fila (p=2) | 42/756 | 5,6 % | 0 | 714 | — |

\* Tiempo orientativo medido en Node 24 sobre 640×360, sin decodificación; no
es una medición en el navegador. En la rejilla completa, `alineado_selector`
sube la lectura exacta de `54,2 %` a `76,2 %` respecto del cuadro crudo
(`nitido`: `75,9 %`). A exposición de `24 ms` la brecha es `39,7 %` → `68,5 %`;
a `8 ms`, `68,8 %` → `83,9 %` en el selector (`84,4 %` en `nitido`). Con módulos
de `1,6 px` (el caso más difícil) la brecha es `39,7 %` → `61,1 %`. El banco
clasifica un empate exacto/incorrecto como fallo, igual que `elegirGanador` del
lector real.

Con un margen del 2 % (`nitidezFusion >= nitidezRef * 1.02`), el
`alineado_selector` mejora 2 de 756 casos sobre `nitido` (`576/756` frente a
`574/756`, 0,3 puntos), dentro de lo que puede explicar el ruido del banco, y
añade registro, reducción y fusión en cada intento. Como el requisito es un
método de alineación para todos los lectores, **se implementa el
`alineado_selector`**: alinea la ráfaga, construye la fusión ponderada por
nitidez en el interior estable del ROI y usa el cuadro más nítido salvo que la
fusión supere ese margen. La restauración 1D con IA existente se conserva como
respaldo sobre el cuadro estabilizado y es independiente de esta preferencia.

## Diseño aplicado en VIE

- **Modo opt-in por dispositivo, para todos los lectores de códigos.** La
  casilla **Estabilización de imagen** en **Configuración de cámara** escribe
  `vie_estabilizacion_imagen` en `localStorage` (`"1"` activada; ausente o `"0"`,
  desactivada). Es una preferencia del navegador, no de la cuenta, y se lee en
  cada intento del lector; cambiarla no reinicia la cámara. Se aplica a los
  visores de cámara de portería y paquetes y a la cámara de documentos
  (cédula, QR, PDF417, códigos de barras), con o sin restauración experimental
  con IA.
- **Ráfaga corta y alineación en cada lector.** Con el modo activo, cada intento
  de `EscaneoBarras` captura 3 cuadros separados por un fotograma de vídeo
  (`requestVideoFrameCallback`; si no existe, sigue con el cuadro actual), estima la
  traslación global entre cuadros, arma la fusión alineada ponderada por
  nitidez y la usa si supera al cuadro más nítido; si no, usa el más nítido.
  El cuadro estabilizado alimenta el escaneo Code128 y demás formatos nativos
  (`BarcodeDetector`), el semáforo de foco y el respaldo de restauración. La
  cámara de documentos aplica la misma ráfaga antes de `jsQR`, `BarcodeDetector`
  (PDF417) o ZXing. En el respaldo QR con `html5-qrcode`, `jsQR` decodifica el
  cuadro estabilizado del canvas. Si la espera no entrega cuadros nuevos (vídeo
  pausado, pestaña oculta), se usa el cuadro actual sin error. Los cuadros de la
  ráfaga son nuevos en cada intento: no se reutiliza un cuadro cacheado para el
  consenso temporal de `600 ms`.
- **Degradación segura.** Sin la API `EstabilizacionImagen` cargada, la casilla
  queda deshabilitada y los lectores funcionan como antes. El modo no promete
  recuperar un código destruido por el desenfoque; para eso siguen el
  restaurador 1D y las pasadas de zoom. El modo es independiente de
  `vie_restauracion_ia`: si la restauración está apagada, la estabilización
  funciona igual; si está encendida, restaura el cuadro ya estabilizado.

## Límites y trabajo futuro

- El banco es sintético y modela traslación y desenfoque de movimiento; no
  incluye rotación de la etiqueta, cambio de escala ni perspectiva. La
  selección del cuadro más nítido es robusta a traslación porque solo elige un
  cuadro completo; las fusiones alineadas fallarían antes con rotación.
- La latencia de una ráfaga de 3 cuadros añade hasta ~`70 ms` antes de cada
  intento cuando el modo está activo; el costo de selección de nitidez es
  pequeño, pero la conversión a gris de los cuadros extra en 1080p pesa en
  equipos lentos. Conviene medir en hardware real antes de activarlo por
  defecto.
- El modo no sustituye la restauración con IA ni la validación de servidor. La
  siguiente vía con mayor potencial es deconvolución guiada por movimiento o
  superresolución multi-cuadro real (Wronski et al., 2019; Li et al., 2026),
  evaluada con los mismos falsos positivos y la misma latencia.
- El diálogo de foto y la cámara nativa del móvil no usan esta selección por
  ráfaga: no son lectores de códigos. El detalle técnico queda en
  `docs/escaneo-barras.md` y la guía de usuario en `docs/configuracion-camara*.md`.

## Fuentes consultadas

- Elble, R. J. y Randall, J. E. (1976). Motor-unit activity responsible for 8-
  to 12-Hz component of human physiological finger tremor. *Journal of
  Neurophysiology*, 39(2), 370–383. DOI
  https://doi.org/10.1152/jn.1976.39.2.370; PMID 943474.
- Gavant, F., Alacoque, L., Dupret, A. y David, D. (2011). A physiological
  camera shake model for image stabilization systems. *IEEE Sensors*, 1461–1464.
  DOI https://doi.org/10.1109/ICSENS.2011.6127172; OpenAlex W2058065490.
- Hasinoff, S. W. et al. (2016). Burst photography for high dynamic range and
  low-light imaging on mobile cameras. *ACM Transactions on Graphics*, 35(6),
  1–12. DOI https://doi.org/10.1145/2980179.2980254.
- Liba, O. et al. (2019). Handheld mobile photography in very low light. *ACM
  Transactions on Graphics*, 38(6), 1–16. DOI
  https://doi.org/10.1145/3355089.3356508; arXiv:1910.11336; OpenAlex
  W2982261062.
- Wronski, B. et al. (2019). Handheld multi-frame super-resolution. *ACM
  Transactions on Graphics*, 38(4), 1–18. DOI
  https://doi.org/10.1145/3306346.3323024; OpenAlex W2943832862.
- Lafenetre, J., Facciolo, G. y Eboli, T. (2023). Implementing Handheld Burst
  Super-Resolution. *Image Processing On Line*, 13, 227–257. DOI
  https://doi.org/10.5201/ipol.2023.460; OpenAlex W4384470560.
- Delbracio, M. y Sapiro, G. (2015). Burst deblurring: Removing camera shake
  through Fourier burst accumulation. *CVPR*, 2385–2393. DOI
  https://doi.org/10.1109/CVPR.2015.7298852; versión extendida: *IEEE
  Transactions on Image Processing*, 24(11), 3293–3307, DOI
  https://doi.org/10.1109/TIP.2015.2442914; arXiv:1505.02731.
- Zhang, H. y Carin, L. (2014). Multi-Shot Imaging: Joint Alignment,
  Deblurring and Resolution-Enhancement. *CVPR 2014*.
  https://openaccess.thecvf.com/content_cvpr_2014/papers/Zhang_Multi-Shot_Imaging_Joint_2014_CVPR_paper.pdf.
- Park, S. H. y Levoy, M. (2014). Gyro-Based Multi-Image Deconvolution for
  Removing Handshake Blur. *CVPR 2014*.
  https://openaccess.thecvf.com/content_cvpr_2014/papers/Park_Gyro-Based_Multi-Image_Deconvolution_2014_CVPR_paper.pdf.
- Kim, M. (2014). Robust Video-Based Barcode Recognition via Online Sequential
  Filtering. *International Journal of Fuzzy Logic and Intelligent Systems*,
  14(1), 8–16. DOI https://doi.org/10.5391/IJFIS.2014.14.1.8; OpenAlex
  W2131836464.
- Sörös, G. (2015). Fast blur removal for wearable QR code scanners. *ISWC
  2015*, 117–124. DOI https://doi.org/10.1145/2802083.2808390.
- Li et al. (2026). An Adaptive Edge-Guided Dual-Network Framework for Fast QR
  Code Motion Deblurring. *Sensors*, 26(15), 4879. DOI
  https://doi.org/10.3390/s26154879; arXiv:2510.12098.
- Shi et al. (2025). Real-Time Multi-Scale Barcode Image Deblurring Based on
  Edge Feature Guidance. *Electronics*, 14(7), 1298. DOI
  https://doi.org/10.3390/electronics14071298.
- Zeng et al. (2026). Decoding Motion-Blurred QR Codes: Motion-Parameter Error
  Tolerance and Model-Based Recovery. arXiv:2610.34788. DOI
  https://doi.org/10.48550/arXiv.2610.34788.
- Foroosh, H., Zerubia, J. B. y Berthod, M. (2002). Extension of phase
  correlation to subpixel registration. *IEEE Transactions on Image
  Processing*, 11(3), 188–200. DOI https://doi.org/10.1109/83.988953; OpenAlex
  W2158453800.
- Evangelidis, G. D. y Psarakis, E. Z. (2008). Parametric Image Alignment
  Using Enhanced Correlation Coefficient Maximization. *IEEE TPAMI*, 1858–1865.
  DOI https://doi.org/10.1109/TPAMI.2008.113.
- Matsushita, Y. et al. (2006). Full-frame video stabilization with motion
  inpainting. *IEEE TPAMI*, 28(7), 1150–1163. DOI
  https://doi.org/10.1109/TPAMI.2006.141.
- Karpenko, A. et al. (2011). Digital Video Stabilization and Rolling Shutter
  Correction using Gyroscopes. Stanford Tech Report CSTR 2011-03.
  https://hci.stanford.edu/cstr/reports/2011-03.pdf.
- W3C. *MediaStream Image Capture* (exposureMode, exposureTime, iso; sin
  restricción estándar de estabilización).
  https://w3c.github.io/mediacapture-image/
- MDN. *MediaTrackConstraints*.
  https://developer.mozilla.org/en-US/docs/Web/API/MediaTrackConstraints
- MDN. *MediaStreamTrack.applyConstraints()*.
  https://developer.mozilla.org/en-US/docs/Web/API/MediaStreamTrack/applyConstraints
