# Bitácora de experimentos: restauración de códigos con webcam

Esta bitácora registra cada intento de datos, modelo y decodificador del lector de
códigos. Sirve para saber qué se probó, qué commit y modelo se usaron, qué se adaptó, qué
métricas salieron y por qué se conservó o descartó un cambio. También registra los
fracasos: un experimento descartado es información útil y no se borra.

## Enfoque vigente: decodificación directa del perfil a texto (2026-12-30)

La forma vigente de modelar el lector de guías es la **decodificación directa**: un modelo
recibe el perfil 1D de 640 muestras extraído de la cámara y devuelve directamente la
secuencia Code128 y el texto. La salida se juzga por la lectura y por sus falsos
positivos, no por parecerse a un perfil restaurado. Restaurar el perfil y después
decodificarlo pertenece a la cadena histórica y no es el criterio para seleccionar
modelos nuevos.

```mermaid
flowchart LR
  P[Perfil 1D de 640 muestras] --> D[Modelo decodificador directo]
  D --> G[Beam con gramática Code128B y checksum]
  G --> T[Texto y puntaje]
  B[Red B] --> A[Acuerdo o umbral calibrado]
  D --> A
```

Criterios de selección:

- Los candidatos comparados deben producir texto desde el perfil de cámara; un modelo que
  solo restaura píxeles no entra en la comparación.
- La métrica primaria es la lectura exacta. También se miden falsos positivos válidos por
  checksum pero con texto incorrecto, desempeño en validación, test y videos retenidos,
  tamaño del modelo y costo de inferencia en el navegador.
- La política de acuerdo y umbral se calibra en validación; el test y los videos retenidos
  no se usan para elegir el checkpoint ni el umbral.
- La cadena U-Net anterior se conserva solo como respaldo de reversión y como control
  histórico; no define la arquitectura de los modelos nuevos.

El punto de partida es el lector directo CTC 1D: las redes B2 y D2 procesan el perfil
normalizado y el beam restringido por Code128B, checksum y parada produce el texto. D2
(CNN-CTC con cabeza auxiliar de perfil) es el mejor modelo individual en test y videos
retenidos, y el acuerdo B2+D2 es la política que controla los falsos positivos. El
dataset vigente es `2026-12-30.18` (2 270 perfiles reales de 23 videos; 1 783 train /
270 val / 217 test). El reentrenamiento de D2 sobre `.18` se documenta en E36: los
reintentos D3, D3b y D3c no superaron la línea base en validación y B2+D2 sigue
desplegado.

<!-- HEADLINE-COMPARATIVA-INICIO -->
## Headline: comparativa del lector (actualizado 2026-12-30)

La comparativa vigente se midió sobre el dataset `2026-12-27.15` (2 173 perfiles
reales de 20 videos; 1 699 train / 264 val / 210 test; E29) y compara la cadena
anterior con la rama directa CTC 1D. El dataset vigente es `2026-12-30.18` (2 270
perfiles reales de 23 videos; 1 783 train / 270 val / 217 test; E34–E35), que añade
dos capturas de `/developer`; las métricas de la tabla histórica siguen medidas sobre
`.15` y la línea base vigente sobre `.18` está en E36. **L0 app** es la
U-Net 32 con receta v22 reentrenada sobre `.15`
(E30) y evaluada con el lector completo de la app (candidatos duros y blandos), que
lee 102/264 en val, 64/210 en test y 11/65 en los nuevos held-out. **B** y **D** son
redes CTC 1D sobre el perfil crudo de 640 muestras (E31); **B2** y **D2** continúan
otras 12 épocas hasta 24. **Acuerdo B2+D2** aplica la política de E32: acepta si los
dos beam devuelven el mismo texto o si el mejor puntaje normalizado supera `-0,316`,
umbral fijado en `val` para una tasa de FP no mayor que la de L0 (5/264). **Nuevos
held-out** son los 65 perfiles de validación/test de los cinco videos posteriores a
`.12` (tres del 2026-12-26 y las dos capturas de `/developer`). **Macro video** es la
media de lectura exacta por video. **FP** es una lectura Code128 válida por checksum
pero con texto incorrecto.

| Modelo | Params | MB | Val 264: exactos / FP | Test 210: exactos / FP | Nuevos held-out 65: exactos / FP | Macro video test / held-out |
|---|---:|---:|---:|---:|---:|---:|
| **L0 app (U-Net 32 + decodificador app)** | 918 465 | 3,67 | 102 (38,6 %) / 5 | 64 (30,5 %) / 8 | 11 (16,9 %) / 2 | 0,369 / 0,110 |
| B beam | 406 140 | 1,62 | 152 (57,6 %) / 30 | 102 (48,6 %) / 21 | 27 (41,5 %) / 7 | 0,446 / 0,419 |
| D beam | 409 693 | 1,64 | 164 (62,1 %) / 29 | 106 (50,5 %) / 30 | 30 (46,2 %) / 12 | 0,464 / 0,430 |
| B2 beam | 406 140 | 1,62 | 171 (64,8 %) / 21 | 106 (50,5 %) / 23 | 35 (53,8 %) / 6 | 0,462 / 0,508 |
| D2 beam | 409 693 | 1,64 | 170 (64,4 %) / 22 | 120 (57,1 %) / 22 | 38 (58,5 %) / 3 | 0,539 / 0,509 |
| **Acuerdo B2+D2 (umbral -0,316)** | 815 833 | 3,26 | **179 (67,8 %) / 5** | **117 (55,7 %) / 9** | **38 (58,5 %) / 1** | **0,507 / 0,532** |

**Modelo vigente: acuerdo B2+D2** (dos modelos CTC 1D de 406 140 y 409 693
parámetros; 3,26 MB frente a 3,67 MB de L0 y a la cadena anterior). En la medición
histórica `.15`, sobre val+test+held-out (539 perfiles) lee 334 exactos (62,0 %) frente
a 177 (32,8 %) de L0; los FP totales empatan 15/539 (2,78 %) con L0 app (val 5 vs 5,
test 9 vs 8, held-out 1 vs 2). Bajo el umbral calibrado solo en validación, el conjunto
gana y la diferencia de test es de un perfil. La corrida JS pura desde `x_raw` (E32)
mueve test a 119/210 con FP 10 y deja val y held-out iguales; el total de FP queda
16/539 frente a 15/539 de L0.

**Línea base reevaluada sobre `2026-12-30.18` (E36):** el par B2+D2 se mantiene como
modelo vigente. Los reintentos D3 con más datos y tres mezclas de entrenamiento no
superaron la línea base en validación y quedaron descartados; no se cambiaron los pesos
desplegados.

| Modelo | Params | Val 270: exactos / FP | Test 217: exactos / FP | Held-out 78: exactos / FP |
|---|---:|---:|---:|---:|
| B2 | 406 140 | 172 / 26 | 108 / 27 | 35 / 12 |
| D2 | 409 693 | 171 / 30 | 121 / 24 | 38 / 10 |
| **Acuerdo B2+D2 (umbral -0,2018)** | 815 833 | **169 / 4** | **111 / 4** | **36 / 5** |
| D3 (mezcla arbitraria, acuerdo) | 815 833 | 167 / 4 | 119 / 8 | 36 / 3 |
| D3b (mezcla original, acuerdo) | 815 833 | 164 / 4 | 116 / 5 | 37 / 3 |
| D3c (4 épocas, lr 1e-4, acuerdo) | 815 833 | 168 / 5 | 120 / 9 | 35 / 4 |

![Línea base y reintentos del lector CTC directo](evidencia/lector-ctc-linea-base-reintentos-2026-12-30.png)


Límites de la comparativa `.18`: los perfiles nuevos son solo de entrenamiento, la
lectura se midió en Python con el beam equivalente al lector JS y los reintentos no
se exportaron porque no superaron validación. En la tabla histórica `.15`, `07-28-18`
sigue con lectura baja (1/5 en held-out); las capturas `3ffbdc91` (2/9) y `07-28-49`
(8/20) quedan detrás de `07-29-19` (21/25) y `bd2c9e06` (6/6). **C3** (clasificador 107
símbolos) no se implementó porque B/D funcionan; **C4** (Transformer) queda diferido; el
oráculo de geometría (E30) descartó la rama A/C2.

![Comparativa del lector directo CTC 1D frente a L0](evidencia/lector-ctc-comparativa-2026-12-27.png)

<details>
<summary>Comparativa histórica de restauración U-Net (E21–E24, dataset 2026-12-26.13)</summary>

La tabla y la gráfica comparan los modelos y variantes evaluados con el mismo
protocolo de robustez y generalización (detalle en E20–E22). **Bits limpio** es la
precisión de bits en el test real (208 perfiles); **mCA** es la precisión media sobre
la rejilla de 23 corrupciones; **mCE** es el error medio de corrupción (menor es
mejor); **Peor corrupción** es la mínima precisión sobre todas las condiciones;
**Peor video** y **Peor etiqueta** son la mínima precisión por grupo; **Bits nuevos**
es la precisión en los 251 perfiles de los tres videos del 2026-12-26 con el modelo
estándar (entrenado con ellos); **Dominio nuevo** es la precisión en esos mismos
perfiles con el modelo entrenado solo con los videos viejos; **ECE** y **AURC**
miden calibración y riesgo selectivo (menor es mejor); **Compuesta** es el promedio de
Bits limpio, mCA, Peor
corrupción, Peor video, Peor etiqueta, Dominio nuevo y DSR limpio; **DSR** es la tasa de
decodificación real con el decodificador blando de la app en un subconjunto
estratificado; **F1 test 48** es `2·TP / (2·TP + FP + FN)` sobre esos 48 perfiles
(TP = acierto, FP = texto incorrecto, FN = no leído o incorrecto); **FP** son lecturas
válidas pero incorrectas.

| Modelo | Params | Bits limpio | mCA | mCE | Peor corrupción | Peor video | Peor etiqueta | Bits nuevos | Dominio nuevo | ECE | AURC | Compuesta | DSR limpio | F1 test 48 | DSR combinado | FP |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| U-Net 32 | 918,465 | 0.8344 | 0.7855 | 0.2145 | 0.7000 | 0.7739 | 0.7937 | 0.8802 | 0.7998 | 0.0337 | 0.1054 | 0.7440 | 0.521 | 0.676 | 0.000 | 0.021 |
| U-Net 48 | 2,065,057 | 0.8339 | 0.7841 | 0.2159 | 0.6964 | 0.7662 | 0.7917 | 0.8819 | 0.8058 | 0.0325 | 0.1057 | 0.7368 | 0.479 | 0.639 | 0.000 | 0.021 |
| U-Net 24 dilatada | 517,009 | 0.8307 | 0.7850 | 0.2150 | 0.6980 | 0.7664 | 0.7887 | 0.8762 | 0.8017 | 0.0304 | 0.1081 | 0.7297 | 0.438 | 0.600 | 0.000 | 0.021 |
| U-Net 24 + alta frec. | 517,177 | 0.8301 | 0.7814 | 0.2186 | 0.7006 | 0.7659 | 0.7887 | 0.8724 | 0.7974 | 0.0295 | 0.1111 | 0.7228 | 0.396 | 0.559 | 0.000 | 0.021 |
| TCN 64 | 263,745 | 0.8273 | 0.7829 | 0.2171 | 0.7052 | 0.7590 | 0.7835 | 0.8759 | 0.8241 | 0.0259 | 0.1084 | 0.7224 | 0.375 | 0.537 | 0.000 | 0.021 |
| U-Net 24 + bordes | 517,009 | 0.8277 | 0.7812 | 0.2188 | 0.6988 | 0.7613 | 0.7864 | 0.8709 | 0.7963 | 0.0269 | 0.1113 | 0.7181 | 0.375 | 0.545 | 0.000 | 0.000 |
| U-Net 24 | 517,009 | 0.8258 | 0.7801 | 0.2199 | 0.7005 | 0.7593 | 0.7839 | 0.8717 | 0.7926 | 0.0310 | 0.1149 | 0.7108 | 0.333 | 0.500 | 0.000 | 0.000 |
| Clásico Wiener | 0 | 0.6205 | 0.6188 | 0.3812 | 0.5904 | 0.5312 | 0.5312 | 0.6554 | 0.6554 | 0.0000 | 0.3742 | 0.5913 | — | — | — | — |
| v19 producción (referencia) | 517,009 | 0.8183 | 0.7728 | 0.2272 | 0.6953 | 0.6852 | 0.6852 | 0.7805 | 0.7805 | 0.0539 | 0.1361 | 0.6696 | 0.250 | 0.393 | 0.000 | 0.021 |

