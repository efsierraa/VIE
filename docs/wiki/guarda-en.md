**Idioma / Language:** [Español](guarda) | English | [Português](guarda-pt) | [Français](guarda-fr)

# Guard

**App examples:** every described feature includes real app screenshots in this language; the support assistant can return them in its answers.

The guard account works at a community gate. It has two main screens: `/guarda` for visits and `/guarda/paquetes` for packages. The `piscina` role account uses `/piscina` (see [Pool](piscina-en)).

## Gate: visits

- **Scan pass:** in `/guarda`, choose **Entry** or **Exit**, scan the code with the USB reader (default) or the camera, or type the 6-character short code. The server records the entry or exit.
- **USB reader:** works with keyboard-emulating readers. The reading is processed even when focus is not in the field. If the camera is open, it stops when the reading arrives.
- **Camera:** reads QR codes and barcodes. It follows the camera chosen in **Camera settings**; if the saved camera is not available, it uses the automatic camera and warns about it. If the server rejects the code (4xx), the camera closes and the error stays visible; if the network fails or there is a 5xx, you can retry with the camera still open. With **Burst stabilization** on (enabled by default in **Camera settings**), each attempt uses a short burst of aligned frames to read QR codes and barcodes.
- **Manual entry:** records someone who does not bring a pass. It asks for first and last names separately, subject, **at least one valid contact** (WhatsApp-enabled mobile phone or email), visitor role, and identification if applicable. Email is optional if there is a WhatsApp-enabled mobile phone; the phone is optional if there is an email. If the document has no readable code, the supporting photo is required and the manual entry's documentary evidence is preserved. If you enter an email and the email channel is active, the pass email is queued when registering the entry.
- **Active visits:** shows who is inside and still valid, with search and pagination. The list shows the total results, "Page X of Y," and a direct page jump, keeps the search text, and returns to its section when changing pages.
- **Visit pass and resend:** the pass card shows the PNG image with code, destination, and validity (no PII), the short code, and the email status (`programado`, queued in the background and not confirmed delivery; `desactivado`; `sin_configurar`; `sin_contacto`; or `limitado` on creation due to quota). **Download image** downloads the authenticated PNG; **Share pass** opens the browser share sheet; **Copy code** copies the short code; **Resend by email** sends the pass only to the saved email while the status is `programado`. The guard does not see the address of a visit created by a resident: they see whether it has email and the notice status, and can resend without seeing it. In their own editable manual entry within the grace hour, they do see and correct the email.
- **Edit manual entry:** you can correct your own manual entries while they are `pendiente` and valid or `dentro`, during the first 60 minutes, including the visitor phone and email. At least one valid contact must remain. A manual visit with an exit recorded, cancelled, or `pendiente` and expired is frozen. Edit control records "email updated" or "email removed" without the value.
- **Automatic closure:** if no one marks the exit, a visit that is `dentro` becomes `finalizada` when the pass expires and gets the note "salida automática".

