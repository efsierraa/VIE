# Identity documents in VIE

[Español](documentos-identidad.md) | English | [Português](documentos-identidad-pt.md) | [Français](documentos-identidad-fr.md)

Fields that request identification — manual entry and visit editing in `/guarda`, new visit in `/residente`, editing in `/admin/historial`, and claiming an unregistered package in `/guarda/paquetes` — accept the building country's document types. In Colombia, ID cards offer **receive the document by its code** as the recommended method; in Mexico, the United States, Canada, and Brazil, the initial types are manual with a supporting photo.

Support research (document formats, readable codes, and browser limits) is in [`outputs/identificacion-documentos-co.md`](../outputs/identificacion-documentos-co.md).

The building country (`Conjunto.pais`, see [`docs/paises-en.md`](paises-en.md)) decides which document types are offered for new records and with which rules. The initial list enables Colombia (`CO`), Mexico (`MX`), the United States (`US`), Canada (`CA`), and Brazil (`BR`). Historical type labels come from the global code registry in `app/paises.py`, not from the current country's list; editing a record without changing its document keeps the stored value without revalidating it.

When the content identifies the type by itself, that derived type takes priority over the selector: PDF417 corresponds to `CC` and MRZ TD3 to `PAS`. For an opaque QR or an MRZ TD1/TD2, the server validates the chosen type against the profile's enabled types. A PDF417 or passport not enabled in the country is rejected with a specific message.

## Document types

| Type | Stored code | Number | What VIE does |
|---|---|---|---|
| National ID card (default) | `CC` | 3 to 10 digits | Receives via PDF417 from the yellow ID card or via QR from the digital ID card; if there is no readable code, supporting photo |
| Foreigner ID card | `CE` | 3 to 15 letters or digits | Receives via QR from the foreigner ID card (stored as evidence) and asks for the number; if there is no code, supporting photo |
| Passport | `PAS` | 4 to 20 letters or digits | The number is typed and a photo of the data page is taken as support; the NFC chip is not read from the browser |

Mexico (`MX`) offers `INE` (default, 10 to 20 letters or digits), `CURP` (18 characters),
and `PAS`; the United States (`US`) offers `DL` (default, 4 to 20 letters or digits), `ID`
(4 to 20 letters or digits), and `PAS`; Canada (`CA`) offers `DL` (default, driver's
license, 4 to 20 letters or digits), `PID` (provincial ID, 4 to 20 letters or digits,
stored in uppercase), and `PAS`; Brazil (`BR`) offers `CPF` (default, 11 digits), `RG`
(Registro Geral, 5 to 14 letters or digits, stored in uppercase), `CNH` (Carteira
Nacional de Habilitação, 11 digits), and `PAS`. Those types have no code reader in the
interface: they ask for a manual number and a supporting photo. Canadian provincial
formats vary and may include hyphens: the app asks to omit hyphens and spaces and rejects
the number if they are written. Canada does not collect the social insurance number (SIN)
or provincial health cards.

Without an explicit type, the API uses the country's default type (`CC` in Colombia, `INE`
in Mexico, `DL` in the United States, `DL` in Canada, `CPF` in Brazil). Historical records
keep their type and label.

## How the ID card is received

```mermaid
flowchart TD
  A[Identification field] --> B{Document type}
  B -->|National ID card| C[Receive with ID card code]
  B -->|Foreigner ID card| C
  B -->|Passport| H[Type number: NFC is not read in the browser]
  C --> D[Scan with camera or 2D reader]
  D --> E{What code is it?}
  E -->|PDF417 from yellow ID card| F[Reads number, first and last names; matches with label or form; fills empty names]
  E -->|QR from digital or foreigner ID card| G[Stores HMAC of code as signature; asks for number]
  E -->|MRZ area as text| I[Validates check digits; fills number and names]
  F --> J[Form ready to save]
  G --> J
  I --> J
```

### PDF417 from the yellow ID card

The back of the yellow ID card with holograms carries a PDF417. VIE tries to read it with the camera or with a USB 2D reader in keyboard mode. The identification camera uses the same process as the QR and barcode readers: camera selected in **Camera settings** (the dialog exists in `/guarda`, `/guarda/paquetes`, and `/developer`; the preference is shared in this browser), high-resolution video (1920×1080 ideal), continuous focus, exposure, and white balance when the track exposes them, and the shared zoom pill (`1×`–`10×` native if the camera allows it, or digital zoom by center crop). To decode, it uses `BarcodeDetector` with `qr_code` and `pdf417` formats when the browser supports them; otherwise it uses `jsQR` for the high-density QR of the digital ID and the included decoder (`html5-qrcode`/ZXing) for PDF417, applying the digital zoom crop first and retrying each frame. The digital ID QR is very dense: the camera must move closer until it fills the frame; if it still does not read, the supporting photo is taken and the number is typed. From the code it extracts document number, first names, last names, and date of birth; with the names:

