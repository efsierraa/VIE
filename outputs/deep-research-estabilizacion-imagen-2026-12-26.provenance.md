# Procedencia: estabilización de imagen para el lector de cámara (2026-12-26)

Consulta realizada el 2026-12-26 para el issue de estabilización de imagen del
lector de VIE. Los resultados se usaron para elegir el modo y no para afirmar
datos no verificados. Los resúmenes de bases bibliográficas se contrastaron con
los registros o la página del artículo citada; el banco de VIE es propio y
reproducible.

## Consultas

- `web_search` (Exa): "handheld camera shake motion blur multi-frame
  stabilization burst photography alignment"; "image stabilization electronic
  video stabilization smartphone hand tremor frequency"; "multi-frame
  super-resolution burst alignment handshake camera low light 2024 2025";
  "lucky imaging selecting sharpest frames handheld camera motion blur"
  (rate limit); "multi-frame barcode deblurring video barcode scanning frame
  integration".
- `google_search`: "MediaStreamTrack applyConstraints exposureTime iso
  MediaTrackCapabilities image stabilization browser getUserMedia"; "physiological
  tremor frequency 8 to 12 Hz normal hand amplitude review PubMed DOI";
  "Gavant physiological camera shake model image stabilization systems 2011
  abstract frequency amplitude".
- `feynman_science_database_search` (OpenAlex): "handheld burst photography
  multi-frame image stabilization motion blur alignment year_from=2015";
  "video stabilization handheld camera motion estimation real-time survey";
  "lucky imaging frame selection motion blur handheld camera"; "camera shake
  hand tremor model image stabilization frequency"; "phase correlation image
  registration translation subpixel"; "video-based barcode recognition blurred
  frames sequence"; "barcode motion blur deblurring camera shake smartphone";
  "physiological hand tremor frequency amplitude normal human"; "A physiological
  camera shake model for image stabilization systems". Se usaron los registros
  W2943832862, W2982261062, W4384470560, W1935182534, W1528488479, W2131836464,
  W2058065490, W2158453800, W4411162372 y W4389600454.
- `feynman_science_database_search` (Semantic Scholar): "multi-frame
  super-resolution burst camera shake alignment handheld" (rate limit; devolvió
  el registro de Dudhane et al., 2022).
- `feynman_science_database_search` (PubMed): búsqueda de Elble y Randall
  (1976), PMID 943474.
- Consultas directas a `api.openalex.org` y `api.crossref.org` para confirmar
  DOI, año, venue y páginas de las referencias principales.
- `read_url_content`: https://arxiv.org/abs/1505.02731,
  https://arxiv.org/abs/1910.11336; intento con https://dl.acm.org/doi/...
  bloqueado por 403 y sustituido por OpenAlex/Crossref.
- `alpha_search`/`alpha_get_paper` no se usaron en esta consulta; la búsqueda
  bibliográfica se hizo con `web_search`, `google_search`, OpenAlex, Crossref,
  Semantic Scholar, PubMed y lectura directa de arXiv/PDF.

## Fuentes y trazabilidad

- Elble y Randall (1976), DOI https://doi.org/10.1152/jn.1976.39.2.370,
  PMID 943474. Título y resumen confirman el componente de 8–12 Hz del temblor
  fisiológico de los dedos.
- Gavant et al. (2011), DOI https://doi.org/10.1109/ICSENS.2011.6127172,
  OpenAlex W2058065490. Modelo fisiológico de sacudida de cámara para sistemas
  de estabilización.
- Hasinoff et al. (2016), DOI https://doi.org/10.1145/2980179.2980254.
  Ráfaga de exposiciones constantes, alineación y fusión robusta.
- Liba et al. (2019), DOI https://doi.org/10.1145/3355089.3356508,
  arXiv:1910.11336, OpenAlex W2982261062. Captura, alineación y combinación de
  múltiples cuadros con medición de movimiento.
- Wronski et al. (2019), DOI https://doi.org/10.1145/3306346.3323024,
  OpenAlex W2943832862. Superresolución multi-cuadro que aprovecha el temblor
  natural; ~100 ms por cuadro RAW de 12 MP en móviles; robusta a movimiento
  local, oclusión y cambios de escena.
