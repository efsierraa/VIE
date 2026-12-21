**Idioma / Language:** [Español](contingencia-paquetes-csv.md) | English | [Português](contingencia-paquetes-csv-pt.md) | [Français](contingencia-paquetes-csv-fr.md)

# Receiving packages by CSV during an outage

This procedure lets the gate keep recording packages while the VIE app is unavailable and
lets administration load those records when the service returns. It applies to guards and
administration of the same community; each community's data stays isolated and only the
community's `admin` account can import.

## When it is used

- **During the outage:** the app does not respond or cannot be signed into. The gate
  records each received package on the CSV template.
- **When the service returns:** administration uploads the file, reviews the row-by-row
  preview, and confirms the import. Packages remain at the gate (`en_porteria`) for normal
  VIE delivery.

```mermaid
flowchart TD
  A["The app is unavailable"] --> B["Gate records receptions on the CSV template"]
  B --> C["The service returns"]
  C --> D["Administration uploads the CSV at /admin/paquetes/csv"]
  D --> E["Preview: valid, duplicate, and error rows with reasons"]
  E -->|"Confirm import"| F["Valid packages in en_porteria"]
  E -->|"Fix the file"| D
  F --> G["History and normal delivery at the gate"]
  F --> H["Edit log: user, counts, and file"]
```

## Before an outage

1. Sign in as administration at `/admin/paquetes/csv` and press **Download CSV template**.
   It is also in the repository as
   [`docs/plantilla-paquetes-contingencia.csv`](plantilla-paquetes-contingencia.csv) and at
   `/static/ejemplo_paquetes_contingencia.csv`.
2. Print or share the template with the gate. Keep it available offline: during an outage
   it cannot be downloaded from the app.
3. If the community does not use towers or uses custom labels (for example **Block** and
   **Department**), tell the gate: the CSV uses the same values and labels shown by the
   app.

The template has exactly this header:

```csv
fecha_hora,destinatario,usuario,nombres,apellidos,torre,apartamento,descripcion,guia,recibido_por,estado,celular,marca_unica
```

## During the outage: what the gate records

One row per received package. File **UTF-8**, separated by **commas** (`,`), with a header
as the first row. Empty lines are ignored. From Excel: “Save as → CSV UTF-8 (comma
delimited)”. A file in `cp1252` or `ISO-8859-1` is rejected as non-UTF-8.

| Column | Required | Rule |
|---|---|---|
| `fecha_hora` | Yes | Reception date and time in the building's effective time zone (its IANA override or the country profile zone; `America/Bogota` by default), format `YYYY-MM-DD HH:MM`. Seconds and ISO 8601 values with an explicit offset (`YYYY-MM-DDTHH:MM:SS-05:00` or `Z`) are accepted; a `T` value without an offset is rejected. It cannot be in the future (a 5-minute margin is allowed). Stored as the package creation date in UTC. |
| `destinatario` | Yes | `residente` or `tercero`. |
| `usuario` | Depends | For a resident: their active username in the community. If provided, `torre` and `apartamento` must match the resident's. |
| `nombres` | Depends | Required for a `tercero` and for a resident identified without `usuario`. First names; up to 80 characters. |
| `apellidos` | Depends | Required for a `tercero` and for a resident identified without `usuario`. Last names; up to 80 characters. |
| `torre` | If the community uses towers | Value of the tower or configured label (for example `B`, `A1`, `PH`), up to 10 characters; stored in uppercase. If the community does not use towers, it may be empty or omitted and its value is ignored. |
| `apartamento` | Yes | Value of the apartment or configured label (for example `502`, `A1`, `101-A`), up to 10 characters. |
| `descripcion` | No | Short package description; up to 200 characters. |
| `guia` | No | Tracking number from the label: letters, digits, and hyphens, up to 40 characters; stored in uppercase. It cannot repeat while a package with that tracking number remains at the gate; a tracking number from a delivered, cancelled, or historical package may be reused in another reception. |
| `recibido_por` | Yes | Name of who received the package at the gate; up to 120 characters. |
| `estado` | No | Empty or `en_porteria`. Any other value rejects the row (see the section on already delivered or returned packages). |
| `celular` | No | For a `tercero`: 7 to 15 digits; validated with the building country's profile (Colombia: 10-digit numbers starting with 3 receive 57; Mexico: 10-digit national numbers receive 52; United States and Canada: 10-digit national numbers receive 1; Brazil: 11-digit national numbers receive 55). Not used to send notices. |
| `marca_unica` | No | Row identifier, up to 80 characters. Used to recognize an already imported row; it is compared ignoring case, accents, and repeated spaces. If missing, a hash of the row content is used. |

The header accepts the canonical names in the table above and also the community's
configured labels for tower and apartment (for example `bloque` and `departamento`)
instead of `torre` and `apartamento`. If a configured label matches a reserved column
(`usuario`, `estado`, `guia`, etc.), use the canonical name `torre` or `apartamento`; the
label never overrides reserved columns. Column order is free; the template already includes
the complete order. Tower and apartment values are alphanumeric and accept the formats the
app already uses (`A1`, `PH`, `101-A`).

Example with the default labels:

```csv
fecha_hora,destinatario,usuario,nombres,apellidos,torre,apartamento,descripcion,guia,recibido_por,estado,celular,marca_unica
2026-01-15 10:30,residente,residente1,Residenta,Uno,1,101,Medium box,ABC-12345,Guard Shift,en_porteria,,
2026-01-15 10:35,tercero,,Ana,Martínez,1,101,White envelope,,Guard Shift,,3001234567,C-002
```

