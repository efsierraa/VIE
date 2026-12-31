# Generated codes: QR or barcode

[Español](codigos-generados.md) | English | [Português](codigos-generados-pt.md) | [Français](codigos-generados-fr.md)

Visit passes and package claim codes are generated in two possible formats: **QR** or
**Code128 barcode**. Building administration chooses the format and it applies to every
role in the building. The default format is barcode. Gate scanners always accept both
formats.

## Where it is chosen

In **My profile** (`/cuenta`), section **Format of building codes**, building
administration (role `admin`) has two exclusive options:

- **Barcode** (value `barras`, default): the code carries the short code with a
  timestamp.
- **QR** (value `qr`): the code carries the signed token the app already used.

The preference is stored on the building (`conjuntos.formato_codigo`) and is read and
written with `PATCH /api/perfil` (`{"formato_codigo": "qr"|"barras"}`). Only the `admin`
role can send that field; any other role receives `403` and the building format does not
change. Sending `null` or `""` as administration resets it to `barras`. The response
returns the effective format in `formato_codigo`. Changes are recorded in the building's
edit control.

Other accounts see the **Format of building codes** section with the current format and a
notice: only building administration can change it. Those accounts have no radio buttons
or save button. Platform superadministration has no operational data and does not show
this control.

The format chosen by administration applies to codes generated anywhere in the building,
regardless of the role that creates, reissues, shares, or downloads them:

| Screen / action | Role that generates | Effective format | Generation point |
|---|---|---|---|
| Resident creates, shows, or downloads a visit pass | Resident | Building format | `POST /api/visits`, `GET /api/visits/{uuid}/pass`, `GET /api/visits/{uuid}/pass/imagen` |
| Guard records a manual entry, resends, or downloads a pass | Guard | Building format | `POST /api/visits/manual`, `GET /api/visits/{uuid}/pass`, `GET /api/visits/{uuid}/pass/imagen` |
| Administration reissues or downloads a visit pass | Admin | Building format | `GET /api/visits/{uuid}/pass`, `GET /api/visits/{uuid}/pass/imagen` |
| Resident views a package code at the gate | Resident | Building format | `GET /api/packages/mine` and `/residente` |
| Resident, guard, or administration shows a package claim | Resident, guard, or admin | Building format | `GET /api/packages/{uuid}/pass` |
| Guard registers an unregistered package | Guard | Building format | `POST /api/packages/manual` |
| Administration reissues a visit or package from history | Admin | Building format | `GET /api/visits/{uuid}/pass`, `GET /api/packages/{uuid}/pass` |

**Exception in package notices.** Every email or WhatsApp notice (to a registered resident
or an unregistered recipient) always includes the **signed claim QR**, even when the
community uses `barras`; if the community uses `barras`, it also adds the Code128 of the
short code. The unregistered recipient's QR is an alternative that does not exonerate.
The rest of the generated codes follow the effective format.

The QR for enabling two-step verification (`/api/me/2fa/setup/start`) and identity document
codes do not change: they do not depend on this format.

## Content and uniqueness

