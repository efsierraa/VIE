**Idioma / Language:** [Español](visitas) | English | [Português](visitas-pt) | [Français](visitas-fr)

# QR visits

Visitor control module: the resident generates a single-use pass, the gate validates it, and administration supervises the history. The visitor role only classifies the visit; it grants no permissions and does not change the pass flow.

## Flow

```mermaid
sequenceDiagram
  participant R as Resident
  participant V as Visitor
  participant G as Guard
  participant A as Administration
  R->>R: Creates the visit and chooses validity
  R-->>V: Shares pass by WhatsApp (QR or barcode and short code)
  V->>G: Arrives at the gate
  G->>G: Scans with USB reader or camera, or types the short code (Entry)
  G->>G: Second scan in Exit mode (optional)
  A->>A: Supervises and filters in /admin/historial
```

## States

| State | Meaning | How it is reached | What can be done |
|---|---|---|---|
| `pendiente` | Pass issued, not yet used for entry. | When the visit is created. | Enter before `expires_at`; cancel; reissue or show the pass again; edit if manual and under 1 hour old. |
| `dentro` | The visitor entered. | Entry recorded. | Mark exit; show or reissue the pass; edit if manual and under 1 hour old. |
| `finalizada` | The visit ended. | Exit marked or automatic exit on expiry. | View only; frozen. |
| `cancelada` | The visit was not used. | Cancelling a `pendiente` visit. | View only; frozen. |

A visit that is `dentro` when its pass expires becomes `finalizada` automatically, with exit time equal to expiry and the note "salida automática". Terminal states (`finalizada` and `cancelada`) are purged after 12 months; `pendiente` and `dentro` are not purged.

## Creating and sharing the pass

The resident creates the visit in `/residente` with these requirements:

- Visitor first and last names separately, subject, and **required visitor mobile phone**: it must be a WhatsApp-enabled mobile phone because it is the pass channel.
- Visitor role: Visitor, Friend or family, Courier or messenger, Worker or technician, Domestic service, Supplier, Health or caregiver, Pet walker, or **Other**. With "Other", the **Specify the role** field is required, accepts up to 60 characters, and is stored as a detail.
- Optional identification: document type and number. In a resident's new visit, the number may remain as a manual reference (`manual`) without asking for a code or photo. See [Identity documents](documentos-de-identidad-en).
- Validity: 1, 2, 4, 8, 12, or 24 hours; extended visits of 2, 7, 15, or 30 days for visiting family or renovations.

The pass is shared by WhatsApp with an image and text, and includes a **6-character short code** and a QR code or barcode according to the building format. The pass can be shown again while the visit is `pendiente` (valid) or `dentro`; an expired `pendiente` visit responds "Pass expired".

### Code format

- **Code128 barcode** is the default. It carries `CODIGO-TIMESTAMP` and is a valid alternative for typing or scanning.
- Only **building administration** can choose between **barcode** and **QR** in **My profile** (`/cuenta`). The QR carries an HMAC-signed token. The format is stored on the building and applies to every pass created, reissued, shared, or downloaded, regardless of role.
- Gate scanners always accept both formats regardless of the current configuration: QR with the camera and barcode with the USB reader or camera.

## Recording entry and exit

In `/guarda`, the guard chooses **Entry** or **Exit** and uses the USB reader (default), the camera, or the typed short code.

- **Pending + entry:** becomes `dentro` and records the time and entry guard. If the pass has expired, it responds "Pass expired". If exit is attempted before entry: "El visitante aún no ha ingresado".
- **Inside + exit:** becomes `finalizada`, records the time and exit guard, and shows the duration. If a new entry is attempted: "El visitante ya ingresó; usa el modo salida".
- **Finalized or cancelled:** the scan is rejected ("Visita ya finalizada" or "Visita cancelada").
- **USB reader:** reads visit passes and package claims; recognizes short code, timestamped barcode, and QR token. If the camera is open, it stops when the reading arrives.
- **Camera:** when it reads a valid code, it closes and the result stays visible. If the server rejects the code (4xx), the camera closes and the error stays visible; only a network or server failure (5xx) leaves it open to retry.

Active visits (`pendiente` and `dentro`) are listed in `/guarda` with search and pagination.

## Manual entry at the gate

The guard records manual entries from `/guarda`:

- First and last names, subject, required visitor mobile phone (WhatsApp-enabled), visitor role, and destination tower and apartment.
- Identification with document type. Without a readable document code, the supporting photo is required; the typed number alone is not enough. Signature matching applies to evidence captured at the gate or by administration.
- The guard can edit their own manual entries while they are `pendiente` or `dentro` and within the first hour. A manual visit with an exit recorded or cancelled is frozen and cannot be edited.
- In historical visits without a mobile phone, the number can still be looked up and completed when editing an active visit.

## Administration and history

In `/admin/historial` → **Entries**, administration filters by date, status, text, or tower and exports to Excel. It can:

- Reissue the pass for `pendiente` or `dentro` visits with WhatsApp delivery and download from a single card.
- Edit manual entries with the same identity rules; edit control records what changed, who changed it, and when.
- View the readable visitor role in tables and Excel.

Visit forms, passes, filters, and exports use the configured tower and apartment labels. If the building does not use towers, forms hide the tower field and new visits are recorded with apartment only; historical visits keep and show their tower when present. See [`docs/configuracion-conjunto-en.md`](https://github.com/efsierraa/VIE/blob/main/docs/configuracion-conjunto-en.md).

Technical details for development: [`docs/roles-visitante-en.md`](https://github.com/efsierraa/VIE/blob/main/docs/roles-visitante-en.md), [`docs/codigos-generados-en.md`](https://github.com/efsierraa/VIE/blob/main/docs/codigos-generados-en.md), and [`docs/escaneo-barras.md`](https://github.com/efsierraa/VIE/blob/main/docs/escaneo-barras.md).
