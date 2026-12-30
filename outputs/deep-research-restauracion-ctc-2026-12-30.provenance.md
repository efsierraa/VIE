# Provenance — decodificadores directos Code128 (2026-12-30)

- Fecha de consulta: 2026-12-30.
- Pregunta: comparar hasta cinco familias de modelos que decodifican directamente un
  perfil 1D Code128 de 640 muestras a texto y seleccionar una para reentrenar.
- Regla de evidencia: los datos de VIE son internos y reproducibles en el repositorio;
  la evidencia de arquitecturas externas es una analogía de dominio, porque no se
  encontró una comparación publicada sobre perfiles Code128 de 640 muestras.
- Fuentes consultadas por subagentes de investigación y contrastadas por el agente
  principal con el repositorio, búsqueda web y bases académicas. Los informes de los
  subagentes quedaron en artefactos de sesión; las URLs primarias se listan abajo.

## Búsquedas y herramientas

- `google_search`: "2025 2026 lightweight CTC 1D signal Conformer Mamba sequence
  recognition barcode decoding", con foco en modelos pequeños, datos y despliegue en
  navegador; devolvió los trabajos de líneas base barcode/CTC y comparativas de
  Conformer, Mamba y atención eficiente.
- `feynman_science_database_search`:
  - OpenAlex semantic: modelos ligeros de reconocimiento de secuencias 1D con CTC,
    convolución, recurrencia, Transformer, Conformer y modelos de estado.
  - OpenAlex semantic: Mamba/state-space y CTC sobre señal cruda, años 2024-2026.
  - Semantic Scholar: barcode decoding CTC neural network one dimensional profile
    (respuesta 0; la búsqueda quedó con rate limit 429).
- Revisión directa del repositorio: `docs/experimentos-restauracion.md` (E30-E33),
  `docs/restauracion-barras.md`, `datasets/escaneo-guias/manifest.json`,
  `scripts/restauracion/dataset.py`, `app/static/js/lector_ctc.js`,
  `app/static/modelo_lector_ctc_b.json`, `app/static/modelo_lector_ctc_d.json`.
- Evaluación local: `scripts/restauracion/entrenar_lector_ctc.py --solo-evaluar`
  sobre el dataset `2026-12-30.18`.

## Fuentes primarias

| # | Fuente | URL / identificador | Uso | Acceso |
|---|---|---|---|---|
| 1 | Shi, Bai y Yao (2017), CRNN | https://arxiv.org/abs/1507.05717; DOI 10.1109/TPAMI.2016.2646371 | Plantilla CNN+BiLSTM+CTC para texto arbitrario | Texto/HTML revisado |
| 2 | Pagès-Gallego y de Ridder (2023), benchmark de nanoporos | https://genomebiology.biomedcentral.com/articles/10.1186/s13059-023-02903-2; DOI 10.1186/s13059-023-02903-2 | Comparación de 90 arquitecturas sobre señal 1D | Texto revisado |
| 3 | Zeng et al. (2020), Causalcall | https://doi.org/10.3389/fgene.2019.01332 | TCN dilatado + CTC sobre señal 1D cruda | Texto/resumen revisado |
| 4 | Kriman et al. (2020), QuartzNet | https://arxiv.org/abs/1910.10261; DOI 10.1109/ICASSP40776.2020.9053889 | Bloque separable 1D entrenado con CTC | Texto/resumen revisado |
| 5 | Gulati et al. (2020), Conformer | https://arxiv.org/abs/2005.08100; DOI 10.21437/Interspeech.2020-3015 | Tamaño y arquitectura Conformer | Texto revisado |
| 6 | Zhu (2025), SqueezeCall | https://doi.org/10.46471/gigabyte.148 | Squeezeformer + CTC en señal 1D | Resumen/texto revisado |
| 7 | Jiang et al. (2024/2025), Speech Slytherin | https://arxiv.org/abs/2407.09732; DOI 10.1109/ICASSP49660.2025.10889391 | ConMamba vs Conformer CTC y costo de secuencia larga | Texto revisado |
| 8 | Zhang et al. (2024/2025), Mamba in Speech | https://arxiv.org/abs/2405.12609; DOI 10.1109/TASLPRO.2025.3566210 | Mamba aislado vs BiMamba en Conformer | Texto revisado |
| 9 | Yao et al. (2025), CR-CTC | https://arxiv.org/abs/2410.05101 | Regularización de consistencia CTC y ablaciones | Texto revisado |
| 10 | Laptev y Ginsburg (2023), confianza por entropía | https://doi.org/10.1109/SLT54892.2023.10022960 | Entropía Tsallis para predicción selectiva | Texto revisado |
| 11 | Slossberg et al. (2020), calibración STR | https://arxiv.org/abs/2012.12643 | Calibración a nivel de secuencia para CTC | Texto revisado |
| 12 | Do et al. (2021), Smart Inference | https://arxiv.org/abs/2004.06297; DOI 10.1109/ICPR48806.2021.9412707 | Checksum/inferencia estructurada en códigos 1D | Texto/HTML revisado |

## Datos internos citados

- `docs/experimentos-restauracion.md`, commit base `cf4a3376`: E30-E33, métricas de
  `.15` para B2/D2 y el oráculo de geometría.
- `datasets/escaneo-guias/manifest.json` y `real/perfiles.npz`: versión
  `2026-12-30.18`, 2 270 perfiles reales, 1 783 train / 270 val / 217 test, 23 videos.
- `app/static/modelo_lector_ctc_{b,d}.json/.bin`: 406 140 y 409 693 parámetros.
- Evaluación local sobre `.18`: B2 172/270, 108/217 y 35/78 exactos; D2 171/270,
  121/217 y 38/78; acuerdo con umbral de validación `-0,2018`: 169/270, 111/217 y
  36/78 exactos, con FP 4/4/5. Archivo generado en
  `ignored/lector-ctc/eval_b2_d2_2026-12-30.18.json`.

## Límites de la búsqueda

- No existe una comparación directa publicada de estas familias sobre Code128 1D de
  640 muestras en los índices consultados; las filas 2-5 son analogías.
- El `google_search` y los subagentes no sustituyen la lectura de cada PDF completo;
  se marcan las fuentes como texto/resumen revisado, no como reproducción de sus
  experimentos.
- La búsqueda en Semantic Scholar devolvió 0 por rate limit; se usó OpenAlex y búsqueda
  web.
- Las métricas de entrenamiento de D3 se añadirán a la bitácora al completar la corrida;
  este brief no anticipa resultados que todavía no existen.
