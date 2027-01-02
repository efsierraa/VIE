**Idioma / Language:** [Español](visitas) | English | [Português](visitas-pt) | [Français](visitas-fr)

# QR visits

**App examples:** every described feature includes real app screenshots in this language; the support assistant can return them in its answers.

Visitor control module: the resident generates a single-use pass, the gate validates it, and administration supervises the history. The visitor role only classifies the visit; it grants no permissions and does not change the pass flow.

## Flow

```mermaid
sequenceDiagram
  participant R as Resident
  participant V as Visitor
  participant G as Guard
  participant A as Administration
  R->>R: Creates the visit and chooses validity
  R-->>V: Shares pass by WhatsApp (browser) or receives it by SMTP email
  V->>G: Arrives at the gate
  G->>G: Scans with USB reader or camera, or types the short code (Entry)
  G->>G: Second scan in Exit mode (optional)
  A->>A: Supervises and filters in /admin/historial
```

![Visit pass ready with QR or barcode, short code, validity and actions to share or resend.](residente-pase-en.webp)

*App example: Visit pass ready with QR or barcode, short code, validity and actions to share or resend.*

## States

| State | Meaning | How it is reached | What can be done |
|---|---|---|---|
| `pendiente` | Pass issued, not yet used for entry. | When the visit is created. | Enter before `expires_at`; cancel; reissue or show the pass again; edit if manual and under 1 hour old. |
| `vencida` (effective) | Pass issued that expired before the visitor entered. | Derived when `status` is `pendiente` and `expires_at <= now`; it is not stored in the database. | View only; the pass cannot be used, cancelled, resent, contact-corrected, or edited. |
| `dentro` | The visitor entered. | Entry recorded. | Mark exit; show or reissue the pass; edit if manual and under 1 hour old. |
| `finalizada` | The visit ended. | Exit marked or automatic exit on expiry. | View only; frozen. |
| `cancelada` | The visit was not used. | Cancelling a `pendiente` visit. | View only; frozen. |

A visit that is `dentro` when its pass expires becomes `finalizada` automatically, with exit time equal to expiry and the note "salida automática". Terminal states (`finalizada` and `cancelada`) and expired `pendiente` visits (12 months after expiry) are purged after 12 months; active `pendiente` and `dentro` visits are not purged. An expired `pendiente` visit shows the effective state `vencida` for the resident and history, and administration can filter by `vencida`; the gate scan responds "Pass expired".

![My visits list with a valid pending visit and an expired visit; the expired one offers no actions.](residente-visitas-en.webp)

*App example: My visits list with a valid pending visit and an expired visit; the expired one offers no actions.*