Pass details, states, and visitor roles are in [Visits](visitas-en). Email resend limits and channel scope are in [`docs/integraciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/integraciones.md).

![Gate screen /guarda to scan visit passes with a USB reader or camera, choose Entry or Exit and see active visits.](guarda-visitas-en.webp)

*App example: Gate screen /guarda to scan visit passes with a USB reader or camera, choose Entry or Exit and see active visits.*

![Result after scanning a pass: the app confirms the visitor's entry and destination.](guarda-visita-resultado-en.webp)

*App example: Result after scanning a pass: the app confirms the visitor's entry and destination.*

![Visit pass card at the gate with the code, email status and actions to share, resend or download.](guarda-pase-en.webp)

*App example: Visit pass card at the gate with the code, email status and actions to share, resend or download.*

![Manual entry form at the gate with visitor details, contact, role, destination and identity document.](guarda-ingreso-manual-en.webp)

*App example: Manual entry form at the gate with visitor details, contact, role, destination and identity document.*

![Identity document field with document type, number and options to receive it by code, photo or manually typed number.](documento-campo-en.webp)

*App example: Identity document field with document type, number and options to receive it by code, photo or manually typed number.*

![Camera settings dialog to choose the camera, burst stabilization and AI restoration.](configuracion-camara-en.webp)

*App example: Camera settings dialog to choose the camera, burst stabilization and AI restoration.*

![Active visits list with total results, Page X of Y, and direct page jump.](guarda-paginacion-en.webp)

*App example: Active visits list with total results, Page X of Y, and direct page jump.*

## Gate: packages

- **Scan code:** the initial card has the **Package tracking number** or **Delivery code** selector. In **Package tracking number**, reading shows **Register package** and **Deliver package**; the **Continue** button only appears when you need to continue. A tracking number longer than 40 characters is rejected.
- **Register package:** add the photo, assign the resident by searching by first or last name, username, tower, apartment, or destination (`Bloque 4`, `Bloque 4 1005`, `4-1005`, or `4.1005` with the configured label; `T4 1005` and `T4.1005` are still accepted), with at least two characters. You can also register the package without a tracking number.
- **Resident notice:** when registering a package for a resident with an account, the notice is sent according to the contacts on their account and the active channel. The guard sees whether the account has email (without the address) and that the resident can update it in **My profile**. The resident's signed QR is issued only to their account contacts, never to an address typed by the guard; the notice includes that QR and, if the community uses a barcode, the Code128 of the short code.
- **Unregistered recipient:** check "The recipient is NOT registered", type first and last names, required mobile phone (WhatsApp-enabled), optional email (stored encrypted and can be corrected during the one-hour edit window), tower and apartment, and take the photo. No document is requested at registration. If you enter an email, the recipient receives the notice by SMTP with the signed QR and, if the community uses `barras`, also the Code128 of the short code, along with their details and instructions. The package is created with a claim QR, Code128 when the community uses `barras`, and short code. An unregistered recipient's QR remains an alternative and delivery requires a document.
- **Notice status:** after registering a package, the guard sees the notice status or reason: **scheduled**, **disabled**, **not configured**, or **no contact**. **Scheduled** means queued in the background, not confirmed delivery. On an unregistered package's pass card, the guard sees the email status and can **Resend by email** only during their grace hour and while it is `programado`; the send goes only to the saved email and does not accept another address. **Share by WhatsApp** on that card opens the system share sheet; it is not a server send. Third-party package messages do not use the guard's contact. The guard sees an unregistered recipient's address only while the package is editable during their grace hour; afterwards they see that an email exists without the address.
- **Deliver package:** scan the claim QR code or claim code in **Delivery code**, or search for the package by short code, name, tower and apartment, tracking number, mobile phone, or description. **View photo** shows the image before delivery; press **Mark delivered**.
- **Secure delivery:** only the signed QR of a registered resident's package is recorded as `qr` and would exonerate the guard in a dispute. Other methods open the **Delivery without QR** dialog and ask for explicit confirmation; "I do not accept" is the initial option.
- **Open disputes:** disputes from any date appear here. You can re-check the document of the person who claimed an unregistered package against the saved evidence.
- **Pending and delivered:** the day's lists include packages at the gate and delivered packages. The pending, open disputes, and today's delivered lists paginate with totals, "Page X of Y," a direct page jump, and a return to their section. The "Sections on this page" index appears after the **Scan code** card and links to **Pending delivery**, **Open disputes**, and **Delivered today**. It appears in the same white bar with soft green buttons as the Admin history index.

The full flow, states, and delivery methods are in [Packages](paquetes-en). Document capture is in [Identity documents](documentos-de-identidad-en).

![Gate packages screen /guarda/paquetes with the Scan code card, the section index, and the pending packages list.](guarda-paquetes-en.webp)

*App example: Gate packages screen /guarda/paquetes with the Scan code card, the section index, and the pending packages list.*

![Register package form with resident search, photo, description and tracking number.](guarda-paquetes-registrar-en.webp)

*App example: Register package form with resident search, photo, description and tracking number.*

![Package registration with “The recipient is NOT registered”: names, mobile, optional email, tower, apartment and photo.](guarda-paquetes-tercero-en.webp)

*App example: Package registration with “The recipient is NOT registered”: names, mobile, optional email, tower, apartment and photo.*

![Result of looking up a package for delivery: photo, recipient, destination and Mark delivered button.](guarda-paquetes-entrega-en.webp)

*App example: Result of looking up a package for delivery: photo, recipient, destination and Mark delivered button.*

![“Delivery without QR” dialog that asks for explicit confirmation when the delivery does not use the resident's signed QR.](guarda-entrega-dialogo-en.webp)

*App example: “Delivery without QR” dialog that asks for explicit confirmation when the delivery does not use the resident's signed QR.*

![Open disputes list at the gate with the package evidence and the action to resolve.](guarda-disputas-en.webp)

*App example: Open disputes list at the gate with the package evidence and the action to resolve.*

## Profile and support

- **My profile** (`/cuenta`) contains your details, contacts, password change, and two-step verification (optional for guards).
- Only administration chooses the building's code format and it applies to every role; the guard always sees the effective format and can scan either one.
- To report an app error, use [Support](soporte-en). If the app fails, record each received package on the contingency CSV template and hand it to administration when the service returns. The template and instructions are in [`docs/contingencia-paquetes-csv-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/contingencia-paquetes-csv-en.md) and the flow summary in [Packages](paquetes-en#reception-during-an-outage-csv). Do not mark packages as delivered or returned in the CSV: record the reception and complete delivery or cancellation at the gate when the app returns.

![My profile screen with personal data, contacts, community code format, 2FA and password change.](cuenta-en.webp)

*App example: My profile screen with personal data, contacts, community code format, 2FA and password change.*

## Tower and label configuration

Gate forms and tables use the tower and apartment labels configured by administration. If the building does not use towers, the tower field does not appear in forms or filters; historical records that keep a tower still show it in tables, passes, and results. When typing a destination or searching for a resident, you can use the configured label, the tower, the apartment, or their keyterms (for example `Bloque 4`, `Bloque 4 1005`, `4-1005`, or `1005`); the label alone or a fragment of it does not list every resident, and legacy formats `T4 1005` and `T4.1005` are still accepted. See [`docs/configuracion-conjunto-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto-en.md).

![Community settings in /admin: tower use, tower and apartment labels, time zone and channels.](admin-configuracion-en.webp)

*App example: Community settings in /admin: tower use, tower and apartment labels, time zone and channels.*
