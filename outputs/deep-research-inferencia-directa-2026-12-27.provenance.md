# Provenance — deep research inferencia directa de Code128 (2026-12-27)

- Fecha de consulta: 2026-12-27.
- Idioma del brief: español.
- Alcance: métodos neuronales/estructurados para inferir contenido de códigos
  1D (Code128 prioritario) directamente desde perfiles 1D degradados, sin el
  esquema «restaurar y decodificar»; baseline de restauración + decodificación.
- Regla aplicada: toda fuente citada tiene URL comprobable en esta sesión. Las
  afirmaciones se marcan como lectura directa, analogía o síntesis en el brief.

## 1. Herramientas y consultas realizadas

### 1.1 Búsquedas web (`web_search`, proveedor `parallel-mcp`; Exa falló por rate limit)

Ronda 1:
- "neural network 1D barcode decoder end-to-end CTC sequence"
- "barcode deblurring deep learning 1D signal"
- "neural barcode decoder github direct decode intensity profile"
- "1D barcode recognition transformer sequence decoding paper"

Ronda 2:
- "\"barcode decoding\" LSTM CTC neural network scanline"
- "end-to-end barcode decoding deep learning raw signal"
- "EAN-13 barcode digit classification CNN decoder"
- "barcode reading deformable templates intensity profile decoder"

Ronda 3:
- "github neural barcode decoder Code128 deep learning"
- "barcode decoding neural network sequence-to-sequence transformer"
- "barcode decoder hidden Markov model Viterbi linear barcodes"
- "deep learning barcode restoration decoding end-to-end 2024 2025"

Ronda 4:
- "\"barcode\" \"CTC\" neural network decoding sequence"
- "\"barcode decoding\" transformer sequence model 1D"
- "\"barcode\" deep learning decoder \"scanline\" sequence"
- "neural network \"EAN-13\" decoding digits CNN accuracy"

Ronda 5:
- "\"one-dimensional barcode\" neural network decoding signal"
- "barcode image restoration decoding jointly learned end-to-end"
- "reverse barcode decoding neural network raw pixels"
- "barcode reading without binarization neural network"

Ronda 6:
- "\"barcode\" decoding \"decoding loss\" restoration decode-aware deep learning"
- "\"barcode\" super-resolution with decoder loss end-to-end decoding rate"
- "barcode module width estimation neural network geometry"
- "\"barcode\" \"differentiable\" decoding template"

Ronda 7:
- "\"Differentiable Weighted Finite-State Transducers\" Hannun"
- "\"differentiable dynamic programming\" Mensch Blondel ICML 2018"
- "EASTER simplifying text recognition 1D convolutions CTC paper"
- "barcode decoding benchmark dataset CODE128 deep learning"

Ronda 8:
- "barcode decoding neural network 2024 2025 end-to-end Code128"
- "arxiv 1D barcode decoding sequence model neural 2023 2024"
- "barcode recognition transformer OCR 1D signal 2025"
- "\"barcode\" \"CTC\" decoder github"

Ronda 9 (verificación de fuentes):
- "Chiron nanopore raw signal CTC genome biology 2018"
- "SACall self-attention nanopore basecaller CTC"
- "TrOCR transformer optical character recognition AAAI 2023"
- "CRNN image-based sequence recognition CTC Shi Bai Yao"
- "\"Bar Code Decoding in a Camera-Based Scanner\" Santosa Goh abstract"
- "\"Bar Code Decoding in a Camera-Based Scanner\" SIAM 2022 geometry algorithm"

### 1.2 Bases académicas (`feynman_science_database_search`)

- Semantic Scholar (degradado a OpenAlex por 429): "deep learning barcode
  decoding 1D damaged barcodes neural network"; "barcode reading without
  deblurring deep learning deblur barcode".
- OpenAlex (anónimo; aviso de presupuesto compartido):
  - "barcode decoding deep learning sequence model CTC attention"
  - "semantic: barcode decoding deep learning"
  - "semantic: neural network decodes one-dimensional barcode signal directly without deblurring"
  - "semantic: connectionist temporal classification raw signal sequence decoding 1D sensor"
  - "semantic: direct barcode sequence recognition neural network end-to-end decoder raw pixels"