**Ganador por robustez compuesta: U-Net 32** (`unet32`),
con Compuesta 0.7440, mCA 0.7855, Peor corrupción
0.7000, Peor video 0.7739, Peor etiqueta
0.7937 y Dominio nuevo
0.7998. DSR limpio en el
subconjunto: 0.521 (FP 0.021; F1 0.676).

> **Datos vigentes:** el dataset `2026-12-30.18` incorpora dos capturas de
> `/developer` con 16 perfiles reales nuevos (total 2 270 reales; 1 783 train /
> 270 val / 217 test; E34–E35). La tabla y la gráfica siguen medidas sobre
> `2026-12-26.13` (208 test y 251 perfiles nuevos); no se reentrenó ningún modelo en
> este cambio, así que las métricas de modelos para los splits `.14` a `.18` quedan
> provisionales hasta el próximo entrenamiento.

![Comparativa de robustez y generalización de los modelos de restauración](evidencia/restauracion-robustez-2026-12-26.png)

### Iteración v22: fine-tune para baja resolución (E23–E24)

El benchmark anterior entrena desde cero. Después se afinó U-Net 32 con 12 000
sintéticos de módulos `0,75–1,3 px` y 24 copias extra de los 201 perfiles nuevos de
train (E23). v22 mantiene el test casi idéntico y mejora la lectura de los videos
nuevos; se adopta como primer modelo de la cadena `v22 → v21 → base → v19 → v17 →
v12 → v11 → v9`, con `corteFuerte = 0,030` y una segunda pasada `{wMin: 0,7,
umbral: 0,03}` cuando la primera no devuelve lectura (E24).

| Modelo | Bits test | mCA | Peor corrupción | Nuevos held-out (modelo) | Nuevos 251 (dos pasadas) | Test 48 (cadena) | F1 test 48 (cadena) | FP test cadena | FP nuevos 251 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| v21 (U-Net 32) | 0.8344 | 0.7855 | 0.7000 | 8/50 (16 %) | 28/251 (11,2 %) | 34/48 | 0.791 | 4 | 4 |
| **v22 (U-Net 32 baja res.)** | 0.8343 | 0.7851 | 0.6979 | 10/50 (20 %); 11/50 con dos pasadas | 38/251 (15,1 %) | 35/48 | 0.814 | 3 | 4 |

Las lecturas se concentran en `07-28-49` (IA0096322190): 38 de 98 cuadros; `07-28-18`
(1005) y `07-29-19` (STI1) siguen en 0. El límite sigue: 11/50 held-out y 38/251 en
los videos nuevos; la precisión de bits global (~0,88) incluye el fondo y no equivale
a lectura exacta. El siguiente paso es burst 1D o un decodificador guiado por
plantilla/geometría.

</details>
<!-- HEADLINE-COMPARATIVA-FIN -->

## Regla de mantenimiento

1. Todo intento se anota aquí **en el mismo commit** que añade o cambia código, datos,
   modelo o función de evaluación. Si el ajuste se hace en varios pasos, cada paso que
   produce una medición nueva se commitea y se anota.
2. Cada entrada incluye: fecha, commit, dataset/version, modelo y checkpoint, referencia
   o idea de partida, adaptación realizada, métricas, resultado observado y decisión
   (`keep`, `descartado`, `bloqueado`).
3. Los experimentos sin commit propio anteriores a esta regla se listan como
   **históricos sin commit de modelo** y se conservan aquí para no perder trazabilidad;
   sus artefactos locales viven en `ignored/` y no se versionan.
4. Si se cambia el dataset, se actualiza también `datasets/escaneo-guias/manifest.json`
   y se ejecuta `python datasets/escaneo-guias/validar.py`.
5. Ningún experimento se valida con cuadros de `train`; los splits de validación son por
   video y tiempo. Una mejora que rompe una guía simple o un caso histórico se descarta
   o se compensa con un respaldo explícito.
6. El **headline** de esta bitácora (tabla comparativa y gráfica de robustez y
   generalización) se actualiza en el mismo commit que añade o cambia un modelo, un
   dataset, una métrica o un experimento comparable. Debe reflejar el modelo vigente y
   las métricas más recientes; si faltan mediciones, se marca como provisional en vez
   de dejar la tabla anterior como actual.

## Línea de versiones

```mermaid
flowchart LR
  P[Prototipo offline PSF/beam] --> V2[v2 · d10584a]
  V2 --> V3[v3 · f5ad8d9]
  V3 --> V4[v4-v7 · prueba, sin commit de modelo]
  V7[v7 · ajuste robusto] --> V8[v8 · eaf072e]
  V8 --> V9[v9 · 637b004]
  V9 --> V10[v10 · descartado]
  V9 --> V11[v11 · e8d2276]
  V11 --> V12[v12 · este commit]
  V12 --> V17[v17 · este commit]
  V17 --> V18[v18/v19 · dataset .8]
  V18 --> V20[v20 · descartado]
  V18 --> V21[v21 · este commit]
  V21 --> V22[v22 · este commit]
  V22 --> PROD[Producción: v22 → v21 → base → v19 → v17 → v12 → v11 → v9]
  D1[Dataset .1 · 91 perfiles] --> V8
  D3[Dataset .3 · 254 perfiles] --> V9
  D4[Dataset .4 · 345 perfiles] --> V11
  D5[Dataset .5 · 482 perfiles · 17-31-53] --> V12
  D6[Dataset .6/.7 · 766 perfiles · 20-55-16] --> V17
  D7[Dataset .8 · 1003 perfiles · 22-07-31] --> V18
  D8[Dataset .9 · 1186 perfiles · 22-33-30] --> V20
  D9[Dataset .10 · 1337 perfiles · 19-12-39] --> DATOS
  D10[Dataset .11 · 1551 perfiles · 14-22-14/46] --> DATOS
  D11[Dataset .12 · 1821 perfiles · 21-39-53/11/49] --> DATOS
  D12[Dataset .13 · 2072 perfiles · 07-28-18/49/19] --> V22
  D13[Dataset .14 · 2129 perfiles · captura developer 48921117900] --> DATOS
  D14[Dataset .15 · 2173 perfiles · captura developer 798861009405001] --> DATOS
  D15[Dataset .16 · 2254 perfiles · captura developer 3272113006] --> DATOS
  D16[Dataset .17 · 2257 perfiles · captura developer 48941956856] --> DATOS
  D17[Dataset .18 · 2270 perfiles · captura developer 48921117494] --> DATOS
```

La ruta rápida de producción usa v22 y candidatos soft de umbral ampliado para el
consenso por carácter; la secuencia de respaldo prueba v21, base histórico, v19, v17,
v12, v11 y v9 y solo pasa al siguiente si el anterior no da una lectura fuerte. Esta
selección secuencial existe para conservar los casos simples y evitar regresiones entre
videos.

## Métricas y criterios de comparación

- **Pérdida de validación**: BCE + 0,3 × L1 sobre probabilidad de barra por píxel.
- **Precisión de bits**: proporción de píxeles cuyo umbral 0,5 coincide con el perfil
  Code128 limpio en validación.
- **Lectura': proporción de perfiles reales cuyo texto esperado aparece en los
  candidatos del modelo y del decodificador. Se mide por video y por etiqueta.
- **Falsos positivos**: texto válido para Code128 pero incorrecto; se controla con
  checksum, validación de formato, residuo del decodificador soft y consenso de dos
  cuadros o consenso por carácter.
- **QA de interfaz**: tiempo desde clic hasta que aparece la guía, si se vio el indicador
  verde y errores de consola en Chromium.

## Entradas históricas

### H0. Prototipo sin red neuronal: PSF, promedio de filas y beam decoding

- **Fecha**: 2026-12-16, anterior a `d10584a`.
- **Commit**: sin commit de modelo; scripts y resultados en
  `ignored/research167_v2b/` y `ignored/restauracion_proto/`.
- **Datos**: video `ignored/test_material/2026-12-16 07-25-38.mp4`, recorte de cámara
  640×480 en `(618,319)`, groundtruth `48751783997`, `JTC000272949224` y
  `JTC000282490061`.
- **Idea de partida**: estimar la PSF con plantilla Code128, promediar filas alineadas
  y decodificar con beam/DP sobre símbolos.
- **Resultados**: `zxing-cpp` 0/1931 cuadros; lector propio 0; `48751783997` decodificó
  exacto en el cuadro 6,8 s con geometría/PSF ajustadas. `JTC000272949224` quedó en
  `JTC000272949184` (dos dígitos distintos) y `JTC000282490061` no tuvo lectura fiable
  (sigma PSF 4,7–5,2 px sobre módulos de 1,45 px).
- **Decisión**: `bloqueado` como solución general; se pasó a un modelo entrenado.

### H1. v2: primera U-Net 1D en el navegador

- **Commit**: `d10584a` (`feat(escaneo): restaurador 1D para códigos borrosos de webcam`).
- **Modelo**: `app/static/modelo_restauracion.{json,bin}`, `Restaurador1D`, 24 canales,
  517 009 parámetros; inferencia JS pura.
- **Datos**: 32 000 sintéticos con desenfoque moderado (módulos 1,15–3,0 px, sigma
  hasta 3,2 px) + 1 536 pares reales augmentados del video anterior; validación 2 000
  sintéticos.
- **Entrenamiento**: 45 pasos, AdamW, lr 2e-3, batch 192, BCE + 0,3 L1.
- **Métricas**: mejor validación 0,1335; precisión de bits 0,9621.
- **Resultado**: el lector con respaldo leyó `JTC000282490061` en la QA de Chromium
  (~1,7 s) y los tres perfiles de regresión; en los segmentos del video, 4/8, 6/11 y
  6/8 cuadros tuvieron lectura y el groundtruth fue el candidato más votado.
- **Límite**: falló en el video nuevo `11-37-41.mp4`, con desenfoque mucho mayor
  (sigma real 5–8 px) y en el video `14-39-59.mp4`.
- **Decisión**: `keep` como modelo base histórico.

### H2. v3: modelo de desenfoque fuerte y decodificador soft DP

- **Commit**: `f5ad8d9` (`feat(escaneo): restauración v3, decoder soft e indicador
  estable`). Los commits `f5ad8d9`, `43bf8ac`, `14ac2f8`, `fcdf035` y `71b7aab`
  contienen las correcciones de estabilidad, validación de pesos y reglas del lector.
- **Modelo**: `app/static/modelo_restauracion_v3.*`, 517 009 parámetros; inicializado
  desde cero con 24 canales.
- **Datos**: 32 000 sintéticos base + 16 000 sintéticos fuertes (sigma hasta 8 px,
  módulos 0,95–3,6 px), 64 pares reales del video anterior y 21 pares nuevos del video
  `11-37-41.mp4`; validación 3 500 sintéticos + 5 pares reales reservados. Split de
  entrenamiento con epochs 1–42, lr 2e-3.
- **Adaptación**: se añadió decodificador soft por verosimilitud sobre la salida de la
  red: estima la rejilla de módulos por fases de bordes, ajusta el origen inicial y
  decodifica con DP sobre el checksum módulo 103. Se añadió un umbral de residuo.
- **Métricas**: mejor validación 0,1682; precisión de bits 0,9435; en el video
  `11-37-41.mp4` el lector compuesto leyó 14/17 cuadros muestreados entre 39 y 55; QA
  Chromium leyó `JTC000282490061` en 2,84 s con verde y 0 errores.
- **Límite**: no leía los videos siguientes; algunos perfiles del video anterior
  necesitaban el modelo base, por lo que se conserva en secuencia.
- **Decisión**: `keep` como respaldo y base de la familia posterior.

### H3. Intentos descartados v4–v7 (históricos sin commit de modelo)

Estos entrenamientos se hicieron antes de la regla de commit por intento. Sus
checkpoints y logs están en `ignored/restauracion_proto/` y no se desplegaron.

