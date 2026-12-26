# Brief: robustez y generalización en restauración de códigos 1D borrosos

Fecha: 2026-12-26. Pregunta: qué modelos y métricas de la literatura reciente
sirven para comparar restauradores de perfiles Code128 1D en cámaras de baja
resolución y desenfocadas, y cuál conviene implementar para maximizar robustez
y generalización sin perder la lectura de las guías reales.

## Contexto

El lector de VIE convierte una banda de cámara en un perfil 1D de 640 muestras,
lo restaura con una U-Net 1D pequeña (`Restaurador1D`, 517 009 parámetros) y lo
decodifica con un DP blando sobre Code128. El dataset versionado
`datasets/escaneo-guias/` tiene 2 072 perfiles reales de 18 videos y 12 guías
(versión `2026-12-26.13`), además de 48 000 perfiles sintéticos y una muestra
pública de contraste. Los videos nuevos (`2026-12-26 07-28-18`, `07-28-49` y
`07-29-19`) tienen módulos de 0,8–1,0 px y perfiles con pocas filas alineadas:
son el caso límite de "leer los pergaminos del Mar Muerto".

La pregunta no es solo qué modelo baja la pérdida de validación. Es qué modelo
mantiene la lectura cuando cambian el desenfoque, el ruido, la resolución, el
contraste, el desplazamiento o la oclusión, y cuando el video o la etiqueta son
de un dominio que no estuvo en entrenamiento.

## Hallazgo principal

La literatura reciente sobre restauración de códigos coincide en cuatro ideas:

1. **La restauración se optimiza para decodificar, no para una imagen bonita.**
   Shi et al. (2025) y Li et al. (2026) muestran que una red guiada por bordes
   puede tener PSNR/SSIM iguales o menores que una red genérica y aun así
   decodificar más códigos. En su comparación, EG-Restormer obtuvo 90,00 % de
   tasa de decodificación frente a 88,67 % de Restormer, aunque Restormer tuvo
   mejor PSNR/SSIM. La métrica primaria debe ser la lectura, no la pérdida.
2. **La estructura del código es una prioridad fuerte.** Las pérdidas con
   región de interés, SSIM y MAE enfocada de Muallim et al. (2025), la guía de
   bordes de Shi et al. (2025) y Li et al. (2026), y la regularización de
   problemas inversos de Embree (2025) y del método PCLS (2026) apuntan a lo
   mismo: preservar transiciones y módulos importa más que suavizar el perfil.
3. **El decodificador y la incertidumbre son parte del modelo.** El DP blando
   con verosimilitud de secuencia y el chequeo módulo 103 de la app son una
   adaptación de la idea de "smart inference" de Do et al. (2020): combinar la
   red con la estructura del código reduce lecturas falsas. La literatura de
   predicción selectiva (Geifman y El-Yaniv, 2017; Traub et al., 2024) y de
   calibración (Guo et al., 2017) añade que hay que medir el riesgo cuando el
   modelo se abstiene y la calibración de la probabilidad, no solo el acierto
   medio.
