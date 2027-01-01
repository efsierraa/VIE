**Idioma / Language:** [Español](paquetes) | English | [Português](paquetes-pt) | [Français](paquetes-fr)

# Packages

**App examples:** every described feature includes real app screenshots in this language; the support assistant can return them in its answers.

Package reception, notification, delivery, and confirmation module. The guard registers the package with a photo, the resident receives a claim code and confirms delivery, and administration supervises history and disputes.

![Gate packages screen /guarda/paquetes with the Scan code card and the pending packages list.](guarda-paquetes-en.webp)

*App example: Gate packages screen /guarda/paquetes with the Scan code card and the pending packages list.*

## Flow

```mermaid
flowchart TD
  A[Package arrives] --> B[Guard scans tracking code or registers without it]
  B --> C[Photo + registered resident]
  B --> D[Recipient NOT registered: name, phone, tower and apt, photo]
  C --> E[Package en_porteria with claim code and short code]
  D --> E
  E --> F[Notice by email or WhatsApp if there is a contact and an active channel]
  F --> G[Guard delivers: QR, code, or search with document]
  G --> H[Package delivered]
  H --> I{Resident confirms or disputes}
  I -->|Confirms or 30 days pass| J[confirmado]
  I -->|I did not receive it| K[disputa]
  K -->|Resolved by gate and administration| J
```

![Gate packages screen /guarda/paquetes with the Scan code card and the pending packages list.](guarda-paquetes-en.webp)

*App example: Gate packages screen /guarda/paquetes with the Scan code card and the pending packages list.*

## States

| State | Meaning | Rules |
|---|---|---|
| `en_porteria` | The package is at the gate and not yet delivered. | It can be edited, assigned, or cancelled. Cancelling an erroneous record only applies from `en_porteria` and deletes the photo immediately. |
| `entregado` | The guard marked delivery. | The resident must confirm or mark "I did not receive it". If they do neither within 30 days, it auto-confirms. The photo is deleted 30 days after delivery. |
| `disputa` | The resident marked "I did not receive it". | Stops the auto-confirmation clock. Administration and gate staff review the evidence and resolve it; on resolution it returns to `confirmado`. |
| `confirmado` | The resident confirmed receipt or the app auto-confirmed. | Final state; purged after 12 months. |
| `cancelado` | Erroneous record cancelled at the gate. | Purged after 12 months. |

![My packages list with statuses, delivery method and buttons to confirm receipt or mark Not received.](residente-paquetes-en.webp)

*App example: My packages list with statuses, delivery method and buttons to confirm receipt or mark Not received.*

## Reception at the gate

The pending, open disputes, and today's delivered lists paginate on the server: they show the total results, "Page X of Y," and a direct page jump, keep filters, and return to the list's section when changing pages.

In `/guarda/paquetes`, the **Scan code** card lets you read the **Package tracking number** with the USB reader or camera, or type the tracking number. The tracking number is optional; if the code exceeds 40 characters, the card warns and does not write a truncated number. With **Burst stabilization** on (enabled by default in **Camera settings**), each camera attempt uses a short burst of aligned frames to read codes and QR. After reading the tracking number, **Register package** and **Deliver package** appear; **Continue** hides while those actions are visible.

1. **Register package:** add the photo (on desktop, **Take photo** opens the camera in a preview dialog; on mobile it uses the native camera; you can also choose a file; it is compressed in the browser). On desktop the dialog requests the camera chosen in **Camera settings** and, if it is not available, uses the automatic camera, warns about it, and keeps the preference; on mobile the native picker does not accept `deviceId`. Assign the resident and submit the form. Resident search uses at least two characters of keyterms over first or last name, username, **tower**, **apartment**, or destination (`Bloque 4`, `Bloque 4 1005`, `4-1005`, `4.1005`, or the configured label; legacy `T4 1005` and `T4.1005` are still accepted); the label alone or a fragment of it does not list every resident. You can register the package without a tracking number as well.
2. **Unregistered recipient:** check "The recipient is NOT registered" and complete first and last names, required mobile phone (WhatsApp-enabled), optional email (stored encrypted and can be corrected during the one-hour edit window), required tower and apartment, and photo. No document is requested at registration because the courier brings the package. If you enter the email, the recipient receives the notice by SMTP with the signed QR and, if the community uses `barras`, also the Code128 of the short code, along with their details and instructions; an unregistered recipient's QR remains an alternative and delivery requires a document. The package is created with a claim QR, Code128 when the community uses `barras`, and a short code. On the package pass card, the guard sees the email status and can resend the notice only to the saved email while the package remains `en_porteria`; the guard sees the address only while the package is editable during their grace hour.
3. **Mobile phone:** required to register and edit a package while it remains at the gate; it must be a WhatsApp-enabled mobile phone. Historical packages without a phone number remain claimable and can be completed when edited.

