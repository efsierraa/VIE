# Procedencia: modo developer para capturar video, logs y etiqueta Code128 (2026-12-26)

Consulta realizada el 2026-12-26 para el issue de VIE sobre un modo developer
activable por superadministración, que captura video, logs y la etiqueta del
restaurador experimental Code128 con IA, guarda la captura en el dataset local y la
envía a `soporte@vie-app.co`, con futura ingesta automática desde correos y
confirmación agéntica de etiquetas.

El brief está en
[`deep-research-modo-developer-ia-2026-12-26.md`](deep-research-modo-developer-ia-2026-12-26.md).
Este sidecar registra qué se buscó, qué se verificó y qué quedó incierto.

## Método y herramientas

- `feynman_science_database_search` (Semantic Scholar y OpenAlex): las consultas a
  Semantic Scholar devolvieron HTTP 429 (pool anónimo rate-limited) y cayeron a
  OpenAlex; OpenAlex devolvió el aviso de presupuesto anónimo. Resultados usados:
  `W2911227954` (Data Statements, DOI 10.1162/tacl_a_00041, TACL 6:587–604) y
  `W2988175183` (Confident Learning, DOI 10.1613/jair.1.12125, JAIR 70:1373–1411).
- `web_search`: varias consultas fallaron por rate limit de Exa (HTTP 429); los
  resultados recuperados se usaron cuando traían fuente y se contrastaron con
  búsquedas de Google o con la página oficial.
- `google_search`: se usó para metadatos bibliográficos, resúmenes y localización de
  documentación oficial. Cuando el dato era decisivo, se contrastó con arXiv, Crossref,
  la página del organismo o una lectura directa.
- `read_url_content`: lectura directa de especificaciones, documentación, RFC y
  artículos (ver tabla).
- `curl` local: comprobación de códigos HTTP y extracción de texto de páginas y
  documentos descargados (arXiv, CVAT, RFC).
- Lectura del repositorio VIE en el worktree: `docs/restauracion-barras.md`,
  `datasets/escaneo-guias/README.md`, `docs/pii.md`, `auditoria_seguridad.md`,
  `SECURITY.md`, `docs/asistente-soporte.md`, `docs/experimentos-restauracion.md`,
  `README.md` (fragmentos) y `AGENTS.md`. Se usó para el contexto de VIE y no como
  literatura externa.
- No se escribió ni modificó código fuera de `outputs/`.

## Consultas y comprobaciones relevantes

- Búsqueda bibliográfica: Datasheets for Datasets; Data Statements; Model Cards;
  Data Cards; Confident Learning; Pervasive Label Errors; Snorkel/weak supervision;
  active learning survey; noisy-label survey y co-teaching; Dawid–Skene; Cohen;
  Krippendorff; LLM-as-a-judge; self-consistency; chain-of-verification; prompt
  injection indirecta; NIST AI RMF; NIST SP 800-92; local-first software; RGPD
  Art. 5/9/25; Ley 1581 de 2012; Privacidad desde el diseño.
- Búsqueda técnica: MediaRecorder/W3C MediaStream Recording; MDN MediaRecorder y
  cuotas de almacenamiento; `getUserMedia` y permisos; Reporting API; `navigator.onLine`;
  `prefers-reduced-motion`; WCAG 2.2; RFC 5321, 6409, 4648, 7208, 6376, 7489; límites
  de adjuntos de Gmail; documentación de Label Studio, CVAT y FiftyOne.
- Comprobaciones textuales: se leyó el resumen de arXiv de Northcutt et al. (2021)
  (`https://arxiv.org/abs/2103.14749`) y se confirmaron las cifras «≥3,3 %»,
  «≥6 % en validación de ImageNet», «51 % de candidatos confirmados» y el impacto
  sobre ranking de modelos. Se leyó la página de RFC 5321 y se localizaron las
  secciones 4.5.3.1.7, 4.5.3.1.9 y 4.5.4.1. La página de CVAT `/docs/qa/` devolvió
  404; se obtuvieron los enlaces oficiales `/docs/qa-analytics/consensus/` y
  `/docs/qa-analytics/quality-control/` desde la navegación del sitio y se leyó su
  texto (replica jobs, voto mayoritario, Ground Truth/honeypots).

## Fuentes consultadas y nivel de verificación