4. **La robustez se mide con varios ejes, no con un solo número.** Hendrycks y
   Dietterich (2019) popularizaron las curvas de severidad y el error medio de
   corrupción (mCE); Koh et al. (2021) y la literatura de grupos miden el peor
   grupo; la generalización de dominio se evalúa dejando un dominio fuera
   (Liu et al., 2026; evaluación de OOD de 2024); y la selección de checkpoint
   debe mirar fiabilidad y calibración, no solo exactitud de origen
   (Liu et al., 2026; "Calibration Beats Robust Training for Worst-Group
   Coverage", 2026).

Para este problema, la consecuencia práctica es comparar los candidatos con
cuatro bloques de métricas: (a) lectura y precisión de bits en el test real;
(b) robustez ante corrupciones controladas (mCE, mCA, peor corrupción, AUC de
severidad); (c) generalización a videos/etiquetas no vistas (peor grupo y
dominio nuevo); y (d) fiabilidad (ECE, AUGRC, riesgo a cobertura fija).

## Literatura consultada y qué aporta

### Restauración y decodificación de códigos

| Trabajo | Aporte | Implicación para VIE |
|---|---|---|
| Lou, Esser, Zhao y Xin (2014), *Partially Blind Deblurring of Barcode from Out-of-Focus Blur*, SIAM J. Imaging Sci., DOI 10.1137/130931254 | Modelo de PSF y deblurring parcialmente ciego para códigos 1D | Justifica estimar geometría/PSF y no confiar en un umbral fijo |
| Rioux et al. (2021), *Blind Deblurring of Barcodes via Kullback–Leibler Divergence*, IEEE TPAMI, DOI 10.1109/TPAMI.2019.2927311 | Deblurring ciego con divergencia KL y estructura de barras | La pérdida debe alinear la señal con la estructura discreta del código |
| Shi et al. (2025), *Real-Time Multi-Scale Barcode Image Deblurring Based on Edge Feature Guidance*, Electronics 14(7):1298, DOI 10.3390/electronics14071298 | Red multi-escala guiada por bordes para códigos en tiempo real | Probar pérdida de bordes y campo receptivo mayor |
| Muallim et al. (2025), *Lightweight Deep Learning Model and Novel Dataset for Restoring Damaged Barcodes and QR Codes in Logistics Applications*, CMES 143(3):3557–3581, DOI 10.32604/cmes.2025.064733 | Pix2Pix/U-Net ligero con pérdida MAE + FMAE (ROI) + SSIM y dataset sintético; en 1D la lectura subió de 7 % a 73 % en train y de 9 % a 44 % en validación | Confirma que el dominio sintético y una pérdida enfocada en la región del código son viables en dispositivos limitados |
| Li et al. (2025), *Motion Deblurring of Barcode Images With High-Frequency Feature Enhancement*, IPMML, DOI 10.1109/ipmml68499.2025.11407187 | Realce de alta frecuencia para desenfoque de movimiento en códigos | Probar un canal de entrada de alta frecuencia |
| Li et al. (2026), *An Adaptive Edge-Guided Dual-Network Framework for Fast QR Code Motion Deblurring*, Sensors 26(15):4879, DOI 10.3390/s26154879 (arXiv:2510.12098) | EG-Restormer con atención guiada por bordes y enrutamiento por severidad; 90,00 % DR vs 88,67 % de Restormer; ADNet reduce 19 % el tiempo | La guía de bordes y la evaluación por tasa de decodificación son el estándar reciente |
| Zhang et al. (2026), *A lightweight causal Mamba network for blurred QR code image restoration*, Scientific Reports, DOI 10.1038/s41598-026-49128-4 | Mamba causal ligero con características HOG para dependencias largas | Alternativa eficiente a Transformers para campo receptivo largo |
| Chaiyarat (2026), *Robust Barcode Decoding from Degraded Images Using YOLOv11 and Signal-based Reconstruction*, IJEETC 15(6):438–447, DOI 10.18178/ijeetc.15.6.438-447 | Localización neuronal + reconstrucción de señal para imágenes degradadas | Refuerza separar detección de banda, restauración de perfil y decodificación |
| Zeng et al. (2026), *Decoding Motion-Blurred QR Codes: Motion-Parameter Error Tolerance and Model-Based Recovery*, arXiv:2610.34788 | Tolerancia al error de parámetros de movimiento y recuperación basada en modelo | La geometría estimada tiene error; hay que medir robustez a desplazamiento/escala |
| *A piecewise constant levelset approach for semi-blind deconvolution: Application to barcode decoding* (2026), arXiv:2606.01156 | Deconvolución semi-ciega con PCLS, Lagrangiano aumentado y ADMM | Línea clásica de regularización; útil como referencia sin red |
| Embree (2025), *Regularizing Ill-Posed Inverse Problems: Deblurring Barcodes*, arXiv:2505.16045 | Regularización de problemas inversos aplicada a códigos | Base para el candidato clásico de deconvolución + umbral |
| Vezzali, Vorabbi y Grana (2025), *Mosaic-SR: An Adaptive Multi-Step Super-Resolution Method For Low-Resolution 2D Barcodes*, IEEE | Superresolución adaptativa que concentra cómputo en la región del código | Motiva evaluar baja resolución como corrupción explícita |
| Wudhikarn, Charoenkwan y Malang (2022), *Deep Learning in Barcode Recognition: A Systematic Literature Review*, IEEE Access 10:8049–8072, DOI 10.1109/access.2022.3143033 | Taxonomía de detección, localización y decodificación | Confirma que la lectura degradada requiere pipeline por etapas |
| Wang, Guevara y Caragea (2022), *Using Deep Learning to Improve Detection and Decoding of Barcodes*, ICIP, DOI 10.1109/ICIP46576.2022.9897371 | Aprendizaje para detección y decodificación | Antecedente de evaluación por lectura real |
| Do et al. (2020), *Smart Inference for Multidigit Convolutional Neural Network based Barcode Decoding*, arXiv:2004.06297 | Inferencia estructurada que combina CNN y decodificador de secuencia | Respalda el DP blando y la validación por checksum |
| *BARGAIN: A Super-Resolution Technique to Gain High-Resolution Images for Barcodes* (2024), DOI 10.1145/3632410.3632461 | Superresolución para códigos de baja resolución | Refuerza el eje de baja resolución |
| *Revitalizing Barcodes: An Image Restoration-Based Approach for Repairing Damaged One-Dimensional Barcodes* (2024), DOI 10.3233/atde240126 | Restauración de códigos 1D dañados con Criminisi | Antecedente de restauración 1D explícita |
| *Blur2seq* (arXiv:2510.20539) y *The RealDefocus Benchmark for Defocus Deblurring* (arXiv:2607.21078) | Secuencia y benchmark de desenfoque real | Referencias previas de la bitácora para desenfoque y evaluación |

### Métricas de robustez, generalización y fiabilidad

| Métrica | Definición operativa | Fuente | Uso en este benchmark |
|---|---|---|---|
| Precisión de bits | Fracción de píxeles cuyo umbral 0,5 coincide con el perfil limpio | Métrica propia del repo | Base de comparación rápida en todo el test |
| BCE / L1 | Pérdida de probabilidad por píxel | Métrica propia del repo | Selección de checkpoint y comparación de calibración |
| mCE / mCA | Error medio (1 − precisión) y precisión media sobre una rejilla de corrupciones y severidades | Hendrycks y Dietterich (2019), arXiv:1807.01697 | Robustez global ante blur, ruido, baja resolución, contraste, desplazamiento y oclusión |
| mCE relativo | mCE dividido por el error limpio del modelo | Hendrycks y Dietterich (2019) | Mide cuánto se degrada un modelo respecto de su propio techo |
| Peor corrupción | Mínima precisión sobre todas las condiciones | Práctica de benchmarks de corrupción (p. ej. arXiv:2612.02105, arXiv:2610.36850) | Detecta fallos catastróficos que el promedio esconde |
| AUC de severidad | Área bajo la curva precisión vs severidad por tipo de corrupción | Hendrycks y Dietterich (2019) | Resume la forma de la degradación |
| Peor grupo | Mínima precisión por video y por etiqueta | Koh et al. (2021), WILDS, arXiv:2012.07421 | Generalización entre dominios de cámara/etiqueta |
| Dominio nuevo | Precisión en los tres videos nuevos cuando el modelo se entrenó solo con videos viejos | Protocolo de generalización de dominio (Liu et al., 2026, arXiv:2609.39934; arXiv:2405.19703) | Mide generalización a cámara/etiqueta no vistas |
| ECE | Error esperado de calibración en 15 bins | Guo et al. (2017), ICML | Calidad de la probabilidad por píxel |
| AUGRC | Área bajo la curva riesgo-cobertura al ordenar por confianza | Traub et al. (2024), NeurIPS; Geifman y El-Yaniv (2017) | Riesgo cuando el lector se abstiene |
| Riesgo a cobertura 80 % | Error medio del 80 % de perfiles más confiables | Predicción selectiva | Riesgo operativo con abstención |
| Tasa de decodificación (DSR) | Fracción de perfiles cuyo texto esperado devuelve el decodificador real | Métrica del dominio (Li et al., 2026; Muallim et al., 2025) | Lectura real con el DP blando de la app |
| Falsos positivos | Texto válido pero incorrecto devuelto por el decodificador | Práctica del repo y de códigos con checksum | Control de lecturas erróneas |
| CER | Distancia de edición media entre texto esperado y leído | Métrica estándar de OCR/secuencia | Matiz de la lectura cuando no es exacta |

## Candidatos seleccionados (3 a 10)

Se comparan ocho familias implementables en el navegador o como referencia
clásica, todas con los mismos datos, épocas y semilla:

1. **Clásico: deconvolución regularizada + umbral** (referencia sin
   entrenamiento; inspirado en Lou et al. y Embree).
2. **U-Net 1D 24 canales** (`Restaurador1D` actual, 517 009 parámetros).
3. **U-Net 1D 32 canales** (mayor capacidad, misma topología).
4. **U-Net 1D 48 canales** (mayor capacidad todavía; mide el costo de ancho).
5. **U-Net 1D 24 + entrada de alta frecuencia (2 canales)** (Li et al., 2025).
6. **U-Net 1D 24 con cuello dilatado (dilatación 4)** (campo receptivo mayor).
7. **TCN 1D dilatada de 64 canales** (8 bloques residuales, dilataciones
   1–64; alternativa sin pooling inspirada en TCN/Mamba ligera).
8. **U-Net 1D 24 + pérdida de bordes** (BCE + L1 + gradiente; Shi et al., 2025;
   Li et al., 2026).
9. **U-Net 1D 24 + TTA** (promedio de desplazamientos/escalas en inferencia).
10. **Ensamble de 3 semillas** del mejor modelo base (si el presupuesto lo
    permite; se reporta como variante de inferencia).

La comparación se hace con el mismo conjunto de entrenamiento (48 000
sintéticos + 24 copias aumentadas de los 1 613 perfiles reales de train), la
misma validación (3 500 sintéticos + 251 reales) y 10 épocas de AdamW con
coseno. El test real tiene 208 perfiles; el dominio nuevo tiene 251 perfiles de
los tres videos del 2026-12-26. La evaluación de decodificación usa el
decodificador blando real de la app sobre un subconjunto estratificado.

## Protocolo de robustez

- **Corrupciones**: blur gaussiano adicional (σ = 1, 2, 3, 4, 6 px), ruido
  gaussiano (σ = 0,02, 0,05, 0,10, 0,15), baja resolución (factor 1,5, 2, 3),
  contraste (ganancia 0,7, 0,5, 0,3, 0,15), desplazamiento (±5, ±10, ±20 px),
  oclusión (5 %, 10 %, 20 % del perfil) y una condición combinada
  (blur 3 + ruido 0,08 + contraste 0,5 + baja resolución 2).
- **Agregados**: mCA, mCE, mCE relativo, peor corrupción y AUC de severidad.
- **Grupos**: peor precisión por video y por etiqueta en el test limpio.
- **Dominio nuevo**: modelos entrenados solo con los 15 videos viejos,
  evaluados en los 251 perfiles de los tres videos nuevos.
- **Fiabilidad**: ECE por píxel, AUGRC y riesgo a cobertura 80 %.
- **Lectura**: DSR, falsos positivos y CER con el decodificador real.

## Límites

- La comparación de arquitecturas se hace desde cero y con un presupuesto fijo
  de épocas; no sustituye un ajuste fino exhaustivo de cada familia.
- Las corrupciones son sintéticas y controladas; no cubren todos los cambios
  de iluminación, inclinación o movimiento real.
- El dominio nuevo tiene tres videos y tres etiquetas; el peor grupo por
  etiqueta puede estar dominado por una etiqueta con pocos perfiles.
- La evaluación de decodificación usa un subconjunto por costo de cómputo; la
  precisión de bits y la pérdida se miden en todo el test.
- El modelo ganador debe seguir siendo exportable a JavaScript puro para el
  navegador; una arquitectura con mejor métrica pero no implementable en el
  cliente no se adopta sin justificar el costo.

## Fuentes y trazabilidad

Las búsquedas se hicieron el 2026-12-26 con `alpha_search` (alphaXiv),
`feynman_science_database_search` (OpenAlex) y `web_search`. Los
identificadores, DOI y URLs primarias están en
`outputs/deep-research-restauracion-robustez-2026-12-26.provenance.md`.

## Resultados del benchmark (2026-12-26)

Se compararon con el mismo protocolo (48 000 sintéticos + 24 copias de los 1 613
perfiles reales de train, 10 épocas, semilla 2026) siete redes y un clásico Wiener.
La tabla y la gráfica están en el headline de
[`docs/experimentos-restauracion.md`](../docs/experimentos-restauracion.md)
(E20–E22) y en `docs/evidencia/restauracion-robustez-2026-12-26.png`.

- **Ganador por robustez compuesta (incluida la tasa de decodificación real)**:
  **U-Net 32** (`modelo_restauracion_v21`), con test limpio 0.8344, mCA 0.7855,
  peor corrupción 0.7000, peor video 0.7739, peor etiqueta 0.7937, dominio nuevo
  0.7998, ECE 0.0337, AUGRC 0.1054 y DSR limpio 0.521 (FP 0.021) en el subconjunto
  estratificado de 48 perfiles. Tiene 918 465 parámetros.
- **Mejor generalización en precisión de bits y peor corrupción**: **TCN 64**
  (dominio nuevo 0.8241, peor corrupción 0.7052, ECE 0.0259, 263 745 parámetros),
  pero su DSR limpio fue 0.375 y su inferencia JS (178 ms/perfil) no fue más rápida
  que U-Net 32 (166 ms/perfil); el archivo sí es menor (1.05 MB frente a 3.67 MB).
- **Límite del dominio nuevo**: los 251 perfiles de los tres videos del 2026-12-26
  tienen módulos de 0,8–1,0 px. Con el decodificador blando de la app, incluso el
  mejor modelo dio 0/60 lecturas exactas; con geometría verdadera el DP devuelve
  cadenas válidas pero incorrectas. La precisión de bits (~0,80–0,82) no se traduce
  en lectura exacta. Se añadió `wMin` opcional a `estimarGeometrias` (probado desde
  0,7), sin cambiar el resultado; el siguiente paso es burst 1D o un decodificador
  guiado por plantilla/geometría.

La literatura de robustez consultada (Hendrycks y Dietterich, 2019; Koh et al.,
2021; Traub et al., 2024; Guo et al., 2017; Liu et al., 2026) se materializó en
mCE/mCA, peor corrupción, peor grupo, dominio nuevo, ECE y AUGRC; la literatura de
códigos (Shi et al., 2025; Li et al., 2026; Muallim et al., 2025; Do et al., 2020)
justificó las pérdidas de bordes, la entrada de alta frecuencia, la evaluación por
tasa de decodificación y la inclusión de TTA como variante de inferencia.


## Actualización v22: fine-tune para baja resolución (2026-12-26)

Después del benchmark se afinó U-Net 32 (v21) con 12 000 sintéticos de módulos
`0,75–1,3 px` y 24 copias extra de los 201 perfiles nuevos de train. v22 mantiene el
test casi igual (`bits 0.8343`, `mCA 0.7851`) y mejora la lectura de los videos nuevos:
held-out 50 pasa de 8/50 (v21) a 10/50 con v22 y 11/50 con dos pasadas; en los 251
perfiles nuevos pasa de 28/251 a 38/251 con dos pasadas. En el test viejo la cadena
`v22 → v21 → base → v19 → v17 → v12 → v11 → v9` queda 35/48 (FP 3) frente a 34/48
(FP 4) de v21. Se bajó `corteFuerte` a 0,030 y se añadió una segunda pasada
`{wMin: 0,7, umbral: 0,03}` en el decodificador. El límite sigue: 11/50 held-out y
38/251 en los videos nuevos (todas las lecturas de `07-28-49`, IA0096322190; `07-28-18`
y `07-29-19` siguen en 0); el siguiente paso es burst 1D o un decodificador guiado por
plantilla/geometría. Detalle en E23–E24 de `docs/experimentos-restauracion.md`.
