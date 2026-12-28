# Brief: inferencia directa de Code128 desde perfiles 1D degradados

Fecha: 2026-12-27.
Pregunta: ¿qué métodos neuronales (y variantes estructuradas directamente
acopladas a una red) pueden inferir el contenido de un código Code128 desde un
perfil 1D de intensidad degradado **sin** el esquema «restaurar el perfil y
luego decodificar», y cuál conviene probar en VIE dadas las restricciones de
navegador, tamaño y latencia?

> **Nota de integridad.** Este brief distingue tres niveles de evidencia:
> (a) **lectura directa** de fuentes primarias (texto completo o resumen
> extendido), (b) **analogía** de un dominio con evidencia fuerte pero no
> Code128, y (c) **síntesis** (combinación de piezas publicadas que ninguna
> fuente evaluó junta). Las cifras del lector VIE son **datos internos
> aportados en el encargo y no verificados aquí**; se marcan como
> provisionales. No se encontró ningún trabajo publicado que entrene una red
> para decodificar Code128 de contenido general directamente desde perfiles 1D;
> eso es una laguna real, no un hueco de búsqueda menor.

---

## 1. Resumen ejecutivo

1. **No existe (hasta donde se pudo verificar) un “decoder neuronal de
   Code128” publicado.** El deep learning en códigos de barras se concentra en
   detección/localización, restauración y clasificación de códigos de longitud
   fija (EAN-13/UPC-A) [4,5,27,28]. Los decodificadores directos fuertes y
   reproducibles son clásicos/estadísticos y operan sobre el perfil crudo sin
   binarizar: plantillas deformables [1,2], un H-HMM que modela explícitamente
   Code128 [3], reconstrucción simbólica [8] y análisis geométrico del escáner
   de cámara [9].
2. **La literatura respalda que el cuello medido (geometría/fase) se ataca
   modelando la geometría como variable latente, no prediciendo píxeles.**
   El H-HMM de Simsekli y Birdal [3] incluye de forma explícita el símbolo, el
   índice, el *warping* (tolerancia de ancho en píxeles) y un contador de
   posición, y decodifica Code128 sin pre/post-procesado; reportó 65,71 % en el
   conjunto difícil frente a 54,28 % de las plantillas deformables de Gallo y
   Manduchi, y 93,18 % frente a 97,72 % en imágenes limpias (lectura directa
   del PDF) [3].
3. **El mejor candidato “neuronal puro” es un decoder CTC 1D** (CNN/TCN → CTC
   sobre el alfabeto de símbolos Code128 + blank), analogía directa de OCR
   secuencial con convoluciones 1D [14,15,16] y de *basecalling* de nanoporos
   sobre señal cruda 1D [17,18,19]. Evita estimar fase/ancho de módulo de forma
   explícita, pero necesita beam search restringido por la gramática Code128 y
   control de falsos positivos.
4. **El mejor candidato estructurado es un “Neural-HMM”**: sustituir la
   emisión gaussiana plegada del H-HMM [3] por emisiones aprendidas (salida de
   la U-Net actual o una cabeza CNN/TCN pequeña) y correr Viterbi/beam con la
   gramática Code128 y el checksum en el bucle. Es la vía más directa para
   convertir la precisión de bits (~0,88, dato interno) en lecturas exactas, y
   se puede entrenar de extremo a extremo con programación dinámica
   diferenciable [23,24,25].
5. **Recomendación**: hacer primero el diagnóstico de geometría oráculo y un
   prototipo **C2** (H-HMM/plantilla con las probabilidades actuales, sin red
   nueva); en paralelo, apostar la investigación principal a **C1** (CTC 1D
   crudo → secuencia Code128 con beam restringido), y usar **C3** (codebook
   aprendido de 107 símbolos + DP geométrico) como puente de bajo riesgo. El
   Transformer autoregresivo **C4** se deja para una segunda ola por su coste
   de datos y su riesgo de alucinación [21]; **C5** (restauración guiada por
   plantilla) es más una mejora del baseline que una alternativa.

---

## 2. Contexto y criterio de comparación

Pipeline actual (según el encargo, no verificado aquí): banda de cámara → perfil
1D de ~640 muestras → `Restaurador1D` (U-Net 1D, 0,5–0,9 M parámetros, inferencia
en JS con WebGPU y workers CPU) → probabilidad barra/no-barra por píxel → DP
blando sobre Code128 que estima fase `x0` y ancho de módulo `w` → consenso
temporal. Datos: ~1700/264/210 perfiles reales de 20 vídeos + generador
sintético. Medido (provisional): módulos de 0,8–1,0 px, precisión de bits ~0,88,
lecturas exactas 11/50 en test retenido, 38/251 en 3 vídeos, 0 lecturas en 2 de
3 vídeos; 2–3 FP por 48 perfiles; frame completo ~77 ms en WebGPU; límite
señalado: recuperación de geometría/fase por el decodificador, no evidencia de
píxel; el promedio de perfiles restaurados por ráfaga falló.

Criterios de evaluación usados en la tabla:
- **Entrada/salida** y qué geometría modela (explícita, latente o aprendida).
- **Evidencia publicada** (tipo y grado de lectura).
- **Factibilidad en JS/WebGPU** (parámetros, operaciones, latencia; límite
  orientativo ≤3–4 MB y decenas de ms por perfil).
- **Riesgo de falsos positivos** (checksum válido pero texto incorrecto).
- **Generalización** a cámaras/etiquetas nuevas.
- **Ventaja esperada** sobre «restaurar y decodificar».