- If the first and last names form is empty, it fills it.
- If it already has names (or it is a package claim with label names), it checks them and shows "coinciden" or "NO coinciden".

The byte layout and field offsets come from a single open repository (reverse engineering, not an official specification); reading by camera or 2D reader must be validated with real ID cards of different vintages. The parser accepts content with NUL bytes (camera or 2D reader), with collapsed NULs, and without NULs (HID readers that discard control characters; in that case it can only recover the document number). A keyboard HID reader does not preserve the padding needed to repair fields by position. Field and offset details are in [`app/documentos.py`](../app/documentos.py).

### QR from the digital ID and foreigner ID card

The polycarbonate digital ID replaces the barcode with an **encrypted QR** containing security and biometric data, readable only by authorized devices; the foreigner ID card also carries a two-dimensional code. VIE **does not decrypt** that QR or validate it against the Registraduría or Migración Colombia: there is no public API to do so.

What it does:

1. Captures the QR content with the camera and sends it to the server.
2. The server returns an **HMAC-SHA-256** of the content (the "signature") and stores it as evidence in the record (`id_firma` in visits, `firma_doc_tercero` in packages). The raw content is not stored.
3. It asks to type the number shown on the document. That number is stored together with the type (`CC` or `CE`), method `qr`, and signature.

The interface avoids promising authenticity verification: it speaks of the "signature" or "evidence" of the scanned code and of name matching, not of an official verification.

### MRZ

The digital ID and foreigner ID card carry a TD1 machine-readable zone on the back; passports carry a TD3. When the MRZ arrives as text at `POST /api/documentos/analizar` (for example, from an OCR or pasted by the person), VIE validates the check digits for number, birth, and expiry, extracts first and last names, and on the Colombian ID takes the 10-digit NUIP from the optional data on line 2. The current interface does not OCR the MRZ: the camera reader targets QR and PDF417.

### Passport and NFC

The electronic passport chip follows ICAO Doc 9303: it uses ISO-DEP and ISO 7816 commands with BAC or PACE. **A web browser cannot read it**: Web NFC only exchanges NDEF messages; WebUSB blocks the Smart Card class (0x0B) of CCID readers; WebHID does not apply; and the Web Smart Card API only exists in ChromeOS for Isolated Web Apps. Therefore, when **Passport** is chosen, VIE hides the scan button, explains that the NFC chip cannot be read from the browser, and asks to type the number as it appears on the document.

## Supporting document photo

When the document has no readable code (passport, damaged ID card, or code-less document) or when the operator wants an additional backup, the **Identificación** field allows **Tomar foto del documento**:

- The photo is taken with the desktop camera in a preview dialog (**Capture photo** delivers a JPEG of the frame) or with the phone's native camera on mobile (`capture="environment"`); a JPEG/PNG/WEBP file can also be chosen. On desktop the dialog requests the camera saved in **Camera settings** (that dialog exists in `/guarda`, `/guarda/paquetes`, and `/developer`; the preference is shared in this browser); if it is not available, it uses the automatic camera, warns about it, and keeps the preference. On mobile the native picker does not accept `deviceId`. It is compressed in the browser, and the server validates it again with Pillow: size and pixel limits, re-encoding to JPEG, and EXIF/GPS removal. HEIC format or the original is not stored.
- **Mandatory** when there is no readable code; **optional** when a PDF417, QR, or MRZ was already scanned. Without a code, the method is `foto` and the server calculates a HMAC-SHA-256 integrity signature over the normalized JPEG (`firma_foto_documento`). With a code, the method and signature are those of the code and the photo remains as backup.
- The image is stored **encrypted** (Fernet with a key derived from `VIE_SECRET`) in the `document_evidence_photos` table, separate from the package photo and its 30-day deletion. It is associated with a visit or package by `entity_type` and `entity_uuid`, and expires after **12 months** (`expires_at`), purged with the startup sweep, manual retention, or owner record purge.
- The photo can only be viewed by **guard or administration of the same community** at `GET /api/visits/{uuid}/documento-foto` and `GET /api/packages/{uuid}/documento-foto`, with `Cache-Control: private, no-store` and the query logged. It is not embedded in HTML/JSON or exposed to the resident; the list shows a "Ver foto del documento" link.
- The photo supports human review: no QR is decrypted, no biometric recognition is performed, and the document's authenticity is not validated. Later code matching still applies only to `pdf417`, `qr`, and `mrz` methods; for `foto`, matching responds `verificable: false`.
- The encryption key is derived from `VIE_SECRET`: changing the secret prevents decrypting existing photos (they remain until expiry or purge).
- In `/guarda`, manual entry for an unregistered guest requires evidence: a readable code if one exists or a photo if there is none; it cannot be closed with the typed number alone. The same applies when claiming an unregistered package. In a resident's new visit, identification is optional and the number is stored as a manual reference without requiring a code or photo, because the resident normally only has the number; when editing or changing the document from the gate, the edit evidence rules apply.