| Fuente | Identificador / URL | Qué se verificó | Límite |
|---|---|---|---|
| Bender y Friedman (2018) | DOI https://doi.org/10.1162/tacl_a_00041 | Título, autores, revista, volumen y páginas vía OpenAlex `W2911227954` | Resumen/registro; no texto completo |
| Gebru et al. (2021) | DOI https://doi.org/10.1145/3458723 | Título, autores, CACM 64(12):86–92, DOI | Metadatos vía búsqueda/Crossref; no texto completo |
| Mitchell et al. (2019) | DOI https://doi.org/10.1145/3287560.3287596 | Título, autores, FAT* 2019, DOI | Metadatos vía búsqueda; no texto completo |
| Pushkarna et al. (2022) | DOI https://doi.org/10.1145/3531146.3533231 ; arXiv:2204.01075 | Título, autores, FAccT '22, DOI | Resumen y metadatos; no texto completo |
| Northcutt, Athalye y Mueller (2021) | arXiv:2103.14749 | Resumen con cifras y hallazgos | Resumen de arXiv |
| Northcutt, Jiang y Chuang (2021) | DOI https://doi.org/10.1613/jair.1.12125 | Título, autores, JAIR 70:1373–1411 vía OpenAlex `W2988175183` | Registro; no texto completo |
| Han et al. (2018) | arXiv:1804.06872 | Título, autores, NeurIPS 2018, idea de co-teaching/memorización | Resumen/búsqueda; no texto completo |
| Song et al. (2022) | DOI https://doi.org/10.1109/TNNLS.2022.3152527 | Título, autores, IEEE TNNLS, DOI | Resumen/búsqueda; no texto completo |
| Ratner et al. (2017) | DOI https://doi.org/10.14778/3157794.3157797 | Título, autores, PVLDB 11(3):269–282 | Resumen/búsqueda; no texto completo |
| Ren et al. (2021) | DOI https://doi.org/10.1145/3472291 | Título, autores, ACM Computing Surveys 54(9):180 | Resumen/búsqueda; no texto completo |
| Dawid y Skene (1979) | DOI https://doi.org/10.2307/2346806 | Título, autores, JRSS C, DOI | Metadatos y resumen; no texto completo |
| Cohen (1960) | DOI https://doi.org/10.1177/001316446002000104 | Título, autor, EPM 20(1):37–46 | Metadatos vía búsqueda |
| Krippendorff (2004) | DOI https://doi.org/10.1111/j.1468-2958.2004.tb00738.x | Título, autor, Human Communication Research, DOI | Metadatos vía búsqueda |
| Zheng et al. (2023) | arXiv:2306.05685 | Título, autores, NeurIPS 2023 D&B y sesgos de jueces LLM | Resumen/búsqueda; no texto completo |
| Wang et al. (2023) | arXiv:2203.11171 | Título, autores, ICLR 2023 y voto mayoritario | Resumen/búsqueda |
| Dhuliawala et al. (2024) | DOI https://doi.org/10.18653/v1/2024.findings-acl.212 | Título, autores, Findings ACL 2024, método | Resumen/búsqueda |
| Greshake et al. (2023) | DOI https://doi.org/10.1145/3605764.3623985 | Título, autores, AISec '23, inyección indirecta | Resumen/búsqueda |
| OWASP LLM01:2025 | https://genai.owasp.org/llmrisk/llm01-prompt-injection/ | URL oficial (HTTP 200) y descripción de inyección indirecta | Resumen del proyecto; no página completa |
| NIST AI RMF 1.0 | DOI https://doi.org/10.6028/NIST.AI.100-1 | Título, NIST AI 100-1, 2023, funciones GOVERN/MAP/MEASURE/MANAGE | Resumen/búsqueda |
| NIST SP 800-92 | DOI https://doi.org/10.6028/NIST.SP.800-92 | Título, autores, 2006, recomendaciones de gestión de logs | Resumen/búsqueda |
| Kleppmann et al. (2019) | DOI https://doi.org/10.1145/3359591.3359737 | Título, autores, Onward! 2019, siete ideales | Resumen/búsqueda |
| RGPD | https://eur-lex.europa.eu/eli/reg/2016/679/oj | Arts. 5(1)(c)(e), 5(2), 9(1) y 25(1)–(2) | `read_url_content` devolvió página vacía; texto verificado por fragmentos citados de EUR-Lex/gdpr-info en búsqueda |
| Ley 1581 de 2012 | https://www.funcionpublica.gov.co/eva/gestornormativo/norma.php?i=49981 | URL oficial (HTTP 200); autorización, finalidad y circulación restringida | Resumen de búsqueda; no texto completo |
| Label Studio | https://labelstud.io/guide/ml.html | Preanotaciones, revisión humana, aprendizaje activo Enterprise vs Community | Lectura directa de la página |
| CVAT | https://docs.cvat.ai/docs/qa-analytics/consensus/ ; https://docs.cvat.ai/docs/qa-analytics/quality-control/ | Replica jobs, mayoría, Ground Truth/honeypots | Lectura directa de páginas; versión de docs variable |
| FiftyOne | https://docs.voxel51.com/brain/index.html | Enlaces y descripción de `compute_mistakenness` | Página y resumen de búsqueda; no se leyó toda la documentación |
| W3C MediaStream Recording | https://www.w3.org/TR/mediastream-recording/ | `timeslice`, `dataavailable`, límites y agotamiento de recursos | Lectura directa; estado Working Draft 16-mar-2026 |
| MDN MediaRecorder | https://developer.mozilla.org/en-US/docs/Web/API/MediaRecorder | Métodos, eventos, estados y compatibilidad | Lectura directa |
| MDN cuotas de almacenamiento | https://developer.mozilla.org/en-US/docs/Web/API/Storage_API/Storage_quotas_and_eviction_criteria | 5 MiB localStorage, best-effort, `persist()`, `QuotaExceededError`, evicción Safari | Lectura directa |
| WCAG 2.2 | https://www.w3.org/TR/WCAG22/ | Recomendación 12-dic-2024; SC 1.4.2, 2.2.1, 2.2.2, 2.3.1, 4.1.3 | Lectura directa; texto amplio |
| W3C Media Capture and Streams | https://www.w3.org/TR/mediacapture-streams/ | Permisos, contexto seguro, `getUserMedia` | URL y descripción de búsqueda |
| W3C Reporting API / MDN | https://www.w3.org/TR/reporting/ ; https://developer.mozilla.org/en-US/docs/Web/API/Reporting_API | Informes de CSP/fallos, `ReportingObserver` | Resumen de búsqueda |
| RFC 5321 | https://www.rfc-editor.org/rfc/rfc5321 | Contenido mínimo 64 KiB, SIZE, 552, reintentos 30 min/4–5 días | Lectura directa del texto |
| RFC 6409 | https://www.rfc-editor.org/rfc/rfc6409 | Puerto 587, autenticación, timeouts cortos | Lectura directa |
| RFC 4648 | https://www.rfc-editor.org/rfc/rfc4648 | Base64 3 octetos → 4 caracteres | Lectura directa |
| RFC 7208 | https://www.rfc-editor.org/rfc/rfc7208 | SPF y autorización de dominios | Lectura directa (parcial) |
| RFC 7489 | https://www.rfc-editor.org/rfc/rfc7489 | DMARC, From, alineamiento, límites de autenticación | Lectura directa (parcial) |
| RFC 6376 | https://www.rfc-editor.org/rfc/rfc6376 | DKIM (referencia normativa) | Solo URL/estado HTTP; no lectura completa |
| Gmail Help | https://support.google.com/mail/answer/6584 | Límite 25 MB en cuentas personales; Workspace lo fija el administrador; reemplazo por enlace de Drive | Lectura directa |
| W3C PROV-O | https://www.w3.org/TR/prov-o/ | Entity/Activity/Agent y propiedades de procedencia | Lectura directa |
| `navigator.onLine` | MDN (resumen de búsqueda) | No fiabilidad de `true` | Resumen de búsqueda |
| `prefers-reduced-motion` | MDN (resumen de búsqueda) | Preferencia de movimiento reducido | Resumen de búsqueda |