Todas las estimaciones de parámetros/latencia de esta tabla son **provisionales**
y deben medirse; no provienen de las fuentes salvo donde se cita.

---

## 3. Mapa de la literatura (qué existe y qué no)

### 3.1 Decodificación directa sin binarizar (clásica, pero directamente aplicable)

- **Tekin y Coughlan (2009)** [1]: modelo bayesiano de plantilla deformable para
  UPC-A. No exige detectar todos los bordes; combina verosimilitud de gradiente,
  priors geométricos y el dígito de paridad/checksum para detectar y corregir
  errores de un dígito. En 79 imágenes: 42/44 limpias frente a 39/44 y 13/44 de
  dos lectores comerciales; 2/35 difíciles frente a 0/35 y 0/35 (lectura directa
  del XML de PMC). Los autores indican que el enfoque generaliza a cualquier
  patrón 1D.
- **Gallo y Manduchi (2011)** [2]: plantillas deformables que **nunca binarizan**;
  ajustan desplazamiento y escala de cada dígito por máxima verosimilitud
  (búsqueda discreta exacta) y luego imponen coherencia espacial con programación
  dinámica. 400–500 ms en VGA en un Nokia N95; >75 % de extremos localizados a
  ≤1 px; cinco bases de datos. Es el decodificador “geométrico/plantilla” de
  referencia.
- **Simsekli y Birdal (2015)** [3]: H-HMM jerárquico con variables latentes
  `símbolo`, `índice`, `warping` (ensancha/estrecha cada símbolo) y `countdown`;
  emisión de normal plegada para negro/blanco; Viterbi con poda (1–4 % de
  estados). Modela **Code128, UPC-A, EAN-13 y Code39**; sin pre/post-procesado;
  60–250 ms; 65,71 % en difícil vs 54,28 % de [2]. Es la evidencia más cercana a
  “inferir contenido directamente del perfil crudo con geometría latente”.
- **Iwen, Santosa y Ward (2013)** [8] y **Santosa y Goh (2022)** [9]:
  incorporan la simbología (diccionario UPC) directamente en la reconstrucción
  de la señal y analizan requisitos de resolución en lectores de cámara. Solo
  se consultó resumen/metadatos; se citan como apoyo conceptual, no cuantitativo.
- **Krešić-Jurić et al. (2006)** [10]: HMM para detección de bordes en señales de
  escáner láser; antecedente de HMM sobre señal 1D.
- **Zlobin et al. (2025)** [29]: tubería ligera de preprocesado neuronal
  (localización, tipificación y normalización) y análisis de cómo afecta a
  escáneres clásicos (OpenCV, WeChat, ZBar, ZXing); confirma que las redes se
  usan alrededor del decodificador clásico, no en su lugar (solo resumen).

### 3.2 Redes que decodifican directamente (evidencia real, pero de alcance limitado)

- **Do et al. (2021)** [4]: “Multidigit CNN” que recibe una imagen de código
  (285×285×3) y produce 13 softmax independientes (dígitos EAN-13). Entrenado
  con 250 000 sintéticos + 20 000 reales aumentados; test de 2000 imágenes
  reales. ResNet50 pasa de 93,35 % a 95,85 % con *Smart Inference* (checksum +
  TTA) y de 133 a 56 errores; MobileNetV2 destilada 83,45 %→90,6 % y 34,2 ms en
  Jetson Nano. Limitaciones declaradas: sigue prediciendo registros falsos y no
  sirve para códigos de longitud variable (Code39). Es **clasificación de
  conjunto cerrado**, no decodificación de Code128 general.
- **Fridborn (2017)** [5]: tesis que, según la descripción de Do et al. [4],
  fue el primer CNN que predice los 13 dígitos a la vez (entrada 196×100×1). No
  se pudo leer el PDF (HTTP 403); se cita como antecedente indirecto.
- **Kera y Kawamoto (2025)** [21]: Transformer que decodifica códigos QR. La
  entrada es la **cadena de bits** del QR (no una imagen degradada), con máscara
  fija; 6 capas encoder + 6 decoder, 500 000 muestras de entrenamiento, >93 % de
  acierto limpio y supera el límite teórico de corrección de errores bajo
  corrupción. Hallazgo crítico para nosotros: el modelo aprende estructura de
  lenguaje y **“corrige” palabras irregulares a palabras plausibles**
  (alucinación), aunque generaliza a otros idiomas y cadenas aleatorias. Es la
  advertencia más clara sobre FP en decodificadores neuronales.
- **Patentes** [30]: clasificadores data-driven que transforman una señal
  degradada en secuencia de dígitos, con umbral de confianza; evidencia de
  práctica industrial, no evaluación peer-reviewed.

### 3.3 Analogías fuertes de señal 1D → secuencia (no códigos de barras)

- **CTC (Graves et al., 2006)** [14]: pérdida y decodificación para alinear
  secuencias sin segmentación; base de todos los candidatos C1/C4.
- **CRNN (Shi et al., 2017)** [15]: CNN + BiLSTM + CTC para reconocimiento de
  texto en imágenes; plantilla estándar para “imagen → secuencia”.
- **EASTER (Chaudhary y Bali, 2021)** [16]: OCR con **solo convoluciones 1D**
  (sin recurrencia), con CTC; una variante de 20 capas supera arquitecturas RNN
  en IIIT-5k y SVT. Es la prueba más directa de que un encoder 1D convolucional
  + CTC es viable y pequeño.
