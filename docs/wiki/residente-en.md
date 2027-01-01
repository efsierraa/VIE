**Idioma / Language:** [Español](residente) | English | [Português](residente-pt) | [Français](residente-fr)

# Resident

**App examples:** every described feature includes real app screenshots in this language; the support assistant can return them in its answers.

The resident account signs in through `/login` with the community code and its username. `/residente` contains **My residence**, **New visit**, **My visits**, **My packages**, and packages at the gate.

## Visits

The **My visits** and **My packages** lists paginate 25 per page: they show the total results, "Page X of Y," and a direct page jump; changing pages returns to the list's section.

1. In **New visit**, enter the visitor's first and last names separately, the subject, the **visitor role**, identification if you have it, and contact details: a WhatsApp-enabled mobile phone or an **email address**. When you choose **Delivery or courier**, the screen marks **Mobile (WhatsApp)** and **Visitor email** as **Optional** and changes each field's help; both can be left empty so you can download the pass image and send it in your delivery app chat (such as Rappi). Other roles still require at least a WhatsApp mobile phone or an email.
2. Choose the validity period: from 1 to 24 hours (selecting **Delivery or courier** preselects `2` hours if you have not changed it), or an extended visit of 2 to 30 days for visiting family or renovations.
3. On save, you receive the pass with a QR code or barcode (the PNG image includes short code, destination, and local validity, with no PII), a 6-character short code, and sharing actions. If you entered an email and the building's email channel is active, the app queues the SMTP email in the background; you will see the status (`programado`, `desactivado`, `sin_configurar`, `sin_contacto` or, if the quota was reached on creation, `limitado`). **Programado** means queued, not confirmed delivery.
4. You can **Download image** (downloads the PNG from the server on Android and desktop; on iPhone opens the native file share sheet so you can choose "Save Image" to Photos and attach it in delivery apps), **Share pass** (opens the system share sheet with image and text for any app; done by the browser, not the server), **Copy code**, or **Resend by email** to the saved email while it is `programado`. Email is sent by the server and does not accept another address than the saved one.
5. While the visit is `pendiente`, you can cancel it. In **My visits** (stacked cards on mobile), you can tap **View code** or **Download image** directly while the visit is `pendiente` or `dentro`; a `pendiente` visit whose pass has expired is shown as `vencida` and offers no pass or cancel actions. With **Correct contact** on the pass card you change the email or phone of an active visit without cancelling it; the visible help and the **Optional** mark follow the visit's saved role. The correction does not send the pass automatically, and you must use **Resend by email** afterwards.
6. The pass is single-use for entry. A second scan marks the exit; if no one marks it, the app closes the visit automatically when the validity period ends.

The visitor role is chosen from Visitor, Friend or family, Courier or messenger, Worker or technician, Domestic service, Supplier, Health or caregiver, Pet walker, and **Other** (with a detail of up to 60 characters). The role only classifies the visit; it does not change permissions or the pass flow. Details in [Visits](visitas-en).

The visitor email is stored encrypted as PII with its hash. Only you see and correct it on your active visits; the guard does not see the address of visits you create as a resident (they see whether there is email and the status), and the guard or administration can edit the email on manual entries under their rules. Automatic sending and email resending share an in-memory quota of the instance: if the process restarts, there is no automatic retry and quotas reset; you can resend manually while the visit remains active.

In a new visit, the document number is optional and, if typed, is stored as a manual reference: residents usually do not have the visitor's physical document. If you have a camera, you can also scan the document code. See [Identity documents](documentos-de-identidad-en).

![Resident screen /residente with the New visit form and the Courier or messenger role selected; phone and email are marked Optional.](residente-en.webp)

*App example: Resident screen /residente with the New visit form and the Courier or messenger role selected; phone and email are marked Optional.*

![Visit pass ready with QR or barcode, short code, validity and actions to share or resend.](residente-pase-en.webp)

*App example: Visit pass ready with QR or barcode, short code, validity and actions to share or resend.*

![My visits list with a valid pending visit and an expired visit; the expired one offers no actions.](residente-visitas-en.webp)

*App example: My visits list with a valid pending visit and an expired visit; the expired one offers no actions.*

## Packages

- When a package arrives for your account, the app notifies you and shows it in **Packages at the gate** with a photo, description, short code, and the QR code or barcode to claim it.
- **Notice:** if your account has email or a WhatsApp-enabled mobile phone and the channel is active, you receive the notice by email and, if Twilio WhatsApp is active and your account has a mobile phone, also by WhatsApp. The notice includes instructions and always your signed QR; if the community uses a barcode, also the Code128 of the short code. Your signed QR is sent only to your account contacts, never to an address provided by the guard.
- **Public claim URL:** `/reclamo/<token>` (and its image) shows the code and instructions without signing in. It is equivalent to your QR: it only works while the package is at the gate, does not show name, document, email, mobile phone, or photo, and is not indexed or cached.
- If a package at the gate has no short code when the list loads, the card shows a translated notice instead of the code image; the rest of the packages remain available.
- At the gate, show your QR code (secure delivery) or your code. When delivering, the guard records the delivery.
- After delivery, in **My packages** you can **confirm receipt** or mark **I did not receive it**. If you mark that you did not receive it, the package moves to `disputa` for administration and gate staff to review.
- If you do not confirm or dispute within 30 days, the package auto-confirms. While packages are pending confirmation, the app shows a reminder with the remaining days; you can close it with ✕, but it appears again on the next load while packages remain pending.
- In a dispute you see the outcome, but not the document number or signature of the person who claimed the package.

In **My packages** you see package statuses and confirm or dispute delivery. Package registration and notices still use your account's active channels; manual resending of a package pass by email goes to the saved contact, never to a free address. The full process is in [Packages](paquetes-en).

![My packages list with statuses, delivery method and buttons to confirm receipt or mark Not received.](residente-paquetes-en.webp)

*App example: My packages list with statuses, delivery method and buttons to confirm receipt or mark Not received.*

![Public claim page with the package code and pickup instructions without signing in.](reclamo-paquete-en.webp)

*App example: Public claim page with the package code and pickup instructions without signing in.*

## Profile and codes

In **My profile** (`/cuenta`) you update your details, mobile phone, and email, change your password, and enable two-step verification (optional for residents). The mobile phone (WhatsApp-enabled) and email are optional; if you register them, you receive package notices on your account's active channels. Your account email is not used as the visitor email: the visitor email is entered on each visit and lives on the visit.

Administration decides the format of codes in the building: it applies to every visit pass and package claim in the building, including those you create, share, or download, and is the same for residents, guards, and administration. In `/cuenta` you see the current format without a control to change it. Gate scanners accept both barcode and QR.

![My profile screen with personal data, contacts, community code format, 2FA and password change.](cuenta-en.webp)

*App example: My profile screen with personal data, contacts, community code format, 2FA and password change.*

## Support

Any authenticated account can open `/soporte` and send a report with screenshots or a short video. See [Support](soporte-en).

![Support form /soporte to send an error, suggestion or other report with attachments and consent.](soporte-en.webp)

*App example: Support form /soporte to send an error, suggestion or other report with attachments and consent.*

## Configurable tower and labels

Administration defines the labels for your residence, passes, and destinations in `/admin`. If the building does not use towers, your residence requires apartment only and forms hide the tower; if your account keeps a historical tower, views and passes keep showing it. The destination format in passes uses the configured labels. See [`docs/configuracion-conjunto-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto-en.md).

![Community settings in /admin: tower use, tower and apartment labels, time zone and channels.](admin-configuracion-en.webp)

*App example: Community settings in /admin: tower use, tower and apartment labels, time zone and channels.*