- arXiv vía OpenAlex (la fuente arXiv solo resuelve IDs): "barcode decoding deep learning".
- Crossref:
  - "A Unified Probabilistic Framework for Robust Decoding of Linear Barcodes Simsekli Birdal"
  - "A Symbol-Based Algorithm for Decoding Bar Codes SIAM Journal on Imaging Sciences"
  - "Partially Blind Deblurring of Barcode from Out-of-Focus Blur Lou Esser Zhao Xin"
  - "SACall neural network basecaller Oxford Nanopore self-attention CTC"
  - "Chiron translating nanopore raw signal directly into nucleotide sequence deep learning"
  - "Comprehensive benchmark architectural analysis deep learning models nanopore sequencing basecalling"

### 1.3 Páginas/PDF recuperados con `fetch_content`

Lectura completa o sustancial:
- https://www.di.ens.fr/umut.simsekli/resources/icassp2015_simsekli_birdal.pdf (PDF, 5 páginas)
- https://arxiv.org/html/2004.06297v3 (Do et al.; HTML)
- https://arxiv.org/html/2004.06297v2 (Do et al.; HTML)
- https://ailb-web.ing.unimore.it/icpr/media/posters/11214.pdf (póster Do et al.)
- https://www.techscience.com/CMES/v143n3/62816/html (Muallim et al.)
- https://arxiv.org/html/2506.20305v1 (Kera y Kawamoto)
- https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&id=2859730 (XML completo Tekin y Coughlan)
- https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&id=3190667 (XML completo Gallo y Manduchi)

Resumen/metadatos:
- https://arxiv.org/abs/2506.20305
- https://arxiv.org/abs/2008.07839 (EASTER)
- https://arxiv.org/abs/1506.02025 (Spatial Transformer Networks)
- https://aclanthology.org/W16-5907/ (Unsupervised Neural HMM)
- https://computeroptics.ru/eng/KO/Annot/KO49-6/490623e.html (Zlobin et al.)

Intentos fallidos o parciales:
- https://pmc.ncbi.nlm.nih.gov/articles/PMC3190667/ (JS; se resolvió con eutils)
- https://pmc.ncbi.nlm.nih.gov/articles/PMC2859730/ (JS; se resolvió con eutils)
- https://pmc.ncbi.nlm.nih.gov/articles/PMC2859730/pdf/nihms159120.pdf (PDF inválido)
- https://users.soe.ucsc.edu/~manduchi/papers/barcodes.pdf (fetch failed)
- https://liu.diva-portal.org/smash/get/diva2:1164104/FULLTEXT01.pdf (HTTP 403)
- https://liu.diva-portal.org/smash/record.jsf?pid=diva2%3A1164104 (HTTP 403)
- https://ieeexplore.ieee.org/iel7/6287639/6514899/09681298.pdf (HTTP 418)
- https://www.ebi.ac.uk/europepmc/webservices/rest/PMC3190667/fullTextXML (HTTP 500)
- https://www.ebi.ac.uk/europepmc/webservices/rest/PMC2859730/fullTextXML (HTTP 500)
- https://europepmc.org/article/PMC/PMC3190667 y PMC2859730 (HTTP 403)
- http://alumni.soe.ucsc.edu/~orazio/papers/GalloPAMI11.pdf (fetch failed)
- https://users.soe.ucsc.edu/~manduchi/papers/GalloWACV09.pdf (fetch failed)
- https://pmc.ncbi.nlm.nih.gov/articles/PMC13468810/ (JS; no se usó para cifras)
- https://epubs.siam.org/doi/10.1137/21M1449658 (HTTP 403; solo fragmentos de búsqueda)

## 2. Tabla de fuentes (ID estable, URL, DOI/ID, acceso)