- **Nanoporos**: **Chiron** [17] traduce la señal cruda a secuencia con
  CNN+RNN+CTC sin segmentación; **SACall** [18] usa CNN + auto-atención + CTC y
  se compara con los basecallers oficiales; el benchmark de 2023 [19] analiza
  arquitecturas CNN/TCN/Transformer con decodificación tipo CTC sobre señal 1D
  cruda. Es la analogía más cercana a “perfil 1D ruidoso → símbolos”, aunque la
  señal de nanoporo es temporal y no tiene módulos de ancho fijo.
- **Transformer OCR**: **TrOCR** [20] (encoder de imagen + decoder de texto)
  muestra el techo de los seq2seq con atención, pero con preentrenamiento a gran
  escala; no es un modelo pequeño entrenable con 1700 muestras reales.

### 3.4 Baseline: restaurar y decodificar

- **Muallim et al. (2025)** [6]: Pix2Pix/U-Net 2D con convoluciones separables
  (256×256×3), YOLOv8 + ZBar para decodificar; en 1D la decodificabilidad sube
  de 7 % a 73 % en entrenamiento y de 9 % a 44 % en validación; en QR de 14 % a
  99 % y de 15 % a 68 % (lectura directa del HTML). Confirma que la restauración
  ayuda pero queda lejos de resolver el caso difícil.
- **Zamberletti et al. (2010/2011)** [28]: MLP que restaura la imagen y luego se
  pasa a ZXing; antecedente del esquema en dos pasos.
- **Restauración con modelo de PSF/prior de código**: Lou et al. [12], Rioux
  et al. [13], Esedoglu [11]; útiles si se quiere estimar desenfoque, pero no
  eliminan la etapa de decodificación.
- **Revisión sistemática** [27]: el deep learning en códigos se usa sobre todo
  para detección/localización; en decodificación la biblioteca más aplicada es
  ZBar (5 trabajos, ~39 %) y ZXing (3, ~23 %) —lo que confirma la ausencia de
  decodificadores neuronales estándar. (Solo se consultó resumen/ fragmentos del
  PDF; la cifra se cita como orientativa.)
- **Interno (provisional)**: el pipeline actual U-Net 1D + DP blando; el cuello
  medido es geometría/fase y los FP son 2–3 por 48 perfiles. No se aportan aquí
  citas externas para estas cifras.

---

## 4. Candidatos (5) y baseline

Las cifras de parámetros y latencia de los candidatos son **estimaciones
provisionales** de ingeniería, no mediciones; deben validarse en VIE (WebGPU y
worker CPU).

### C1. Decoder secuencial CTC sobre el perfil crudo (CNN/TCN 1D → CTC)

**Idea.** Entrenar una red 1D (CNN dilatada o TCN residual, sin pooling agresivo)
que emita, por cada paso temporal (p. ej. 160–320 pasos para 640 muestras), una
distribución sobre el alfabeto Code128 (107 símbolos + `blank`, o bien caracteres
ASCII + `blank`). La pérdida CTC [14] alinea la secuencia de símbolos con la
señal sin necesitar la posición ni el ancho de módulo; el decodificador es
greedy o *prefix beam search* restringido por la gramática Code128 (inicio,
checksum módulo 103, stop) y el checksum.
- **Entrada/salida**: 640×1 (normalizado por fila/contraste) → secuencia de
  símbolos → texto. Sin probabilidad por píxel ni `x0`, `w` explícitos.
- **Arquitectura sugerida**: 4–8 bloques residuales 1D (64–128 canales,
  dilataciones 1–16, stride total 2–4), ~0,3–1,5 M parámetros; cabeza lineal
  `T×108`. En fp16 cabe en 1–3 MB; en fp32 ~2–6 MB (habría que cuantizar).
- **Datos/objetivos**: solo etiquetas de texto (el generador sintético etiqueta
  gratis); ~1700 reales + sintéticos con augmentaciones de blur, ruido,
  contraste, submuestreo (0,5–1,5 px/módulo), desplazamiento y recorte. Para
  Code128 no hace falta etiquetar módulos ni fases.
- **Evidencia**: CTC [14]; CRNN [15]; EASTER (solo conv 1D + CTC) [16]; Chiron
  [17], SACall [18], benchmark de basecallers [19]. **Analogía fuerte**, no hay
  artículo de Code128 con CTC.
- **Factibilidad JS/WebGPU**: alta. La red es un montón de convoluciones 1D +
  una capa lineal; el beam CTC en JS (T≈320, ~108 clases, longitud ~20–30) es
  milisegundos. El cuello de latencia es la red, no el decodificador.
- **Riesgos**: (i) CTC asume alineamiento monótono y separa repeticiones con
  `blank`; con 11 módulos/símbolo a 0,8–1,0 px/módulo hay ~9–11 px por símbolo,
  así que el encoder debe tener suficiente resolución temporal (stride ≤2, o
  usar strides diluidos). (ii) Puede producir secuencias válidas por checksum
  pero erróneas; mitigar con beam restringido, umbral de verosimilitud y
  votación temporal. (iii) Necesita más datos que un modelo geométrico; el
  sintético debe cubrir la brecha de cámara real. (iv) La generalización a
  etiquetas nuevas es plausible (no aprende un vocabulario cerrado), pero debe
  demostrarse con cadenas aleatorias.
