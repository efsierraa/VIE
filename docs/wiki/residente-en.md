**Idioma / Language:** [Español](residente) | English | [Português](residente-pt) | [Français](residente-fr)

# Resident

The resident account signs in through `/login` with the community code and its username. `/residente` contains **My residence**, **New visit**, **My visits**, **My packages**, and packages at the gate.

## Visits

1. In **New visit**, enter the visitor's first and last names separately, the subject, the visitor's mobile phone (required, WhatsApp-enabled), the visitor role, and identification if you have it.
2. Choose the validity period: from 1 to 24 hours, or an extended visit of 2 to 30 days for visiting family or renovations.
3. On save, you receive the pass to share by WhatsApp (image and text) with a QR code or barcode and a 6-character short code.
4. While the visit is `pendiente`, you can cancel it. If the visitor loses the pass, you can show it again in **My visits** while it is still `pendiente` or `dentro`.
5. The pass is single-use for entry. A second scan marks the exit; if no one marks it, the app closes the visit automatically when the validity period ends.

The visitor role is chosen from Visitor, Friend or family, Courier or messenger, Worker or technician, Domestic service, Supplier, Health or caregiver, Pet walker, and **Other** (with a detail of up to 60 characters). The role only classifies the visit; it does not change permissions or the pass flow. Details in [Visits](visitas-en).

In a new visit, the document number is optional and, if typed, is stored as a manual reference: residents usually do not have the visitor's physical document. If you have a camera, you can also scan the document code. See [Identity documents](documentos-de-identidad-en).

## Packages

- When a package arrives for your account, the app notifies you and shows it in **Packages at the gate** with a photo, description, short code, and the QR code or barcode to claim it.
- **Notice:** if your account has email or a WhatsApp-enabled mobile phone and the channel is active, you receive the notice by email and, if Twilio WhatsApp is active and your account has a mobile phone, also by WhatsApp. The notice includes instructions and always your signed QR; if the community uses a barcode, also the Code128 of the short code. Your signed QR is sent only to your account contacts, never to an address provided by the guard.
- **Public claim URL:** `/reclamo/<token>` (and its image) shows the code and instructions without signing in. It is equivalent to your QR: it only works while the package is at the gate, does not show name, document, email, mobile phone, or photo, and is not indexed or cached.
- If a package at the gate has no short code when the list loads, the card shows a translated notice instead of the code image; the rest of the packages remain available.
- At the gate, show your QR code (secure delivery) or your code. When delivering, the guard records the delivery.
- After delivery, in **My packages** you can **confirm receipt** or mark **I did not receive it**. If you mark that you did not receive it, the package moves to `disputa` for administration and gate staff to review.
- If you do not confirm or dispute within 30 days, the package auto-confirms. While packages are pending confirmation, the app shows a reminder with the remaining days; you can close it with ✕, but it appears again on the next load while packages remain pending.
- In a dispute you see the outcome, but not the document number or signature of the person who claimed the package.

The full process is in [Packages](paquetes-en).

## Profile and codes

In **My profile** (`/cuenta`) you update your details, mobile phone, and email, change your password, and enable two-step verification (optional for residents). The mobile phone (WhatsApp-enabled) and email are optional; if you register them, you receive package notices on your account's active channels.

Administration decides the format of codes in the building: it applies to every visit pass and package claim in the building, including those you create, share, or download, and is the same for residents, guards, and administration. In `/cuenta` you see the current format without a control to change it. Gate scanners accept both barcode and QR.

## Support

Any authenticated account can open `/soporte` and send a report with screenshots or a short video. See [Support](soporte-en).

## Configurable tower and labels

Administration defines the labels for your residence, passes, and destinations in `/admin`. If the building does not use towers, your residence requires apartment only and forms hide the tower; if your account keeps a historical tower, views and passes keep showing it. The destination format in passes uses the configured labels. See [`docs/configuracion-conjunto-en.md`](https://github.com/efsierraa/VIE/blob/main/docs/configuracion-conjunto-en.md).