| # | Fuente | URL | DOI / ID | Tipo | Acceso en esta sesión | Uso en el brief |
|---|---|---|---|---|---|---|
| 1 | Tekin & Coughlan (2009), A Bayesian Algorithm for Reading 1D Barcodes | https://pmc.ncbi.nlm.nih.gov/articles/PMC2859730/ | 10.1109/CRV.2009.31; PMID 20428491; PMCID PMC2859730 | conferencia | texto completo XML vía NCBI efetch | plantilla deformable, checksum, resultados 42/44 y 2/35; generalización |
| 2 | Gallo & Manduchi (2011), Reading 1-D Barcodes with Mobile Phones Using Deformable Templates | https://pmc.ncbi.nlm.nih.gov/articles/PMC3190667/ | 10.1109/TPAMI.2010.229; PMID 21173448; PMCID PMC3190667 | revista | texto completo XML vía NCBI efetch | sin binarización, shift/scale por dígito, DP, 400–500 ms, >75 % ≤1 px |
| 3 | Simsekli & Birdal (2015), A Unified Probabilistic Framework for Robust Decoding of Linear Barcodes | https://www.di.ens.fr/umut.simsekli/resources/icassp2015_simsekli_birdal.pdf | 10.1109/ICASSP.2015.7178310 | conferencia | PDF completo (5 pp.) | H-HMM con warp/countdown, Code128, Viterbi con poda, 93,18/97,72 y 65,71/54,28, 60–250 ms |
| 4 | Do, Tolcha, Jun & Kim (2021), Smart Inference for Multidigit CNN based Barcode Decoding | https://arxiv.org/abs/2004.06297 | 10.1109/ICPR48806.2021.9412707; arXiv:2004.06297 | conferencia | HTML v2/v3 y póster | MDCNN 13 dígitos, 93,35→95,85 %, 133→56 errores, 34,2 ms Jetson Nano, límites |
| 5 | Fridborn (2017), Reading Barcodes with Neural Networks | https://liu.diva-portal.org/smash/record.jsf?pid=diva2:1164104 | DiVA diva2:1164104; OpenAlex W2774106495 | tesis | SOLO metadatos + descripción en [4]; PDF 403 | antecedente CNN 13 dígitos; no verificado directamente |
| 6 | Muallim, Küçük, Bareket & Kahraman (2025), Lightweight DL Model and Novel Dataset for Restoring Damaged Barcodes and QR Codes | https://www.techscience.com/CMES/v143n3/62816/html | 10.32604/cmes.2025.064733; OpenAlex W4411162372 | revista | HTML completo | baseline restauración: 1D 7→73 % train, 9→44 % val; QR 14→99 / 15→68 |
| 8 | Iwen, Santosa & Ward (2013), A Symbol-Based Algorithm for Decoding Bar Codes | https://epubs.siam.org/doi/10.1137/110834378 | 10.1137/110834378 | revista | resumen/metadatos (OpenAlex/Crossref/búsqueda) | simbología en la reconstrucción (apoyo conceptual) |
| 9 | Santosa & Goh (2022), Bar Code Decoding in a Camera-Based Scanner: Analysis and Algorithm | https://epubs.siam.org/doi/10.1137/21M1449658 | 10.1137/21M1449658 | revista | resumen/fragmentos (403 al PDF) | análisis de resolución/geometría de cámara |
| 10 | Krešić-Jurić, Madej & Santosa (2006), Applications of HMMs in bar code decoding | https://www.sciencedirect.com/science/article/abs/pii/S0167865506001309 | 10.1016/j.patrec.2006.03.014 | revista | resumen | HMM de bordes en señal de escáner |
| 11 | Esedoglu (2004), Blind deconvolution of bar code signals | https://doi.org/10.1088/0266-5611/20/1/007 | 10.1088/0266-5611/20/1/007 | revista | metadatos/resumen | deconvolución ciega con TV |
| 12 | Lou, Esser, Zhao & Xin (2014), Partially Blind Deblurring of Barcode from Out-of-Focus Blur | https://doi.org/10.1137/130931254 | 10.1137/130931254 | revista | metadatos (Crossref) | deblurring parcialmente ciego |
| 13 | Rioux et al. (2021), Blind Deblurring of Barcodes via Kullback-Leibler Divergence | https://doi.org/10.1109/TPAMI.2019.2927311 | 10.1109/TPAMI.2019.2927311 | revista | metadatos/resumen | deblurring ciego con divergencia KL |
| 14 | Graves, Fernández, Gomez & Schmidhuber (2006), Connectionist Temporal Classification | https://www.cs.toronto.edu/~graves/icml_2006.pdf | ICML 2006 (sin DOI) | conferencia | PDF enlazado; definición estándar | pérdida/decodificación CTC |
| 15 | Shi, Bai & Yao (2017), An End-to-End Trainable NN for Image-Based Sequence Recognition | https://arxiv.org/abs/1507.05717 | 10.1109/TPAMI.2016.2646371 | revista | metadatos/HTML | CRNN CNN+RNN+CTC |
| 16 | Chaudhary & Bali (2021), EASTER: Efficient and Scalable Text Recognizer | https://arxiv.org/abs/2008.07839 | arXiv:2008.07839; 10.21428/594757db.65eda33c | conferencia | resumen (arXiv) | OCR solo convoluciones 1D + CTC |
| 17 | Teng et al. (2018), Chiron: translating nanopore raw signal directly into nucleotide sequence | https://academic.oup.com/gigascience/article/7/5/giy037/4966989 | 10.1093/gigascience/giy037 (corrección 10.1093/gigascience/giz049) | revista | resumen/fragmentos | CNN+RNN+CTC sobre señal cruda; 4000 reads; >2000 bases/s |
| 18 | Huang, Nie, Ni, Luo & Wang (2022), SACall | https://github.com/huangnengCSU/SACall-basecaller | 10.1109/TCBB.2020.3039244 | revista + repo | resumen + README/Repo | CNN + Transformer + CTC en señal cruda |
| 19 | Pagès-Gallego & de Ridder (2023), Comprehensive benchmark… nanopore basecalling | https://doi.org/10.1186/s13059-023-02903-2 | 10.1186/s13059-023-02903-2 | revista | resumen/fragmentos | benchmark de arquitecturas CTC sobre señal 1D |
| 20 | Li et al. (2023), TrOCR | https://arxiv.org/abs/2109.10282 | 10.1609/aaai.v37i11.26538 | conferencia | resumen | encoder-decoder Transformer OCR |
| 21 | Kera & Kawamoto (2025), Learning Moderately Input-Sensitive Functions: QR Code Decoding | https://arxiv.org/abs/2506.20305 | arXiv:2506.20305 | preprint | HTML completo | Transformer QR: bit-string, 500k, >93 %, alucinación |
| 22 | Jaderberg et al. (2015), Spatial Transformer Networks | https://arxiv.org/abs/1506.02025 | arXiv:1506.02025 | conferencia | resumen | resampling geométrico diferenciable (C3) |
| 23 | Hannun, Pratap, Kahn & Hsu (2020), Differentiable Weighted Finite-State Transducers | https://arxiv.org/abs/2010.01003 | arXiv:2010.01003; repo gtn-org/gtn | preprint | resumen/página | decodificación diferenciable con autómatas |
| 24 | Mensch & Blondel (2018), Differentiable Dynamic Programming… | https://arxiv.org/abs/1802.03676 | PMLR 80:3462–3471 | conferencia | resumen/página | DP diferenciable para entrenar el decoder |
| 25 | Collobert, Hannun & Synnaeve (2019), A Fully Differentiable Beam Search Decoder | https://arxiv.org/abs/1902.06022 | PMLR 97:1341–1350 | conferencia | resumen/página | beam search diferenciable |
| 26 | Tran, Bisk, Vaswani, Marcu & Knight (2016), Unsupervised Neural HMMs | https://aclanthology.org/W16-5907/ | 10.18653/v1/W16-5907 | taller | página/PDF | Neural HMM como antecedente |
| 27 | Wudhikarn, Charoenkwan & Malang (2022), DL in Barcode Recognition: A Systematic Literature Review | https://ieeexplore.ieee.org/document/9681298 | 10.1109/ACCESS.2022.3143033; OpenAlex W4205635493 | revista | resumen + fragmentos (PDF 418) | panorama; ZBar/ZXing dominan decodificación |
| 28 | Zamberletti, Gallo, Carullo & Binaghi (2010/2011) | https://doi.org/10.1007/978-3-642-25382-9_3 | 10.1007/978-3-642-25382-9_3; 10.5220/0002811600050011 | conferencia | resumen/metadatos | restauración MLP + ZXing (baseline) |
| 29 | Zlobin et al. (2025), Lightweight NN-based pipeline for barcode image preprocessing | https://computeroptics.ru/eng/KO/Annot/KO49-6/490623e.html | 10.18287/COJ1759 | revista | resumen | pipeline de preprocesado neuronal alrededor de escáneres clásicos |
| 30 | Patentes US8905314B2 y US12008431B2 | https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/8905314 ; .../12008431 | US8905314B2; US12008431B2 | patente | fragmentos | clasificador data-driven y estimación de módulo (industria) |

