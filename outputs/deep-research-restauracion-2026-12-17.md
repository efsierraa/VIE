# Brief: restauración y lectura de códigos 1D borrosos con webcam

Fecha: 2026-12-17. Pregunta: cómo mejorar el framework de restauración 1D de VIE
para etiquetas logísticas desenfocadas (segunda y tercera guía del video
`2026-12-16 20-55-16.mp4`) sin subir la resolución de cámara ni mover la etiqueta,
evitando lecturas incorrectas y conservando los casos históricos.

## Hallazgo principal

Las publicaciones recientes sobre restauración de códigos coinciden en tres ideas
que se complementan: (1) la restauración debe optimizarse para la **decodificación**
y para preservar bordes estructurados, no solo para una imagen visualmente agradable;
(2) cuando un cuadro está limitado por el desenfoque, la información útil aparece al
**fusionar varios cuadros** con alineación de alta precisión (burst/multi-frame), no
en aumentar la capacidad de una red sobre un solo cuadro; y (3) la decisión debe usar
**verosimilitud de secuencia + consenso/confianza**, porque un modelo puede producir
una cadena Code128 válida pero incorrecta cuando el perfil es ambiguo.

En el video nuevo la primera etiqueta tiene perfiles con correlación alta con el
patrón limpio, mientras que la segunda y la tercera tienen `ratio = sigma/w` cercano
a 2–3 en la mayoría de los cuadros y correlaciones bajas; por eso un modelo entrenado
en otro dominio devuelve cadenas erróneas con residuo bajo (`JTC000272X4X524` en el
cuadro 273 del modelo v12). La acción aplicada fue ampliar el dataset y entrenar v17
con perfiles del video nuevo, estimar la longitud con los patrones de inicio/parada
y exigir consenso por carácter entre cuadros antes de entregar una guía.

## Literatura consultada y qué aporta

- **GenMFSR: Generative Multi-Frame Image Restoration and Super-Resolution**
  (arXiv:2603.19187, 2026). Propone usar el movimiento natural de la cámara para
  restaurar y superresolver con varios cuadros; motiva acumular perfiles alineados
  de cuadros consecutivos en lugar de confiar en un cuadro aislado.
- **Feature Alignment with Equivariant Convolutions for Burst Image
  Super-Resolution** (arXiv:2503.08300, 2025) y **Deep Burst Super-Resolution**
  (arXiv:2101.10997, 2021), **Burst Image Restoration and Enhancement**
  (arXiv:2110.03680, 2021), **BurstM** (arXiv:2409.15384, 2024) y **FMA-Net++**
  (arXiv:2512.04390, 2025). La alineación subpíxel/feature alignment entre cuadros
  es la parte crítica del burst; justifica invertir en registrar perfiles (escala,
  desplazamiento, fase) antes de promediar y no solo promediar tiempo.
- **An Adaptive Edge-Guided Dual-Network Framework for Fast QR Code Motion
  Deblurring** (arXiv:2510.12098, 2025). En códigos, la pérdida de bordes es la que
  rompe la decodificación; una red guiada por bordes y enfocada en la tasa de
  lectura supera a la restauración perceptual genérica. Inspira conservar una rama
  de perfiles/restauración y evaluar siempre con lectura real, no solo MSE.
- **Smart Inference for Multidigit Convolutional Neural Network based Barcode
  Decoding** (arXiv:2004.06297, 2020). Combinar una CNN con un decodificador de
  secuencia/estructurado reduce errores frente a leer solo con el clasificador;
  respalda nuestro decodificador soft DP y la estimación de longitud con
  inicio/parada.
- **Deep Learning in Barcode Recognition: A Systematic Literature Review**
  (Wudhikarn et al., IEEE Access 10, 2022, DOI 10.1109/access.2022.3143033,
  OpenAlex W4205635493). Taxonomía de detección, localización y decodificación;
  confirma que la lectura degradada requiere combinar etapas y no una sola red.
- **Lightweight Deep Learning Model and Novel Dataset for Restoring Damaged
  Barcodes and QR Codes in Logistics Applications** (Muallim et al., CMES 2025,
  DOI 10.32604/cmes.2025.064733, OpenAlex W4411162372). Usa datos sintéticos y un
  modelo ligero para dispositivos con recursos limitados; apoya nuestro generador
  determinista, el modelo de 517 009 parámetros y la inferencia JS pura.
- **Robust Barcode Decoding from Degraded Images Using YOLOv11 and Signal-based
  Reconstruction** (Chaiyarat, IJEETC 2026, DOI 10.18178/ijeetc.15.6.438-447,
  OpenAlex W7240051799). Localización neuronal + reconstrucción de señal para
  imágenes degradadas; refuerza separar detección de banda, restauración de
  perfil y decodificación.
