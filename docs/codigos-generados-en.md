# Generated codes: QR or barcode

[Español](codigos-generados.md) | English

Visit passes and package claim codes are generated in two possible formats: **QR** or **Code128 barcode**. The default format is barcode. Only community administration (role `admin`) can change it; all other roles always use barcode. Gate scanners always accept both formats.

## Where it is chosen

In **My profile** (`/cuenta`), section **Format of my codes**, community administration (role `admin`) has two exclusive options:

- **Barcode** (value `barras`, default): the code carries the short code with a timestamp.
- **QR** (value `qr`): the code carries the signed token the app already used.

The preference is stored per user in `users.formato_codigo` and is read and written with `PATCH /api/perfil` (`{"formato_codigo": "qr"|"barras"}`). Only the `admin` role can send that field; any other role receives `403` and its codes are always generated in `barras` format, even if the row has another value. Changes are recorded in edit control.

Other accounts see the **Format of codes** section with a notice: only community administration can choose between barcode and QR, and pass and claim codes are always issued as barcode. Those accounts have no radio buttons or save button.

The format chosen by administration applies to codes that administration generates, reissues, shares by WhatsApp, or downloads for visitors and packages:

| Screen / action | Role that generates | Effective format | Generation point |
|---|---|---|---|
| Resident creates or shows a visit pass | Resident | `barras` | `POST /api/visits`, `GET /api/visits/{uuid}/pass` |
| Guard records a manual entry or resends a pass | Guard | `barras` | `POST /api/visits/manual`, `GET /api/visits/{uuid}/pass` |
| Administration reissues a visit pass | Admin | The one in their profile (`barras` by default) | `GET /api/visits/{uuid}/pass` |
| Resident views a package code at the gate | Resident | `barras` | `GET /api/packages/mine` and `/residente` |
| Guard or administration shows a package claim | Guard or admin | `barras` for guard; profile format for administration | `GET /api/packages/{uuid}/pass` |
| Guard registers an unregistered package | Guard | `barras` | `POST /api/packages/manual` |

The QR for enabling two-step verification (`/api/me/2fa/setup/start`) does not change: it is always QR.

## Content and uniqueness

```mermaid
flowchart TD
  A[Account generating the code] --> B{Is it an admin with qr format?}
  B -->|yes| T[Signed token with uuid and timestamp]
  B -->|no| C[Short code + '-' + UTC timestamp in base36 milliseconds]
  T --> I[PNG with caption: Código and torre·apto]
  C --> I
  I --> S[Guard scans with camera: QR or Code128]
  S --> L{Is it a short code or barcode?}
  L -->|no| V[Validate signed token]
  L -->|yes| C2[Look up short code in visits or packages]
  C2 --> U[Validate timestamp within the record lifetime]
  U --> R[Process entry/exit or show package]
```

- **QR**: the content is the same signed token as always (`uuid.timestamp.firma`), which the server validates by signature, validity, and state.
- **Barcode**: Code128B encodes the text `CODIGO-TIMESTAMP`, for example `K7M2PA-1A2B3C`. `CODIGO` is the six-character short code of the pass or package; `TIMESTAMP` is the UTC emission time in uppercase base36 milliseconds. The timestamp makes each issuance unique and limits its use to the record lifetime.
- **Validation on scan**: when the reader receives text without dots (short code or `CODIGO-TIMESTAMP`), the server separates the code from the timestamp, looks up the visit or package in the guard's community, and requires the timestamp to fall between record creation (with a `5` minute margin) and the scan moment (with the same margin). A short code typed by hand without a timestamp still works as before.
- **Image**: the PNG is approximately `404`–`448` px wide depending on code length and carries the same caption lines as the QR (code and torre·apto). In the interface it is shown at full card width (`formato-barras`) and the buttons say "Ver código" or "Descargar código".

## Security and delivery effect

The barcode uses the **short code**, not the signed token. For visits it works the same as typing the short code for entry or exit. For packages, scanning a barcode is processed as delivery by code: it is a **valid alternative** for claiming with a standard webcam, but **it is not as secure as QR**, because it does not carry the resident's signature and does not exonerate the guard in a dispute. The profile screen warns about this before changing the format. Barcode is the default format; QR is the only one that produces verified delivery (`metodo_entrega = "qr"`).

## Where the code lives

- `app/codigos.py`: QR and Code128 generator, `formato_efectivo`, `codigo_barras_unico`, timestamp separation and validation.
- `app/models.py` and `app/main.py`: `users.formato_codigo` column, migration with default `barras`, and normalization for non-`admin` roles and values outside `qr`/`barras`.
- `app/routers/api.py`: `PATCH /api/perfil` (only `admin` changes `formato_codigo`), generation in visit and package endpoints, and reading short or timestamped codes in `/api/scan`, `/api/scan/qr`, and `/api/packages/scan`.
- `app/templates/cuenta.html` and `app/static/js/cuenta.js`: **Format of my codes** selector only for administration; fixed format notice for other accounts.
- Resident, guard, packages, administration, and `porteria.js` templates and JS: image format, "Ver código" / "Descargar código" labels, and short/barcode detection on scan.
- `app/static/js/escaneo_barras.js`: custom Code128 reader that decodes the barcode in the browser in addition to QR.

## Verification

```powershell
.venv\Scripts\python -m pytest tests/test_codigos_generados.py tests/test_configuracion_camara.py tests/test_escaneo_barras.py
```

`tests/test_codigos_generados.py` verifies that only administration sees and saves the preference, that residents and guards receive `403` and always generate barcode even if the row has another value, that the default format is `barras`, and that a visit pass and a package claim decode with the custom Code128 reader. It also tests that the timestamp makes each code unique, that an old or future timestamp is rejected, and that short codes without a timestamp still work. Chromium QA is in [`docs/qa/escaneo-webcam-167/README.md`](qa/escaneo-webcam-167/README.md).