- Lafenetre et al. (2023), DOI https://doi.org/10.5201/ipol.2023.460,
  OpenAlex W4384470560. Implementación abierta de superresolución de ráfaga
  sostenida a mano; necesidad de movimiento subpíxel.
- Delbracio y Sapiro (2015), DOI https://doi.org/10.1109/CVPR.2015.7298852 y
  https://doi.org/10.1109/TIP.2015.2442914, arXiv:1505.02731, OpenAlex
  W1528488479. Acumulación de ráfaga de Fourier: promedio ponderado por
  magnitud en frecuencia, sin estimar el núcleo de desenfoque; supone
  desenfoques distintos entre cuadros.
- Zhang y Carin (2014), CVPR 2014,
  https://openaccess.thecvf.com/content_cvpr_2014/papers/Zhang_Multi-Shot_Imaging_Joint_2014_CVPR_paper.pdf.
  Compara selección del mejor cuadro frente a alineación/desenfoque/resolución
  conjunta de múltiples tomas.
- Park y Levoy (2014), CVPR 2014,
  https://openaccess.thecvf.com/content_cvpr_2014/papers/Park_Gyro-Based_Multi-Image_Deconvolution_2014_CVPR_paper.pdf.
  Compara alinear-y-promediar con deconvolución multi-imagen usando giróscopo.
- Kim (2014), DOI https://doi.org/10.5391/IJFIS.2014.14.1.8, OpenAlex
  W2131836464. Reconocimiento de códigos en vídeo con cuadros borrosos mediante
  filtrado secuencial en línea.
- Sörös (2015), DOI https://doi.org/10.1145/2802083.2808390, ISWC 2015,
  117–124. Eliminación rápida de desenfoque para escáneres QR vestibles.
- Li et al. (2026), DOI https://doi.org/10.3390/s26154879, arXiv:2510.12098.
  Red dual guiada por bordes para desenfoque de movimiento de QR; la tasa de
  decodificación como métrica.
- Shi et al. (2025), DOI https://doi.org/10.3390/electronics14071298. Desenfoque
  multi-escala guiado por bordes para códigos en tiempo real.
- Zeng et al. (2026), arXiv:2610.34788, DOI
  https://doi.org/10.48550/arXiv.2610.34788. Tolerancia al error de los
  parámetros de movimiento y recuperación de QR desenfocados.
- Foroosh et al. (2002), DOI https://doi.org/10.1109/83.988953, OpenAlex
  W2158453800. Correlación de fase con extensión subpíxel.
- Evangelidis y Psarakis (2008), DOI https://doi.org/10.1109/TPAMI.2008.113.
  Alineación paramétrica ECC.
- Matsushita et al. (2006), DOI https://doi.org/10.1109/TPAMI.2006.141.
  Estabilización de vídeo de cuadro completo con inpainting de movimiento.
- Karpenko et al. (2011), Stanford CSTR 2011-03,
  https://hci.stanford.edu/cstr/reports/2011-03.pdf. Estabilización y corrección
  de rolling shutter con giróscopo.
- W3C MediaStream Image Capture, https://w3c.github.io/mediacapture-image/.
  Revisado para `exposureMode`, `exposureTime`, `iso`; el documento no contiene
  la cadena `stabil` (comprobación textual local en la fecha de consulta).
- MDN `MediaTrackConstraints`,
  https://developer.mozilla.org/en-US/docs/Web/API/MediaTrackConstraints y
  `applyConstraints()`,
  https://developer.mozilla.org/en-US/docs/Web/API/MediaStreamTrack/applyConstraints.
- Evidencia propia: `scripts/restauracion/bench_estabilizacion.js` (756
  ráfagas sintéticas, semilla fija), resultados en
  `ignored/experimentos-estabilizacion/resultado_bench_final.txt` y gráfica
  versionada `docs/evidencia/estabilizacion-imagen-2026-12-26.png`. El banco y
  la bitácora `docs/experimentos-restauracion.md` conservan los fracasos (FBA,
  promedio sin alinear y fusiones alineadas).