![Result after scanning a pass: the app confirms the visitor's entry and destination.](guarda-visita-resultado-en.webp)

*App example: Result after scanning a pass: the app confirms the visitor's entry and destination.*

## Creating and sharing the pass

The resident creates the visit in `/residente` with these requirements:

- Visitor first and last names separately, subject, visitor role, and contact: a WhatsApp-enabled mobile phone or a **valid email address**. When the resident selects **Delivery or courier**, the screen marks both fields as **Optional** and adjusts their help; both can be left empty so they can download the image and send it in a delivery app chat (such as Rappi). Other roles and in-person manual gate entries still require at least a WhatsApp mobile phone or an email.
- Visitor role: Visitor, Friend or family, Courier or messenger, Worker or technician, Domestic service, Supplier, Health or caregiver, Pet walker, or **Other**. With "Other", the **Specify the role** field is required, accepts up to 60 characters, and is stored as a detail. **Edit contact** follows the same rule and shows the help and **Optional** mark based on the visit's saved role.
- Optional identification: document type and number. In a resident's new visit, the number may remain as a manual reference (`manual`) without asking for a code or photo. See [Identity documents](documentos-de-identidad-en).
- Validity: 1, 2, 4, 8, 12, or 24 hours (choosing **Delivery or courier** preselects `2` hours if untouched); extended visits of 2, 7, 15, or 30 days for visiting family or renovations.
- Visitor email: optional, stored **encrypted as PII** with its hash. The owning resident sees and corrects it on their active visits; the guard or administration does so under the manual-entry editing rules.

The pass includes a **6-character short code**, a QR code or barcode according to the building format, and a PNG image with a minimal non-PII caption (`Code`, `Destination`, and `Valid until` in the community's time zone). It can be viewed or downloaded while the visit is `pendiente` (valid) or `dentro`; an expired `pendiente` visit is shown as `vencida` and responds "Pass expired".

**Download, share, and email are separate channels.** The primary **Download image** button downloads the PNG from `GET /api/visits/{uuid}/pass/imagen` (no-store and rate-limited); on iPhone it opens the native file share sheet without text so you can choose "Save Image" straight to Photos and attach it in delivery apps. **Share pass** opens the browser share sheet with image and text for any app; **Copy code** copies the short code to the clipboard. Email is sent by the server through SMTP: when creating the visit or the manual entry, if a saved email exists and the email channel is active, the pass is queued in the background after saving the visit; an SMTP failure neither blocks nor reverts the record. **Resend by email** on the card repeats the send only to the saved email.

The pass email carries plain text and HTML with the inline PNG image of the QR code or barcode, the visitor name, building, destination, role, short code, validity in the building's effective time zone, and instructions according to whether the visit is pending or already entered. It does not include the document or the photo.

### Email status

| Status | Meaning |
|---|---|
| `programado` | Queued to send in the background; it does not confirm delivery. |
| `desactivado` | The building email switch or the platform master switch is off. |
| `sin_configurar` | The channel is on but SMTP credentials are missing. |
| `sin_contacto` | The visit has no saved email. |
| `limitado` | The send limit was reached when creating the visit; the email was not queued. |

![Visit pass card at the gate with the code, email status and actions to share, resend or download.](guarda-pase-en.webp)

*App example: Visit pass card at the gate with the code, email status and actions to share, resend or download.*

### Resend by email and limits

- The owning resident, the guard, and building administration can resend the pass for a `pendiente` (valid) or `dentro` visit from the pass card. The server sends **only to the saved email**; it does not accept another address in the request.
- The guard does not see the address of a visit created by a resident: they see whether it has email and the notice status, and can resend to the saved value. They see it in their own editable manual entry during the one-hour grace period. Administration sees and resends to the saved email, but does not change the email of a visit created by a resident: only its owner does so with **Correct contact**. Manual entries follow guard and administration editing rules.
- A cancelled, expired, or already finished visit is not resent. If the channel is disabled or not configured, resending returns a clear error.
- Limits live in process memory: 10 sends every 10 minutes per route and IP, 20 every 10 minutes per account, 120 every 10 minutes per building, at most 3 sends per hour per visit counting the automatic one, and a 60-second wait between sends for the same visit. If the quota is full on creation, the visit is saved and the notice becomes `limitado`; an explicit resend returns `429` with `Retry-After`.
- There is no automatic retry if the process restarts, and quotas reset with it; manual resend remains available. Quotas are not shared across instances: scaling to multiple instances requires a shared store.

![Pass reissued from admin history with code, WhatsApp link, download and email resend.](admin-pase-en.webp)

*App example: Pass reissued from admin history with code, WhatsApp link, download and email resend.*

### Code format

- **Code128 barcode** is the default. It carries `CODIGO-TIMESTAMP` and is a valid alternative for typing or scanning.
- Only **building administration** can choose between **barcode** and **QR** in **My profile** (`/cuenta`). The QR carries an HMAC-signed token. The format is stored on the building and applies to every pass created, reissued, shared, or downloaded, regardless of role.
- Gate scanners always accept both formats regardless of the current configuration: QR with the camera and barcode with the USB reader or camera.

![Visit pass ready with QR or barcode, short code, validity and actions to share or resend.](residente-pase-en.webp)

*App example: Visit pass ready with QR or barcode, short code, validity and actions to share or resend.*

![My profile screen with personal data, contacts, community code format, 2FA and password change.](cuenta-en.webp)

*App example: My profile screen with personal data, contacts, community code format, 2FA and password change.*

![Resident screen /residente with the New visit form and the Courier or messenger role selected; phone and email are marked Optional.](residente-en.webp)

*App example: Resident screen /residente with the New visit form and the Courier or messenger role selected; phone and email are marked Optional.*

![Visit pass ready with QR or barcode, short code, validity and actions to share or resend.](residente-pase-en.webp)

*App example: Visit pass ready with QR or barcode, short code, validity and actions to share or resend.*

## Recording entry and exit

In `/guarda`, the guard chooses **Entry** or **Exit** and uses the USB reader (default), the camera, or the typed short code.

- **Pending + entry:** becomes `dentro` and records the time and entry guard. If the pass has expired, it responds "Pass expired". If exit is attempted before entry: "El visitante aún no ha ingresado".
- **Inside + exit:** becomes `finalizada`, records the time and exit guard, and shows the duration. If a new entry is attempted: "El visitante ya ingresó; usa el modo salida".
- **Finalized or cancelled:** the scan is rejected ("Visita ya finalizada" or "Visita cancelada").
- **USB reader:** reads visit passes and package claims; recognizes short code, timestamped barcode, and QR token. If the camera is open, it stops when the reading arrives.
- **Camera:** when it reads a valid code, it closes and the result stays visible. If the server rejects the code (4xx), the camera closes and the error stays visible; only a network or server failure (5xx) leaves it open to retry.

Active visits (`pendiente` and `dentro`) are listed in `/guarda` with search and pagination. The list shows the total results, "Page X of Y," and a direct page jump, and returns to its section when changing pages.

![Gate screen /guarda to scan visit passes with a USB reader or camera, choose Entry or Exit and see active visits.](guarda-visitas-en.webp)

*App example: Gate screen /guarda to scan visit passes with a USB reader or camera, choose Entry or Exit and see active visits.*

![Result after scanning a pass: the app confirms the visitor's entry and destination.](guarda-visita-resultado-en.webp)

*App example: Result after scanning a pass: the app confirms the visitor's entry and destination.*

## Manual entry at the gate

The guard records manual entries from `/guarda`:

- First and last names, subject, **at least one valid contact** (WhatsApp-enabled mobile phone or email address), visitor role, and destination tower and apartment. Email is optional if there is a WhatsApp-enabled mobile phone; the phone is optional if there is an email.
- Identification with document type. Without a readable document code, the supporting photo is required; the typed number alone is not enough. Signature matching applies to evidence captured at the gate or by administration. The mandatory documentary evidence for manual entry is unchanged.
- If there is an email and the channel is active, registering the entry queues the pass email in the background; the guard sees the notice status.
- The guard can edit their own manual entries while they are `pendiente` or `dentro` and within the first hour, including the visitor email; they see the address on that editable card. A manual visit with an exit recorded or cancelled is frozen and cannot be edited.
- In historical visits without a mobile phone, the number can still be looked up and the previous contact is preserved; when editing an active visit, a legacy phone that does not change is kept and the contact can be completed.

![Manual entry form at the gate with visitor details, contact, role, destination and identity document.](guarda-ingreso-manual-en.webp)

*App example: Manual entry form at the gate with visitor details, contact, role, destination and identity document.*

![Identity document field with document type, number and options to receive it by code, photo or manually typed number.](documento-campo-en.webp)

*App example: Identity document field with document type, number and options to receive it by code, photo or manually typed number.*

## Administration and history

The **Entries** and **Edit log** lists show the total results, "Page X of Y," and a direct page jump; changing pages keeps filters and returns to their section.

In `/admin/historial` → **Entries**, administration filters by date, status, text, or tower and exports to Excel. It can:

- Reissue or show the pass for `pendiente` or `dentro` visits and share it by WhatsApp, download it, or resend it by email to the saved contact from a single card.
- Edit manual entries with the same identity rules; edit control records what changed, who changed it, and when, with "email updated" or "email removed" without storing the address.
- View and resend the email for active visits; administration does not change the email of a visit created by a resident, which only its owner corrects.
- View the readable visitor role in tables and Excel.

Visit forms, passes, filters, and exports use the configured tower and apartment labels. If the building does not use towers, forms hide the tower field and new visits are recorded with apartment only; historical visits keep and show their tower when present. See [`docs/configuracion-conjunto-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto-en.md).

Technical details for development: [`docs/roles-visitante-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/roles-visitante-en.md), [`docs/codigos-generados-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/codigos-generados-en.md), [`docs/escaneo-barras.md`](https://github.com/mapacho314/VIE/blob/main/docs/escaneo-barras.md), and [`docs/integraciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/integraciones.md).

![Admin history with Entries, Packages, and Pool selector with all three sections active, filters and Excel export.](admin-historial-en.webp)

*App example: Admin history with Entries, Packages, and Pool selector with all three sections active, filters and Excel export.*

![Pass reissued from admin history with code, WhatsApp link, download and email resend.](admin-pase-en.webp)

*App example: Pass reissued from admin history with code, WhatsApp link, download and email resend.*