- **Ventaja esperada**: elimina de raíz la estimación explícita de fase/ancho que
  el equipo identifica como cuello; una sola red y un decodificador restringido.
  Si la evidencia de píxel (0,88) es real, CTC puede convertirla en secuencias
  correctas sin pasar por un perfil intermedio.

### C2. Neural-HMM / Viterbi estructurado con geometría latente (recomendado a corto plazo)

**Idea.** Mantener el modelo de estados del H-HMM [3] —`(símbolo, índice,
warping, countdown)`— pero cambiar la emisión: en lugar de la normal plegada
sobre intensidades, usar (a) las probabilidades barra/no-barra de la U-Net
actual, o (b) una pequeña cabeza CNN/TCN entrenada para emitir
`p(color | contexto)` por píxel. Las transiciones codifican la gramática Code128
(inicio, símbolos, checksum, stop); Viterbi/beam con poda devuelve la secuencia
más probable y su puntuación. La geometría (`x0`, ancho de símbolo, warping) se
marginaliza o se infiere como estado, que es exactamente el cuello medido.
- **Entrada/salida**: 640 (o 640 probabilidades) → ruta de estados → texto +
  verosimilitud. El estado puede incluir tolerancia de ancho ±2 px y un contador
  de módulos.
- **Evidencia**: H-HMM con Code128 [3] (lectura directa; 65,71 % difícil vs
  54,28 % de plantillas [2]); plantillas deformables [1,2]; HMM de bordes [10];
  maquinaria de entrenamiento: Neural HMM [26], DP diferenciable [24], WFST
  diferenciable [23], beam diferenciable [25]. **El decodificador es directo;
  la versión “neural” es una síntesis.**
- **Factibilidad JS/WebGPU**: media-alta. El Viterbi con 300–2000 estados y 640
  pasos es ~0,2–1,3 M operaciones por perfil (tabla de transiciones dispersa);
  con `Float32Array` en JS debería ser del orden de milisegundos a decenas de ms
  (el original en Matlab/C++ reporta 60–250 ms [3]). Se puede **reutilizar la
  U-Net actual** para las emisiones sin entrenar una red nueva.
- **Riesgos**: (i) si las probabilidades de la U-Net no contienen información de
  fase suficiente, el H-HMM no mejorará; el diagnóstico oráculo (sección 6) lo
  detecta. (ii) Ingeniería de la tabla de transiciones Code128 y poda; hay que
  validar que no se pierdan rutas. (iii) La verosimilitud del H-HMM debe
  calibrarse para no producir FP; el checksum es una restricción fuerte, no una
  garantía. (iv) El entrenamiento end-to-end con DP diferenciable es opcional y
  añade complejidad.
- **Ventaja esperada**: la más alta si el cuello es geométrico. Convierte la
  precisión de bits en texto al integrar sobre fases/anchos, y puede hacerlo
  **sin cambiar el modelo** (solo el decodificador), lo que permite validar la
  hipótesis en días y no semanas.

### C3. Codebook aprendido / clasificador de 107 símbolos + DP geométrico (con rejilla de módulos)

**Idea.** En vez de predecir píxeles o una secuencia completa, aprender un
clasificador `107-way` (o 103+start/stop) por símbolo sobre una ventana del
perfil; alinear las ventanas con una rejilla de módulos estimada (por búsqueda
de `x0`, `w` o por un módulo tipo Spatial Transformer [22]) y decodificar con DP
Code128. Es la versión “codebook aprendido” de las plantillas [1,2] y de la
clasificación multi-etiqueta [4,5].
- **Entrada/salida**: ventana de perfil (p. ej. 11·w muestras remuestreadas a
  una longitud canónica) → 107 probabilidades; secuencia → DP con checksum.
- **Evidencia**: MDCNN de 13 dígitos [4] (93,35→95,85 %, 56 errores/2000);
  Fridborn [5]; plantillas [1,2]; Spatial Transformer [22]; patente [30].
  Analogía + síntesis; no hay evaluación publicada de 107 símbolos Code128.
- **Factibilidad JS/WebGPU**: alta; el clasificador puede ser ~0,2–1 M
  parámetros y el DP es trivial. Es la opción más cercana a “plantilla +
  red pequeña” e interpretable.
- **Riesgos**: (i) depende de la rejilla de módulos; un error de fase de medio
  módulo degrada la clasificación; (ii) 107 clases con pocos datos reales;
  (iii) FP si el DP no impone gramática completa; (iv) si se usa un clasificador
  de longitud fija se pierde la ventaja de Code128 (variable).
- **Ventaja esperada**: media-alta; mejor calibración y menor coste que C1, pero
  no elimina la dependencia geométrica (la hace más explícita). Buen puente si
  C1 no aprende alineamiento con pocos datos.

### C4. Transformer seq2seq (encoder 1D + decoder autoregresivo o CTC)

**Idea.** Encoder de convoluciones 1D + capas de auto-atención sobre el perfil;
decoder autoregresivo sobre caracteres (o cabeza CTC para evitar autoregresión).
Aprende dependencias de largo alcance (deriva de fase, blur no estacionario) de
forma global.
- **Evidencia**: TrOCR [20] (encoder+decoder transformer, preentrenado a gran
  escala); SACall [18] (CNN+Transformer+CTC en señal cruda); decoder QR [21]
  (Transformer 6+6 capas, entrada de bits, 500 000 muestras, >93 % limpio, pero
  alucina palabras). **Analogía; no hay evidencia de 1D Code128.**