## Repositorio VIE consultado

- `docs/restauracion-barras.md`: estado experimental, `vie_restauracion_ia`, modelos
  v22/v21 y consenso entre cuadros.
- `datasets/escaneo-guias/README.md`: manifiesto, versión `2026-12-26.13`, 2 072
  perfiles reales, splits por video/tiempo y SHA-256.
- `docs/experimentos-restauracion.md`: bitácora y métricas del restaurador.
- `docs/pii.md`: clasificación de PII, cifrado, retenciones y responsables.
- `auditoria_seguridad.md` y `SECURITY.md`: controles existentes, reportes de soporte
  con consentimiento, mapeo SOC 2/Ley 1581.
- `docs/asistente-soporte.md` y `README.md`: telemetría del asistente, retención,
  límites de adjuntos y flujo de soporte.

## Qué quedó incierto o requiere verificación adicional

1. No hay un estudio primario que evalúe «confirmación agéntica de etiquetas» para
   etiquetas Code128; las afirmaciones se apoyan en literatura adyacente de
   anotación, jueces LLM y seguridad de agentes.
2. Los límites reales del proveedor de correo de `vie-app.co` (tamaño máximo,
   cuotas, políticas de adjuntos, autenticación del dominio) no se consultaron; se
   citan límites de RFC y de Gmail como referencias, no como configuración de VIE.
3. La compatibilidad de códecs y el comportamiento de `MediaRecorder`/IndexedDB no se
   probaron en los dispositivos y navegadores de portería de VIE; MDN y el estándar
   describen variabilidad entre navegadores.
4. El RGPD se consultó por fragmentos citados (la página EUR-Lex no se renderizó en
   `read_url_content`); la Ley 1581 se verificó por URL oficial y resumen. La
   aplicabilidad concreta depende del responsable, país del conjunto y contrato; se
   recomienda revisión legal.
5. Las métricas de Northcutt et al. (2021) se verificaron en el resumen de arXiv; no
   se reprodujeron. Las citas de Dawid–Skene, Cohen, Krippendorff, Song, Han, Ren,
   Ratner, Zheng, Wang, Dhuliawala, Greshake, Pushkarna, Mitchell, Gebru y Kleppmann
   se basan en metadatos/resúmenes y no en lectura completa de cada PDF.
6. La documentación de Label Studio distingue Enterprise y Community; las funciones
   de aprendizaje activo automatizado pueden requerir licencia Enterprise.
7. Se intentó consultar Sentry Browser SDK y la página `/docs/qa/` de CVAT; la
   primera devolvió 404 con la URL probada y la segunda se corrigió a las rutas
   oficiales. Sentry no se usó como fuente; la Reporting API cubre el patrón de
   reportes del navegador.
