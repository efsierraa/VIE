# Brief: decodificadores directos de Code128 desde perfiles 1D degradados

Fecha: 2026-12-30. Pregunta: ¿qué familia de modelo conviene reentrenar para convertir
un perfil 1D de cámara de 640 muestras en texto Code128 directamente, sin pasar por
un restaurador de perfiles, dadas las restricciones de este repositorio?

## Regla de modelado

La forma vigente de modelar el lector es la **decodificación directa del perfil a
texto**. Todos los candidatos de esta comparación reciben la señal cruda normalizada y
producen una secuencia Code128; la salida se evalúa por lectura exacta y falsos
positivos, no por parecido con un perfil limpio. Restaurar y después decodificar es la
cadena histórica y queda fuera de la selección de modelos nuevos.

```mermaid
flowchart LR
  P[Perfil 1D de 640 muestras] --> D[Decodificador directo]
  D --> B[Beam con gramática Code128B y checksum]
  B --> T[Texto y puntaje]
  T --> A[Acuerdo entre dos redes o umbral de validación]
```

## Evidencia interna

El dataset vigente es `2026-12-30.18`: 2 270 perfiles reales de 23 videos
(`1 783 train / 270 val / 217 test`). Los videos con perfiles de validación o test son
seis y aportan 78 perfiles held-out. Las métricas de la tabla histórica todavía
corresponden a `.15`; la evaluación directa de los modelos CTC congelados sobre `.18`
se hizo en esta investigación con el mismo decodificador beam del navegador.

| Modelo congelado | Parámetros | Val 270 exactos / FP | Test 217 exactos / FP | Held-out 78 exactos / FP |
|---|---:|---:|---:|---:|
| B2 CNN-CTC | 406 140 | 172 / 26 | 108 / 27 | 35 / 12 |
| D2 CNN-CTC + cabeza auxiliar | 409 693 | 171 / 30 | 121 / 24 | 38 / 10 |
| Acuerdo B2+D2, umbral calibrado en val (`-0,2018`) | 815 833 | 169 / 4 | 111 / 4 | 36 / 5 |

D2 es el mejor modelo individual en test y held-out. El acuerdo B2+D2 es el mecanismo
que controla los falsos positivos, aunque la calibración sobre `.18` cambia el umbral
respecto de `-0,316` y hay que recalcularlo cuando cambie el par de modelos. El modelo
directo de producción experimental sigue siendo este par; la cadena U-Net anterior es
solo un respaldo de reversión.

## Candidatos comparados

Se comparan cinco familias de decodificadores directos. Salvo el bloque interno de VIE,
ninguna fuente revisada entrenó o evaluó su modelo sobre perfiles Code128 de 640
muestras; las ventajas de las demás familias son analogías de dominio y hipótesis que
se deben medir.

| # | Familia decodificadora | Evidencia y qué aporta | Costo y despliegue | Riesgo principal | Decisión |
|---|---|---|---|---|---|
| 1 | **CNN-CTC D2** (`LectorCTC1D`, 48 canales, 4 bloques dilatados, cabeza auxiliar de perfil) | Es la única familia con evidencia directa en Code128 de VIE: 0,41 M de parámetros, 1,64 MB, mejor modelo individual en test/held-out de `.18`; B2 congelado actúa como acuerdo y control. | Inferencia convolucional totalmente paralela en tiempo; ya probada en JS y WebGPU. | Sobreajuste a las guías y baja lectura en cadenas arbitrarias; el acuerdo reduce FP, no la falta de datos. | **Seleccionado para reentrenar como D3.** |
| 2 | **CRNN / BiLSTM-CTC** (CNN 1D + una o dos BiLSTM + CTC) | CRNN de Shi et al. [1] es una plantilla de texto arbitrario sin segmentación; el benchmark de nanoporos de 90 arquitecturas [2] favorece encoders LSTM sobre Transformers. | Las 320 muestras se recorren secuencialmente en las capas recurrentes; una versión pequeña de 64–96 ocultas podría caber, pero la latencia JS/WebGPU no está medida. | Requiere dos pasadas de datos y puede sobreajustar con 1 783 perfiles reales; no hay evidencia Code128. | Retener como retador arquitectónico si D3 no mejora la integración temporal. |
| 3 | **TCN / QuartzNet-lite CTC** (convoluciones 1D dilatadas o separables) | Causalcall [3] decodifica señal 1D cruda con TCN+CTC; QuartzNet [4] demuestra bloques separables con CTC. Es especialmente natural para WebGPU. | Paralelo en tiempo y compatible con los kernels actuales; una versión de 0,4–0,8 M parámetros es plausible. | El cuello medido parece ser contenido/calibración, no capacidad de campo receptivo; no hay comparación directa Code128. | Tercer candidato; útil si se necesita más contexto sin RNN. |
| 4 | **Conformer / Squeezeformer-CTC** | Conformer [5] combina convolución local y atención global; Squeezeformer [6] reduce cómputo temporal. Hay ASR y señal 1D que usan CTC con estas familias. | El Conformer pequeño publicado ronda 10,3 M de parámetros; aun recortado a 2–4 bloques añade atención y kernels nuevos. | Presupuesto de tamaño y latencia; sin validación en un modelo Code128 tan pequeño. | Después de CRNN/TCN, no como primer intento. |
| 5 | **BiMamba / ConMamba-CTC** | Mamba selectivo reduce el costo de contexto largo y ConMamba [7] mejora a Conformer en ASR; Mamba en habla [8] muestra que el híbrido con Conformer es más fuerte que Mamba aislado. | Los modelos publicados rondan 31,6 M de parámetros y exigen kernels de scan; a T=320 la ventaja de longitud no aparece y el cliente JS/WebGPU tendría que implementar el scan. | Costo, dependencia de runtime y poca evidencia con datos pequeños; no es una opción de navegador inmediata. | Investigación futura, no reentrenamiento actual. |