```mermaid
flowchart TD
  A[Account generating the code] --> B{conjuntos.formato_codigo == qr?}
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

- **QR**: the content is the same signed token as always (`uuid.timestamp.firma`), which
  the server validates by signature, validity, and state.
- **Barcode**: Code128B encodes the text `CODIGO-TIMESTAMP`, for example
  `K7M2PA-1A2B3C`. `CODIGO` is the six-character short code of the pass or package;
  `TIMESTAMP` is the UTC emission time in uppercase base36 milliseconds. The timestamp
  makes each issuance unique and limits its use to the record lifetime.
- **Validation on scan**: when the reader receives text without dots (a short code or
  `CODIGO-TIMESTAMP`), the server separates the code from the timestamp, looks up the
  visit or package in the guard's building, and requires the timestamp to fall between
  record creation (with a `5` minute margin) and the scan moment (with the same margin).
  A short code typed by hand without a timestamp still works as before. Reading either
  format does not depend on the current value of `conjuntos.formato_codigo`: an already
  issued QR code is still validated after the building switches to barcode, and vice
  versa.
- **Image and PNG download**: barcodes use a `3` px module and `120` px bar height
  (roughly `606`–`672` px wide), and QR codes use `box_size=8` with a `4`-module quiet
  zone so passes stay scannable after JPEG recompression in delivery and messaging apps.
  Visit captions include only the short code, destination with the community's configured
  labels, and local expiration (`Valid until`), with no PII (no name, ID, contact, subject,
  or free-text role); package captions keep code and destination. Captions are drawn with
  `DejaVuSans-Bold.ttf` bundled in `app/static/fonts/` (full Latin coverage, license in
  `LICENSE-DejaVu.txt`). `GET /api/visits/{uuid}/pass/imagen` returns the authenticated PNG
  with `Content-Disposition: attachment` (sanitized filename), `Cache-Control: private,
  no-store`, `X-Content-Type-Options: nosniff`, `Cross-Origin-Resource-Policy: same-origin`,
  `cross-site` request rejection, and a rate limit of `40` downloads per minute per IP.
- **Missing short code**: if the format is `barras` and a record has no short code, the
  generator does not fall back to QR: it raises an error. Historical packages receive a
  short code during startup cleanup (`asignar_codigos_faltantes`).

## Security and delivery effect

The barcode uses the **short code**, not the signed token. For visits it works the same
as typing the short code for entry or exit. For packages, scanning a barcode is processed
as delivery by code: it is a **valid alternative** for claiming with a standard webcam,
but **it is not as secure as QR**, because it does not carry the resident's signature and
does not exonerate the guard in a dispute. The profile screen warns about this before
changing the format. Barcode is the default format; QR is the only one that produces
verified delivery (`metodo_entrega = "qr"`) for a registered resident. A QR code or
barcode for an unregistered package always remains `busqueda` and requires a document.

## Migration and source of truth

The source of truth is `conjuntos.formato_codigo` (`VARCHAR(10) NOT NULL`, default
`barras`). `users.formato_codigo` was the previous source; its column may still exist in
existing databases, but the application no longer reads or writes it. No column is
dropped and no operational records are touched.

The migration lives in `app/main.py::_agregar_formato_codigo_conjunto()` and runs from
`_ensure_schema()` on every startup. On SQLite and PostgreSQL:

1. If `conjuntos.formato_codigo` already exists, it does nothing: a later administration
   change is not overwritten with an old `users.formato_codigo` value.
2. If it is missing, it adds the column with default `barras` and, in the same
   transaction, inherits the administration choice for each building.
3. To inherit, it takes the administrator with a valid value (`qr` or `barras`) and the
   highest `users.id`, preferring active administrators over inactive ones, and writes
   each building's format explicitly (including `barras`). If no administrator has a
   valid value, the building stays on `barras`.
4. Inheritance is read inside the transaction. On PostgreSQL an advisory lock serializes
   concurrent worker startups and `ADD COLUMN IF NOT EXISTS` avoids duplicating the
   column; the second worker waits, sees the created column, and does not reapply
   inheritance. On SQLite, writes are serialized by the database; if two startups
   collide with the column already created after the winner committed, the loser tolerates
   the existing-column error because the winner's `ALTER` and inheritance committed
   together. A lock or connection failure is not hidden: startup fails with the original
   error. The `ALTER` and the inheritance update commit together; if no valid
   administrator existed, the column keeps the default value `barras`.

`_ensure_schema()` runs `_migrar_multiconjunto()` before this migration: in a database
predating multi-building support, the default building already exists and
`users.conjunto_id` is filled when the administration choice is inherited, so it is not
lost.

If a package at the gate has no short code when listed, the API adds
`codigo_error: "error.api.registro_sin_codigo"` and `/residente` shows the translated
notice without hiding the rest of the packages.

## Where the code lives

- `app/codigos.py`: QR and Code128 generator, `formato_efectivo`, `codigo_barras_unico`,
  timestamp separation and validation.
- `app/static/fonts/DejaVuSans-Bold.ttf` and `LICENSE-DejaVu.txt`: bundled caption font;
  `app/codigos.py` loads it before system fonts and `scripts/make_icons.py` uses it when
  regenerating the icons.
- `app/models.py` and `app/main.py`: `conjuntos.formato_codigo` column, migration with
  default `barras`, and inheritance from the administration choice.
- `app/routers/api.py`: `PATCH /api/perfil` (only `admin` changes the building's
  `formato_codigo`), generation in visit and package endpoints, and reading short or
  timestamped codes in `/api/scan`, `/api/scan/qr`, and `/api/packages/scan`.
- `app/templates/cuenta.html` and `app/static/js/cuenta.js`: **Format of building codes**
  selector only for administration; current format and notice for other accounts.
- Resident, guard, packages, administration, and `porteria.js` templates and JS: image
  format, "Ver código" / "Descargar código" labels, and short/barcode detection on scan.
- `app/static/js/escaneo_barras.js`: custom Code128 reader that decodes the barcode in
  the browser in addition to QR.

## Verification

```powershell
.venv\Scripts\python -m pytest tests/test_codigos_generados.py tests/test_configuracion_camara.py tests/test_escaneo_barras.py
```

`tests/test_codigos_generados.py` verifies that only administration sees and saves the
format, that residents and guards receive `403` and see the current format without
controls, that the default is `barras`, that the building format applies to resident,
guard, packages, and history and switches to the opposite format when changed, that the
migration preserves the administration choice with a deterministic rule, that both
formats scan even after the configuration changes, and that a visit pass and package claim
 decode with the custom Code128 reader. It also tests that the timestamp makes each code
 unique, that an old or future timestamp is rejected, and that short codes without a
 timestamp still work, that the caption loads the bundled font when system fonts fail,
 and that the label is translated into English. Visual QA for the format is in
 [`docs/qa/qr-barras-248/README.md`](qa/qr-barras-248/README.md) and for the caption in
 [`docs/qa/qr-leyenda-acentos/README.md`](qa/qr-leyenda-acentos/README.md).
