# QR-verified package delivery

[Español](entrega-qr.md) | English | [Português](entrega-qr-pt.md) | [Français](entrega-qr-fr.md)

## The idea

The claim QR of a **registered resident's** package carries the **uuid signed with HMAC** (`sign_package` in `app/security.py`): only the server can generate it and nobody can alter it. If delivery is marked after scanning that signed claim at the gate, there is evidence that **the resident presented their claim**. In a dispute over "I did not receive it", that evidence **exonerates the guard**: it is the resident's responsibility to keep and present their QR.

The QR of a **manually registered** package also carries the signed uuid and can be scanned, but it only validates the package: delivery is recorded as `busqueda`, the identity document is still required, and it **does not exonerate** the guard.

The QR does not prove who was holding the phone; it proves that the signed claim was used at the gate — the same logic as a single-use visit pass.

## Recorded delivery method (`packages.metodo_entrega`)

| Method | When | Evidence |
|---|---|---|
| `qr` | The signed claim of a registered resident was scanned | Server-side cryptographic verification: `decode_package_token(token)` matches the uuid and issuance falls within the package lifetime; exonerates |
| `codigo` | The short code was typed or the package was located by tracking number (resident) | The code/tracking number appears in the pending table: does not prove the resident was there |
| `busqueda` | Unregistered recipient found by code, name, destination, tracking number, phone, or description, or with their claim QR | Compensated with the **identity document** of the person claiming; does not exonerate |
| `NULL` | Deliveries before method recording | No documented exoneration |

An altered token or a token from another package → **400 and no delivery**. A valid token from a package with `tercero = true` is accepted, but delivery remains `busqueda` and requires an identity document: the QR of an unregistered recipient is not secure delivery.

The QR includes the signed issue timestamp. On scan it is rejected if that timestamp is more than 5 minutes in the future or more than 5 minutes before package creation; a delivered or cancelled package is rejected by its state. There is no expiration by age: while the package is at the gate, its QR — and a shared screenshot — keeps working until delivery. The complete model is in [SECURITY.md](../SECURITY.md).

At the gate, a valid claim closes the camera and leaves focus on **Mark delivered** (or on the identity document field if the recipient is not registered). An invalid or expired token shows the error and also closes the scanner; only a network or server failure (5xx) keeps the camera open to retry.

If delivery is not the QR of a registered resident (short code, search for an unregistered recipient, their claim QR, or identity document), **Mark delivered** opens the **Delivery without QR** dialog; for the QR of an unregistered recipient the title is **Delivery with unregistered QR** and the text warns that it is an alternative. "I do not accept" has initial focus; Escape and clicking outside also cancel, without sending the delivery. Only **I accept delivery** records the alternative method. The QR of a registered resident keeps simple confirmation.

## Exoneration rule

When a dispute is resolved and the package has `metodo_entrega = "qr"` and `tercero = false`:

- **Edit control** records "entrega verificada por QR (responsabilidad del residente)" — permanent and visible in admin history.
- The resolution alert mentions it to the guard.

A package with `tercero = true` never exonerates, even if an old row was left as `qr`; startup corrects it to `busqueda`.

## Document matching in a dispute

In a delivery to an unregistered recipient, identity evidence is the received document: the number, the code with its HMAC signature (PDF417, QR, or MRZ), or, if there is no readable code, an encrypted **supporting photo** (12 months, visible only to guard and administration) with its server-calculated integrity signature. The typed number alone is not enough when claiming an unregistered package. In a dispute, gate staff or administration can re-scan or paste the coded document of the person who claimed and the app analyzes it on the server and compares it with the stored signature; the result is recorded in `package_document_checks` (append-only) with who, when, format, and whether it matched. Because the QR does not carry the number in clear text, when matching it the interface asks to type the document number and the server compares it with the recorded one before declaring a match; the QR does not link that number to the document. The supporting photo has no automatic code matching: a guard or administration person reviews it. The resident sees the result without the number or signature and cannot open the photo. Matching does not validate identity or query the Registraduría or Migración. If the document was typed by hand there is no signature to compare; the interface explains this and does not offer the button. Details in [docs/documentos-identidad-en.md](documentos-identidad-en.md#later-matching-and-disputes).

## Who can see the claim QR

- **Resident**: only their own packages.
- **Guard**: only **unregistered** packages (needed to resend the claim by WhatsApp). That QR does not exonerate: when scanned, delivery is recorded as `busqueda`. The guard who delivers cannot generate a resident's package QR — otherwise the evidence would be worthless.
- **Administration**: all (support when the resident loses WhatsApp).
- Endpoint: `/api/packages/{uuid}/pass` (`paquete_pass` in `app/routers/api.py`).

## Sending the QR and public URL

The notice for an `en_porteria` package goes out by SMTP email and/or WhatsApp according to
the contacts and the community switches. Sending it over those channels does not change
the evidence: delivery is only recorded as `qr` when the signed claim of a registered
resident is scanned.

- **Registered resident.** The notice always includes the **signed QR**; if the community
  uses `barras`, it also includes the Code128 of the short code. The signed QR only goes
  to the contacts of their account, and the guard cannot issue it or redirect it to
  another email; the guard sees whether the account has an email (without the address)
  and the notice status.
- **Public URL.** When a public HTTPS URL is configured (saved or
  `RAILWAY_PUBLIC_DOMAIN`), the notice includes the signed link `/reclamo/<token>`, the QR
  image `/reclamo/<token>/codigo.png` and, if the community uses `barras`, the Code128
  image `/reclamo/<token>/barras.png`. They use the same token as the QR, only work while
  the package is `en_porteria`, show no name, document, email, phone, or photo, and are
  served without caching and without indexing. Possession of the link is equivalent to
  possession of the QR.
- **Unregistered recipient.** If the guard provided the optional email, the notice goes
  out by SMTP; with WhatsApp on and a stored mobile number, also by WhatsApp. The notice
  always includes the signed QR and, if the community uses `barras`, also the Code128 of
  the short code; claiming it requires an identity document: that QR is an alternative
  and does not exonerate.
- **Manual resend.** The package pass card allows resending by email only to the saved
  contact (the unregistered recipient's email or the resident account's email); it does
  not accept a free address in the request. Resending does not change the evidence:
  delivery is still recorded only when scanned at the gate and does not turn an
  alternative delivery into `qr`.

## Where the method is shown

- Chip next to the status in "Entregados hoy" (gate), admin history, and the resident's "Mis paquetes": **Entrega segura · QR** (green), **Alternativa · código**, and **Alternativa · búsqueda** (amber).
- **Paquetes** sheet of the Excel exporter, "Método" column: `QR (segura)`, `código (alternativa)`, `búsqueda (alternativa)`.
- JSON log on delivery and dispute resolution; document matches are shown in the package record (latest result, who, date, and count), in administration history, and in the Excel columns "Verificada el", "Verificada por", "Formato verificado", and "N.º de verificaciones".

## Legacy deliveries

Deliveries before this feature have `metodo_entrega = NULL` and are shown with the gray chip **Sin método registrado**: they have no documented exoneration. Also, on startup, old rows with `tercero = true` and `metodo_entrega = "qr"` are converted to `busqueda`; the `UPDATE` is idempotent. The auto-confirmation rule ([docs/paquetes-confirmacion-en.md](paquetes-confirmacion-en.md)) still applies the same way.