| Modelo | Inicialización y datos | Entrenamiento | Mejor validación | Resultado | Decisión |
|---|---|---|---|---|---|
| v4 | `Restaurador1D(32)` desde cero, 48 000 sintéticos + reales augmentados; 55 424 train / 4 500 val | 30 épocas, lr 2e-3 | score 0,2795; bits 0,8933 (época 3) | 0/26 perfiles nuevos y 0/3 perfiles históricos | descartado |
| v5 | v3 fine-tune, dataset anterior con 55 424 train / 4 500 val | 12 épocas, lr 4e-4 | score 0,2905; bits 0,9142 (época 1) | perdió perfiles previos; no superó a v3 | descartado |
| v6 | v3 fine-tune con los 167 perfiles del video `11-37-41` + 48 000 sintéticos; 53 544 train / 3 500 val | 8 épocas, lr 3e-4 | val 0,1668; bits 0,9442 (época 1) | no mejoró la lectura de perfiles reales y perdió casos históricos | descartado |
| v7 | v3 fine-tune con perfiles reales de geometría robusta (`v4`/`v3`/antiguo) y 48 000 sintéticos; 50 496 train / 5 000 val | 16 épocas, lr 5e-4 | mejor val 0,2530; bits 0,9068 (época 1) | base útil para v8, pero insuficiente junto con el decodificador exacto | base de v8 |

## Entradas versionadas

### E1. v8: primer dataset versionado y lectura de las tres guías de `14-39-59`

- **Commit**: `eaf072e` (`feat(escaneo): dataset versionado y restaurador v8 para las
  tres guías`). La ampliación de bandas y consenso por carácter se registró en
  `75ef1cf`.
- **Dataset**: `2026-12-16.1`, `91` perfiles reales (`67 train / 15 val / 9 test`) en
  `datasets/escaneo-guias/`; 48 000 sintéticos; muestra pública MIT de 2 imágenes.
- **Modelo**: `app/static/modelo_restauracion_v8.*`, 517 009 parámetros; fine-tune de v7
  sobre 55 488 inputs de entrenamiento (48 000 sintéticos + reales augmentados) y
  validación con 78 reales / 15 pares reservados.
- **Entrenamiento**: 24 épocas, lr 8e-4, weight decay 1e-3; selección por score
  `0,5 · val_real + 0,5 · val_sintético`.
- **Métricas**: mejor época 3, score 0,3022; precisión real 0,8301; precisión
  sintética 0,9442. El decodificador soft restringido al alfabeto de guías y el consenso
  por carácter elevaron la lectura práctica.
- **QA**: video `14-39-59`, cuadros 38, 160 y 240 leídos en 3,71 s, 3,11 s y 3,05 s,
  con verde y 0 errores de consola.
- **Límite**: el video `16-38-59` y la webcam fija `17-08-34` seguían fallando.
- **Decisión**: `keep` como respaldo histórico; sustituido por v9 en la primera pasada.

### E2. v9: datos de `16-38-59` y split temporal

- **Commit**: `637b004` (`feat(dataset): 254 perfiles reales y modelo v9 para el video
  16-38-59`). El modelo se entrenó con el split anterior de 90 reales de train y 20 de
  validación; el dataset versionado en ese commit se amplió a 254 perfiles con split
  temporal (`172 train / 38 val / 44 test`) tras revisar la fuga por cuadros vecinos.
- **Modelo**: `app/static/modelo_restauracion_v9.*`, 517 009 parámetros; fine-tune de v8
  con 48 000 sintéticos + reales augmentados, 20 épocas, lr 6e-4.
- **Métricas**: mejor época 3, score 0,3135; precisión real 0,8211; sintética 0,9437.
  En la evaluación ampliada de val/test leyó 58/82 perfiles.
- **QA**: video `16-38-59`, cuadros 40, 160 y 240 leídos en 2,56 s, 3,75 s y 4,16 s,
  con verde y 0 errores.
- **Decisión**: `keep` como respaldo; se conserva porque recupera perfiles de videos
  anteriores que v11 pierde.

### E3. v10: ajuste con 254 perfiles; descartado

- **Artefacto**: `ignored/research167_proto/modelo_restaurador_v10.pt` (no versionado).
- **Commit**: sin commit de modelo; la medición se hizo antes de la regla de bitácora y
  se documenta aquí en el commit de esta bitácora.
- **Datos**: dataset `2026-12-16.3`, 172 train / 38 val; 48 000 sintéticos; 64 copias de
  augmentation por perfil real; 59 008 train / 4 260 val.
- **Entrenamiento**: fine-tune de v9, 16 épocas, lr 5e-4.
- **Métricas**: mejor época 1, score 0,2746; precisión real 0,8461; sintética 0,9434.
- **Resultado**: en el video `16-38-59` bajó a 32/63 perfiles leídos frente a 34/63 de
  v9 y en val/test 49/82 frente a 58/82.
- **Decisión**: descartado por sobreajuste al conjunto de entrenamiento y menor lectura
  en validación.

### E4. v11: webcam de escritorio con foco fijo (`17-08-34`)

- **Commit**: `e8d2276` (`feat(webcam): dataset de 345 perfiles y modelo v11 para foco
  fijo`).
- **Dataset**: `2026-12-16.4`, **345 perfiles reales** de cinco videos (`234 train / 52
  val / 59 test`), split temporal por video/etiqueta y `raw-material.json` con SHA-256
  de todo `ignored/test_material/`. Se añadieron 91 perfiles de la webcam.
- **Modelo**: `app/static/modelo_restauracion_v11.*`, 517 009 parámetros; fine-tune de
  v9 con 48 000 sintéticos + 234 reales × 48 copias de augmentation; 59 232 train /
  4 540 val; 14 épocas, lr 4e-4, weight decay 1e-3.
- **Métricas**: mejor época 1, score 0,2923; precisión real 0,8260; sintética 0,9441.
  En los 91 perfiles reales de la webcam leyó 47/91 frente a 13/91 de v9; en los
  cuadros de QA leyó las tres guías.
- **QA Chromium**: video `17-08-34`, cuadros 54, 140 y 294 leídos en 4,86 s, 4,17 s y
  5,23 s, con verde y 0 errores.
- **Regla de no regresión**: el lector prueba base → v11 → v9. La prueba automatizada
  exige los 13 perfiles de regresión de los cinco videos: históricos, `11-37-41`,
  `14-39-59`, `16-38-59` y `17-08-34`.
- **Decisión**: `keep` como primera pasada para webcam de escritorio.

### E5. v12: dataset `2026-12-16.5` y video `17-31-53`

- **Commit**: el commit que introduce esta entrada y el modelo
  `app/static/modelo_restauracion_v12.{json,bin}`.
- **Dataset**: `2026-12-16.5`, 482 perfiles reales de seis videos (`330 train / 73 val /
 79 test`); 137 perfiles nuevos del video `17-31-53` (59 de `48751783997`, 25 de
  `JTC000272949224`, 53 de `JTC000282490061`) con criterio de calidad explícito para
  este dominio (`width >= 220 px`, `nr >= 12`, `corr_hp >= 0.35`, `corr_xy >= 0.28`,
  `w >= 1.1`). Se añadieron `raw-material.json`, muestras `v8-cuadro-*` y la validación
  actualizada.
- **Modelo**: `Restaurador1D(24)`, 517 009 parámetros, inicializado desde v11; 330
  reales × 48 copias de augmentation + 48 000 sintéticos = 63 840 entradas de train y
  4 960 de validación; 14 épocas, lr 4e-4, weight decay 1e-3; semilla 51/53.
- **Métricas**: mejor época 1, score 0.3066; precisión real 0.8257; precisión sintética
  0.9435. El mejor checkpoint se eligió por score de validación real+sintética.
- **Cambios de decodificador y extracción**: bandas con recorrido horizontal completo y
  rango vertical 70–420; alineación de filas con desplazamiento máximo de 24 px;
  decodificador soft con opción de longitud forzada para votación por carácter y umbral
  ampliado `0.075` en la ruta rápida; se conserva la secuencia de respaldo base/v11/v9.
- **QA Chromium**: cuadros 80, 280 y 456 del video, leídos en 2,40 s, 2,66 s y 2,66 s,
  verde y 0 errores (`restauracion-v12-qa-chromium.json`). La lectura en video continuo
  depende del consenso temporal; los cuadros muy degradados no se leen aislados.
- **Decisión**: `keep` para la ruta rápida de la webcam.

### E6. v13: especialista de dominio v8; descartado

- **Commit**: sin checkpoint versionado; entrenamiento local
  `ignored/restauracion_proto/train_v13.py`, log `train_v13.log`.
- **Datos**: perfiles v8 train/val del split temporal (`96/21`), 48 000 sintéticos
  fuertes+base; augment fijo 80 copias por perfil.
- **Entrenamiento**: inicializado desde v11, 28 épocas, lr 3e-4, 31 680 entradas.
- **Métricas**: mejor `valV8` 0.4683 / acc 0.8360 en época 1; en épocas posteriores
  subió a 0.5757 con acc 0.8371 (sobreajuste al conjunto real pequeño, sin mejora de
  validación sintética).
- **Decisión**: descartado; no se exporta. El fracaso se conserva para no repetir un
  especialista con augment fijo y validación escasa.

### E7. v14: fine-tune de alta calidad; descartado

- **Commit**: sin checkpoint versionado; entrenamiento local `train_v14.py`, log
  `train_v14.log`.
- **Datos**: perfiles v8 con `corr_xy >= 0.45` (67 train / 16 val), 28 000 sintéticos;
  augment online distinto por época (escala, desplazamiento, blur, contraste, ruido),
  semilla 61/91.
- **Entrenamiento**: inicializado desde v12, 20 épocas, lr 1.5e-4, 34 432 entradas por
  época.
- **Métricas**: mejor `valV8` 0.4266 / acc 0.8292 en época 1; empeoró después hasta
  0.4580 / 0.8333 en época 20. El error de validación no justificó sustituir v12.
- **Decisión**: descartado; no se exporta.

### E8. Experimentos de alineación multicuadro y consenso; conclusión de límites

- **Commit**: sin modelo versionado; prototipos en
  `ignored/research167_v8/{stack_restaurado.py,sim_fast2.js,sim_voto_force.js}` y
  artefactos de QA/branch en `ignored/`.
- **Idea**: alinear perfiles restaurados con escala/desplazamiento y promediarlos;
  el promedio con geometría conocida decodifica las tres guías (correlación 0.897–0.971
  frente al patrón limpio), pero la geometría estimada en navegador por fase de bordes
  falla en frames muy borrosos y el registro por correlación confunde perfiles.
  Se descartó la ruta de acumulador en producción porque agregaba latencia y un texto
  incorrecto podía repetirse desde un cuadro estático.
- **Alternativa conservada**: decodificador soft con umbral ampliado y consenso por
  carácter sobre candidatos de varios cuadros; respaldo multi-modelo.
- **Decisión**: experimento `bloqueado` para uso general; no se afirma lectura
  universal. Los datos y scripts quedan como pista para un futuro alineador con
  geometría de plantillas de start/stop.

### E9. v15: video 20-55-16 con split temporal contiguo

- **Artefacto**: `ignored/restauracion_proto/modelo_restaurador_v15.pt` (no versionado en app).
- **Datos**: dataset `2026-12-16.6` (482 previos + 299 perfiles del video nuevo,
  split contiguo 70/15/15); 540 train / 118 val / 16 épocas, lr 3e-4; iniciado en v12.
- **Métricas**: mejor score 0.3098 (val real 0.4505, acc 0.8181; sintética 0.1691,
  acc 0.9436); en el video nuevo la guía1 entrenaba pero val/test generalizaba mal
  (guía3 0/23 exactas por cuadro en val/test). En votación por frames del video, la
  guía2 mejoró de 0 a 11–12/24 y la guía3 quedó 0/23.
- **Decisión**: descartado como checkpoint productivo; sirvió para diagnosticar el
  cambio de dominio entre cuadros lejanos y cercanos.

### E10. v16: bloques temporales de 8 perfiles con guarda

- **Artefacto**: `ignored/restauracion_proto/modelo_restaurador_v16.pt` (no
  desplegado en app).
- **Datos**: `2026-12-16.7`, splits por bloques alternos de 8 perfiles con eliminación
  de vecinos inmediatos entre splits; 560 train / 102 val; v16 ep1 (mejor validación)
  y ep5 (más lectura en entrenamiento).