- **Factibilidad JS/WebGPU**: media. Un transformer de 2–4 capas, `d=128`,
  ~0,5–2 M parámetros cabe, pero la decodificación autoregresiva de 20–30
  tokens añade latencia (decenas de ms; habría que medir). La variante con CTC
  es más rápida.
- **Riesgos**: (i) **alucinación**: el caso QR [21] muestra que el modelo imita
  el lenguaje y “corrige” cadenas; en Code128 los contenidos son arbitrarios
  (URLs, IDs), por lo que un prior de lenguaje puede aumentar FP; (ii) hambre de
  datos (500 000 muestras en [21]); 1700 reales + sintético puede no bastar;
  (iii) dificultad de imponer gramática Code128 en decoding autoregresivo
  (habría que usar beam restringido por autómata, costoso).
- **Ventaja esperada**: potencialmente alta en contexto global, pero riesgo/beneficio
  peor que C1/C2 para este tamaño de datos. Segunda ola.

### C5. Restauración guiada por plantilla / decoder diferenciable (mejora del baseline)

**Idea.** No predecir el perfil limpio con BCE por píxel, sino (a) estimar el
PSF/desenfoque y la geometría con una red pequeña, y (b) definir la pérdida con
la plantilla Code128 o con un decodificador diferenciable [23,24,25] de modo que
el gradiente premie la secuencia correcta. Alternativamente, deconvolución
ciega/parcial [11,12,13] + plantillas [1,2].
- **Evidencia**: deblurring de códigos [11,12,13]; decodificación simbólica [8];
  restauración + decodificador [6,28]; DP/beam diferenciables [23,24,25].
- **Factibilidad**: alta (cerca del pipeline actual); el coste es implementar
  la pérdida/decodificador diferenciable en entrenamiento (Python offline) y
  portar el decoder a JS.
- **Riesgos**: el PSF real puede ser no estacionario; el modelo puede seguir
  siendo “restaurar y decodificar” si el decoder no está en el bucle.
- **Ventaja esperada**: baja-media. Es el baseline que el equipo ya tiene;
  conviene como comparación controlada, no como alternativa principal.

---

## 5. Tabla comparativa

| ID | Candidato | E/S y geometría | Evidencia (lectura) | Factibilidad JS/WebGPU | Riesgo FP | Generalización | Ganancia esperada vs baseline | Estado |
|---|---|---|---|---|---|---|---|---|
| B | **Baseline**: U-Net 1D → prob./píxel → DP blando Code128 | 640 → 640 probs → texto; geometría explícita en el DP | Contexto interno (provisional); restauración [6,28] | Ya existe | Medio (2–3/48, interno) | Depende de datos | — | Interno |
| C1 | **CTC 1D** (CNN/TCN → símbolos Code128 + blank) | 640 → secuencia; geometría aprendida por alineamiento | CTC [14], CRNN [15], EASTER [16], Chiron [17], SACall [18], benchmark [19] | **Alta**; ~0,3–1,5 M; 1–3 MB fp16 | Medio-alto; mitigable con gramática/checksum/umbral | Buena si sintético cubre cámara real | **Alta**: elimina fase/módulo explícitos | Analogía fuerte |
| C2 | **Neural-HMM/Viterbi** con gramática Code128 y geometría latente | 640 o probs → ruta de estados → texto; geometría explícita/latente | H-HMM Code128 [3]; plantillas [1,2]; HMM [10]; DP/WFST [23,24]; Neural HMM [26] | **Media-alta**; DP con poda; reutiliza U-Net | Bajo-medio; gramática+checksum+puntuación | Buena; modela warp | **Alta** si el cuello es geometría | Decoder directo; neural es síntesis |
| C3 | **Codebook aprendido** (107-way) + DP / rejilla de módulos (STN) | ventana → 107 probs → DP; geometría explícita o aprendida | MDCNN EAN-13 [4,5]; plantillas [1,2]; STN [22]; patente [30] | **Alta**; ~0,2–1 M | Medio; 107 clases y checksum | Media; depende de rejilla | Media-alta; interpretable | Analogía + síntesis |
| C4 | **Transformer seq2seq** (encoder 1D + decoder/CTC) | 640 → texto; geometría aprendida por atención | TrOCR [20], SACall [18], QR transformer [21] | Media; 0,5–2 M; latencia autoregresiva | **Alto** (alucinación [21]) | Requiere muchos datos | Potencial alta; riesgo alto | Analogía (2D/bits) |
| C5 | **Restauración guiada por plantilla / decoder diferenciable** | 640 → PSF/plantilla → texto; geometría + PSF | [6,8,11,12,13,28]; DP/beam dif. [23,24,25] | Alta (cerca del baseline) | Medio | Buena si PSF estable | Baja-media; no elimina la etapa | Directa para restauración |

**Lectura de la tabla.** Si la hipótesis del equipo es correcta (el límite es
geometría/fase, no píxel), C2 y C1 son los que atacan el cuello de forma
distinta: C2 lo **modela**, C1 lo **aprende**. C3 es el compromiso más barato;
C4 es el más ambicioso y el más expuesto a FP; C5 es el control.

---

## 6. Recomendación

### 6.1 Orden de experimentos

1. **Día 1–2: diagnóstico oráculo (sin red nueva).** Evaluar el decodificador
   actual con (a) la geometría verdadera (`x0`, `w` de la etiqueta) y (b) un
   template-matching exacto [1,2] sobre el perfil crudo. Si con geometría
   oráculo las lecturas exactas suben mucho, el cuello es de decodificación y
   C2 es la apuesta correcta; si no suben, el problema es de emisión/perfil y
   hay que replantear.