### How the resident is identified

- **With `usuario`:** that active username in the same community is used. If `torre` and
  `apartamento` are also written, they must match the resident's; otherwise the row is an
  error.
- **Without `usuario`:** exact matches are searched among active residents of the
  community by `nombres`, `apellidos`, `torre` (when the community uses towers), and
  `apartamento`, ignoring case and accents. If no resident matches or more than one
  matches, the row is an error and the reason is shown; write `usuario` to disambiguate.
- A resident who is inactive, belongs to another community, or has a role other than
  `residente` is not counted.

### Third parties

With `destinatario=tercero`, an unregistered-recipient package (`tercero=True`) is created
with the available data: first names, last names, destination, description, tracking
number, and optional mobile phone. The package is provisionally linked to the importing
account until administration assigns it to a resident, just like a third-party package
registered at the gate. Tower and apartment are stored as they appear on the label, just
like manual registration; they are not checked against the resident registry.

### Packages already delivered or returned during the outage

The CSV is a **reception** log. Only rows with `estado` empty or `en_porteria` are
imported. If a row carries `entregado`, `devuelto`, `cancelado`, or any other status, it is
rejected with a clear reason and the package is not created: VIE does not invent a delivery
or cancellation without the gate's normal evidence and flow.

If a package was already delivered or returned during the outage, record it as a reception
in the CSV (empty status or `en_porteria`) and, after importing it, complete the delivery
or cancellation at the gate like any other package. Delivery records the method and
document data when required; cancellation only applies from `en_porteria`.

## When the service returns: administration import

1. Go to `/admin/paquetes/csv` from the **Packages received during an outage (CSV)** card
   on `/admin` or from the menu. The template link is also on `/admin`.
2. Press **Review CSV** and choose the file. The app validates the header and every row
   and shows a **preview** without creating packages: total, rows to create, duplicates,
   and rejected rows, with the reason per line.
3. Fix the file if there are errors and review it again. Duplicates are not errors: they
   indicate the row was already imported or a package at the gate already has that
   tracking number.
4. Press **Confirm import**. Only valid rows are created; rows with errors or duplicates
   are skipped and the final result shows created, duplicate, and rejected counts with the
   reason for each row.
5. Check in `/admin/historial?tipo=paquetes&estado=en_porteria` that the new packages
   appear. They are delivered normally at the gate with QR, code, or search; they have a
   short code and no photo because they were recorded on paper. Delivery, confirmation,
   dispute, and retention flow is the same as any other package.
6. Check the **Edit log** in `/admin/historial`: the import records who made it, when, how
   many rows were created, duplicated, or rejected, and the file reference (name and hash).
   Row content is not stored in that log.

### Limits, errors, and empty file

- Maximum file size: **1 MB**; maximum **1000 data rows** (not counting the header). The
  file is read with a cap and a larger file is rejected with a controlled error without
  importing anything.
- An empty file, a file without data rows, a file with an invalid header, or a file that
  is not UTF-8 is rejected as a whole with a clear message; no package is created.
- Each invalid row is reported with its line number and reason; the rest of the valid rows
  are still imported. No row is imported silently.
- API errors respond `400` with the detail translated into the active language.

### Idempotency: uploading the same file again

Each valid row gets a key persisted on the package:

- If the row has `marca_unica`, the key is that mark.
- Otherwise, it is a deterministic hash of the date, recipient type, destination,
  description, tracking number, receiver, mobile phone, and recipient data.

Before creating a package, the key is checked and the import verifies that no other
package at the gate has the same tracking number. Uploading the same file again creates no
packages: every row appears as a duplicate. A row repeated inside the same file is also
marked as a duplicate, and a tracking number from a package still at the gate (for example,
a package registered online before the outage) prevents duplication. A tracking number from
a delivered, cancelled, or historical package may be reused in another reception; if the
row has no `marca_unica`, the row key still prevents duplicating the exact same reception.
A row whose content changed without `marca_unica` or a tracking number is considered a
different package; to correct an already imported row, edit it from history or register it
again only if it truly is another package.

### No automatic notifications

Packages imported from a contingency do not trigger immediate notices or periodic
reminders to the resident by WhatsApp or email. The resident sees them in their app and
the gate delivers them through the normal flow. This rule is deliberate so residents are
not flooded with late notices for packages that already arrived during the outage.

## Technical reference

- Screen: `GET /admin/paquetes/csv` (`admin` role only). Template:
  `GET /admin/paquetes/plantilla.csv` (`admin` role only).
- API: `POST /api/admin/paquetes/csv/preview` and `POST
  /api/admin/paquetes/csv/importar`, with `multipart/form-data` and field `file`; both
  require an `admin` session in the community.
- Implementation: [`app/paquetes_csv.py`](../app/paquetes_csv.py). New fields on
  `packages`: `recibido_por`, `clave_contingencia` (unique index per `conjunto_id`), and
  `importado_contingencia`; the migration is idempotent in SQLite and PostgreSQL.
- The immediate notice and the reminder sweep exclude `importado_contingencia=True`.
- Tests: [`tests/test_paquetes_csv_244.py`](../tests/test_paquetes_csv_244.py).