- **Métricas**: mejor score 0.3000 (val real 0.4309, acc 0.8323; sintética 0.1692,
  acc 0.9433). Guía1 val 12/17 exactas; guía2 train 28/65 y test 1/6; guía3
  train 3/61 (ep1) / 20/61 (ep5); el resto de la cadena no generalizaba aún a la
  guía3.
- **Decisión**: base para v17; no se usa en producción.

### E11. v17: entrenamiento con todos los perfiles del video nuevo

- **Commit**: el commit que añade `modelo_restauracion_v17.{json,bin}`, dataset `.7`,
  `decodificarLongitudAutomatica` y consenso ampliado.
- **Datos**: 614 reales de entrenamiento (todos los perfiles nuevos + train de videos
  previos), validación en 73 perfiles de videos viejos + 4 000 sintéticos; 32 000 +
  16 000 sintéticos y 48 copias de augmentation por real; inicializado desde v16 ep5,
  16 épocas, lr 3e-4.
- **Métricas**: mejor validación vieja+sintética 0.3133 en época 1; guía1 val/test
  exactas 12/17 y 6/13; guía2 test 1/6; guía3 val/test 2/6 y 3/6 exactas (antes 0/23).
  En votación de todos los frames del video: votos de caracteres exactos en las tres
  guías con ratio 0.89–1.0 usando candidatos de residuo ≤ 0.06.
- **Decisión**: `keep` como modelo principal.

### E12. Longitud automática, bandas rotatorias y consenso

- **Commit**: el mismo commit de v17.
- **Cambios**: `decodificarLongitudAutomatica` usa `costeInicio` + `costoParada` para
  elegir la longitud probable (159/281 top1, 151 exactos en el test offline); umbral
  de banda relativo 0.985 (recuerdo top4 269/284 vs 255/284); ventana rotatoria de 4
  bandas sobre 6; consenso por carácter con candidatos de residuo ≤ 0.075 y ventana
  de 14 s.
- **Simulación de video** (`autoresearch.sh`, stride 10): guía1 leída en 3 intentos,
  guía2 en 4, guía3 en 10; `wrongFirst=null`.
- **QA Chromium**: cuadros 0, 271 y 442 leídos en 3,78 s, 3,99 s y 2,32 s, verde y 0
  errores (`docs/qa/escaneo-webcam-167/restauracion-v13-qa-chromium.json`).
- **Literatura**: ver `outputs/deep-research-restauracion-2026-12-17.md` y su
  `.provenance.md`; inspirado en burst/multi-frame SR, edge-guided restoration y
  decodificación secuencial.
- **Decisión**: `keep`; siguiente límite es el burst 1D con registro subpíxel de
  perfiles y PSF estimada por cuadro.

### E13. v18: video `22-07-31` y dataset `2026-12-16.8`

- **Artefacto**: `ignored/restauracion_proto/modelo_restaurador_v18.pt` (ep1/val y
  ep5 para lectura).
- **Datos**: 237 perfiles nuevos del video `22-07-31` (250 antes de guarda de
  splits; 754 train / 126 val / 123 test en dataset total 1 003); entrenamiento con
  todos los perfiles de los dos videos nuevos + train de videos previos (851 reales),
  32 000 + 16 000 sintéticos, 48 copias de augmentation por real; iniciado desde v17,
  14 épocas, lr 2.5e-4.
- **Métricas**: mejor validación vieja+sintética 0.3174 (ep1). En el video nuevo,
  v18 ep5 lee por cuadro guía1 63/95 train y 12/12 val y 4/12 test; guía2 28/33 train
  y 4/6 val; guía3 36/66 train, 3/6 val y 1/7 test (v17: 18/95, 0/6, 3/66, 0/6, 0/7).
- **Simulación**: v18 ep5 lee las tres guías en 2, 7 y 19 intentos; ep1 no alcanzaba
  guía2/3 en el muestreo cada 1 s.
- **Decisión**: ep5 se usa como base de v19 por lectura del dominio nuevo; el tradeoff
  de validación vieja queda registrado.

### E14. v19: ajuste corto con validación de videos nuevos

- **Commit**: el commit que añade `modelo_restauracion_v19.{json,bin}`, dataset `.8`,
  QA v14 y documentación.
- **Datos/entrenamiento**: desde v18 ep5, 10 épocas, lr 1.5e-4, mismos 851 reales +
  sintéticos; validación = 126 perfiles de todos los videos (incluye los dos nuevos)
  para no optimizar solo el dominio viejo; test sigue fuera de validación.
- **Métricas**: mejor score 0.2737 en época 2; simulate video cada1s: guía1 en 2
  intentos, guía2 en 7 y guía3 en 10 intentos, `wrongFirst=null`.
- **QA Chromium**: cuadros 40, 300 y 515 leídos en 2,22 s, 2,14 s y 3,87 s, verde y
  0 errores; regresión `17-08-34` 3/3 con verde y 0 errores.
- **Decisión**: `keep` en producción.

### E15. v20: video `22-33-30` y dataset `2026-12-16.9`; descartado

- **Artefacto**: `ignored/research167_v11/modelo_restaurador_v20.pt` (no desplegado).
- **Datos**: 183 perfiles nuevos de `22-33-30` (65/35/91 antes de guarda; 61/35/87
  versionados) y total 1 186 reales (907 train / 144 val / 135 test); entrenamiento
  desde v19 con perfiles de los tres videos nuevos + videos previos, 8 épocas,
  lr 1.5e-4, 1 034 reales y sintéticos; validación con todos los `val`.
- **Métricas**: mejor score 0.2642 (época 3), pero en el video nuevo la tercera guía
  solo decodificó 3/72 en train con geometría verdadera, y la simulación de video no
  leyó las guías 2/3; el modelo no superó a v19.
- **Decisión**: descartado; el fallo queda registrado. El dataset se conserva con
  la limitación documentada.

### E16. Preproceso en tiempo real y fallback de bandas

- **Commit**: el commit que añade `mejorarCuadroGris`, la búsqueda de respaldo en
  bandas mejoradas y el dataset `.9`.
- **Método**: iluminación local Retinex-lite por caja, ganancia adaptativa por
  varianza local, unsharp 3×3 suave y estiramiento por percentiles; coste ~11–24 ms
  por cuadro 640×480. Se usa para detectar bandas solo cuando la pasada sobre el
  cuadro crudo no obtiene candidatos; los perfiles se siguen extrayendo del cuadro
  original para no romper la distribución del restaurador.
- **Medición**: sin fallback, la simulación del video `22-33-30` con v19 no leía la
  segunda guía; con bandas mejoradas la segunda se leyó en 16 intentos y la regresión
  del video `17-08-34` permaneció 3/3. La tercera guía sigue siendo el límite físico
  en cuadros de ~1 px/módulo.
- **Literatura**: `outputs/deep-research-restauracion-2026-12-17.md` actualizado con
  CLAHE/Retinex, RRNet, baja luz móvil, unsharp y enfoque en tiempo real.
- **Decisión**: `keep` como fallback y base para el futuro burst 1D.

### E17. Dataset `2026-12-17.10`: video `19-12-39` y guía `48849795524`

- **Commit**: el commit que añade el dataset `.10`, este documento y las pruebas.
- **Datos**: video `ignored/test_material/2026-12-17 19-12-39.mp4` (OBS 1920×1080@60,
  23,52 s, recorte de cámara 640×480 en `(618,319)`), etiqueta STI1 con Code128B
  `48849795524`; 163 perfiles pasaron el extractor robusto/filtro y 151 quedaron
  tras eliminar vecinos inmediatos entre splits (115 train / 18 val / 18 test).
  Total **1 337 perfiles reales** de diez videos (1 022 train / 162 val / 153 test).
- **Métricas**: validador de dataset OK; no se entrenó modelo en este intento
  (cambio solo de dataset y trazabilidad).
- **Decisión**: `keep`; la etiqueta nueva queda disponible para futuros
  entrenamientos y QA sin alterar el modelo desplegado.

### E18. Dataset `2026-12-18.11`: videos `14-22-14` y `14-22-46`

- **Commit**: el commit que añade el dataset `.11`, este documento y las pruebas.
- **Datos**: dos videos OBS 1920×1080@60 con una etiqueta STI1 cada uno:
  `2026-12-18 14-22-14.mp4` (24,35 s, guía `48856449971`) y
  `2026-12-18 14-22-46.mp4` (33,18 s, guía `48856449945`). Tras filtro de calidad
  y guarda de vecinos: 45 y 169 perfiles (214 nuevos), total **1 551 perfiles
  reales** de doce videos (`1 190 train / 189 val / 172 test`).
- **Métricas**: validador de dataset OK; no se entrenó modelo en este intento.
- **Decisión**: `keep`; nuevas guías disponibles para futuras evaluaciones y
  entrenamientos.

### E19. Dataset `2026-12-21.12`: videos `21-39-53`, `21-45-11` y `21-45-49`

- **Commit**: el commit que añade el dataset `.12`, este documento y las pruebas.
- **Datos**: tres videos OBS 1920×1080@60 con una etiqueta cada uno:
  `2026-12-21 21-39-53.mp4` (18,72 s, guía `48861231231`),
  `2026-12-21 21-45-11.mp4` (17,93 s, guía `48869477736`) y
  `2026-12-21 21-45-49.mp4` (25,58 s, guía `JTC000270453477`). Tras filtro de calidad
  y guarda de vecinos: 97, 90 y 83 perfiles (270 nuevos), total **1 821 perfiles
  reales** de quince videos (`1 412 train / 219 val / 190 test`).
- **Métricas**: validador de dataset OK; no se entrenó modelo en este intento.
- **Decisión**: `keep`; nuevas guías disponibles para futuras evaluaciones y
  entrenamientos.

### D0. Documentación y organización del dataset

- **Commit**: el commit que introduce esta bitácora (`git log --follow -- docs/experimentos-restauracion.md`).
- **Cambios**: se crea esta bitácora, se añade la regla a `AGENTS.md`, se actualiza el
  catálogo de raw material y se enlaza el dataset versionado.
- **Decisión**: `keep`; toda entrada futura debe actualizar este archivo y tener su
  propio commit.

### E20. Dataset `2026-12-26.13`: videos `07-28-18`, `07-28-49` y `07-29-19`

- **Commit**: el commit que añade el dataset `.13`, este documento y las pruebas.
- **Datos**: tres videos OBS 1920×1080@60 con una etiqueta cada uno:
  `2026-12-26 07-28-18.mp4` (18,13 s, guía `6942103171574`, 37 perfiles),
  `2026-12-26 07-28-49.mp4` (23,05 s, guía `IA0096322190`, 98 perfiles) y
  `2026-12-26 07-29-19.mp4` (26,03 s, guía `48886087118`, 116 perfiles). Tras
  filtro de calidad y guarda de vecinos: 251 perfiles nuevos, total **2 072
  perfiles reales** de dieciocho videos (`1 613 train / 251 val / 208 test`).
  Criterio propio para módulos de 0,8–1,0 px: `width >= 100 px`, `filas >= 5`,
  `corr_hp >= 0.36`, `corr_xy >= 0.30`, `w >= 0.8`.
- **Métricas**: validador de dataset OK; no se entrenó modelo en este intento.
- **Decisión**: `keep`; nuevas guías disponibles para el benchmark de robustez.

### E21. Benchmark de robustez y generalización (2026-12-26)

- **Commit**: el commit que añade este documento; los scripts del benchmark están en
  `scripts/restauracion/` (`benchmark_robustez.py`, `modelos_candidatos.py`,
  `comparar_robustez.py`, `decode_batch.js`), y los resultados y checkpoints en
  `ignored/research167_v15/`.
- **Dataset**: `2026-12-26.13`, 2 072 perfiles reales; test 208 perfiles y dominio
  nuevo 251 perfiles de los tres videos del 2026-12-26.
- **Protocolo**: se entrenaron desde cero 7 candidatos (U-Net 24, U-Net 32, U-Net 48,
  U-Net 24 + entrada de alta frecuencia, U-Net 24 con cuello dilatado, TCN 64 y U-Net
  24 + pérdida de bordes) con 48 000 sintéticos + 24 copias de los 1 613 perfiles de
  train, 10 épocas, AdamW con coseno y semilla 2026; validación 3 500 sintéticos +
  251 reales. Se añadieron el clásico Wiener (sin entrenamiento) y la referencia v19
  de producción (no reentrenada con el dataset `.13`). La rejilla de corrupciones
  tiene 23 condiciones (blur, ruido, baja resolución, contraste, desplazamiento,
  oclusión y combinada).
