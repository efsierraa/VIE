# Procedencia de la búsqueda: zoom webcam 10× (2026-12-16)

Búsquedas hechas el 2026-12-16 con `web_search` (Exa), `feynman_science_database_search`
(Semantic Scholar/OpenAlex) y lectura de los documentos del repositorio. Los resúmenes
de cada resultado se usaron para seleccionar fuentes; cuando se cita un trabajo se
incluye su DOI o identificador persistente en el brief.

## Consultas

1. `real-time webcam digital zoom image enhancement browser super-resolution barcode scanning`
2. `barcode image enhancement low resolution unsharp masking contrast limited adaptive histogram equalization decoding`
3. `multi-frame super-resolution webcam static scene real-time video upscaling 2024 2025`
4. `"Marginal-Gain Candidate Scheduling" QR code decoding enhancement`
5. `barcode scanning digital zoom canvas crop upscaling sharpen browser performance`
6. `SVG feConvolveMatrix unsharp mask live video CSS filter performance Chrome`
7. `feynman_science_database_search` (OpenAlex): `multi-frame super-resolution burst video static scene real time lightweight`
8. `feynman_science_database_search` (Semantic Scholar): `low resolution barcode image enhancement super-resolution decoding blurred barcode restoration` (sin resultados; la consulta equivalente en OpenAlex devolvió los registros usados).

## Fuentes y trazabilidad

- Lafenetre et al. (2023), DOI https://doi.org/10.5201/ipol.2023.460,
  OpenAlex W4384470560, PDF abierto https://www.ipol.im/pub/art/2023/460//article.pdf.
  Aporta: superresolución multi-cuadro, digital zoom, necesidad de movimiento subpíxel.
- Aouam et al. (2025), DOI https://doi.org/10.1109/cist65886.2025.11224180.
  Aporta: CNN multi-cuadro liviana para video de baja resolución en tiempo real.
- Wang (2026), DOI https://doi.org/10.70267/cai.v3n6.297313,
  https://journals.zeuspress.org/index.php/CAI/article/view/1845.
  Aporta: candidatos de escalado/CLAHE/nitidez con ganancia marginal y costo.
- Zlobin et al. (2025), DOI https://doi.org/10.18287/coj1759.
  Aporta: pipeline de normalización/preprocesamiento de códigos.
- Lou et al. (2014), DOI https://doi.org/10.1137/130931254.
  Aporta: deblurring de códigos fuera de foco y PSF.
- Rioux et al. (2021), DOI https://doi.org/10.1109/TPAMI.2019.2927311.
  Aporta: deblurring ciego de códigos con divergencia KL.
- Shi et al. (2025), DOI https://doi.org/10.3390/electronics14071298.
  Aporta: deblurring multi-escala guiado por bordes para códigos.
- MDN, https://developer.mozilla.org/en-US/docs/Web/SVG/Guides/Applying_SVG_effects_to_HTML_content
  y resultado de búsqueda sobre SVG filters en HTML. Se evaluó un filtro SVG para el
  realce visible y se descartó por costo por cuadro; el cambio final usa contraste y
  brillo CSS y el realce 1D del lector.

## Evidencia local

- `docs/experimentos-zoom.md`: diseño, métricas y decisiones del cambio.
- `docs/qa/zoom-webcam-10x/README.md` y `docs/qa/zoom-webcam-10x/*.png`: QA de UI.
- `ignored/exp/` y `ignored/qa-zoom10/`: scripts y salidas locales no versionadas.