2. **Día 2–5: prototipo C2 con las probabilidades actuales.** Implementar el
   H-HMM/Viterbi con estados `(símbolo, índice, warp, countdown)` y gramática
   Code128 + checksum [3], alimentado por la salida de `Restaurador1D` (y
   comparar con el perfil crudo). No requiere reentrenar la U-Net; es la prueba
   más directa de la hipótesis y la de menor coste.
3. **Semana 1–2: C1 en paralelo.** Entrenar el decoder CTC 1D sobre perfil
   crudo con sintético + real; evaluar con beam restringido Code128. Comparar
   contra B y C2 con las mismas particiones (vídeos retenidos y los 3 vídeos
   nuevos).
4. **Si C1 no aprende con los datos disponibles: C3** (clasificador 107-way +
   rejilla de módulos/STN) como puente; y solo después **C4**. **C5** se mantiene
   como control y posible mejora incremental.

### 6.2 Por qué C2 primero y C1 como apuesta principal

- C2 es la única opción que **reutiliza el modelo actual** y ataca exactamente la
  variable que el equipo señala como cuello (fase/ancho); la literatura muestra
  que un H-HMM con warping y reglas de simbología decodifica Code128 sin
  preprocesado y supera a plantillas deformables en el conjunto difícil [3].
- C1 es la única que **elimina por completo** la etapa de restauración y la
  geometría explícita; tiene anclaje directo en CTC/OCR 1D [14,16] y en
  *basecalling* de señal cruda [17,18,19]. Su coste (red pequeña, beam en JS) es
  compatible con las restricciones. El híbrido **C1 + beam restringido por
  autómata Code128** es probablemente el sistema final más fuerte: la red
  propone símbolos y el autómata/checksum poda lo inválido.
- C4 no se descarta, pero su relación coste/riesgo es peor: el caso QR [21]
  demuestra que un Transformer puede aprender a “corregir” contenido y producir
  alucinaciones plausibles, precisamente el fallo que el equipo penaliza.

### 6.3 Protocolo de evaluación mínimo (para que la comparación sea justa)

- **Particiones**: mismas 1700/264/210; además *leave-one-video-out* y los 3
  vídeos nuevos como dominio no visto; nunca entrenar con ellos.
- **Métricas**: lectura exacta, precisión de bits, CER, FP por perfil (texto
  válido por checksum pero incorrecto), cobertura/abstención, latencia por
  perfil (WebGPU y worker CPU), tamaño del modelo.
- **Controles**: (i) geometría oráculo; (ii) etiquetas aleatorias de Code128
  (no solo las guías) para detectar priors de vocabulario; (iii) entradas vacías
  o no-código para medir FP; (iv) permutación de etiquetas para detectar
  leakage; (v) ablación con/sin checksum y con/sin gramática; (vi) comparación
  con y sin TTA/consenso temporal.
- **Calibración**: umbral de verosimilitud por perfil seleccionado en validación
  para una tasa de FP objetivo; reportar riesgo a cobertura fija (p. ej. 80 %).

---

## 7. Qué falsificaría la recomendación

La recomendación (C2 primero, C1 como apuesta principal) quedaría refutada si:

1. **Geometría oráculo no ayuda**: con `x0`, `w` verdaderos y plantillas exactas
   sobre el perfil crudo, la lectura exacta no supera claramente al baseline
   actual. Entonces el cuello no es la geometría del decodificador; C2 no
   arreglaría nada y habría que atacar la emisión o la información del perfil.
2. **C2 no mejora con las probabilidades actuales**: el H-HMM/DP sobre la salida
   de `Restaurador1D` no produce más lecturas exactas que el DP blando en
   validación/test. Indicaría que las probabilidades por píxel no contienen fase
   recuperable y que hace falta reentrenar la emisión (o ir a C1).
3. **C1 no generaliza**: el CTC alcanza alta exactitud en entrenamiento pero en
   vídeos retenidos/nuevos queda por debajo del baseline o solo funciona en
   sintético. Señal de brecha de dominio; habría que añadir datos reales o
   augmentación específica de cámara, o replantear C1.
4. **Falsos positivos inaceptables**: el nuevo método produce textos válidos por
   checksum pero incorrectos con frecuencia mayor que el baseline (o falla en
   perfiles vacíos/no-código). Si el beam restringido no reduce los FP por
   debajo del umbral operativo, C1/C4 quedan descalificados aunque suban la
   tasa de lectura.
5. **Falla en contenido arbitrario**: el modelo acierta en las guías conocidas
   pero falla en cadenas Code128 aleatorias o con caracteres raros (p. ej.
   cambios de juego A/B/C). Sería evidencia de que aprendió el vocabulario, no
   el código; el caso QR [21] muestra exactamente este riesgo.
6. **Límite de información**: incluso con un perfil limpio pasado por la
   degradación estimada, la precisión de bits es tan baja que ninguna secuencia
   es identificable. En ese caso el problema no es el decodificador sino la
   resolución temporal; habría que explorar superresolución temporal/multifila
   (no el promedio de ráfaga ya probado).
7. **Restricciones de producto**: el modelo supera 3–4 MB o los ~50 ms/perfil en
   el dispositivo objetivo (WebGPU y CPU worker). Entonces C1/C4 no son
   desplegables tal cual y habría que cuantizar, destilar o quedarse en C2/C3.