- **Resultados**: ver la tabla del headline. El mejor puntaje compuesto fue
  **U-Net 32** con 0.7440; el test limpio quedó en
  0.8344, mCA 0.7855, peor corrupción
  0.7000, peor video 0.7739, peor
  etiqueta 0.7937 y dominio nuevo
  0.7998. La referencia v19 de
  producción obtuvo 0.7728 de mCA y
  nan
  en dominio nuevo. El clásico Wiener quedó en
  0.6188 de mCA, con menor
  precisión absoluta pero sin degradación apreciable.
- **Límite de lectura**: en los 251 perfiles nuevos, el mejor modelo tiene 0/60
  aciertos exactos con el decodificador blando; incluso con la geometría verdadera el
  DP devuelve cadenas válidas pero incorrectas. La precisión de bits (~0,80–0,82 en
  dominio nuevo) no se traduce en lectura exacta porque los módulos miden 0,8–1,0 px
  y el estimador de geometría/decodificador no recupera la fase. Se añadió `wMin`
  opcional a `estimarGeometrias` (por defecto 1,15; probado desde 0,7) y la lectura
  sigue en 0/60; el siguiente paso es burst 1D o un decodificador guiado por
  plantilla/geometría.
- **Decisión**: `keep` para **U-Net 32**; se exporta como v21
  en la cadena de producción. Los demás candidatos quedan como referencia y los
  descartes se conservan para no repetir arquitecturas sin mejora.

### E22. v21: U-Net 32 como modelo principal (2026-12-26)

- **Commit**: el commit que añade `app/static/modelo_restauracion_v21.{json,bin}`,
  la generalización de `inferir` en `app/static/js/restauracion_barras.js`, este
  documento y las pruebas.
- **Modelo**: U-Net 32, 918,465 parámetros;
  checkpoint `ignored/restauracion_proto/modelo_restaurador_v21.pt`; exportado a
  `modelo_restauracion_v21.json` y `.bin`.
- **Cambios**: `Restaurador1D` acepta `in_ch` y `dil_bot`; `exportar_web.py` los
  escribe en el manifiesto; `inferir` lee `c`, `in_ch` y `dil_bot` del meta y calcula
  el canal de alta frecuencia cuando hace falta; se añade `inferirTCN` para el
  candidato TCN 64 y `wMin`/`wMax` opcionales a `estimarGeometrias`; `cargarModelos`
  prueba v21 primero y conserva la cadena de respaldo base → v19 → v17 → v12 → v11 → v9.
- **Métricas**: test limpio 0.8344; mCA 0.7855; peor
  corrupción 0.7000; peor video 0.7739;
  peor etiqueta 0.7937; dominio nuevo
  0.7998; ECE
  0.0337; AURC 0.1054; DSR limpio
  0.521 y FP 0.021.
- **QA**: `tests/test_restauracion_barras.py` en verde con los modelos históricos y
  el nuevo; `node --check` de `restauracion_barras.js` en verde.
- **Decisión**: `keep`; se conserva la cadena de respaldo y la evaluación de
  regresión de los fixtures históricos.

### E23. v22: fine-tune de U-Net 32 para baja resolución (2026-12-26)

- **Commit**: el commit que añade `app/static/modelo_restauracion_v22.{json,bin}` y
  este documento.
- **Datos**: 12 000 sintéticos con módulos `0,75–1,3 px` (semilla 20261228; el
  generador acepta `w_min`/`w_max` sin cambiar la muestra determinista por defecto) y
  24 copias extra de los 201 perfiles nuevos de train, sumados a 48 000 sintéticos
  base/fuerte y 38 712 reales aumentados; total 103 536 entradas de train. Validación:
  251 reales + 3 500 sintéticos + 1 500 de baja resolución.
- **Entrenamiento**: desde `unet32` (v21), 8 épocas, lr 2e-4, AdamW con coseno,
  semilla 20261230; mejor época 4, score 0,2261.
- **Métricas**: test limpio 0.8343 (v21 0.8344), mCA 0.7851 (v21 0.7855), peor
  corrupción 0.6979 (v21 0.7000), peor video 0.7628 (v21 0.7739), ECE 0.0361, AURC
  0.1035, bits nuevos 0.8867 (v21 0.8802). DSR en held-out nuevo (50): 10/50 con v22
  (FP 0) frente a 8/50 de v21 (FP 1); con dos pasadas 11/50 (FP 0). DSR en los 251
  perfiles nuevos: 38/251 con dos pasadas (FP 4) frente a 28/251 de v21; todas las
  lecturas corresponden a `07-28-49` (38 de 98 cuadros), mientras `07-28-18` (1005) y
  `07-29-19` (STI1) siguen en 0. Test 48 con la cadena: 35/48 (FP 3) frente a 34/48
  (FP 4) de v21. Contrapartida: leve caída en el test viejo sin cadena (55 vs 57 de
  208) y en peor video/ECE.
- **Decisión**: `keep`; v22 se adopta como primer modelo de la cadena `v22 → v21 →
  base → v19 → v17 → v12 → v11 → v9` (3,67 MB). El límite sigue: 11/50 held-out y
  38/251 en los videos nuevos; el siguiente paso es burst 1D o un decodificador
  guiado por plantilla/geometría.

### E24. Calibración de residuo y segunda pasada para módulos < 1,15 px (2026-12-26)

- **Commit**: el mismo de E23 (`app/static/js/restauracion_barras.js`).
- **Idea**: el decodificador blando usa `corteFuerte = 0,045` para decidir si un
  candidato bloquea el respaldo y `estimarGeometrias` busca `w >= 1,15 px`. En los
  perfiles nuevos (`w` 0,82–1,0 px) los aciertos tienen residuo ~0,018–0,030 y los
  falsos positivos ~0,033–0,048.
- **Cambios**: `corteFuerte` baja a `0,030` (un candidato con residuo 0,040 ya no
  bloquea el respaldo; los fixtures históricos quedan 13/13 con v22) y
  `decodificarPerfilRestaurado` intenta una segunda pasada `{wMin: 0,7, umbral:
  0,03}` si la primera no devuelve nada o su residuo supera 0,03, y conserva el
  candidato de menor residuo. Se conserva `fuerte = 0,048` y la búsqueda por defecto
  desde 1,15 px.
- **Métricas**: en los 251 perfiles nuevos, v22 pasa de 31 aciertos/0 FP con la
  pasada por defecto a 38 aciertos/4 FP con dos pasadas; en held-out 50, de 10/0 a
  11/0. En el test viejo (208) v22 mantiene 55/208 y sube FP de 2 a 3; con la cadena
  v22 + v21 + base + v19 + v17 + v12 + v11 + v9 el test 48 queda 35/48 (FP 3) y los
  nuevos held-out 11/50 (FP 2), todos de `07-28-49` (IA0096322190). Bajar el umbral a
  0,03 sobre `wMin=0,7` reduce los FP de 27 a 1 en los 251 nuevos frente a aceptar con
  0,048.
- **Decisión**: `keep`; se documenta el trade-off y se conserva la cadena de
  respaldo. El siguiente paso es burst 1D o un decodificador con plantilla/geometría.

### E25. Burst 1D con promedio de perfiles restaurados; descartado (2026-12-26)

- **Commit**: el mismo de E23; artefactos en `ignored/research167_v15/burstiter_*`.
- **Idea**: alinear cada perfil restaurado con su geometría `g`, iterar `x0`/`w` por
  correlación con el promedio y promediar por video; inspirado en burst/multi-frame SR.
- **Métricas**: en `07-28-49` (IA0096322190) la precisión de módulos del promedio
  iterado subió a 0,904 en held-out (20 cuadros) y 0,868 con los 98; sin embargo el
  perfil promedio no decodifica (el DP con geometría conocida devuelve una cadena
  incorrecta). En `07-28-18` (1005) y `07-29-19` (STI1) la precisión de módulos del
  burst quedó en 0,54–0,57, cerca de azar. El promedio de perfiles crudos dio
  0,50–0,56 en los tres videos.
- **Decisión**: `descartado`; el promedio de perfiles no sustituye la lectura por
  cuadro. Se conserva v22 + consenso temporal, que lee 11/20 cuadros held-out de
  `07-28-49`. Los videos `07-28-18` y `07-29-19` siguen bloqueados; el siguiente paso
  es un decodificador guiado por plantilla o superresolución con PSF por cuadro, no
  promedio directo.

### E26. Inferencia acelerada por WebGPU y workers de CPU (2026-12-26)

- **Commit**: el commit que añade `app/static/js/restauracion_worker.js`, los shaders
  WGSL y la ruta asíncrona en `app/static/js/restauracion_barras.js`, adapta
  `escaneo_barras.js` y declara la URL versionada del worker en las dos plantillas de
  portería; sin cambios en dataset ni en modelo.
- **Idea**: la U-Net 1D v22 de 918 465 parámetros tardaba `166 ms` por perfil en Node
  y varios cientos de milisegundos en Chrome; cuatro bandas por intento bloqueaban el
  hilo principal del escáner. La convolución 1D, GELU, sigmoide, max-pooling y
  concatenación con upsampling se trasladan a shaders de cómputo WebGPU; cuando no hay
  WebGPU, un pool de workers reparte las bandas entre los núcleos del CPU. El
  decodificador blando sigue en workers de CPU aunque la inferencia use GPU.
- **Adaptación**: `Restaurador1D` y `TCN1D` se construyen como grafos de operaciones
  con pesos subidos una vez por modelo y memorias de trabajo reutilizadas por forma;
  cada lote de perfiles se serializa en una cola de GPU y cada error de validación o
  dispositivo perdido cae a los workers. Los workers importan las URLs versionadas de
  `escaneo_barras.js` y `restauracion_barras.js`, cargan cada modelo bajo demanda y se
  limitan a `min(4, núcleos)` (`2` si `deviceMemory <= 2`). `escaneo_barras.js` usa
  `restaurarPerfilesAsync`, `decodificarBlandoAsync` y `restaurarCadenaAsync` con
  respaldo a la función síncrona.
- **Métricas**: Chrome headless sobre Windows, RTX 5070 Ti Laptop, 24 hilos, modelo
  v22 y cuatro perfiles de 640 muestras (medianas de varias corridas; evidencia en
  [`docs/qa/restauracion-aceleracion-374/`](qa/restauracion-aceleracion-374/README.md)).
  Restaurar un perfil: `159 ms` JS síncrono, `174 ms` worker de CPU, `4 ms` WebGPU.
  Restaurar cuatro perfiles: `670 ms` síncrono, `169 ms` con 4 workers, `15,6 ms` con
  WebGPU. Decodificar cuatro perfiles: `174 ms` síncrono, `78 ms` en workers. Cuadro
  completo (restaurar y decodificar cuatro bandas): `~844 ms` síncrono, `251 ms` con
  workers y `77 ms` con WebGPU. Diferencia máxima WebGPU frente a JS: `1,31e-6` en
  perfiles reales y menor que `1e-7` en U-Net sintética con dos canales de entrada y
  dilatación y en TCN con residuos; workers: `0`. Fixtures de regresión y
  `restaurarCadenaAsync` conservan las lecturas `48751783997`, `JTC000272949224` y
  `JTC000282490061`; `node --check` en verde en los tres JS.
- **Decisión**: `keep`; la ruta asíncrona sustituye a la síncrona en el escáner y la
  síncrona queda como respaldo exacto para Node y navegadores sin WebGPU ni workers.
  La cuantización int8 y WASM SIMD quedan como ideas si hiciera falta más latencia; no
  se usan porque WebGPU ya deja el intento por debajo del intervalo de `400 ms` y los
  workers cubren el CPU.

### E27. Estabilización de imagen por ráfaga para todos los lectores de códigos (2026-12-26)

- **Commit:** el de este cambio (rama `efsierraa/estabilizacion-imagen-2026-12-26`).
- **Fenómeno:** el pulso de quien sostiene la cámara mueve la etiqueta o el
  documento. El temblor fisiológico normal tiene un componente de `8–12 Hz`
  (Elble y Randall, 1976) y la sacudida de cámara se modela con componentes de
  `1–15 Hz` (Gavant et al., 2011). Cada cuadro de una ráfaga puede tener un
  desenfoque de movimiento distinto.