## 2.bis Nota sobre numeración

La numeración de fuentes salta el ID 7 (no se usó ninguna fuente con ese ID);
los IDs 1–6 y 8–30 son estables y coinciden entre el brief y esta hoja.

## 3. Notas de integridad

- **No inventado**: todas las URLs de la tabla se abrieron o se obtuvieron de
  metadatos de OpenAlex/Crossref; las que no se pudieron abrir están marcadas
  como tales (p. ej. Fridborn [5], SIAM [9], Wudhikarn PDF).
- **Lectura antes de resumir**: los números atribuidos a [1,2,3,4,6,21] se
  tomaron de texto completo/HTML/póster. Los de [17,18,19,27] proceden de
  resúmenes o fragmentos y se usan de forma cualitativa, salvo donde el brief lo
  indica.
- **No se encontró** ningún paper de decodificación neuronal de Code128 de
  contenido general ni repo open-source equivalente. Los resultados de GitHub
  revisados eran: pipelines YOLO + ZXing/pyzbar (detección + decodificador
  clásico), CRNN, EASTER2, SACall, y librerías clásicas (ZXing/Barry/CodaraScan).
  No se citan como “decoder neuronal Code128”.
- **Datos internos de VIE**: las cifras (0,88 bits, 11/50, 38/251, 2–3 FP/48,
  77 ms, 1700/264/210, 0,5–0,9 M params) provienen del encargo y no se
  verificaron en fuentes públicas; el brief las marca como provisionales.
- **Sesgos conocidos**: (i) mayoría de evidencia en UPC-A/EAN-13 (longitud fija,
  4 anchos) y no Code128; (ii) los datasets de barcode decoding son pequeños o
  no públicos (Do et al. [4] sí publica 2500, pero URL resl.kaist.ac.kr no se
  verificó); (iii) la analogía de nanoporos es temporal, no espacial.
- **Búsqueda**: Semantic Scholar devolvió 429 y se usó OpenAlex; Exa devolvió
  rate limit y se usó `parallel-mcp`. OpenAlex avisó de presupuesto anónimo
  compartido.

## 4. Preguntas abiertas / seguimiento

- Medir en VIE: latencia real de C1/C2/C3 en WebGPU y worker CPU; tamaño de
  modelo en fp16/cuantizado.
- Verificar si el dataset de Do et al. [4] sigue disponible
  (resl.kaist.ac.kr/doc/datasets) y si contiene Code128 (no, EAN-13).
- Leer completos [9] y [29] si se quiere justificar la estimación neuronal de
  tamaño de módulo.
- Explorar si existe literatura 2026 no indexada en las bases consultadas
  (p. ej. talleres) sobre decodificación neuronal de Code128; en las consultas
  realizadas no apareció.
