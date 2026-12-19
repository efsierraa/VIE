# Procedencia — Documentos de identidad en la portería (issue #204)

Investigación hecha el 2026-12-19 con el flujo `/deepresearch` (dos investigadores
`researcher`, un `verifier` y un `reviewer`) para decidir cómo manejar cédula de
ciudadanía, cédula de extranjería y pasaporte en los campos de identificación de VIE.

## Alcance y método

- **T1 (documentos):** formatos y códigos legibles de cédula amarilla (PDF417), cédula
  digital (QR cifrado + MRZ TD1), cédula de extranjería (código bidimensional + MRZ),
  pasaporte (MRZ TD3 + chip NFC ICAO 9303), longitudes de número y Ley 1581 de 2012.
  Brief completo de trabajo en `outputs/.drafts/identificacion-documentos-co-research-docs.md`
  (42 fuentes numeradas y consultas literales).
- **T2 (navegador y NFC):** Web NFC (solo NDEF), WebUSB, WebHID, Web Smart Card API,
  librerías JS para eMRTD, Barcode Detection API, lectores USB 1D/2D y OCR de MRZ.
  Brief de trabajo en `outputs/.drafts/identificacion-documentos-co-research-web.md`
  (68 fuentes numeradas y consultas literales).
- **Verificación:** `verifier` revisó URLs, añadió citas [n] y escribió
  `outputs/.drafts/identificacion-documentos-co-cited.md`; se corrigió la URL de la
  Resolución 4222 de 2024 (sin `www`) y se documentaron las páginas de Registraduría que
  responden 403 a clientes automatizados (leídas por extractos indexados y espejos
  oficiales).
- **Revisión:** `reviewer` revisó el brief citado; sus hallazgos se aplicaron en la
  versión final `outputs/identificacion-documentos-co.md` y en
  `outputs/.drafts/identificacion-documentos-co-verification.md`.

## Fuentes primarias usadas

- Registraduría Nacional del Estado Civil — Cédula de ciudadanía:
  <https://www.registraduria.gov.co/-Cedula-de-Ciudadania-.html>
- Registraduría — Seguridad de la cédula digital:
  <https://wapp.registraduria.gov.co/identificacion/cedula-digital/seguridad.html>
- Registraduría — Cédula digital 2.0:
  <https://registraduria.gov.co/Cedula-digital-2-0-nueva-actualizacion-contiene-la-autenticacion-de-la-firma-de.html>
- Registraduría — Circular Única de Registro Civil e Identificación (2023):
  <https://cancilleria.gov.co/sites/default/files/Normograma/docs/pdf/circular_registraduria_0001_2023.pdf>
- Migración Colombia — Resoluciones 1395 de 2025, 2570 de 2019 y 4222 de 2024
  (normograma de Cancillería).
- ICAO Doc 9303, Partes 4, 5, 10, 11 y 12:
  <https://www.icao.int/publications/doc-series/doc-9303>
- W3C Web NFC: <https://w3c.github.io/web-nfc/>; MDN Web NFC:
  <https://developer.mozilla.org/en-US/docs/Web/API/Web_NFC_API>
- WHATWG WebUSB, clases de interfaz protegidas:
  <https://usb.spec.whatwg.org/#has-a-protected-interface-class>
- WICG Web Smart Card: <https://wicg.github.io/web-smart-card/>
- Congreso de Colombia — Ley Estatutaria 1581 de 2012:
  <https://www.jep.gov.co/Normograma/NORMOGRAMA%20DE%20PROCESOS/Leyes/25.%20LEY%20ESTATUTARIA%201581%20DE%202012.pdf>
- Repositorios técnicos: `Eitol/colombian-cedula-reader` (PDF417),
  `Eitol/colombian_cedula_mrz_reader` (TD1), `johan-sellstrom/web-nfc-iso-dep`
  (propuesta `NFCIsoDepReader`), `Sec-ant/zxing-wasm`, `mrz-scanner-web`,
  `web-mrz-reader`.

## Evidencia local y artefactos

- `outputs/identificacion-documentos-co.md` — brief final citado.
- `outputs/.drafts/identificacion-documentos-co-{draft,cited,research-docs,research-web}.md`
  — borradores y notas de investigación.
- `outputs/.plans/identificacion-documentos-co*.md` y `*-workflow.js` — plan y encargos.
- `docs/documentos-identidad.md` — decisión de producto y funcionamiento en VIE.
- `docs/experimentos-restauracion.md` — bitácora del parser (autoresearch).
- `docs/qa/identificacion-documentos-204/` — capturas antes/después y resultados de QA.
- `ignored/autoresearch-identificacion/` — banco de 16 casos (local, no versionado).
- `ignored/qa-identidad-204/` — scripts de QA y perfiles de Chrome (local, no versionado).

## Nota de fiabilidad

Las conclusiones sobre qué puede leer un navegador se apoyan en especificaciones y
documentación de plataforma; las del formato PDF417 y de la MRZ TD1 colombiana, en
documentación técnica y repositorios abiertos (fuentes secundarias) más el estándar
ICAO. No se probó con documentos reales ni con hardware NFC/lectores 2D físicos; el QR
de la cédula digital se trata como opaco porque la Registraduría lo describe como cifrado
y no se encontró especificación pública.