- **Referencias:** ráfaga alineada y fusionada en móviles (Hasinoff et al.,
  2016; Liba et al., 2019; Wronski et al., 2019; Lafenetre et al., 2023),
  acumulación de ráfaga de Fourier (Delbracio y Sapiro, 2015), comparación de
  mejor cuadro frente a multi-toma (Zhang y Carin, 2014), reconocimiento de
  códigos en vídeo (Kim, 2014; Sörös, 2015) y desenfoque de QR guiado por
  bordes o movimiento (Li et al., 2026; Shi et al., 2025; Zeng et al., 2026).
  El brief y la procedencia están en
  `outputs/deep-research-estabilizacion-imagen-2026-12-26.md` y su
  `.provenance.md`.
- **Banco:** `scripts/restauracion/bench_estabilizacion.js`, 36
  configuraciones × 21 evaluaciones = 756 ráfagas de 3 cuadros a 30 fps, guía
  Code128 sintética (módulo `1,6`/`2,0`/`2,4 px`, amplitud `2`/`4`/`6 px`,
  exposición `8`/`24 ms`, ruido σ=4, fondo liso o texturado). Se exige consenso
  de ≥2 filas de 5 y se cuenta como FP cualquier Code128 válido con otro texto.
- **Candidatos y métricas** (lectura exacta / FP / fallos; tiempo orientativo
  por ráfaga en Node sobre 640×360, sin decodificación):

| Candidato | Método | Exacta | Tasa | FP | Fallos | Costo |
|---|---|---:|---:|---:|---:|---:|
| `alineado_selector` | alinea y elige la fusión solo si supera en ≥2 % al cuadro más nítido | 576/756 | 76,2 % | 18 | 162 | ~16,4 ms |
| `nitido` | cuadro más nítido de los 3 | 574/756 | 75,9 % | 18 | 164 | ~0,2 ms |
| `alineado_subpixel` | alineación subpíxel + promedio ponderado | 532/756 | 70,4 % | 18 | 206 | ~19,0 ms |
| `alineado_top2` | alinea y promedia los 2 más nítidos | 527/756 | 69,7 % | 14 | 215 | ~14,7 ms |
| `alineado_ponderado` | alinea y pondera por nitidez | 500/756 | 66,1 % | 14 | 242 | ~16,3 ms |
| `alineado_medio` | alinea y promedia igual | 468/756 | 61,9 % | 12 | 276 | ~15,9 ms |
| `crudo` | un solo cuadro actual | 410/756 | 54,2 % | 14 | 332 | 0 ms |
| `promedio` | promedio de 3 cuadros sin alinear | 46/756 | 6,1 % | 2 | 708 | ~3,6 ms |
| `fba` | Fourier burst 1D por fila (p=2) | 42/756 | 5,6 % | 0 | 714 | — |

- **Resultado:** la ráfaga sube la lectura exacta de `54,2 %` a `75,9 %`
  (`nitido`) o `76,2 %` (`alineado_selector`); el selector conserva los 18 FP
  de `nitido` y el crudo tiene 14. A exposición de `24 ms` la brecha es
  `39,7 %` → `68,5 %`; con módulos de `1,6 px`, `39,7 %` → `61,1 %`. Las
  fusiones alineadas solas quedan en 61,9–70,4 %; FBA 1D y el promedio sin
  alinear quedan casi inhabilitados. Con el margen del 2 %, el selector mejora
  2 de 756 casos sobre `nitido` a cambio de registro y fusión; se conserva como método
  de alineación y respaldo cuando la fusión supera en nitidez al mejor cuadro.
  Gráfica: `docs/evidencia/estabilizacion-imagen-2026-12-26.png`.
- **Adaptación:** módulo `app/static/js/estabilizacion_imagen.js`
  (preferencia `vie_estabilizacion_imagen`, nitidez por gradientes, registro
  piramidal bloques + gradiente, fusión alineada con ROI). `EscaneoBarras`
  captura 3 cuadros por intento con el modo activo, usa el cuadro estabilizado
  para Code128, foco y restauración, y repinta el canvas para `BarcodeDetector`.
  La cámara de documentos (`identificacion.js`) hace la misma ráfaga antes de
  jsQR/PDF417/ZXing. En el respaldo QR con `html5-qrcode` de los visores,
  `jsQR` decodifica el cuadro estabilizado del canvas. El modo es independiente
  de `vie_restauracion_ia` (`con o sin modo experimental de IA`) y se aplica a
  todos los lectores de cámara: QR, barras, PDF417 y cédula.
- **Decisión:** `keep` de la estabilización por ráfaga con el selector alineado;
  `descartado` como método principal el promedio sin alinear, la fusión sin
  selector y FBA 1D en perfiles; el costo de la alineación queda justificado por
  el requisito de cubrir todos los lectores. Los límites (rotación, escala,
  desenfoque severo) quedan en `docs/escaneo-barras.md`.

### E28. Dataset `2026-12-27.14`: captura de `/developer` con etiqueta `48921117900`

- **Commit:** el commit que añade el dataset `.14`, el script
  `scripts/curar_captura_developer.py`, el módulo
  `scripts/restauracion/captura_developer.py`, este documento y las pruebas.
- **Datos:** captura local `3ffbdc91-bac5-4e41-946c-1c34a34c9ab9`
  (`captura-3ffbdc91-bac5-4e41-946c-1c34a34c9ab9.webm`, 25,148 s, 640×480,
  `video/webm`, SHA-256 `83e68b51e5978b32eed3a0cf98f8a79ab50e97646b4a8c007ee6fe7a90da9bd0`),
  etiqueta `48921117900` confirmada explícitamente por el mantenedor antes de la
  curación. La extracción encontró 58 perfiles; con el filtro de calidad y la guarda
  de vecinos quedaron 57 (48 train / 7 val / 2 test), tres muestras de cámara y el
  sidecar catalogado en `raw-material.json`. Total: **2 129 perfiles reales** de
  diecinueve videos (`1 661 train / 258 val / 210 test`). Criterio de calidad:
  `width >= 100 px`, `filas >= 5`, `corr_hp >= 0.36`, `corr_xy >= 0.30`, `w >= 0.8`.
- **Métricas:** `datasets/escaneo-guias/validar.py` en verde (2 129 perfiles, 62
  archivos verificados, muestra sintética reproducible); dry-run previo sin escritura;
  fila de `developer_captures` actualizada a `label_status = confirmada`,
  `dataset_version = 2026-12-27.14`; `tests/test_curacion_captura_developer.py` en
  verde. No se entrenó ni evaluó ningún modelo.
- **Decisión:** `keep` del dataset `.14` y del flujo de curación con confirmación
  humana obligatoria; las métricas de la tabla principal siguen siendo las de
  `2026-12-26.13` y quedan pendientes de actualizar con un reentrenamiento posterior.

### E29. Dataset `2026-12-27.15`: captura de `/developer` con etiqueta `798861009405001`

- **Commit:** el commit que añade el dataset `.15`, la documentación y la prueba del
  dataset actualizado.
- **Datos:** captura local `bd2c9e06-5225-4ab0-bcb7-488cf7763b81`
  (`captura-bd2c9e06-5225-4ab0-bcb7-488cf7763b81.webm`, 16,062 s, 640×480,
  1 444 801 bytes, SHA-256
  `f6abcfd02afd07fe846eb98e5047f3c495286cfb97649016e9e6317267cbccbd`), etiqueta
  `798861009405001` confirmada explícitamente por el mantenedor antes de la
  curación. La extracción encontró 46 perfiles; con el filtro de calidad y la guarda
  de vecinos quedaron 44 (38 train / 6 val / 0 test), tres muestras de cámara y el
  sidecar catalogado en `raw-material.json`. Total: **2 173 perfiles reales** de
  veinte videos (`1 699 train / 264 val / 210 test`). Criterio de calidad:
  `width >= 100 px`, `filas >= 5`, `corr_hp >= 0.36`, `corr_xy >= 0.30`, `w >= 0.8`.
- **Métricas:** `datasets/escaneo-guias/validar.py` en verde (2 173 perfiles, 65
  archivos verificados, muestra sintética reproducible); dry-run previo sin escritura;
  fila de `developer_captures` actualizada a `label_status = confirmada`,
  `dataset_version = 2026-12-27.15`; `tests/test_dataset_escaneo.py` actualizado y en
  verde. No se entrenó ni evaluó ningún modelo.
- **Decisión:** `keep` del dataset `.15`; las métricas de la tabla principal siguen
  siendo las de `2026-12-26.13` y quedan pendientes de actualizar con un
  reentrenamiento posterior.

### E30. Dataset `2026-12-27.15`: L0 (v22) reentrenada, oráculo de geometría y diagnóstico

- **Commit:** este commit; scripts y artefactos locales en
  `ignored/inferencia-directa/` (no versionado).
- **Datos:** `2026-12-27.15` (2 173 reales; 1 699 train / 264 val / 210 test) con
  `bench_data_v16.npz` (48 000 sintéticos + 24 copias de los 1 699 train; 352
  perfiles de los cinco videos nuevos, 65 de ellos held-out).
- **L0:** U-Net 32 con receta v22 (base v21, 12 000 sintéticos de baja resolución,
  24 copias extra de los 287 perfiles nuevos de train, 8 épocas, lr 2e-4, seed
  20261230) entrenada con Python 3.15.3 + torch 2.14.0+cu130. Métricas en test 210:
  bits 0,8349, mCA 0,7853, peor corrupción 0,6996, peor video 0,7655, bits nuevos
  0,8878. Lectura exacta con el lector completo de la app: val 102/264 (FP 5), test
  64/210 (FP 8), nuevos held-out 11/65 (FP 2), nuevos 352 66/352 (FP 6).
- **Oráculo de geometría (Q17):** con `x0`, `w` verdaderos y plantillas Code128
  exactas sobre el perfil restaurado por L0: test 51/210 (FP 148, 11 sin lectura
  por borde) frente a 56/210 con geometría estimada; held-out 8/65 frente a 10/65.
  Sobre el perfil crudo: 0/210. El perfil limpio `y` lee 199/199 factibles (100 %)
  con 0 FP. **Decisión:** el cuello no es solo la geometría del decodificador;
  A/C2 (decoder-only) queda descartada y se pasa a B/D.
- **Decisión:** `keep` de L0 como línea base y `descartado` de A/C2 por el oráculo.

### E31. CTC 1D sobre el perfil crudo: B, D y continuación (B2, D2)

- **Commit:** este commit; brief en
  `outputs/deep-research-inferencia-directa-2026-12-27.md`.
- **Modelos:** `LectorCTC1D`, CNN 1D con tallo (k 7 y k 5, 48 canales), 4 bloques
  residuales dilatados a 640, convolución stride 2 a 320, 4 bloques residuales a
  320 y cabeza lineal a 108 clases (107 símbolos Code128 + blank). B no tiene cabeza
  auxiliar (406 140 parámetros); D añade una cabeza de perfil de módulo (409 693).
- **Datos:** 52 000 sintéticos etiquetados (24 000 base `w` 1,15–3,0, 24 000
  subpíxel `w` 0,7–1,6, 4 000 con etiquetas ASCII imprimible aleatorias) + 40 776
  copias aumentadas de los 1 699 perfiles reales de train = 94 475 entradas.
  Validación: 264 reales + 3 000 sintéticos; nunca val/test en train.
- **Entrenamiento:** 12 épocas, AdamW lr 1e-3 coseno, lote 128, CTC con blank 107;
  en D se suma 0,5 × (BCE + 0,3 L1) de la cabeza auxiliar. B2/D2 continúan desde
  B/D con lr 4e-4 otras 12 épocas (24 en total). Lectura exacta greedy en val:
  B 0,367 → B2 0,455; D 0,356 → D2 0,405.
- **Decodificación:** beam CTC con gramática Code128B (inicio 104, datos 0–102,
  checksum módulo 103, parada 106), ancho 24, top-12 por paso. Resultados beam
  (exactos / FP en val 264, test 210, held-out 65): B 152/30, 102/21, 27/7; D
  164/29, 106/30, 30/12; B2 171/21, 106/23, 35/6; D2 170/22, 120/22, 38/3.
  Nuevos 352: B 245/352, D 257/352. Sin umbral, el beam sube la lectura pero
  también los FP.