![Register package form with resident search, photo, description and tracking number.](guarda-paquetes-registrar-en.webp)

*App example: Register package form with resident search, photo, description and tracking number.*

![Package registration with “The recipient is NOT registered”: names, mobile, optional email, tower, apartment and photo.](guarda-paquetes-tercero-en.webp)

*App example: Package registration with “The recipient is NOT registered”: names, mobile, optional email, tower, apartment and photo.*

![Gate packages screen /guarda/paquetes with the Scan code card and the pending packages list.](guarda-paquetes-en.webp)

*App example: Gate packages screen /guarda/paquetes with the Scan code card and the pending packages list.*

![Package claim pass reissued from history with code, share and download.](admin-pase-paquete-en.webp)

*App example: Package claim pass reissued from history with code, share and download.*

## Reception during an outage (CSV)

If the app is unavailable, the gate records each received package on a CSV template. Administration imports it when the service returns:

1. **Before the outage:** download the template at `/admin/paquetes/csv` (**Download CSV template**) or use [`docs/plantilla-paquetes-contingencia.csv`](https://github.com/mapacho314/VIE/blob/main/docs/plantilla-paquetes-contingencia.csv). Print it or share it with the gate.
2. **During the outage:** one row per received package, UTF-8 comma-separated, with reception date and time in the building's effective time zone (`YYYY-MM-DD HH:MM`), recipient (`residente` or `tercero`), username or first and last names, tower (when the community uses it) and apartment, description, optional tracking number, `recibido_por`, and optional `marca_unica`.
3. **When the service returns:** administration uploads the CSV at `/admin/paquetes/csv`, reviews the row-by-row preview, and confirms. Only valid rows are created; each error is reported with its line and reason.

Import rules:

- Residents are identified by `usuario` or by an exact match of first names, last names, and location; if missing or ambiguous, the row is an error. Third parties are created with `tercero=True` and the available data.
- Imported packages remain `en_porteria`, appear in history, and are delivered through the normal flow.
- Uploading the same file again does not duplicate packages: the row is recognized by `marca_unica` or by a hash of its content, and a tracking number of a package still at the gate is also recognized as a duplicate; a tracking number from a delivered, cancelled, or historical package may be reused.
- The CSV only imports receptions (`estado` empty or `en_porteria`). Rows with `entregado`, `devuelto`, or `cancelado` are rejected: delivery or cancellation is completed at the gate through the normal flow.
- The reception date and time cannot be in the future; a 5-minute margin is allowed for clock differences.
- Imported packages **do not send automatic notices or reminders**.
- The file allows up to 1 MB and 1000 rows; a larger or empty file is rejected as a whole. The import is recorded in the edit log with user, counts, and file reference.

Full guide in [`docs/contingencia-paquetes-csv-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/contingencia-paquetes-csv-en.md).

![Outage package import screen with template download and CSV upload.](admin-paquetes-csv-en.webp)

*App example: Outage package import screen with template download and CSV upload.*

![CSV preview with rows to create, duplicates and rejected rows before confirming.](admin-paquetes-csv-vista-en.webp)

*App example: CSV preview with rows to create, duplicates and rejected rows before confirming.*

## Notices and reminders

- The notice text, HTML, instructions, and WhatsApp summary are written in the language saved on the resident's account; if the account has no preference, they use the active request language and, in browserless sweeps or for third parties without an account, Spanish.
- When a package becomes `en_porteria`, the app sends an immediate notice; for a resident with an account it also sends reminders while it remains pending, with a three-day window between actual notices.
- A **resident with an account** receives the notice if their account has email or a WhatsApp-enabled mobile phone and the channel is active; the notice includes instructions and always their signed QR (and also the Code128 of the short code if the community uses a barcode). The resident's signed QR is sent only to their account contacts, never to an address provided by the guard.
- An **unregistered recipient** receives the notice at the optional email provided at registration if the email channel is active and, if Twilio WhatsApp is active, at the package's mobile phone. Third-party package messages do not use the guard's contact.
- If email and WhatsApp are on and both contacts exist, both channels are tried; WhatsApp is primary and a failure does not block the other. Without Twilio WhatsApp active there is no automatic WhatsApp sending; the manual WhatsApp button remains available as a fallback.
- With Twilio active the same recipient and content logic applies. In production, the approved template carries the signed public claim URL in the summary variable when a public URL is configured; in sandbox it may include the image.
- The notice includes the total number of packages, short codes, tracking numbers, and descriptions; never the photo. The guard sees the notice status or reason: **scheduled**, **disabled**, **not configured**, or **no contact**. **Scheduled** means queued in the background, not confirmed delivery.
- If the channel is off for the community or master switch, nothing is sent or logged. If it is on but credentials or template are missing, it reaches **dry** mode in `notification_logs` without opening the network. An SMTP or Twilio error is isolated and does not revert the package.
- No notice is sent on delivery, confirmation, or dispute.
- Automatic attempts are recorded in `notification_logs` with status `enviado`, `error`, or `seco` and a unique key per package, channel, and local date of the building (its effective time zone) to avoid repeated notices on the same day.
- **Resend by email:** the package pass card (gate for unregistered recipients, administration in history) shows the email status and allows resending while the package is `en_porteria` and the status is `programado`. The server sends only to the saved contact — the unregistered recipient's email or the resident account's email — and does not accept a free address in the request. The owning resident can also resend to their account email; the guard does not generate or resend the QR of a resident's package and can only resend an unregistered package by email during their edit window. Manual resending does not create a new `notification_logs` entry and has no automatic retry. **Share by WhatsApp** on the card opens the system share sheet; it is not a server send.
- Resends share in-memory limits of the process: 10 sends every 10 minutes per route and IP, 20 every 10 minutes per account, 120 every 10 minutes per community, at most 3 resends per hour per package, and a 60-second wait between resends for the same package. If a limit is exceeded, it returns `429` with `Retry-After`. Quotas are not shared across instances and reset when the process restarts; scaling to multiple instances requires a shared store.

![Public claim page with the package code and pickup instructions without signing in.](reclamo-paquete-en.webp)

*App example: Public claim page with the package code and pickup instructions without signing in.*

## Delivery

At the gate, the resident shows their QR or barcode, or the guard searches for the package.

- **Public claim URL:** `/reclamo/<token>` (and its image) shows the code and instructions without signing in. It is equivalent to the QR: it only works while the package is at the gate, does not show name, document, email, mobile phone, or photo, and is not indexed or cached.
- In **Delivery code**, the USB reader reads barcodes and the camera reads QR codes and barcodes. **View photo** shows the package photo before delivery.
- **Search package:** by short code (primary search), recipient name, tower and apartment, tracking number, mobile phone, or description. Each result shows code, name, destination, and other details.
- **Mark delivered:** records the delivery and method. If the package does not appear, was already delivered, or the code is invalid, the scanner closes and the error stays visible; only a 5xx keeps the camera open to retry.
- **Deliver package from the tracking number:** finds the package and leaves focus on **Mark delivered** or on the document if the recipient is not registered. If the tracking number does not exist or the package was already delivered, it shows the error in the same card and offers **Register this package** with the tracking number loaded.

### Delivery methods and responsibility

| Method | When | Effect in a dispute |
|---|---|---|
| `qr` | The signed QR of a **registered resident's** package was scanned. | **Secure delivery**: exonerates the guard and leaves a permanent record in edit control. |
| `codigo` | The short code was typed or the package was found by tracking number. | Alternative: does not prove the resident presented their QR; does not exonerate. |
| `busqueda` | Unregistered recipient found by code, name, destination, tracking number, phone, or description, or with their claim QR or barcode. | Alternative: requires the recipient's document; does not exonerate. |
| `NULL` | Deliveries before the method was recorded. | No method recorded; no documented exoneration. |

- The signed QR of a registered resident **keeps simple confirmation**. Any other route opens the **Delivery without QR** dialog (or **Delivery with unregistered QR**): **I do not accept** receives initial focus, Escape or clicking outside cancels without submitting, and only **I accept delivery** records the alternative method.
- An altered token or a token from another package responds 400 and does not deliver. A delivered or cancelled package is rejected by its state. The QR carries a signed issue timestamp with a 5-minute margin; it does not expire with age while the package remains at the gate.
- The QR of an unregistered recipient is accepted, but delivery is recorded as `busqueda` and requires a document.
- The claim barcode is a valid alternative, but it does not carry the resident's signature and does not exonerate the guard.

![“Delivery without QR” dialog that asks for explicit confirmation when the delivery does not use the resident's signed QR.](guarda-entrega-dialogo-en.webp)

*App example: “Delivery without QR” dialog that asks for explicit confirmation when the delivery does not use the resident's signed QR.*

![Result of looking up a package for delivery: photo, recipient, destination and Mark delivered button.](guarda-paquetes-entrega-en.webp)

*App example: Result of looking up a package for delivery: photo, recipient, destination and Mark delivered button.*

![“Delivery without QR” dialog that asks for explicit confirmation when the delivery does not use the resident's signed QR.](guarda-entrega-dialogo-en.webp)

*App example: “Delivery without QR” dialog that asks for explicit confirmation when the delivery does not use the resident's signed QR.*

## Unregistered recipient and disputes

When claiming an unregistered package, the person presents their QR and identity document. The guard checks the name against the document, receives it by code if the type has a reader (PDF417 from the Colombian ID card or QR from the digital or foreigner ID as a signature), or types the number as an alternative; without a readable code, the supporting photo is required. Delivery is recorded as `busqueda` and does not exonerate.

- **Assignment:** administration receives the alert for packages without a resident on the dashboard, registers the resident in **New account**, and presses **Assign to resident**. The package gets an owner and the resident sees it in their app. A package can also be assigned after delivery.
- **Open disputes:** disputes from any date appear in **Open disputes** in `/guarda/paquetes` and in the administration **Disputes** center (`/admin/disputas`), with the summary panel on `/admin`. Resolution is two-party: the gate (guard or administration) and the resident confirm separately and close only when both accept; every confirmation is recorded in edit control. Guard and administration can **re-check** the document against the saved evidence; every attempt is recorded in `package_document_checks` with who, when, format, and whether it matched. Guide in [`docs/centro-disputas-admin-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/centro-disputas-admin-en.md).
- The document's supporting photo has no automatic code check: a guard or administration person reviews it. The resident sees the dispute outcome without the document number or signature.

![Package registration with “The recipient is NOT registered”: names, mobile, optional email, tower, apartment and photo.](guarda-paquetes-tercero-en.webp)

*App example: Package registration with “The recipient is NOT registered”: names, mobile, optional email, tower, apartment and photo.*

![Open disputes list at the gate with the package evidence and the action to resolve.](guarda-disputas-en.webp)

*App example: Open disputes list at the gate with the package evidence and the action to resolve.*

![Dispute center /admin/disputas with filters and open and resolved case cards.](admin-disputas-en.webp)

*App example: Dispute center /admin/disputas with filters and open and resolved case cards.*

![Dispute case detail with delivery data, document evidence, photo, history and gate confirmation.](admin-disputa-caso-en.webp)

*App example: Dispute case detail with delivery data, document evidence, photo, history and gate confirmation.*

## Confirmation and retention

- In `/residente`, **My packages** lets you confirm receipt or mark **I did not receive it**. While there are delivered packages pending confirmation, a reminder shows the remaining days; ✕ closes it only for the current load.
- Administration sees **delivered without confirmation** on the dashboard and in `/admin/historial?tipo=paquetes&estado=entregado`, with "N days without confirmation (auto at 30)", and exports that filter to Excel.
- Photos of delivered packages are deleted 30 days after delivery; photos of pending packages are kept until delivered. `entregado`, `confirmado`, or `cancelado` records are purged after 12 months.

Forms, searches, passes, and exports use the configured tower and apartment labels. If the building does not use towers, package forms hide the tower field and destination is captured with apartment only; historical packages keep and show their tower when present. See [`docs/configuracion-conjunto-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto-en.md).

Technical details: [`docs/paquetes-confirmacion-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/paquetes-confirmacion-en.md), [`docs/entrega-qr-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/entrega-qr-en.md), [`docs/documentos-identidad-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/documentos-identidad-en.md), and [`docs/integraciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/integraciones.md).

![My packages list with statuses, delivery method and buttons to confirm receipt or mark Not received.](residente-paquetes-en.webp)

*App example: My packages list with statuses, delivery method and buttons to confirm receipt or mark Not received.*