## Stored evidence

| Field in visits | Field in packages | Values |
|---|---|---|
| `id_tipo` | `tipo_doc_tercero` | Global registry code (`CC`, `CE`, `DL`, `PID`, `ID`, `INE`, `CURP`, `CPF`, `RG`, `CNH`, `PAS`) |
| `id_metodo` | `metodo_doc_tercero` | `manual` (legacy), `pdf417`, `qr`, `mrz`, `foto` |
| `id_firma` | `firma_doc_tercero` | HMAC-SHA-256 (64 hex) of the scanned code or normalized photo; empty in historical manual records |
| `document_evidence_photos` | `document_evidence_photos` | Encrypted photo, MIME, who took it, capture date, and 12-month expiry |

Method and signature must be consistent: a code method requires the signature returned by `/api/documentos/analizar`; a `foto` method requires the normalized photo and its server-calculated integrity signature; a number without a signature is `manual` (legacy only); `pdf417` only applies to `CC` and `qr` does not apply to `PAS`. The server analyzes the received content to calculate the signature: for PDF417 over `pdf417\n{número}`, for MRZ over `mrz\n{formato}\n{número}`, and for QR over `qr\n{contenido}`; a signature sent by the client without the content is not accepted. The HMAC key is derived from `VIE_SECRET`. The HMAC is deterministic: the same code produces the same signature on repeated reads and on two deployments sharing the same secret; the signature cannot be reversed without the key, but it does not promise resistance to correlation. Changing `VIE_SECRET` makes new signatures differ from old ones (the stored value is preserved).

When editing a visit, if the number and type do not change and the interface does not send a new method, the previous evidence is preserved. Changing the number or type leaves the document as `manual` without a signature.

## Privacy

The encrypted QR of the digital ID may contain biometric data, which Law 1581 of 2012 classifies as sensitive data. VIE does not store the raw QR content or the content of the scanned code: it stores an HMAC with the server key and only the fields needed to match the delivery (type, number, visitor or recipient names). The supporting photo, when captured, is stored encrypted in a separate table, restricted to guard/administration, and purged after 12 months or with the record; it is never exposed in resident responses. The HMAC is deterministic (same input and same secret give the same signature), so it does not promise to prevent correlating reads; its advantage is not storing biometrics or raw content. The number and names were already stored before this feature in visits and in unregistered package delivery. Canada does not collect the social insurance number (SIN) or provincial health cards.

## Later matching and disputes