- **Decisión:** `keep` de B2 y D2 como modelos de la rama directa; **C3** no se
  implementa (B/D ya aprenden), **C4** (Transformer) queda diferido y **C5** como
  control histórico.

### E32. Política de acuerdo, calibración en val, controles y lector JS

- **Commit:** este commit (`app/static/js/lector_ctc.js`,
  `modelo_lector_ctc_{b,d}.{json,bin}`, integración en `escaneo_barras.js`).
- **Calibración:** el puntaje del beam es el log de la ruta ganadora dividido por
  la longitud del texto. Se fija el umbral en `val` maximizando exactos con FP
  ≤ 5/264 (FP de L0 app en val): `-0,316`. Política: aceptar si B2 y D2 coinciden,
  o si el mejor puntaje supera el umbral (desempate por mayor puntaje). Resultado:
  val 179/264 (FP 5), test 117/210 (FP 9), held-out 38/65 (FP 1); acuerdo puro:
  val 154/0, test 96/1, held-out 31/0.
- **Controles (Q18):** etiquetas aleatorias con alfabeto de la app
  `[A-Za-z0-9-]{6,18}` en 600 sintéticos: B2 16 exactos/60 FP, D2 16/83, acuerdo
  12/0 FP (límite: generalización débil a cadenas arbitrarias, FP anulados por el
  acuerdo). Entradas vacías/sin código (600): B2 34 FP, D2 87 FP, acuerdo 1 FP
  (0,17 %). Permutación de etiquetas: B2/D2 coinciden con el azar (21,0 esperado
  vs 20,7 medio permutado en test), sin fuga de etiqueta. Ablación sin verificar
  checksum en test: B2 73 exactos/137 FP frente a 106/23; D2 84/126 frente a
  120/22; el checksum reduce FP ~6–15×.
- **Implementación:** `lector_ctc.js` replica inferencia y beam en JS puro
  (CPU) y en WebGPU con shader `WGSL_CTC` que admite stride; `leerPerfilAsync`
  usa WebGPU si existe y cae a CPU si falla. La corrida JS pura desde `x_raw` con la
  normalización del módulo (Node, 106,9 s/264 perfiles en CPU) da val 179/264 con FP 5
  (idéntico a Python), test 119/210 con FP 10 (Python sobre `x_norm`: 117/210, FP 9;
  la diferencia es de redondeo de normalización en dos perfiles de frontera) y
  held-out 38/65 con FP 1 (idéntico). La rama vive tras la casilla «Restauración
  experimental con IA» (`vie_restauracion_ia`) y la cadena anterior queda para la
  bandera de reversión de una release. Exportación: 1,62 MB + 1,64 MB.
- **Decisión:** `keep` de la política acuerdo+umbral y de la rama CTC como lector
  experimental primario.

### E33. Dataset `2026-12-29.16`: captura de `/developer` con etiqueta `3272113006`

- **Commit:** el commit que añade el dataset `.16`, la documentación y la prueba del
  dataset actualizado.
- **Datos:** captura local `0a4375db-4c16-401e-bb58-b2b73fdd94f4`
  (`captura-0a4375db-4c16-401e-bb58-b2b73fdd94f4.webm`, 15,331 s, 640×480,
  1 422 296 bytes, SHA-256
  `3a74aca0f59d4fcf2044ec5610cd942933ba36339fb6e24e44b51cc68a86db60`), etiqueta
  `3272113006` confirmada explícitamente por el mantenedor antes de la curación.
  La extracción encontró 84 perfiles; con el filtro de calidad y la guarda de vecinos
  quedaron 81 (68 train / 6 val / 7 test), tres muestras de cámara y el sidecar
  catalogado en `raw-material.json`. Total: **2 254 perfiles reales** de veintiún
  videos (`1 767 train / 270 val / 217 test`). Criterio de calidad:
  `width >= 100 px`, `filas >= 5`, `corr_hp >= 0.36`, `corr_xy >= 0.30`, `w >= 0.8`.
- **Métricas:** `datasets/escaneo-guias/validar.py` en verde (2 254 perfiles, 68
  archivos verificados, muestra sintética reproducible); dry-run previo sin escritura;
  fila de `developer_captures` actualizada a `label_status = confirmada`,
  `dataset_version = 2026-12-29.16`; `tests/test_dataset_escaneo.py` actualizado y en
  verde. No se entrenó ni evaluó ningún modelo.
- **Decisión:** `keep` del dataset `.16`; las métricas de la tabla principal siguen
  siendo las medidas sobre `.15` y quedan pendientes de actualizar con un
  reentrenamiento posterior.

### E34. Dataset `2026-12-30.17`: captura de `/developer` con etiqueta `48941956856`

- **Commit:** el commit que añade el dataset `.17`, la documentación y la prueba del
  dataset actualizado.
- **Datos:** captura `8765678c-4d7d-4e34-8c8e-c640851c9844`
  (`captura-8765678c-4d7d-4e34-8c8e-c640851c9844.webm`, 16,473 s, 640×480,
  1 511 050 bytes, SHA-256
  `8afe226f5b3b8cc45efa1380cc08245ae6fa2160a53952d6a466fb05063ac0ac`), etiqueta
  `48941956856` confirmada explícitamente por el mantenedor antes de la curación. La
  extracción encontró 3 perfiles y los 3 quedaron curados (3 train / 0 val / 0 test),
  con tres muestras de cámara y el sidecar catalogado en `raw-material.json`. Total:
  **2 257 perfiles reales** de veintidós videos (`1 770 train / 270 val / 217 test`).
- **Métricas:** `datasets/escaneo-guias/validar.py` en verde (2 257 perfiles, muestra
  sintética reproducible); dry-run previo sin escritura; fila de `developer_captures`
  actualizada a `label_status = confirmada`, `dataset_version = 2026-12-30.17`. No se
  entrenó ni evaluó ningún modelo.
- **Decisión:** `keep` del dataset `.17`; el reentrenamiento queda pendiente para el
  siguiente intento sobre `.18`.

### E35. Dataset `2026-12-30.18`: captura de `/developer` con etiqueta `48921117494`

- **Commit:** el commit que añade el dataset `.18`, la documentación y la prueba del
  dataset actualizado.
- **Datos:** captura `53737bd7-6a5c-4a33-ab9b-771b1d0941d3`
  (`captura-53737bd7-6a5c-4a33-ab9b-771b1d0941d3.webm`, 14,343 s, 640×480,
  1 320 759 bytes, SHA-256
  `ad7f83b6223502ca09983202913cac023e4ac5b7b13594961e1b2c879fed6785`), etiqueta
  `48921117494` confirmada explícitamente por el mantenedor antes de la curación. La
  extracción encontró 13 perfiles y los 13 quedaron curados (13 train / 0 val / 0 test),
  con tres muestras de cámara y el sidecar catalogado en `raw-material.json`. Total:
  **2 270 perfiles reales** de veintitrés videos (`1 783 train / 270 val / 217 test`).
- **Métricas:** `datasets/escaneo-guias/validar.py` en verde (2 270 perfiles, 74
  archivos verificados, muestra sintética reproducible); dry-run previo sin escritura;
  fila de `developer_captures` actualizada a `label_status = confirmada`,
  `dataset_version = 2026-12-30.18`. No se entrenó ni evaluó ningún modelo.
- **Decisión:** `keep` del dataset `.18`; la línea base CTC se volvió a evaluar en E36.

### E36. Línea base CTC sobre `.18` y reintentos D3

- **Commit:** el commit que añade `scripts/restauracion/entrenar_lector_ctc.py`,
  `LectorCTC1D` en `modelo.py`, este documento y el brief
  `outputs/deep-research-restauracion-ctc-2026-12-30.md`.
- **Datos:** `2026-12-30.18` (2 270 reales; 1 783 train / 270 val / 217 test). Held-out
  son los 78 perfiles val/test de los seis videos con perfiles retenidos. La evaluación
  se hizo en Python con el mismo beam, gramática Code128B, checksum y política de
  acuerdo del lector JS; el fixture de regresión coincide con B2 y D2.
- **Línea base congelada:** B2 172/270 val (FP 26), 108/217 test (FP 27), 35/78
  held-out (FP 12); D2 171/270 val (FP 30), 121/217 test (FP 24), 38/78 held-out
  (FP 10). El acuerdo B2+D2, con umbral recalculado en val (`-0,2018`) para FP ≤ 5/270,
  da 169/270 (FP 4), 111/217 (FP 4) y 36/78 (FP 5).
- **Reintentos desde D2:** se entrenó D3 con 26 000 sintéticos arbitrarios, 16 000 de
  baja resolución y 10 000 base (12 épocas, lr 2e-4), y D3b con la mezcla original de
  4 000 arbitrarios, 24 000 subpíxel y 24 000 base (12 épocas, lr 2e-4). D3c repitió la
  mezcla original solo 4 épocas con lr 1e-4. Los tres usaron 24 copias aumentadas de
  los 1 783 perfiles de train, semilla fija y evaluación solo en val/test/held-out.
- **Resultados (beam; exactos/FP):**

| Modelo | Val 270 | Test 217 | Held-out 78 | Umbral val |
|---|---:|---:|---:|---:|
| B2+D2 congelado (línea base) | 169 / 4 | 111 / 4 | 36 / 5 | -0,2018 |
| D3 (mezcla arbitraria) | 167 / 4 | 119 / 8 | 36 / 3 | -0,2510 |
| D3b (mezcla original) | 164 / 4 | 116 / 5 | 37 / 3 | -0,1664 |
| D3c (4 épocas, lr 1e-4) | 168 / 5 | 120 / 9 | 35 / 4 | -0,2549 |

  La lectura greedy en val fue D2 107/270, D3 113/270, D3b 119/270 y D3c 104/270;
  la mejora greedy no se tradujo en una mejora del beam con gramática. Los checkpoints
  y las métricas completas quedaron en `ignored/lector-ctc/` y no se exportaron.
  El proceso de entrenamiento terminó con una violación de acceso después de guardar
  el checkpoint; al cargarlo de nuevo se verificaron `arch`, `c`, `aux`, época y
  métricas completas.
- **Decisión:** `descartado` D3, D3b y D3c; `keep` de B2+D2 como modelo vigente. Ninguna
  variante superó la línea base en validación, así que no se cambiaron los pesos de
  `app/static/modelo_lector_ctc_{b,d}.*` ni el umbral del lector.

## Headline: estabilización de imagen (2026-12-26)

La comparación de métodos de estabilización de imagen para el lector de códigos
se resume aquí; el detalle y el banco están en E27 y
`outputs/deep-research-estabilizacion-imagen-2026-12-26.md`.

| Método | Lectura exacta | Tasa | FP | Uso |
|---|---:|---:|---:|---|
| `alineado_selector` (implementado) | 576/756 | 76,2 % | 18 | Alinea la ráfaga y elige fusión solo si supera 2 % al mejor cuadro |
| `nitido` | 574/756 | 75,9 % | 18 | Cuadro más nítido de la ráfaga |
| `crudo` | 410/756 | 54,2 % | 14 | Línea base de un cuadro |

![Comparativa de estabilización de imagen](evidencia/estabilizacion-imagen-2026-12-26.png)

## Parámetros e ideas para los siguientes intentos

Se listan para que el próximo intento parta de hipótesis concretas, no de prueba ciega.

### Datos

- Ampliar el generador sintético a módulos de `0,75–1,15 px`: hoy
  `scripts/restauracion/dataset.py` muestrea `w` desde `1,15 px`, mientras los videos
  nuevos tienen `w ≈ 0,85–0,95 px`. El modelo vio ese ancho solo en 201 perfiles reales
  de train; incluirlo en la base sintética y en la rejilla de corrupciones es la vía
  directa para que la precisión de bits se traduzca en lecturas exactas.
- Extraer perfiles de **todos los cuadros** de cada video y mantener el split temporal
  por bloques; ya se hizo con `17-08-34` (91 perfiles) y `16-38-59` (254 en la versión
  anterior).
- Añadir un cubo **easy** explícito (sigma < 1,2 px) y otro **hard** (sigma > 5 px) a la
  validación para detectar sobreajuste y regresiones en casos simples.