**Experimento decisivo más barato**: el oráculo de geometría (punto 1). Si
falla, se ahorra semanas; si funciona, valida C2 y justifica C1.

---

## 8. Limitaciones y cobertura

- **No se encontró** un artículo revisado por pares de decodificación neuronal
  de Code128 de contenido general desde perfiles 1D; la propuesta C1 es una
  analogía fundamentada (CTC/OCR 1D y basecalling), no una receta publicada.
- **No se encontró** un repositorio open-source de un decoder neuronal directo
  de Code128. Los repositorios revisados (YOLO + ZXing/pyzbar, CRNN, SACall,
  EASTER) confirman el panorama: detección/restauración o CTC en otros dominios.
- **Fuentes no leídas completas**: Fridborn [5] (HTTP 403; descrito por Do et
  al. [4]); Santosa y Goh [9] y Wudhikarn [27] (solo resumen/fragmentos);
  patentes [30] (fragmentos); Li et al. 2026 (no usada para cifras).
- **Datos internos**: las cifras de VIE (0,88 bits, 11/50, 38/251, 2–3 FP/48,
  77 ms, 1700/264/210) son del encargo y no se verificaron en esta
  investigación; se marcan como provisionales.
- **Sesgo de dominio**: la mayoría de la evidencia de códigos 1D es UPC-A/EAN-13
  (longitud fija, 4 anchos) y no Code128 (11 módulos, 107 símbolos, cambios de
  juego); la extrapolación debe validarse empíricamente.

---

## 9. Fuentes (numeradas)

1. E. Tekin y J. Coughlan, “A Bayesian Algorithm for Reading 1D Barcodes”,
   CRV 2009, pp. 61–67. DOI 10.1109/CRV.2009.31.
   https://pmc.ncbi.nlm.nih.gov/articles/PMC2859730/
2. O. Gallo y R. Manduchi, “Reading 1-D Barcodes with Mobile Phones Using
   Deformable Templates”, IEEE TPAMI 33(9):1834–1843, 2011.
   DOI 10.1109/TPAMI.2010.229.
   https://pmc.ncbi.nlm.nih.gov/articles/PMC3190667/
3. U. Simsekli y T. Birdal, “A Unified Probabilistic Framework for Robust
   Decoding of Linear Barcodes”, ICASSP 2015.
   DOI 10.1109/ICASSP.2015.7178310.
   https://www.di.ens.fr/umut.simsekli/resources/icassp2015_simsekli_birdal.pdf
4. T. Do, Y. Tolcha, T. J. Jun y D. Kim, “Smart Inference for Multidigit
   Convolutional Neural Network based Barcode Decoding”, ICPR 2020/2021,
   pp. 3019–3026. DOI 10.1109/ICPR48806.2021.9412707. arXiv:2004.06297.
   https://arxiv.org/abs/2004.06297
5. F. Fridborn, “Reading Barcodes with Neural Networks”, tesis, Linköping
   University, 2017. https://liu.diva-portal.org/smash/record.jsf?pid=diva2:1164104
6. T. Muallim, H. Küçük, M. Bareket y M. Kahraman, “Lightweight Deep Learning
   Model and Novel Dataset for Restoring Damaged Barcodes and QR Codes in
   Logistics Applications”, CMES 143(3):3557–3581, 2025.
   DOI 10.32604/cmes.2025.064733.
   https://www.techscience.com/CMES/v143n3/62816/html
8. M. A. Iwen, F. Santosa y R. Ward, “A Symbol-Based Algorithm for Decoding Bar
   Codes”, SIAM J. Imaging Sci., 2013. DOI 10.1137/110834378.
9. F. Santosa y M. Goh, “Bar Code Decoding in a Camera-Based Scanner: Analysis
   and Algorithm”, SIAM J. Imaging Sci. 15(3):1017–1040, 2022.
   DOI 10.1137/21M1449658.
10. S. Krešić-Jurić, D. Madej y F. Santosa, “Applications of hidden Markov
    models in bar code decoding”, Pattern Recognition Letters 27(14):1665–1672,
    2006. DOI 10.1016/j.patrec.2006.03.014.
11. S. Esedoglu, “Blind deconvolution of bar code signals”, Inverse Problems
    20(1):121–135, 2004. DOI 10.1088/0266-5611/20/1/007.
12. Y. Lou, E. Esser, H. Zhao y J. Xin, “Partially Blind Deblurring of Barcode
    from Out-of-Focus Blur”, SIAM J. Imaging Sci., 2014.
    DOI 10.1137/130931254.
13. G. Rioux, C. Scarvelis, R. Choksi, T. Hoheisel y P. Maréchal, “Blind
    Deblurring of Barcodes via Kullback-Leibler Divergence”, IEEE TPAMI
    43(1):77–88, 2021. DOI 10.1109/TPAMI.2019.2927311.
14. A. Graves, S. Fernández, F. Gomez y J. Schmidhuber, “Connectionist Temporal
    Classification: Labelling Unsegmented Sequence Data with Recurrent Neural
    Networks”, ICML 2006. https://www.cs.toronto.edu/~graves/icml_2006.pdf
15. B. Shi, X. Bai y C. Yao, “An End-to-End Trainable Neural Network for
    Image-Based Sequence Recognition and Its Application to Scene Text
    Recognition”, IEEE TPAMI 39(11):2298–2304, 2017.
    DOI 10.1109/TPAMI.2016.2646371. arXiv:1507.05717.