When the resident disputes delivery of an unregistered package, gate staff or administration can **re-check** the document against the evidence stored at delivery. Matching uses the same server analysis: the scanned content is sent (by camera, 2D reader, or pasted, up to 4096 characters) and the server calculates the canonical signature and compares it in constant time with `firma_doc_tercero`; it also requires the re-analyzed format to match the method recorded at delivery (`pdf417`, `qr`, or `mrz`) and, if the document carries a number, that it match `cedula_tercero`. For PDF417 and MRZ the number comes from the code; for QR the code does not carry the number in clear text, so the interface asks to type it and the server normalizes and compares it with `cedula_tercero` before declaring a match (`requiere_numero` while it is missing). For records created with the previous signature of raw content (PR #206), matching also accepts that legacy signature only if the presented text matches exactly; new signatures are canonical. No QR is decrypted and the Registraduría or Migración is not queried.

```mermaid
sequenceDiagram
  actor G as Guard or admin
  participant UI as Match document dialog
  participant API as POST /api/packages/{uuid}/verificar-documento
  participant DB as package_document_checks
  G->>UI: Scans or pastes presented document
  UI->>API: type, content
  API->>API: analyzes on server and calculates canonical signature
  API->>DB: adds row (verifier, format, match, date)
  API-->>UI: match / NO match, presented number and name
  UI-->>G: result; on close reloads the row
```

- **Who can match:** guard and administration of the community. The resident receives `403` on the endpoint; on screens they see the matching result without the document number or signature.
- **Append-only history:** every attempt adds a row in `package_document_checks` (`conjunto_id`, `package_id`, `package_uuid`, `verifier_id`, `formato`, `coincide`, `created_at`). The previous row is not overwritten; the package record shows the latest match and total count, and each match is also added to edit control. Excel adds the columns "Verificada el", "Verificada por", "Formato verificado", and "N.º de verificaciones".
- **Manual:** a hand-typed document has no code signature; the endpoint responds `verificable: false` without adding a row and the interface does not show the match button.
- **Gate:** `/guarda/paquetes` separates **Disputas abiertas** (any date) from **Entregados hoy**; open disputes are not duplicated in today's list. Each dispute row shows the evidence, the latest match, **Cotejar documento**, and **Resolver disputa**.
- **Mobile:** guard, administration, and resident package tables become cards below 700 px; actions remain visible and touch buttons are at least 44 px high. On desktop, the administration actions column stays fixed to the right edge.
- **Dialog:** identifies the package and recipient, opens with focus on the **Número leído del documento** field, and accepts camera, paste, or a USB 2D reader burst in keyboard mode. That field is read-only except after reading the QR, when it is enabled to type the number shown on the document and match it; it is marked for the USB reader inside `dialog[open]`. The gate or administration capturer delivers the reading even when the dialog is open. In normal forms the USB reader still consumes only strong PDF417/MRZ to avoid confusing keys with a code.
- **Response privacy:** `POST /api/packages/{uuid}/confirmar`, `/disputar`, and `/resolver` return the package with `para_residente=True` when the caller is a resident; they do not include `cedula_tercero` or `firma_doc_tercero`.
- **Limits:** matching confirms that the presented code corresponds to the stored evidence, not the identity of the person presenting it. The system assumes that whoever operates the database or server does not alter the history.

## Where it appears

| Screen | Field | Behavior |
|---|---|---|
| `/guarda` · manual entry | `id_number`, `id_tipo`, `id_metodo`, `id_firma` | By code or typed; fills empty names |
| `/guarda` · edit manual entry | same | Preloads type and number; preserves evidence if the document does not change |
| `/guarda/paquetes` · unregistered claim | `cedula`, `tipo_documento`, `metodo_documento`, `firma_documento` | Matches PDF417 names with label names |
| `/residente` · new visit | `id_number`, `id_tipo`, `id_metodo`, `id_firma` | Number only: the resident usually does not have the visitor's physical document; stored as `manual` without requiring code or photo |
| `/admin/historial` · edit manual entry | same | Same as guard editing |

A USB 2D reader in keyboard mode can send PDF417 or MRZ as a burst: if focus is in the **Número** field of an identification, `identificacion.js` consumes the reading before the pass reader. It only consumes codes that unambiguously identify a document (`PubDSK_` or `<<` in MRZ); an opaque pass or package token, or an encrypted ID card QR, is not auto-consumed and follows its normal flow (ID card QR is read with the camera). The exception is the **Cotejar documento** dialog, where focus is in a dedicated read-only field: any non-empty reading is accepted there, including the QR of a digital ID, because the field's only purpose is to receive the document to compare.

## Tests

- `tests/test_documentos_identidad.py`: PDF417 parser (fixed, collapsed, no NUL), TD1/TD3 MRZ, type and method normalization, API, and persistence in visits and packages.
- `ignored/autoresearch-identificacion/bench.py` (local): 16-case benchmark used in the autoresearch cycle; result 16/16 after two improvements (MRZ window with noise and PDF417 number without NUL).
- Browser QA and before/after screenshots: [`docs/qa/identificacion-documentos-204/README.md`](qa/identificacion-documentos-204/README.md), [`docs/qa/verificacion-documento-208/README.md`](qa/verificacion-documento-208/README.md), and, for camera zoom and PDF417, [`docs/qa/escaner-cedula/README.md`](qa/escaner-cedula/README.md). PDF417 reading was tested with payloads built according to the documented layout and a synthetic PDF417 in Y4M video, not with a physical ID card. Byte fidelity of `BarcodeDetector`'s `rawValue` on a real PDF417 remains pending testing.
- Attempt log: [`docs/experimentos-restauracion.md`](experimentos-restauracion.md).

## References

- Registraduría Nacional del Estado Civil — Cédula de ciudadanía: <https://www.registraduria.gov.co/-Cedula-de-Ciudadania-.html>
- Registraduría — Seguridad de la cédula digital: <https://wapp.registraduria.gov.co/identificacion/cedula-digital/seguridad.html>
- Migración Colombia — Resolución 1395 de 2025 (cédula de extranjería, ICAO 9303): <https://cancilleria.gov.co/normograma/compilacion/docs/resolucion_uaemc_1395_2025.htm>
- ICAO Doc 9303, Partes 4, 5, 10 y 11: <https://www.icao.int/publications/doc-series/doc-9303>
- W3C Web NFC: <https://w3c.github.io/web-nfc/> · MDN: <https://developer.mozilla.org/en-US/docs/Web/API/Web_NFC_API>
- `Eitol/colombian-cedula-reader` (PDF417) and `Eitol/colombian_cedula_mrz_reader` (MRZ TD1): <https://github.com/Eitol/colombian-cedula-reader>, <https://github.com/Eitol/colombian_cedula_mrz_reader>
- `NFCIsoDepReader` proposal: <https://github.com/johan-sellstrom/web-nfc-iso-dep>