- Usar las recetas de entrenamiento públicas de `123metro/barcode-datasets` (MIT) sin
  tocar su `eval`, y ampliar la muestra de evaluación pública a más imágenes.
- Medir la PSF efectiva de cada webcam (foco fijo, distancia, inclinación) y muestrear
  el augment sintético con esa distribución; incluir desenfoque de movimiento
  direccional, brillo especular, curvatura de etiqueta y recortes de borde.
- Guardar en el manifiesto la distancia/zoom de captura y la resolución original del
  stream para separar dominios por cámara.

### Modelo

- Probar `Restaurador1D` con 32 y 48 canales, campo receptivo mayor (dilataciones o más
  niveles) y pérdida de bordes/SSIM además de BCE + L1; comparar parámetros, latencia y
  lectura real, no solo pérdida.
- Añadir un canal de entrada con gradiente/high-pass y otro con confianza de enfoque;
  evaluar si ayuda en foco fijo sin aumentar mucho el modelo.
- Entrenar con muestreo balanceado por dominio (video/cámara) y por dificultad; usar
  `val` por video para elegir checkpoint por lectura, no solo por pérdida.
- Probar TTA (desplazamientos horizontales ±1–3 px, escalas 0,98/1,02) y promedio de
  probabilidades antes del decodificador; medir el costo en hardware limitado.
- WebGPU y workers de CPU ya están implementados (E26); evaluar cuantización int8,
  WASM SIMD o un lote real de GPU si el modelo crece, manteniendo JS puro como
  respaldo de hardware limitado.

### Decodificador y decisiones

- Mejorar el consenso temporal: votar por píxel/módulo en perfiles alineados entre
  cuadros, además del consenso por carácter actual.
- Probar hipótesis de inicio Code128 A/B/C y longitudes alternativas con puntuación
  bayesiana; conservar el alfabeto de guías como primera pasada y el decodificador
  general como respaldo.
- Calibrar el umbral de residuo (hoy 0,048) con curvas de precisión/recall sobre
  perfiles reales y negativos sintéticos; registrar falsos positivos.
- Revisar la estimación de geometría con búsqueda multiescala y refinar el ancho de
  módulo con ajuste de mínimos cuadrados sobre bordes detectados.
- Medir latencia p95 en hardware limitado y limitar bandas/intentos por presupuesto de
  tiempo; si el presupuesto se agota, devolver el último candidato fuerte sin bloquear
  la interfaz.

### Literatura de referencia

- Lou, Esser, Zhao y Xin (2014), *Partially Blind Deblurring of Barcode from
  Out-of-Focus Blur*, SIAM J. Imaging Sciences, DOI 10.1137/130931254.
- Rioux, Scarvelis, Choksi, Hoheisel y Maréchal (2021), *Blind Deblurring of Barcodes
  via Kullback–Leibler Divergence*, IEEE TPAMI, DOI 10.1109/TPAMI.2019.2927311.
- Shi et al. (2025), *Real-Time Multi-Scale Barcode Image Deblurring Based on Edge
  Feature Guidance*, Electronics 14(7):1298, DOI 10.3390/electronics14071298.
- Wang, Guevara y Caragea (2022), *Using Deep Learning to Improve Detection and
  Decoding of Barcodes*, ICIP, DOI 10.1109/ICIP46576.2022.9897371.
- *An Adaptive Edge-Guided Dual-Network Framework for Fast QR Code Motion Deblurring*
  (arXiv:2510.12098), *Smart Inference for Multidigit Convolutional Neural Network
  based Barcode Decoding* (arXiv:2004.06297), *Blur2seq* (arXiv:2510.20539) y
  *The RealDefocus Benchmark for Defocus Deblurring* (arXiv:2607.21078).
- Datasets públicos: `123metro/barcode-datasets` (MIT; su README pide no entrenar con
  `eval`), `mapo80/barcodes` (CC-BY-SA-4.0), `BenSouchet/barcode-datasets` y ArteLab
  Medium Barcode 1D.

## 2026-12-19 — Lector de documentos de identidad (issue #204)

- **Commit:** `8b5e75d` (parser, API y evidencia); la corrección de la heurística de
  detección de MRZ tras el QA de cámara va en el siguiente commit de la PR #204.
- **Dataset:** banco local `ignored/autoresearch-identificacion/bench.py` con 16 casos:
  PDF417 con NUL, colapsado, sin segundo nombre, con ceros a la izquierda, con acentos,
  truncado a 530 bytes y sin NUL (lector HID); MRZ TD1 colombiana, sin relleno en la
  línea 3, estándar, concatenada, con ruido y con dígito de control inválido; MRZ TD3
  normal, concatenada y con ruido.
- **Referencia:** `Eitol/colombian-cedula-reader` (desplazamientos del PDF417 de la
  cédula amarilla), `Eitol/colombian_cedula_mrz_reader` (TD1 colombiana; NUIP de 10
  dígitos en los datos opcionales de la línea 2), ICAO Doc 9303 Partes 4, 5, 10 y 11
  (TD1, TD3, ISO-DEP y BAC/PACE), Registraduría (QR cifrado de la cédula digital) y
  Migración Colombia (código bidimensional y MRZ de la cédula de extranjería). El brief
  citado está en `outputs/identificacion-documentos-co.md`.
- **Adaptación:** parser propio en `app/documentos.py`: PDF417 por desplazamientos fijos
  o por partes separadas por NUL; extracción del número en PDF417 sin NUL; MRZ TD1
  colombiana tolerante a la línea 3 recortada y con búsqueda de la ventana válida entre
  ruido de OCR; TD3; firma HMAC-SHA-256 del contenido del código con `VIE_SECRET` (no se
  guarda el QR crudo). Pruebas en `tests/test_documentos_identidad.py`.
- **Métricas:** bench v1 12/16 (0.75; dos fallos eran expectativas mal armadas del
  propio banco y se corrigieron); bench v2 14/16 (0.875); H1 ventana de líneas MRZ
  15/16 (0.9375, keep); H3 tomar los primeros 10 dígitos tras `PubDSK_1` devolvía la
  tarjeta dactilar (descartada); H2 tomar los últimos 10 dígitos del bloque tras
  `PubDSK_1` 16/16 (1.0, keep). QA funcional en navegador: 30/30 comprobaciones.
- **Decisión:** keep. El QR de la cédula digital y de extranjería no se descifra ni se
  valida contra la entidad emisora; el chip NFC del pasaporte no se lee desde el
  navegador (Web NFC es solo NDEF). Documentado en `docs/documentos-identidad.md` y en
  `docs/qa/identificacion-documentos-204/README.md`.

## 2026-12-20 — Cámara de cédula con zoom y lectura PDF417/QR

- **Commit:** `d36bb9b` (cámara de identificación con visor compartido, zoom y
  decodificador PDF417/QR).
- **Dataset:** PDF417 binario sintético de 531 bytes con NUL generado con
  `pdf417gen` a partir del payload del banco local `ignored/autoresearch-identificacion`,
  renderizado en PNG y en video Y4M de 1280×720; QR sintético de
  `ignored/qa-identidad-204/qr_cedula.y4m`; video blanco/patrón para las capturas de zoom.
- **Referencia:** el lector de barras/QR existente de portería (`BarcodeDetector` para
  QR/PDF417 cuando está disponible y `html5-qrcode`/ZXing como respaldo) y la
  documentación de PDF417 de `docs/documentos-identidad.md`.
- **Adaptación:** `identificacion.js` abre la cámara con las mismas restricciones y
  controles continuos que portería; `zoom_camara.js` extrae el control de zoom compartido
  y `identificacion.js` aplica su recorte central al cuadro que entrega al decodificador.
  Con `BarcodeDetector` usa un detector nativo `{qr_code, pdf417}`; sin él, captura el
  cuadro en canvas y llama a `Html5Qrcode.scanFileV2` (ZXing) a baja frecuencia.
  `tests/test_configuracion_camara.py` comprueba la presencia del módulo compartido y del
  motor; la QA de navegador está en `docs/qa/escaner-cedula/`.
- **Métricas:** antes (commit `dc97344`) el PDF417 en video Y4M no se leía en 4,5 s y
  la cámara no mostraba zoom. Después se lee en aproximadamente 1 s: número
  `1150940755`, método `pdf417`, firma de 64 hex y nombres completados; el QR se lee como
  evidencia; el zoom digital pasa de `1×` a `1,5×` y vuelve; 0 errores de consola y 0
  desbordamientos a 390 px.
- **Decisión:** keep. La prueba es sintética y no sustituye probar con una cédula física
  ni con la cámara de un teléfono real; la MRZ continúa sin OCR de cámara.

## 2026-12-20 — QR denso de cédula digital con jsQR

- **Commit:** `70855c5` (fallback `jsQR` para QR de alta densidad y guía para acercar el QR).
- **Dataset:** QR sintético version 22 (109 módulos) con payload aleatorio de 800 bytes en
  Y4M de 1280×720 a 520 px; además, la foto de una cédula digital real recibida para
  diagnóstico (953×1271 px, QR de ~200 px para ~130 módulos, ≈1,5 px/módulo).
- **Referencia:** el lector QR de alta densidad de la cédula digital y la limitación del
  ZXing incluido en `html5-qrcode` 2.3.8, que no decodificó el QR sintético de 109
  módulos; `jsQR` 1.4.0 sí lo leyó. En la foto real, `jsQR`, `zxing-cpp` y OpenCV
  fallaron por submuestreo del QR; no es recuperable desde esa imagen.
- **Adaptación:** `identificacion.js` mantiene `Html5Qrcode.scanFileV2` (ZXing) para
  PDF417 y añade `jsQR` sobre el mismo canvas/recorte para QR; los dos se cargan desde
  jsDelivr con SRI. El mensaje de cámara indica acercar el QR de la cédula digital al
  marco; si no lee, queda la foto de soporte y el número digitado.
- **Métricas:** el QR sintético de 109 módulos pasó de no leerse con ZXing a leerse en
  ~0,8 s con `jsQR`; PDF417 siguió leyendo en ~0,2 s en la regresión; QR pequeño en
  ~0,1 s; 0 errores de consola.
- **Decisión:** keep para QR denso. Para cédulas digitales reales la captura debe tener
  suficiente resolución (acercar el QR al marco); la MRZ no se OCR-ea por cámara en esta
  entrega.

## 2026-12-20 — QR binario real, contraste y semáforo de calidad

- **Commit:** `85a4984` (`jsQR.binaryData`, respaldo de contraste y semáforo de foco para documentos).
- **Dataset:** QR real de una cédula digital aportada temporalmente por el usuario (imagen de 953×1271 px; el QR ocupa ~600 px y tiene 790 bytes binarios, sin texto UTF-8 válido); no se versionó la imagen. Pruebas controladas con ese QR reescalado a 300, 400, 500 y 600 px, con y sin contraste, y con QRs sintéticos nítidos/desenfocados para los estados del semáforo.
- **Referencia:** `jsQR` 1.4.0 expone `binaryData` aunque `data` quede vacío para contenido binario; `literales` de `html5-qrcode` 2.3.8 fallaban en QR de 109 módulos. El semáforo de guías no servía para QR porque `medirFoco` mide rachas horizontales de Code128: sobre un QR daba `cobertura=0`.
- **Adaptación:** `identificacion.js` reconstruye Latin-1 desde `binaryData`, conserva PDF417 con `BarcodeDetector`/ZXing, agrega un segundo intento de `jsQR` cada ~280 ms con contraste estirado p2–p98 y muestra un semáforo rojo/amarillo/verde calculado con contraste, Laplaciano normalizado y proporción de bordes fuertes en el marco.
- **Métricas:** con contraste, el QR real se lee a 600 px donde el crudo falla; a 300/400 px ninguno lee (límite de resolución). El QR real llenando ~620 px se acepta en la app como `qr` con firma de 64 hex. Semáforo: video nítido → verde en 2 cuadros; QR desenfocado radio 2 → amarillo; fondo vacío → rojo. `test_configuracion_camara`, documentos, sintaxis JS y escaneo de barras: 94 pruebas en verde.
- **Decisión:** keep. El QR binario de la cédula digital requiere acercar la cámara hasta que ocupe el marco; si no se logra resolución suficiente, el flujo ofrece foto de soporte + número. La MRZ sigue sin OCR de cámara.