16. K. Chaudhary y R. Bali, “EASTER: Efficient and Scalable Text Recognizer”,
    arXiv:2008.07839; Canadian AI 2021.
    DOI 10.21428/594757db.65eda33c. https://arxiv.org/abs/2008.07839
17. H. Teng et al., “Chiron: translating nanopore raw signal directly into
    nucleotide sequence using deep learning”, GigaScience 7(5):giy037, 2018.
    DOI 10.1093/gigascience/giy037.
18. N. Huang, F. Nie, P. Ni, F. Luo y J. Wang, “SACall: A Neural Network
    Basecaller for Oxford Nanopore Sequencing Data Based on Self-Attention
    Mechanism”, IEEE/ACM TCBB, 2022. DOI 10.1109/TCBB.2020.3039244.
    https://github.com/huangnengCSU/SACall-basecaller
19. M. Pagès-Gallego y J. de Ridder, “Comprehensive benchmark and architectural
    analysis of deep learning models for nanopore sequencing basecalling”,
    Genome Biology 24:83, 2023. DOI 10.1186/s13059-023-02903-2.
20. M. Li et al., “TrOCR: Transformer-Based Optical Character Recognition with
    Pre-trained Models”, AAAI 2023. DOI 10.1609/aaai.v37i11.26538.
    arXiv:2109.10282.
21. H. Kera y K. Kawamoto, “Learning Moderately Input-Sensitive Functions: A
    Case Study in QR Code Decoding”, arXiv:2506.20305, 2025.
    https://arxiv.org/abs/2506.20305
22. M. Jaderberg, K. Simonyan, A. Zisserman y K. Kavukcuoglu, “Spatial
    Transformer Networks”, NeurIPS 2015. arXiv:1506.02025.
23. A. Hannun, V. Pratap, J. Kahn y W.-N. Hsu, “Differentiable Weighted
    Finite-State Transducers”, arXiv:2010.01003, 2020.
24. A. Mensch y M. Blondel, “Differentiable Dynamic Programming for Structured
    Prediction and Attention”, ICML 2018, PMLR 80:3462–3471. arXiv:1802.03676.
25. R. Collobert, A. Hannun y G. Synnaeve, “A Fully Differentiable Beam Search
    Decoder”, ICML 2019, PMLR 97:1341–1350. arXiv:1902.06022.
26. K. M. Tran, Y. Bisk, A. Vaswani, D. Marcu y K. Knight, “Unsupervised Neural
    Hidden Markov Models”, ACL Workshop on Structured Prediction for NLP, 2016,
    pp. 63–71. DOI 10.18653/v1/W16-5907.
27. R. Wudhikarn, P. Charoenkwan y C. Malang, “Deep Learning in Barcode
    Recognition: A Systematic Literature Review”, IEEE Access 10:8049–8072,
    2022. DOI 10.1109/ACCESS.2022.3143033.
28. A. Zamberletti, I. Gallo, M. Carullo y E. Binaghi, “Decoding 1-D Barcode
    from Degraded Images Using a Neural Network”, 2011.
    DOI 10.1007/978-3-642-25382-9_3; y “Neural Image Restoration for Decoding
    1-D Barcodes using Common Camera Phones”, VISAPP 2010.
29. P. K. Zlobin et al., “Lightweight neural network-based pipeline for barcode
    image preprocessing”, Computer Optics 49(6):1071–1080, 2025.
    DOI 10.18287/COJ1759.
30. Patentes: US8905314B2 (“Barcode recognition using data-driven classifier”);
    US12008431B2 (“Decoding of linear barcodes under unfavorable conditions”).
    https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/8905314
    https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/12008431

---

## 10. Estado de cobertura

| Pregunta / tarea | Estado | Nota |
|---|---|---|
| Buscar decodificadores neuronales directos de 1D barcodes | hecho | Solo EAN-13 de conjunto cerrado [4,5]; QR [21]; señal 1D en nanoporos [17,18] |
| Verificar si existe Code128 neuronal publicado | hecho | No encontrado; laguna declarada |
| Leer fuentes primarias clásicas de decodificación directa | hecho | [1,2] XML completo; [3] PDF completo |
| Leer evidencia de restauración baseline | hecho | [6] HTML; [28] resumen; [12,13] metadatos/resumen |
| Leer evidencia de CTC/1D sequence models | parcial | [14,15,16,17,18,19] resúmenes/HTML; no se leyó el PDF íntegro de todos |
| Leer el caso transformer QR | hecho | [21] HTML |
| Cuantificar latencia/parametros de los candidatos | pendiente | estimaciones provisionales; medir en VIE |
| Revisar patentes y repositorios | parcial | [30] fragmentos; repositorios CRNN/EASTER/SACall verificados por URL |
| Fuentes inaccesibles | registrado | Fridborn 403; SIAM 403; IEEE PDF 418; PMC JS (se usó eutils) |

---

## 11. Anexo: por qué “promedio de ráfaga” pudo fallar y qué no prometer

Es una inferencia, no un resultado publicado: si la fase `x0` o el ancho aparente
`w` cambian entre cuadros (cabeceo, desenfoque variable, distorsión de
perspectiva), promediar perfiles restaurados **desalinea** los módulos y borra
justo la evidencia que el decodificador necesita. Un enfoque CTC/HMM que alinee
cada perfil por separado antes de combinar (o que puntúe cada cuadro y vote
secuencias) es más compatible con esa observación. No se encontró evidencia
publicada específica sobre promediado de ráfagas en códigos 1D; se marca como
hipótesis a contrastar.