- **Decoding Motion-Blurred QR Codes: Motion-Parameter Error Tolerance and
  Model-Based Recovery** (arXiv:2610.34788, 2026). El desenfoque de movimiento
  exige modelar la PSF y tolerar error de parámetros; motiva estimar PSF/geometría
  y no confiar ciegamente en un umbral de confianza.
- Trabajos base ya usados: Lou et al. (SIAM J. Imaging Sci. 2014,
  DOI 10.1137/130931254), Rioux et al. (IEEE TPAMI 2021,
  DOI 10.1109/TPAMI.2019.2927311), Shi et al. (Electronics 2025,
  DOI 10.3390/electronics14071298) y Wang et al. (ICIP 2022,
  DOI 10.1109/ICIP46576.2022.9897371), sobre deblurring de códigos, PSF y
  decodificación guiada por aprendizaje.

## Diseño aplicado

1. **Datos primero**: dataset `2026-12-16.7` con 766 perfiles reales de siete
   videos; el video nuevo aporta 284 perfiles curados con bloques temporales
   alternos para que train/val/test cubran distintas distancias y desenfoques.
2. **Modelo**: v17 (U-Net 1D de 24 canales, 517 009 parámetros, inicializada desde
   v16) entrenada con perfiles nuevos + videos previos + 32 000 sintéticos base y
   16 000 fuertes, augmentation realista y early stopping por validación.
3. **Longitud automática**: `decodificarLongitudAutomatica` estima la longitud
   probable con los patrones Code128 de inicio y parada y luego decodifica con DP
   soft; evita que el estimador de fases elija una longitud falsa en perfiles
   desenfocados.
4. **Consenso temporal**: candidatos con residuo ≤ 0,075 alimentan el voto por
   carácter entre cuadros (mayoría estricta, soporte ≥ 2, ratio ≥ 0,72). En
   simulación de video, las tres guías se leen sin lecturas incorrectas:
   `48751783997` en 3 intentos, `JTC000272949224` en 4 y `JTC000282490061` en 10.
5. **Bandas**: puntaje de transiciones con umbral relativo 0,985 y ventana
   rotatoria de 4 bandas sobre las 6 mejores para no perder el código cuando el
   texto o el brillo dominan el puntaje.

## Límites y siguiente iteración

- El desenfoque muy fuerte destruye información en un perfil aislado; la lectura
  depende del consenso entre cuadros y de la posición del código en el encuadre.
- El siguiente salto es un **burst 1D en el navegador**: registrar perfiles con
  fase/escala subpíxel usando el movimiento natural de la mano, promediar antes de
  decodificar y estimar la PSF por cuadro; la literatura burst indica que esto
  recupera resolución más allá de promediar salidas de la red.
- Mantener evaluación separada por video/tiempo, no entrenar con `public/*/eval`,
  y registrar cada intento en `docs/experimentos-restauracion.md` con métricas de
  lectura, falsos positivos y latencia.

## Fuentes y trazabilidad

Las búsquedas se hicieron con `alpha_search` (alphaXiv) y
`feynman_science_database_search` (OpenAlex/Semantic Scholar) el 2026-12-17. Los
identificadores y URLs primarios están en
`outputs/deep-research-restauracion-2026-12-17.provenance.md`.


## Actualización 2026-12-17: video `22-07-31` y tercera guía

El video nuevo contiene tres tracking numbers y añade 237 perfiles al dataset
(`2026-12-16.8`, 1 003 reales). La segunda y tercera guía siguen teniendo más
desenfoque que la primera; v18/v19 mejoran la lectura al añadir esos perfiles y
mantener el consenso por carácter. La tercera guía sigue siendo el caso limitante
(lectura en 10 intentos en simulación y 3,87 s en QA con cuadro favorable); el
siguiente experimento recomendado por la literatura burst es registrar perfiles de
varios cuadros con fase subpíxel y estimar la PSF antes de decodificar.


## Actualización 2026-12-17 (2): preproceso en tiempo real

Nuevas fuentes consultadas: Pre-processing Image using Brightening, CLAHE and
Retinex (arXiv:2003.10822), IA-CLAHE (arXiv:2604.16010), RRNet (arXiv:2601.01865),
Tuning adaptive gamma correction (arXiv:2507.19574), MobileIE (arXiv:2507.01838),
UltraFast-LiNET (arXiv:2512.02965), RT-Focuser (arXiv:2512.21975), MobileMEF
(arXiv:2408.07932) y FLOL (arXiv:2501.09718). Ideas aplicadas: normalización local
de iluminación + contraste adaptativo + unsharp suave a 640×480 (11–24 ms), usando
la versión mejorada como respaldo de detección de bandas y conservando el cuadro
original para no alterar al restaurador. Las fuentes de IA-CLAHE y RRNet recuerdan
que el preproceso debe ser adaptativo y barato; los modelos móviles de baja luz
refuerzan que no conviene una red de realce pesada en el navegador. Resultados y
límites están en `docs/experimentos-restauracion.md` (E15–E16).