B2 (CNN-CTC sin cabeza auxiliar) no cuenta como familia separada: es el gemelo congelado
que acompaña a D2 en la política de acuerdo. Se conserva para comparar falsos positivos
y no se reemplaza en este intento.

## Mejoras de entrenamiento que acompañan al ganador

La literatura reciente respalda mejoras que no cambian la arquitectura desplegada:

- **CR-CTC** [9] regulariza dos vistas aumentadas del mismo perfil con una pérdida de
  consistencia bidireccional. En ASR mejora la tasa de error sin agregar parámetros de
  inferencia. Es una hipótesis trasladable a Code128, no un resultado del dominio.
- **Reequilibrar el contenido sintético** hacia cadenas imprimibles arbitrarias ataca
  el fallo medido: el control de 600 cadenas aleatorias aceptaba solo 12 exactas con
  0 FP en `.15`. Se aumenta la proporción de etiquetas arbitrarias sin usar val/test.
- **Decodificación selectiva calibrada** con entropía Tsallis [10] y calibración a nivel
  de secuencia [11] puede reducir falsos positivos sin reentrenar el encoder. Debe
  calibrarse en validación y reportar cobertura y riesgo, no solo exactitud.

## Selección y receta del próximo intento

**Selección: D2 (CNN-CTC con cabeza auxiliar de perfil) como mejor modelo para
reentrenar, junto con B2 congelado para el acuerdo.** Es la opción con evidencia directa
de lectura en Code128, la única ya validada en el navegador y la que muestra el mejor
desempeño individual en test y held-out. Las alternativas arquitectónicas no tienen
evidencia Code128 y añaden costo de despliegue.

Receta registrada para D3 sobre `2026-12-30.18`:

1. Inicializar desde los pesos exportados de D2; conservar 48 canales, `T=320`,
   108 clases y la cabeza auxiliar de perfil.
2. Entrenar 12 épocas con AdamW, lr `2e-4`, coseno, lote 128 y semilla fija.
3. Usar los 1 783 perfiles reales de train con 24 copias aumentadas por perfil
   (desplazamiento y ruido) y 52 000 sintéticos: 26 000 cadenas imprimibles
   arbitrarias, 16 000 de baja resolución y 10 000 de la distribución base. Val y test
   nunca se aumentan.
4. Conservar la pérdida CTC sobre `[inicio, datos, checksum, parada]` y el peso
   `0,5 × (BCE + 0,3 × L1)` de la cabeza auxiliar.
5. Evaluar D3 solo y con B2 congelado; calibrar el umbral en validación para una tasa
   de FP no mayor que la línea base y reportar val, test y held-out. No sustituir los
   pesos desplegados hasta que exista una mejora verificada.

## Límites

- No se encontró un estudio peer-reviewed que compare estas arquitecturas sobre
  perfiles Code128 de 640 muestras; la comparación de arquitecturas es indirecta.
- La evidencia de CR-CTC, confianza selectiva y calibración proviene principalmente de
  ASR y reconocimiento de texto; sus ganancias en Code128 deben medirse.
- Los perfiles reales nuevos son pocos (16 perfiles, todos train) y no sustituyen una
  validación externa amplia.
- Las métricas de `.18` de esta evaluación usan Python; la paridad exacta con la ruta
  JS/WebGPU debe verificarse al exportar cualquier checkpoint que pase la validación.

## Fuentes

1. Shi, Bai y Yao, *An End-to-End Trainable Neural Network for Image-Based Sequence
   Recognition and Its Application to Scene Text Recognition*, arXiv:1507.05717,
   DOI 10.1109/TPAMI.2016.2646371.
2. Pagès-Gallego y de Ridder, *Comprehensive benchmark and architectural analysis of
   deep learning models for nanopore sequencing basecalling*, Genome Biology 24:83
   (2023), DOI 10.1186/s13059-023-02903-2.
3. Zeng et al., *Causalcall: Nanopore Basecalling Using a Temporal Convolutional
   Network*, Frontiers in Genetics (2020), DOI 10.3389/fgene.2019.01332.
4. Kriman et al., *QuartzNet: Deep Automatic Speech Recognition with 1D Time-Channel
   Separable Convolutions*, arXiv:1910.10261.
5. Gulati et al., *Conformer: Convolution-augmented Transformer for Speech
   Recognition*, arXiv:2005.08100.
6. Zhu, *SqueezeCall: nanopore basecalling using a Squeezeformer network*, GigaByte
   (2025), DOI 10.46471/gigabyte.148.
7. Jiang et al., *Speech Slytherin: Examining the Performance and Efficiency of Mamba
   for Speech Separation, Recognition, and Synthesis*, arXiv:2407.09732.
8. Zhang et al., *Mamba in Speech: Towards an Alternative to Self-Attention*,
   arXiv:2405.12609.
9. Yao et al., *CR-CTC: Consistency Regularization on CTC for Improved Speech
   Recognition*, arXiv:2410.05101 (ICLR 2025).
10. Laptev y Ginsburg, *Fast Entropy-Based Methods of Word-Level Confidence Estimation
    for End-to-End ASR*, DOI 10.1109/SLT54892.2023.10022960.
11. Slossberg et al., *On Calibration of Scene-Text Recognition Models*,
    arXiv:2012.12643.
12. Do et al., *Smart Inference for Multidigit Convolutional Neural Network based
    Barcode Decoding*, arXiv:2004.06297, DOI 10.1109/ICPR48806.2021.9412707.
