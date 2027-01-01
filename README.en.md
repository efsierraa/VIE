# VIE — Vigilancia de Ingresos y Egresos

[Español](README.md) | English | [Português](README.pt.md) | [Français](README.fr.md)

[![CI](https://github.com/mapacho314/VIE/actions/workflows/ci.yml/badge.svg)](https://github.com/mapacho314/VIE/actions/workflows/ci.yml)
[![Licencia MIT](https://img.shields.io/badge/licencia-MIT-2ea44f.svg)](LICENSE)
[![Python 3.15](https://img.shields.io/badge/python-3.15-3776AB.svg)](https://www.python.org/)

**Access control for your community, in one scan.**

VIE is a free, open-source app for the gate of residential communities. The resident generates a single-use QR pass, the guard validates it in seconds, and administration keeps the history. It also registers packages with a photo, notice, and claim QR, controls the pool, and receives support reports.

It is designed for **security companies** that operate the gate for several communities: the company manages the operation and its staff accounts, while each community's administration and board supervise their data.

The full rationale, goals, and impact are in [pitch.md](pitch.md).

## Index

- [What VIE is](#what-vie-is)
- [Subscriptions and landing page](#subscriptions-and-landing-page)
- [User documentation](#user-documentation)
- [Languages](#languages)
- [How it works](#how-it-works)
- [Organizations and communities](#organizations-and-communities)
- [Invitations and automatic reminders](#invitations-and-automatic-reminders)
- [Stack](#stack)
- [Run locally](#run-locally)
- [Mobile demo](#mobile-demo)
- [Free deployment](#free-deployment)
- [Import users from CSV](#import-users-from-csv)
- [Import packages from CSV during an outage](#import-packages-from-csv-during-an-outage)
- [Security](#security)
- [Tests and CI](#tests-and-ci)
- [Contributing](#contributing)
- [License](#license)

## What VIE is

The app covers two main flows — **people** (QR visits and pool) and **packages** — and adds support and multi-community administration. Each screen solves a gate task:

| Module | What it solves |
|---|---|
| **Guard · Entries** | Scan entry and exit, register manual entries, view the day's entries and active visits, and edit your own entries while they remain pending or inside, for 1 hour |
| **Guard · Packages** | Register packages with photo, scan tracking numbers, and deliver with QR, code, or identity document (types depend on the building country); pending and delivered for the day |
| **Admin · Home** | Daily metrics, the building's tower/label configuration, the community's email and WhatsApp switches, and access to CSV import for packages received during an outage |
| **Admin · Accounts** | Create accounts with email/WhatsApp invitations or CSV, resend invitations, assign passwords, and activate or deactivate |
| **Admin · History** | Filter entries, packages, and pool by type, date, status, text, or tower; export to Excel; assign packages even after delivery; control edits (what changed, who, and when); and reissue the QR for `pendiente` or `dentro` visits and `en_porteria` packages, with WhatsApp delivery and download from a single card |
| **Pool** | Record entries and exits for adults, children, and guests |
| **Support** | Send reports with attachments that become GitHub issues |
| **Support assistant** | Answer usage questions only from the wiki, with voice, optional photos, references, a daily limit, and a Support draft |

Long lists across the app (administration, assistant, gate, resident, pool, and platform) show the total results, "Page X of Y," and a direct page jump; changing pages keeps filters and, when the view reloads, returns to that list's section. On `/admin/historial` and `/guarda/paquetes`, a top index with the visible sections lets you jump directly to each one.

On mobile, pages are organized with a bottom navigation bar.

## Subscriptions and landing page

VIE's code is free (MIT) and can be copied, forked, adapted, and self-hosted for free. The
official instance at `vie-app.co` is funded by a **paid** monthly subscription per
community: initial price **50,000 COP/month**, up to 10,000 accounts per community, 5 grace
days after the paid period ends, and payment through Mercado Pago Suscripciones in COP. The
**Organization plan** lets an organization with more than one community buy several
communities from `/suscribirse` (creating a single `org_admin` multi-community account with
one 2FA, an organization code `org-...` chosen at signup, and a quick switcher to operate
all active communities without signing out) or add additional communities from
`/suscripcion`, up to 10 by default (configurable in `/plataforma`). Organizations that need
more communities than that limit are handled by sales at `mariana.vazquez@vie-app.co`;
platform superadministration subscribes them from `/plataforma` with a CSV (details in
[docs/suscripciones.md](docs/suscripciones.md) and [docs/org-admin.md](docs/org-admin.md)). If Mercado Pago fails or is not configured,
the purchase is handled by email at `soporte@vie-app.co`, and superadministration activates it
from `/plataforma → Manual payments`. Superadministration can also disable online payments from
`/plataforma → Suscripciones`; manual payment remains available. Expired paid communities
keep their data for 6 months; existing communities without a registered subscription remain
exempt.

The **30-day free trial** is off by default (`VIE_PRUEBA_HABILITADA=0`) and is enabled in
`/plataforma → Suscripciones`. With the trial on and SMTP configured, a new public signup
with an eligible canonical email stores an encrypted request for 24 hours
(`VIE_PRUEBA_VERIFICACION_HORAS`) and sends a confirmation link; when the link is confirmed,
the first community and its administration are activated and additional communities from
the Organization plan remain pending payment and inactive. Without SMTP or if sending
fails, the signup returns an error and creates no account, organization, or community.
During the trial the community allows up to 25 total accounts and cannot export its data.
On day 30 access stops exactly at `fin_en`, with no grace period, and the daily sweep
deletes the signup's operational data, accounts, requests, and support reports with local
attachments if there is no approved payment or manual activation before the purge; only an
eligibility record with HMAC hashes remains. Paid, grace, exempt, or legacy communities are
untouched, and the 6-month retention for expired or canceled paid subscriptions remains a
separate path. During the trial the administrator can pay with Mercado Pago or request
manual payment; if approved or activated before the purge, the paid month starts when the
trial ends if days remain (`max(hoy, fin_en)`). A rejected payment does not open grace
during the trial, and a pending manual request does not stop the purge. Notices appear in
the app (`/suscripcion`, `/admin`, and public status) and by SMTP email: signup confirmation,
a reminder at the warning days (5 by default), and the last day; each milestone is sent
once. The same canonical email cannot start a second trial but can make a paid signup.
External backups and attachments already published in GitHub issues are not deleted
automatically; the scope of that exception is still pending the maintainer's decision.

- `/` is the public landing page; `/login` remains the current sign-in, and `/suscribirse`
  is the sales page. `/suscribirse` shows the direct personal data notice before filling out
  the form and links to `/condiciones#datos`; the same notice appears when confirming a
  trial and when approving or managing a subscription with access. `/suscripcion` is where
  administrators manage the subscription, and `/condiciones` publishes the terms of service.
  The technical flow, Mercado Pago and trial variables, and tunnel test are in
  [docs/suscripciones.md](docs/suscripciones.md).

Anonymous public pages `/`, `/suscribirse`, `/acerca`, and `/condiciones` load Google Tag
Manager (`GTM-M8SMKDRH`) with Consent Mode v2 denied by default to measure visits and
Google Ads campaigns; the footer notice lets visitors accept or reject measurement cookies.
The purchase confirmation `/suscripcion/confirmada`, with no token or account data,
measures the purchase conversion with the amount paid, the currency, and the internal
subscription number only if measurement is accepted. No resident, visitor, account, form,
or token data is sent, and the authenticated app and token pages do not load the tag. The
notice is in `/condiciones#medicion` and the technical details are in
[docs/medicion-publica.md](docs/medicion-publica.md).

### Devices and requirements

The public landing page (`/`) explains in `#dispositivos` what VIE runs on and shows an animated demo of the flow with new screenshots in `app/static/img/landing/landing-demo-*.webp`, generated from the local app with synthetic data. The demo can be paused, respects `prefers-reduced-motion`, and leaves the first scene and the steps readable without JavaScript.

- **Phone:** up-to-date browser; Chrome, Edge, or Firefox on Android, and Safari on iPhone or iPad. The camera requires HTTPS and browser permission. On Android it can be installed as a PWA; visitors install nothing.
- **Computer:** gate and administration run in the browser (up-to-date Chrome, Edge, Firefox, or Safari).
- **Best performance at the gate:** 1080p webcam and USB or Bluetooth barcode reader in keyboard mode (it sends the code as a keyboard and ends with Enter or Tab). The camera reads QR codes and barcodes, and the short code can be typed as a fallback.
- Readers that only use USB-COM/serial or HID POS cannot be read: they need keyboard mode or the camera.

Visual QA for this landing ran in headless Chromium at 1280, 390, and 320 px; it was not tested on real iOS/Android devices or real Safari/Firefox/Edge. The capture recipe and limits are in [docs/qa/landing-349/README.md](docs/qa/landing-349/README.md).

## User documentation

The usage and operation guide for guards, administration, residents, and security companies is in the [VIE wiki](https://github.com/mapacho314/VIE/wiki/Home-en). Its source pages live in [`docs/wiki/`](docs/wiki/) and are published when changes are merged into `main`; each user page has English (`*-en.md`), Portuguese (`*-pt.md`), and French (`*-fr.md`) versions with language links at the top and real app screenshots showing every described feature in all four languages. The rule for what is published in the wiki and how it is updated is in [docs/wiki-publicacion.md](docs/wiki-publicacion.md). The versions of this README are [README.md](README.md), [README.pt.md](README.pt.md), and [README.fr.md](README.fr.md). Development, deployment, backups, security, and technical logs continue in this README and in [`docs/`](docs/). The journey to the first stable release is in [docs/mvp.html](docs/mvp.html): a self-contained visual report, in Spanish, detailing the commits, pull requests, and issues of the MVP.

## Languages

The interface is available in neutral Latin American Spanish (LATAM), English (United States), Brazilian Portuguese, and Canadian French. The header shows a selector with flags (a hybrid flag of Colombia and Mexico for Spanish, not Spain, the United States for English, Brazil for Portuguese, and Canada for French) and the ES, EN, PT, and FR codes that switch the language without leaving the current screen and work without JavaScript; the preference is stored in the `vie_idioma` cookie for one year and, when signed in, the chosen language is also stored on the account for package notices and invitations; Spanish is the default. The app declares the active language in `<html lang="...">` (`es`, `en-US`, `pt-BR`, or `fr-CA`), translates templates, JavaScript messages, visible API errors, and export labels, and reads texts from `app/i18n/es.json`, `app/i18n/en.json`, `app/i18n/pt.json`, and `app/i18n/fr.json`.

Every interface change updates all four catalogs in the same PR; `tests/test_idiomas.py` fails if a key is missing in one language. User documentation is also maintained in all four languages: [README.md](README.md), [README.pt.md](README.pt.md), [README.fr.md](README.fr.md), the wiki pages (`*-en.md`, `*-pt.md`, and `*-fr.md`), and the user guides under `docs/` with their counterparts and language links. The architecture, scope, and steps to add texts or languages are in [docs/idiomas.md](docs/idiomas.md).

## How it works

### Visits

1. **Resident**: creates a visit with first and last names separately, subject, optional identification (document type from the building country), **role** and, unless the role is **Courier or messenger**, **at least one valid contact: WhatsApp-enabled mobile phone or email address**. Email is optional if there is a phone and the phone is optional if there is email; with **Courier or messenger** both are optional, and the screen marks them **Optional** and changes their help. The role is chosen from Visitor, Friend or family, Courier or messenger, Worker or technician, Domestic service, Supplier, Health or caregiver, Pet walker, or **Other** (with an editable text field); details in [docs/roles-visitante-en.md](docs/roles-visitante-en.md). They receive a **single-use QR** with a **6-character short code**, the role, and the validity. It is shared by WhatsApp manually from the browser (image and text) and, if an email was entered and the email channel is active, the app sends the pass by SMTP in the background. **Resend by email** uses only the saved email. Validity ranges from 1 to 24 hours; for visiting family or renovations there are **extended visits** from 2 to 30 days.
2. **Guard**: scans the pass with the **USB reader** (default) or the camera, or types the short code, and records the **entry**. The reader reads both the pass barcode when administration chose that format and the QR via camera. An optional second scan marks the **exit** and calculates the duration. If no one marks the exit, the app **marks it automatically when the QR expires** and adds the note "salida automática".
3. **Active visits**: the guard can check at any time which visits are **inside the community and valid**, with name search and pagination.
4. **Administration**: supervises everything from history with full traceability.

**Visitor email and status.** The visitor email is optional, stored encrypted as PII with its hash, and only the owning resident sees and corrects it on active visits (the guard or administration on manual entries under editing rules). The guard does not see the address of visits created by residents: they see whether it has email and the notice status, and can resend only to the saved value. The visible status is `programado` (queued in the background, not confirmed delivery), `desactivado`, `sin_configurar`, `sin_contacto` or `limitado` on creation because the quota was reached. Sending and resending share in-memory limits per route, account, community, and visit (3 sends per hour per visit counting the automatic one and a 60-second wait); they reset when the process restarts, are not shared across instances, and there is no automatic retry after a restart. **Share by WhatsApp** opens the system share sheet: WhatsApp remains manual for visits, with no Twilio template; email is sent by the server. A cancelled, expired, or finished visit is not resent.

When a valid QR is read, the camera closes and the result stays visible. If the server rejects the code with a 4xx (invalid QR, visit already recorded), the camera also closes and the error stays visible; only a network or server failure (5xx) keeps it open to retry.

**Camera zoom**: in `/guarda`, `/guarda/paquetes`, and in the camera of identification fields (gate, unregistered packages, resident's new visit, and administration editing), a discreet pill **− 1× +** appears over the bottom band of the video while the camera is active. If the track exposes native zoom, the buttons apply that zoom up to `10×` relative to the base level; if not — as on desktop webcams — **digital zoom** is enabled with levels `1×`, `1.5×`, `2×`, `3×`, `4×`, `5×`, `6×`, `7×`, `8×`, `9×`, and `10×`. Zooming in applies a visible contrast and brightness enhancement to the view and, in the camera reader and document reading, the same center crop reaches the decoder. Digital zoom crops and enlarges the same frame the decoder receives; in the QR fallback with `html5-qrcode` it only enlarges the view. Double-tap on the video — or double-click with a mouse — toggles between the base level and the next one. If a barcode or QR is not well focused or does not read on the first try, try different zoom levels and move the phone or label closer or farther; digital zoom does not add resolution, so a high level may require zooming out or moving the code closer. The reading limit depends on the pixels the camera delivers to the crop; details and log in [docs/zoom-camara.md](docs/zoom-camara.md) and [docs/experimentos-zoom.md](docs/experimentos-zoom.md).

**Camera settings**: in `/guarda`, `/guarda/paquetes`, `/developer`, and `/admin/historial`, the floating menu includes **Camera settings** to choose which video camera the three gate and package viewers, the document camera, and the desktop photo dialog (package, document, and support) use on this device, and to enable or disable **burst stabilization** and **experimental AI restoration** (in `/developer` restoration is forced on and no checkbox is shown; it stays isolated in memory and does not change the shared `/guarda` preference). The dialog is shared (same UI) and exists in `/guarda`, `/guarda/paquetes`, `/developer`, `/admin/historial`, and `/soporte`; in `/soporte` it opens from an inline button next to the photo controls, with no floating menu or assistant, and `/admin/soporte` has no camera settings. The camera preference is shared in this browser with the document camera and the photo dialog. All three preferences are stored in the browser. Burst stabilization is enabled by default: each reader and the document camera capture a short burst, align the frames, and use the sharpest one or the fusion if it improves; it works with or without restoration. Restoration is disabled by default; when enabled, the reader downloads and runs the models when the capture is still blurry. While disabled, it reads only with the Code128 reader and image processing, and the page shows the notice. If the saved camera disappears, the app uses the automatic camera, warns about it, and keeps the preference. On mobile the saved camera also applies to the viewers and the document camera; the mobile photo dialog uses the native camera (`input capture`), which does not accept `deviceId`. The capture list shows **Database** to indicate whether ingestion was marked manually;
the mark does not store the video in the database. Details in [docs/configuracion-camara-en.md](docs/configuracion-camara-en.md).

**Identity documents**: identification fields accept the document types of the building's country. The initial list enables Colombia (`CO`: national ID card, foreigner ID card, and passport), Mexico (`MX`: INE voter ID, CURP, and passport), the United States (`US`: driver's license, state ID, and passport), Canada (`CA`: driver's license, provincial ID `PID`, and passport), and Brazil (`BR`: CPF, RG, CNH, and passport). The country is stored on each building and defines rules, labels, time zone, and texts; see [docs/paises-en.md](docs/paises-en.md). Types without a reader (INE, CURP, driver's license/state ID, `PID`, CPF, RG, CNH, and passport) ask for a manual number and supporting photo and hide scanning. For Colombian ID cards, the recommended and default option is **receive the document by its code**:

- **Yellow ID card with holograms**: VIE reads the **PDF417** on the back with the camera or a 2D reader, extracts number, first and last names, and matches them with the package label or form names. If the name fields are empty, it fills them. The identification camera uses the same high-resolution, continuous-focus, and native or digital zoom (`1×` to `10×`) scanner as the QR and barcode readers; if the browser offers `BarcodeDetector`, it decodes QR and PDF417 with it; otherwise it analyzes the full frame with the included decoder (ZXing), applying the zoom crop. The parser tolerates present, collapsed, or missing NULs (in the latter case it recovers only the number). The field layout comes from open technical documentation (reverse engineering, not an official specification), and camera reading of a real PDF417 remains to be validated with physical documents.
- **Digital ID card (polycarbonate) and foreigner ID card**: the QR is an encrypted code that VIE does not decrypt or validate against the Registraduría or Migración Colombia. It is captured and an **HMAC-SHA-256** is stored as a signature (evidence) without storing the raw content; then the number shown on the document is typed. The TD1/TD3 **MRZ area** is validated if it arrives as text (check digits), not by camera OCR.
- **Passport**: the number is typed and a **supporting photo** of the data page is taken. The **NFC** chip of the electronic passport (ICAO 9303) cannot be read from a web browser: Web NFC only handles NDEF and ISO-DEP access is not available; the interface says so when Passport is selected.
- **Supporting photo**: if the document has no readable code, the photo is required; with a scanned code it is optional. On desktop it is taken in a camera preview dialog (**Capture photo** delivers a JPEG of the frame); on mobile it uses the native camera or you can choose a file. The server validates and re-encodes the JPEG without EXIF/GPS, stores it encrypted in the separate `document_evidence_photos` table for 12 months, and shows it only to guard and administration; the resident does not see it. Manual entry for an unregistered guest and claiming an unregistered package require a code or photo, not just the typed number.

The **Type number** option remains available as an alternative, but without a code it requires the supporting photo, and a manual record cannot be closed with the number alone at the gate or when claiming an unregistered package. In a **resident's new visit**, the number is optional and stored as a manual reference (`id_metodo=manual`) without asking for a code or photo, because the resident normally does not have the visitor's physical document; later signature matching applies to evidence captured at the gate, administration, or package claims. Document type, method (`manual`, `pdf417`, `qr`, `mrz`), and code signature are stored as evidence in visits and in unregistered package delivery; tables and Excel show type and method. In a dispute, gate staff or administration can **re-check** the document against saved evidence: the server analyzes the received content (camera, USB 2D reader, or pasted text), compares the signature, and records every attempt in an append-only history (`package_document_checks`) with who, when, format, and whether it matched. The resident sees the outcome without the document number or signature. Open disputes from any date appear separately in `/guarda/paquetes` and in the administration center `/admin/disputas`; hand-typed documents have no signature and cannot be matched. Guide in [docs/centro-disputas-admin-en.md](docs/centro-disputas-admin-en.md). Details in [docs/documentos-identidad-en.md](docs/documentos-identidad-en.md) and verification in [docs/qa/identificacion-documentos-204/README.md](docs/qa/identificacion-documentos-204/README.md) and [docs/qa/verificacion-documento-208/README.md](docs/qa/verificacion-documento-208/README.md).

**Generated code format**: in **My profile** (`/cuenta`), only building administration chooses whether visit passes and package claim codes generated in the building come out as **Code128 barcode** (default) or **QR**. The choice is stored on the building and applies to every role, including residents and guards, and to codes created, reissued, shared, or downloaded from `/residente`, `/guarda`, `/guarda/paquetes`, and `/admin/historial`; platform superadministration does not operate visits or packages. The barcode carries the short code with a unique timestamp; scanners accept both formats regardless of the current configuration. The USB reader reads all barcodes and the camera remains available for QR and as a fallback. For packages, the barcode is a valid alternative for claiming, although it is not as secure as the signed QR and does not exonerate the guard in a dispute. Details in [docs/codigos-generados-en.md](docs/codigos-generados-en.md).

**USB barcode reader**: in `/guarda` and `/guarda/paquetes`, a USB reader in keyboard mode (USB-KB) is the default method for reading barcodes. The reference reader is the **SAT LD101R PLUS 1D laser USB**, which by default sends the code as a keyboard and ends with Enter; the app's reader recognizes that burst (with Enter, Tab, or no suffix after `120 ms` of silence) and processes the reading even when focus is not in the code field. It works with USB or Bluetooth readers that emulate a keyboard; those using only USB-COM/serial or HID POS need to be configured in keyboard mode. In `/guarda` it reads visit passes (entry and exit, including passes generated as barcode instead of QR) and package claim codes. In `/guarda/paquetes`, the **Package tracking number / Delivery code** selector indicates where the next reading goes. If the camera is open, it stops when the reader sends a reading. The browser cannot enumerate a keyboard HID reader: the app treats it as the default method and does not show a "connected" status; the camera remains available as a fallback button. Details and verification in [docs/escaneo-barras.md](docs/escaneo-barras.md) and [docs/qa/lector-usb-202/README.md](docs/qa/lector-usb-202/README.md).

**Mobile phone and email**: an active visit requires at least one valid contact, a WhatsApp-enabled mobile phone or an email address, except when a resident creates a visit with the **Courier or messenger** role, where both are optional and the screen marks them **Optional**; **Edit contact** follows the visit's saved role. The phone is optional if there is email and the email is optional if there is a WhatsApp-enabled mobile phone; a legacy phone that is not changed is kept when editing. Historical visits without a phone number remain searchable and an active legacy visit can be completed when edited. A manual visit with an exit recorded or cancelled is frozen: neither gate nor administration can edit its data, to avoid altering history after the person left. In unregistered package records, the phone is also required to send the QR to the recipient; email is optional and, when provided, the notice goes out by SMTP. In profiles it is optional. Historical packages without a number remain claimable and are completed when edited. The phone is shown in tables, histories, and Excel, and remains as a contact for reminders. **Share by WhatsApp** is always available and uses the system share sheet: the saved number does not decide whether it appears; for visits it is not a server send.

### Packages

It is probably the most useful feature day to day: reception with photo, notice to the resident with claim QR, verified delivery, and confirmation. No notebooks or phone calls.

The tracking number is read with the USB reader (default); if the camera is used, the scanner uses `BarcodeDetector` when the browser offers it and, if there is no reading, its own Code128 reader. The camera reader averages stable frames, searches first in the guide frame and then in the full frame, applies soft focus, `2×` or `4×` enlargement, and adaptive thresholding with subpixel edges, handles rotated labels, and requires row consensus before delivering the tracking number. When the capture is still blurry and experimental AI restoration is enabled, an in-browser 1D restorer recovers aligned bar profiles, passes them through a network trained with synthetic and real Code128 profiles, and only delivers text when it repeats in two different frames. The network uses WebGPU when the browser offers it and, otherwise, splits the bands across CPU workers; the models are downloaded once and inference never leaves the device. If that restoration is disabled in **Camera settings**, the models are not downloaded and the network does not run; the reader still uses Code128 and image passes. With **burst stabilization** enabled, each attempt in the viewers and the document camera takes 3 frames, aligns them, and uses the sharpest one or the fusion if it improves; it also applies to QR, ID-card PDF417, and the `html5-qrcode` QR fallback. In the three camera viewers (`/guarda` and `/guarda/paquetes`), an indicator above the frame shows image focus before the reader delivers the code: red with "Apunta al código" when it does not recognize a code in the frame, yellow with "Sostén, acerca o aleja" when the code is visible but still blurry or moving, and green with "Mantén quieto" when the bars are focused; the box also changes to dashed yellow or green. The indicator measures the frame image (horizontal bar transitions and vertical coherence), does not depend on a previous reading, and requires two consecutive rounds to change state, except when there is no code or no contrast, which returns to red in the same round. The three viewers share the same reader, image processing, zoom, and direct camera when the browser supports QR with `BarcodeDetector`; the pass and delivery viewers (`#reader` and `#reader-pkg`) use `html5-qrcode` as QR fallback. All read QR and barcodes. Details in [docs/escaneo-barras.md](docs/escaneo-barras.md) and [docs/restauracion-barras.md](docs/restauracion-barras.md). The versioned dataset of real and synthetic profiles and a public contrast sample, with manifest and validator, is in [`datasets/escaneo-guias/`](datasets/escaneo-guias/README.md).

Platform superadministration can enable **developer mode** on specific accounts from
`/plataforma → Developer mode`. An enabled account sees a **Developer mode** link that
opens `/developer`: a lab that reuses the experimental reader and restorer, records the
camera without audio with `MediaRecorder`, lets you play and inspect the video, trim it,
correct the package label, and save or send the capture to `soporte@vie-app.co` (video +
JSON with logs and metadata). The package label can be filled with the USB or Bluetooth
barcode reader in keyboard mode and corrected before confirming; the field stays editable
and confirmation is not checked automatically. The video and its JSON are saved in the local folder the
person chooses in the browser (for example, `ignored/test_material` in their checkout);
the server does not keep them and only receives the video when it is sent by email. In
Chrome and Edge, you cannot choose the full Downloads, Documents, or Desktop folders
directly: the interface asks you to create and choose a subfolder such as Downloads/VIE. The
capture remains pending confirmation and does not modify `datasets/escaneo-guias/`.
In `/developer`, the camera is chosen from **Camera settings** in the floating menu (same browser
preference as `/guarda`), falling back to automatic if the saved one is unavailable;
experimental restoration stays on, isolated in memory and without changing the shared `/guarda` preference, and the recorded camera's reference and
specifications are saved in the capture's metadata. Details in
[docs/modo-developer.md](docs/modo-developer.md).

1. A package arrives. The **guard** starts at **Scan code**, the first card in `/guarda/paquetes`, with destination **Package tracking number**. Fire the **USB reader** at the **barcode** on the label (Code128, EAN-13, or QR), or type the **tracking number** and press **Continue**; it is optional. The card shows **Register package** and **Deliver package** without advancing on its own. While those actions are visible, **Continue** hides; it returns when editing or clearing the tracking number, or if the submit reports an error. When moving down to **Register package**, the card repeats the captured tracking number with a **Change** link; without a tracking number, it reminds you that you can register without a number or capture it above with **Capture tracking number**.
   If the code exceeds 40 characters, the card warns and does not write a truncated tracking number.
   To register, add the **photo** (on desktop, **Take photo** opens the camera in a preview dialog; on mobile it uses the native camera; you can also choose a file; it is compressed in the browser), assign the resident, and submit the form; the tracking number stays in the record. Without a tracking number, the guard goes directly to **Register package**.
   To find the resident, type at least two characters of their first or last name, username, **tower**, **apartment**, or destination terms (for example `Bloque 4`, `Bloque 4 1005`, `4-1005`, or `4.1005` with the configured label); the legacy formats `T4 1005` and `T4.1005` are still accepted. The configured tower label is accepted together with the destination. The label alone does not list everyone, and neither does a fragment of the label.
2. The resident sees the notice in their app: photo, description, short code, and **QR or barcode to claim it**, according to the configured format. If their account has an email, they also receive the notice by SMTP, and if WhatsApp is on and they have a mobile number, by WhatsApp; the message always includes the signed QR and, if the community uses `barras`, also the Code128 of the short code. When a public HTTPS URL is configured, the notice includes the signed link `/reclamo/<token>`.
3. At the gate, the resident shows the QR or barcode. The guard chooses destination **Delivery code** and **views the photo**, finds the package, and presses **Mark delivered**. The USB reader reads the barcode directly; the camera reads QR and barcodes. On reading, the camera closes and focus moves to **Mark delivered** — or to the document field if the recipient is not registered. If the package does not appear, was already delivered, or the code is invalid, the scanner closes and the error stays visible; only a network or server failure (5xx) keeps the camera open to retry. If **Deliver package** is chosen on the tracking-number card, the app finds the package and leaves focus on **Mark delivered** — or on the unregistered recipient's document. If the tracking number does not exist or the package was already delivered, it shows the error on the same card and offers **Register this package** with the tracking number loaded. If delivery was made **by scanning the signed claim**, it is recorded as **QR-verified** (`metodo_entrega`): in a dispute it exonerates the guard, and the guard cannot generate that QR; only the resident and administration issue it. See [docs/entrega-qr-en.md](docs/entrega-qr-en.md).
4. The resident **confirms receipt** or marks "I did not receive it"; in that case the package enters dispute for administration. The **Open disputes** panel on `/admin` summarizes cases and opens the **Disputes** center (`/admin/disputas`), where administration filters by status, search, tower, apartment, delivery date, and sort order, reviews the evidence, and confirms the gate side. Open disputes, whether from today or previous days, are also listed in **Open disputes** in `/guarda/paquetes`. Resolution is two-party: the gate (guard or administration) and the resident confirm separately and close only when both accept; every confirmation is recorded in edit control. Guide in [docs/centro-disputas-admin-en.md](docs/centro-disputas-admin-en.md).
5. If the resident does not confirm within **30 days**, the package **auto-confirms**. Their app shows a **real-time reminder** with the remaining days, which can be closed. The complete rule is in [docs/paquetes-confirmacion-en.md](docs/paquetes-confirmacion-en.md). Administration inspects pending items from the dashboard and history.
6. Photos of delivered packages are **deleted automatically 30 days after** delivery; pending package photos are kept until delivered. **Delivered, confirmed, or cancelled package records are purged after 12 months**, just like terminal visits and `pendiente` visits that expired without entering. A `pendiente` visit whose pass expired is shown as `vencida` and offers no pass or cancel actions.

**Photos inside the app.** The My residence thumbnail, "View image" at the gate and in history, the claim photo, and the preview before registering enlarge in the same viewer. It closes with ✕, Escape, or clicking the background; focus returns to the link or button that opened it and no new tab is opened.

**Delivery method.** The signed QR of a package **from a registered resident** is **secure delivery**: it is recorded as `qr` and, in a dispute, exonerates the guard. Other methods allow delivery but are alternatives and do not exonerate the same way:

| Method | How it is recorded | What it implies |
|---|---|---|
| Signed QR of a registered resident | `qr` | Secure delivery; exonerates the guard |
| Short code | Alternative · code | Does not prove the resident presented their QR |
| Unregistered search by code, name, destination, tracking number, phone, or description, and document | `busqueda` | The document (CC, CE, or passport) is required; the QR only identifies the package |
| QR of a manually registered package | Alternative | Does not exonerate the same way |

Gate, history, and resident view show the method next to the status with chips **Entrega segura · QR**, **Alternativa · código**, **Alternativa · búsqueda**, and **Sin método registrado** (deliveries before method recording). Excel export uses the same terms in the **Method** column.

When delivery is not the QR of a registered resident, the app asks for explicit confirmation in the **Delivery without QR** dialog: "No acepto" receives initial focus, cancelling with Escape or clicking outside sends nothing, and only **Acepto la entrega** records the alternative method. The QR of an unregistered recipient opens the same dialog with a warning that it is an alternative and does not exonerate. The QR of a registered resident keeps simple confirmation.

#### Packages for an unregistered recipient

When a package arrives by courier for a person without an account — most likely a new resident — the guard checks **"The recipient is NOT registered"**:

1. Type the **recipient name** (first and last names separately), their **mobile phone** (required, WhatsApp-enabled), an **optional email** — stored encrypted as PII and editable during the one-hour edit window —, the **tower and apartment** — required, they appear on the label — and take the **photo**. No ID card is requested at registration: the courier brought the package.
2. The package is **created with a claim QR and short code**. If you provided an email, VIE sends the notice by SMTP with the signed QR and, if the community uses `barras`, also the Code128 of the short code; it includes short code, tracking number, description, destination, and instructions; claiming it requires an identity document. With WhatsApp on and a mobile number, it is also sent by WhatsApp. In any case you can resend it with **View QR** from the pending list; the image carries the printed code.
3. When claiming, the person presents **their QR and identity document**. The guard scans the package QR or code, or finds it in **Deliver package** by **short code** (primary search), recipient name, tower and apartment, tracking number, mobile phone, or description; each result shows the code, name, destination, and other package details. Then the guard checks the name against the document, **receives the document by its code** (PDF417 from the yellow ID card or QR from the digital or foreigner ID card as a signature), or **types the number** as an alternative, and confirms in **Delivery without QR**. That QR is an alternative: it does not exonerate the guard.
4. Administration receives the **alert** for "packages without a resident" on the dashboard, registers the resident in "New account", and presses **Assign to resident**. The package gets an owner and the resident sees it in their app.
5. If it is never assigned, the package is delivered with the document and stays in history.
6. The photo is deleted 30 days after delivery; the document number and the scanned code signature remain in the record as evidence.

The QR of an unregistered recipient is an alternative and does not exonerate. The guard form shows the notice status or reason (`programado`, `desactivado`, `sin_configurar`, `sin_contacto`) and does not claim "sent" in the background. The guard sees whether a resident account has an email, without the address, and the notice status; there is no field to redirect a resident's signed QR to another email.

The **recipient's mobile phone** is required to register and edit the package while it remains at the gate; it must be a WhatsApp-enabled mobile phone (the API rejects landlines, numbers without a country code, and invalid formats). Historical packages without a phone number **remain claimable** and the number can be completed when editing.

If the app fails, the guard records each received package on the contingency CSV template and administration imports it when the service returns. See [Import packages from CSV during an outage](#import-packages-from-csv-during-an-outage) and the full guide in [docs/contingencia-paquetes-csv-en.md](docs/contingencia-paquetes-csv-en.md).

### Pool

The pool role records entries and exits for **adult residents**, **children** — always with their companion; they never enter or leave alone — and multiple minors per adult, with first and last names. **Guests** are linked to a sponsor resident and can also bring children. The page shows "In the pool now" as one card per group (adult or guest with their open children) with a confirmed group exit, a guided entry form by entry type (alone, with children, or guest), and "Today's entries" as a compact list; search and pagination work by group, and administration supervises everything in History. Complete rule in [docs/piscina-en.md](docs/piscina-en.md).

### Support

Any authenticated account opens `/soporte` and sends a report of type **error**, **suggestion**, or **other**, with title, description, and up to 4 images or videos. The app completes the context — community, role, user, screen, browser, deployed version, and date — and creates an issue `[Soporte] <title>` in `mapacho314/VIE`. Attachments are uploaded as assets of the `feedback-media` release.

The issue and its attachments are **public**: the form requires a consent checkbox and the description is published with `@` mentions neutralized. Attachments are stored outside `app/static`, with a random name, and downloading them requires an administration session for the same community.

Without `VIE_GITHUB_TOKEN`, the report remains **pending**; if creating the issue fails it becomes **error**. In both cases it is kept, administration sees it in `/admin/soporte`, and retry is possible. A release or asset failure does not prevent the issue: it is created anyway with a note in the body. Complete guide, token permissions, and diagnostics in [docs/soporte-en.md](docs/soporte-en.md).

### Support assistant

The floating button includes **Support assistant**, a dialog that answers usage questions with the VIE wiki as its only source and links the pages supporting each answer. If the wiki does not cover the question, it points to `/soporte`. It answers in the active interface language and prefers the wiki pages in that language (`*-en.md`, `*-pt.md`, or `*-fr.md`, and the base pages in Spanish); if there are no matching pages, it falls back to the available ones. It does not access private resident, visit, package, or account data, and it performs no actions in the app.

It includes a single composer with a microphone (**Dictate question**, Web Speech API when the browser allows it; text stays editable and no audio is sent or stored), up to **3 JPEG/PNG/WebP photos of 2 MB each** (6 MB total) with preview and remove, and send. Answers render safe Markdown (paragraphs, bold, lists, code, and links only to the wiki), with a **Thinking…** state while waiting; on desktop the dialog can be resized with a handle and remembers its size, while on mobile it fills the screen. It includes the **Continue in Support** link that opens `/soporte` with a `sessionStorage` draft of the question, last answer or notice, references, photos if they fit, and language. Nothing is published automatically: the form requires consent and the draft is cleared on submit. Photos are sent to the model only with `VIE_AGENTE_VISION=1`; otherwise a notice is shown and they are kept for the handoff.

It uses OpenCode Go (`deepseek-v4.1-flash` by default). Platform superadministration configures the API key from `/plataforma → Assistant settings`; it is stored encrypted with `VIE_CREDENTIALS_KEY` and is never shown. If no key is stored, the app uses `VIE_AGENTE_API_KEY` as a fallback; without either one it responds unavailable and the panel shows it. The same card enables or disables the assistant and sets a **global** daily request limit (UTC date; `0` or empty = no limit). The counter is persistent, and when exhausted the app responds 429 without calling the model. Architecture, variables, the wiki source, and how to evaluate answers are in [docs/asistente-soporte-en.md](docs/asistente-soporte-en.md). The user page is in the wiki: [Support assistant](https://github.com/mapacho314/VIE/wiki/asistente-de-soporte-en).

Since #265 the assistant records per-request telemetry (user, role, community, model, tokens,
estimated cost, latency, and state; never the question text), applies a monthly budget in
tokens or USD with per-model prices and per-user limits (allowance, delay, penalty, and dynamic
allowance), and exposes to superadministration the summary, user table, and JSON/CSV export
with a revocable read-only token. The formulas, endpoints, and `curl` example are in
[docs/asistente-soporte-en.md](docs/asistente-soporte-en.md#budget-costs-and-per-user-limits-265).

Since #282 each building's administration can save its own API key on the **Assistant usage
and costs** page (`/admin/asistente`), reachable from the **Assistant usage and costs** card
on `/admin` and the **Assistant costs** administration menu tab. The
key field has an eye inside the field on the right to show or hide what is typed on mobile
and desktop. With a readable own key, the building's questions use that key, its monthly
token and USD
budget, per-model prices with global fallback, dynamic allowance, delays/threshold, and
hard budget; its Assistant usage and costs panel shows only that building's usage (summary, series, users,
events, JSON/CSV export, and revocable token). Without an own key it inherits the platform.
The superadmin global switch remains the master control, and an unreadable key blocks the
building without falling back to the platform key. Global `/plataforma` aggregates count
only `clave_origen='plataforma'`; per-person limits remain a global superadmin policy. The
technical guide and endpoints are in
[docs/asistente-soporte-en.md](docs/asistente-soporte-en.md#per-building-own-configuration-282).

### Invitations and automatic reminders

Package notices and invitations are written in the language stored on the recipient's
account; without a saved preference they use the active request language and, by default,
Spanish. A third party without an account uses the request language or Spanish.

Individual sign-ups — any role from `/admin/cuentas` and administrators from `/plataforma` — create an **inactive** account with at least one contact (email or WhatsApp-enabled mobile phone) and send an invitation to set the password. The invitation lasts **72 hours**, works only once, and is regenerated from the same account; while it is pending, a password cannot be assigned and the account cannot be activated manually. The administration CSV keeps its `clave` column and creates active accounts.

The invitation tries **email** first; if it is missing, turned off, or fails, it tries **WhatsApp**. It never sends both if the first succeeded. The manual link is always shown once with **Copy link**, **Open WhatsApp**, and **Open email**; if the API is not configured or fails, the account is not rolled back and the link remains available.

An `en_porteria` package notifies immediately and reminds while it remains pending, with a three-day window between actual notices. A **resident with an account** receives email if the account has `email` and, when WhatsApp is on and the account has a mobile number, also WhatsApp; the notice always includes the **signed QR** and, if the community uses `barras`, also the Code128 of the short code. A **third party without an account** receives a notice if the guard provided the optional email or if they have a mobile number; the message always carries the signed QR and, if the community uses `barras`, also the Code128 of the short code, along with the short code, tracking number, description, destination, and instructions; its QR is an alternative that does not exonerate. If both channels are on and contacts exist, WhatsApp and email are sent; WhatsApp is the primary channel and a failure does not block the other. No notice is sent on delivery, confirmation, or dispute. The message never includes the photo. The resident's signed QR only goes to their account contacts: the guard cannot redirect it.

**Package pass card.** The package pass card shows the email status: **scheduled**, **disabled**, **not configured**, or **no contact**. **Scheduled** means queued in the background, not confirmed delivery. The card allows **Resend by email** only to the saved contact while the package is `en_porteria` and the status is `programado`; it does not accept a free address. Manual resending does not create a new `notification_logs` entry and has no automatic retry. **Share by WhatsApp** on the card opens the system share sheet and is not a server send. Resends share in-memory limits (10 sends every 10 minutes per route and IP, 20 per account, 120 per community, 3 per hour per package, 60-second wait); exceeding them returns `429` with `Retry-After`, quotas reset on restart, and they are not shared across instances.

**Configuration.** The superadministrator configures the public HTTPS URL, SMTP, and Twilio in `/plataforma → Message integrations`, stores credentials encrypted with `VIE_CREDENTIALS_KEY`, and can test each connection. In `/admin`, each community administrator turns **email** and **WhatsApp** on or off for their community: email starts on and WhatsApp starts off. The email master switch is on when SMTP is configured; the WhatsApp master switch starts off. For invitation links, the effective URL follows this priority: the URL saved in the panel, Railway's `RAILWAY_PUBLIC_DOMAIN` turned into `https://` if defined and valid, and the HTTPS origin of the current request. If there is no public HTTPS URL, automatic links are not sent and the manual link remains available; in local HTTP that manual link uses the browser origin. Package notices use that same URL for the signed link `/reclamo/<token>`, the QR image `/reclamo/<token>/codigo.png`, and, if the community uses `barras`, the Code128 image `/reclamo/<token>/barras.png`: the token is the same as the QR, it only works while the package is `en_porteria`, it shows no name, document, email, phone, or photo, it is neither cached nor indexed, and possession of the link is equivalent to possession of the QR.

Each WhatsApp message is charged to the Twilio account and Meta may charge per conversation or template. In production the app always sends Meta-approved templates for invitations and package notices; if the template is missing, it does not open a connection to Twilio and uses the fallback. The sandbox allows free text only to numbers joined to the sandbox. Twilio also requires recipient consent. Visit passes have no Twilio template: their WhatsApp is manual from the browser; their email uses SMTP and manual resending shares the in-memory limits above. Invitations keep their own state and attempt contract; pool, support, disputes, and free-trial verification (SMTP only) do not change in this scope.

**Visit pass email.** If the visit has an email and the email channel is active, creating the resident visit or the manual entry queues the pass by SMTP in the background, after saving the visit and without blocking or reverting it if SMTP fails. The email is `multipart/alternative` with text and HTML and an inline PNG image of the QR or barcode; it includes visitor, destination, role, short code, validity in the building's time zone, and instructions, never the document or photo. It is resent only to the saved email and does not accept another address. States are `programado`, `desactivado`, `sin_configurar`, `sin_contacto`, or `limitado` on creation due to quota; there is no automatic retry after a process restart. In-memory limits are 10 sends every 10 minutes per route, 20 per account, 120 per community, 3 per hour per visit (counting the automatic one), and a 60-second wait between sends for the same visit. **Share by WhatsApp** for visits opens the system share sheet and does not use Twilio.

A switch turned off for the community or master sends nothing and records nothing; when on without credentials or template, the attempt stays `seco` without opening a network connection; an SMTP or Twilio error stays as a sanitized `error` and does not revert the package. Package attempts are recorded in `notification_logs` with status `enviado`, `error`, or `seco`, and a unique key per package, channel, and local date of the building prevents repeated notices the same day. Email is stored in lowercase; for WhatsApp the building country's profile applies: with Colombia (`CO`), 10-digit numbers starting with 3 receive the `57` prefix; Mexico (`MX`) gives `52` to 10-digit national numbers; the United States (`US`) and Canada (`CA`) give `1` to 10-digit national numbers and share the `+1` prefix without being distinguished by digits; Brazil (`BR`) gives `55` to 11-digit national numbers matching the mobile pattern; landlines or numbers without a country code are skipped.

The step-by-step guide — public URL, SMTP, Twilio, template variables, per-community activation, legacy credentials, and diagnostics — is in [docs/integraciones.md](docs/integraciones.md). Twilio costs, sandbox, production, and verification are in [docs/whatsapp-twilio.md](docs/whatsapp-twilio.md).

Railway's Free, Trial, and Hobby plans block outbound SMTP: with them, email cannot connect to Gmail or another server, and invitations use the manual link. The Pro plan and above enables SMTP after redeploying the service. Gmail serves as SMTP with two-step verification, an app password, and a limit of around 500 recipients per day. Requirements and alternatives in [docs/integraciones.md](docs/integraciones.md#requisitos-del-proveedor-y-de-red).

## Organizations and communities

An installation — a VIE deployment running on a server — can serve several organizations, and each organization has one or more **communities**. The community is the data boundary.

```mermaid
flowchart TD
  P[Superadministration] --> O[Organization]
  O --> C1[Community]
  O --> C2[Community]
  C1 --> U[Accounts: admin, guard, resident, pool]
  C1 --> D[Visits, packages, pool, and history]
```

### Glossary

| Term | Definition |
|---|---|
| **Organization** | Whoever operates VIE. It can be a security company, a real estate company, or a community administration; it groups one or more communities. |
| **Community** | The site managed in VIE and its data boundary: groups its towers or buildings and its gate. Each community has its own access code. |
| **Tower / Block / Building** | The visible name of the `tower` field inside the community. Each building decides whether it uses towers and what to call the field; stored in `conjuntos.usa_torre`, `etiqueta_torre`, and `etiqueta_apartamento`. It is not the site or a data boundary. |
| **Gate** | The access operation of a community: the guard validates entries, delivers packages, and serves residents. Each community has its own gate and its own accounts. |
| **Security company** | A type of organization: the one providing security staff. It is not an entity or model role; guard accounts belong to the community, not the company. |
| **Organization administrator (`org_admin`)** | An organization-scoped account created by invitation from `/plataforma/organizaciones/{id}`. It signs in with its organization code (`org-<slug>-<id>`), uses a single mandatory 2FA, and switches between active communities in its organization from the header selector, without access to `/plataforma` or other organizations. See [`docs/org-admin.md`](docs/org-admin.md). |
| **Installation** | The VIE deployment running on a server and serving one or more organizations. The "platform-wide" master switches apply to the whole installation. |
| **Platform** | The superadministration of the installation: creates organizations, communities, and administrators, and does not see operational data. It is accessed with the reserved code `plataforma`. |

An organization does not have to be a security company: it can also be a real estate company or the community administration. In the model, "security company" is not an entity or a role; it is only an example of who can operate an organization.

- **Login**: community code + username. The same username can exist in two communities because it is unique **per community**. The code is entered once and the browser remembers it.
- **Isolation**: visits, packages, pool, accounts, and history are filtered by community. A guard, admin, or system from another community receives 404 or 400, never someone else's data.
- **Inactive community**: blocks login and open sessions for its users; data remains intact.
- **Superadministration**: reserved code `plataforma`. It creates organizations, communities, and administrators, and does not see visits, packages, residents, or pool data.
- **Multiple organizations**: an installation serves several organizations — a security company, a real estate company, or an administration — and the superadministrator creates and renames them from `/plataforma`; each keeps its communities and data.
- **Building country**: each building stores an ISO 3166-1 alpha-2 code in `pais` (default `CO`). The country defines the mobile and WhatsApp format, document types and rules, time zone, and help texts. The initial list enables Colombia (`CO`), Mexico (`MX`), the United States (`US`), Canada (`CA`), and Brazil (`BR`); only platform superadministration changes the country from `/plataforma`, building administration sees it read-only in `/admin/cuentas` and `/cuenta`, and operational pages have no selector. Existing data is preserved and later edits only validate modified fields. Details, UI/UX decision, and steps to add a country in [docs/paises-en.md](docs/paises-en.md).

### Tower and label configuration

Each building's administration configures in **Administration → Building configuration** (`/admin`) whether the building uses towers and what the tower and apartment fields are called (for example **Block** and **Department**). The label is used in forms, tables, filters, passes, alerts, messages and exports; it does not modify stored values.

When the building does not use towers, the field disappears from forms, filters and validations, and a resident is saved with apartment only. Existing records keep their tower and views keep showing it when present. CSV import keeps its structure: the `torre` column must exist but may be empty (its value is ignored). Tower and apartment are strings and accept alphanumeric values such as `B`, `A1`, `PH` or `101-A`.

Details, migration and default values in [docs/configuracion-conjunto-en.md](docs/configuracion-conjunto-en.md).

### Organization and building visual brand

Platform superadministration sets the **Organization brand** card in `/plataforma` (base theme and logo), and building administration edits only its override in `/admin` → **Building brand**; both show a **Preview** before saving. The organization base brand applies to all its buildings, past, present, and future, unless they have their own customization. Themes are curated presets (VIE, corporate blue, teal, and burgundy) without inline styles; logos accept static PNG/JPG/WebP up to 2 MB and 4 MP, are converted to PNG at up to 512 px and 256 KB, and are served versioned. `/login` keeps the VIE brand and `/reclamo/<token>` uses the building brand.

### Building time zone

Each building can choose an IANA time zone in **Administration → Building configuration**
(`/admin`). Without an override it inherits the country profile's zone (`America/Bogota`,
`America/Mexico_City`, `America/New_York`, `America/Toronto`, or `America/Sao_Paulo`); the
curated options include several zones in Mexico, the United States, Canada, and Brazil.
The effective zone is used for visible dates and times,
“today”, day filters, daily metrics, exports, reminders, and contingency CSV dates.
Stored timestamps remain in UTC, and expirations, QR codes, and tokens do not change. The
support assistant's daily limit remains global in UTC and does not reset per building time
zone. Details in [docs/paises-en.md](docs/paises-en.md).

The first superadministrator is created from the console; everything else is done from `/plataforma`:

```powershell
.venv\Scripts\python seed_platform.py --usuario jefe --clave una-clave-segura --nombres "María" --apellidos "Pérez"
```

Sign in with code `plataforma` and that username. If the superadministrator loses the phone and backup codes, recovery is also from the console: `seed_platform.py --reset-2fa --usuario jefe`.

### Web and user statistics

In `/plataforma → Web statistics`, platform superadministration views public page views
grouped by city with rolling UTC windows: last 24 hours (by hour), last 7 days, last 30
days, or last 12 months. Only anonymous public pages are counted (landing, login, about,
signup, and terms); internal pages, token routes, bots, prefetch, and sessions are excluded.
No IP, user, route, query string, or identifier is stored: only aggregates by UTC hour,
country, and city. City is estimated from a local database configured in `VIE_GEOIP_DB`
(MaxMind GeoLite2 City or DB-IP City Lite) or from trusted edge headers such as Cloudflare;
without a source, visits are grouped as “No city”. The card shows total page views, distinct
cities, average per hour/day/month, period peak, change from the previous period, and the
percentage with known location, plus the top 10 cities + “Other cities” + “No city”, with
percentages over the total; 13-month retention with daily and startup purge. Above web
traffic it shows a “Current status (UTC)” block with active, grace, expired, canceled,
pending, and exempt subscriptions; active, ending-soon, and expired trials; and registered,
enabled, and inactive users. All are aggregate counts without names or identifiers and are
not published on the landing page.

In the **Current status (UTC)** block, the eight subscription and trial blocks that have a
recorded subscription open the subscriptions table filtered by that effective state
(`?suscripcion_estado=...#suscripciones-config`), applied on the server before the 100-row
cut; the table shows the matching total, the active filter, and a link to clear it, and
trial rows include the trial end date. “Active” includes canceled subscriptions that keep
the paid period, and “Trials ending soon” uses the same UTC snapshot and notice days as the
summary. “Exempt” and user counts stay as informational text because they have no dedicated
screen that avoids exposing identifiers. In web traffic, “Page views” leads to the trend
and “Distinct cities” and “With location” lead to the cities table; average, peak, and
change remain informational, and traffic links are disabled when there is no data. Links
keep the selected window, search text, and organization/community parameters.

The same card enables or disables, off by default, an optional public block on the landing
page (`/`). When enabled, the landing page shows only the total page views for the last 30
days (UTC) and the number of distinct cities, without city names, without JavaScript, and
without a public endpoint. If there is no data, no city source, or the query fails, the
section is hidden or shows only the total. Technical detail in
[docs/estadisticas-web.md](docs/estadisticas-web.md).

### Account invitations

From `/plataforma`, the superadministrator creates the organization, the community, and its first administrator with at least one contact (email or WhatsApp-enabled mobile phone). The account is created pending and the app tries to send the invitation automatically; it also shows the link once to copy it or open it in WhatsApp or email.

Community administration creates the remaining accounts from **Accounts** with the same invitation flow: resident, guard, pool, or admin. The invitee opens the link, sets their password (8 to 72 characters; accents and emojis count as several), becomes active, and signs in through normal login with the community code. The link is valid for **72 hours** and single use; **Resend invitation** or **New invitation** generates a new one and invalidates the previous one. Deactivating the account revokes the pending link. While the account is pending, "Password" cannot be used and it cannot be activated.

The administration CSV still creates active accounts with its `clave` column.

Existing data migrates automatically on startup to "Main organization / Main community", with code `principal`. Names and code are adjusted with the `VIE_DEFAULT_*` variables. Buildings from before #226 stay on Colombia (`CO`); the migration adds `pais` without revalidating their visits, packages, accounts, or documents. Startup also requires community codes to be unique regardless of case: if an old database stores `Norte` and `norte`, the application does not start and the error names the codes that need to be corrected.

## Stack

| Layer | Technology |
|---|---|
| **Backend** | Python + FastAPI, SQLAlchemy, SQLite (development) / Postgres (production) |
| **Frontend** | Jinja2 + custom CSS, no frameworks. Installable PWA on Android. Static assets with content hash, gzip, and a cache-first service worker for versioned URLs. Style follows the Zen of Python: rules in [AGENTS.md](AGENTS.md) |
| **QR** | HMAC-signed (itsdangerous), single-use validated on the server |
| **Tests** | pytest (backend) and Bun (`bun test`, `bun lint`, `bun check`, `bun fmt`) |

## Run locally

> Tool versions: the repo pins Python 3.15.3 (`.python-version`), Bun 1.5.0 (`.mise.toml` and `package.json`), and uv 0.14.0 (`.mise.toml`). If you use [mise](https://mise.jdx.dev), `mise install` sets up all three; otherwise install Python, [Bun](https://bun.sh), and [uv](https://docs.astral.sh/uv/) manually (pyenv is equivalent for Python).

```powershell
uv sync

# local secret (do not reuse this value in production)
$env:VIE_SECRET = "dev-secret-local-cambia-esto"

# create the platform superadministrator (the password is read from the environment)
$env:VIE_SEED_CLAVE = "una-clave-segura"
uv run python seed_platform.py --usuario jefe --nombres "María" --apellidos "Pérez"

# start the server (without uvicorn proxy headers: client IP comes from the socket)
uv run python -m uvicorn app.main:app --reload --no-proxy-headers
```

Open `http://127.0.0.1:8000`.

> The scanner camera only works on `https://` or `localhost`. To test from a phone, follow [Mobile demo](#mobile-demo).

### Environment variables

| Variable | Description | Default |
|---|---|---|
| `VIE_DATABASE_URL` | SQLAlchemy URL; required in production (Railway or `VIE_ENV=production`) | `sqlite:///./vie.db` only locally |
| `VIE_ENV` | `production` marks production on another provider or when the Railway environment is not named `production` | empty |
| `VIE_SECRET` | Secret for signing QR codes and sessions | `dev-secret-change-me` (change it!) |
| `VIE_CREDENTIALS_KEY` | Key for encrypting SMTP/Twilio credentials and the assistant API key saved from the panel | empty |
| `VIE_PII_KEY` | Dedicated key for encrypting PII at rest ([policy](docs/pii-en.md)); if missing it is derived from `VIE_SECRET` with a warning | empty |
| `VIE_PII_KEY_PREVIA` | Previous key only during a `VIE_PII_KEY` rotation; remove it when done | empty |
| `VIE_COOKIE_SECURE` | `1` for HTTPS-only cookies (production) | `0` |
| `VIE_RETENTION_MONTHS` | Months before purging terminal or expired-pending visits and terminal packages | `12` |
| `VIE_RETENCION_VENCIDA_MESES` | Months before purging operational data of a community with an expired or canceled paid subscription (does not apply to trial purge) | `6` |
| `VIE_SUSCRIPCION_PRECIO_COP` | Initial monthly plan price per community (COP) | `50000` |
| `VIE_SUSCRIPCION_LIMITE_USUARIOS` | Initial account limit per community | `10000` |
| `VIE_SUSCRIPCION_MAX_CONJUNTOS_ORGANIZACION` | Initial Organization plan community limit per organization (2 to 1000) | `10` |
| `VIE_SUSCRIPCION_DIAS_GRACIA` | Grace days after the paid period ends | `5` |
| `VIE_PRUEBA_HABILITADA` | `1` enables the 30-day free trial for the first community of a new public signup; also editable in `/plataforma → Suscripciones` | `0` |
| `VIE_PRUEBA_DIAS` | Initial trial length in days | `30` |
| `VIE_PRUEBA_LIMITE_USUARIOS` | Initial total account quota for a community on trial | `25` |
| `VIE_PRUEBA_DIAS_AVISO` | Days before `fin_en` to show the expiry notice in the app and send the first email reminder | `5` |
| `VIE_PRUEBA_VERIFICACION_HORAS` | Validity in hours of the trial signup confirmation link | `24` |
| `VIE_PRUEBA_HMAC_KEY` | Optional dedicated HMAC key for trial eligibility hashes; if missing, the PII HMAC key (`VIE_PII_KEY` or `VIE_SECRET`) is used; rotating it breaks reuse detection for existing trials | empty |
| `VIE_SOPORTE_EMAIL` | Visible support email in manual fallback and terms | `soporte@vie-app.co` |
| `VIE_VENTAS_EMAIL` | Visible sales email for organizations above the community limit; the notice is a `mailto:` link | `mariana.vazquez@vie-app.co` |
| `VIE_MERCADOPAGO_ACCESS_TOKEN_TEST` | Mercado Pago Suscripciones Access Token for tests; used outside production | empty |
| `VIE_MERCADOPAGO_WEBHOOK_SECRET_TEST` | Test Webhooks secret signature; validates `x-signature` | empty |
| `VIE_MERCADOPAGO_ACCESS_TOKEN_PROD` | Mercado Pago Suscripciones Access Token for production | empty |
| `VIE_MERCADOPAGO_WEBHOOK_SECRET_PROD` | Production Webhooks secret signature; validates `x-signature` | empty |
| `VIE_ENFORCE_ADMIN_2FA` | `1` requires TOTP for admin and superadmin; `0` only for tests | `1` |
| `VIE_RATE_LIMIT` | `1` enables rate limits (global and per route); `0` for tests | `1` |
| `VIE_RATE_LIMIT_GLOBAL` | Maximum burst per IP; `0` disables only the global limit | `600` |
| `VIE_RATE_LIMIT_GLOBAL_VENTANA` | Seconds to refill the burst | `60` |
| `VIE_RATE_LIMIT_MAX_CLAVES` | Maximum IPs stored in each counter map | `10000` |
| `VIE_MAX_REQUEST_BYTES` | Maximum request size in bytes; `0` disables it | `33554432` (32 MiB) |
| `VIE_CLIENT_IP_HEADER` | Proxy IP header: empty (socket), `x-real-ip`, `cf-connecting-ip`, `x-forwarded-for` | empty |
| `VIE_PROXY_CONFIABLE` | `1` accepts the header even without `VIE_TRUSTED_PROXIES` (only behind an edge) | empty |
| `VIE_PROXY_HOPS` | Trusted hops from the right with `x-forwarded-for` | `1` |
| `VIE_TRUSTED_PROXIES` | IPs/CIDRs of proxies whose header is accepted | empty |
| `VIE_GEOIP_DB` | Path to the local MMDB database (GeoLite2-City or DB-IP City Lite) used to estimate city and country from page views; empty = only trusted headers or “No city” | empty |
| `VIE_DEFAULT_ORG_NAME` | Organization for migrated data | `Organización principal` |
| `VIE_DEFAULT_CONJUNTO_NAME` | Community for migrated data | `Conjunto principal` |
| `VIE_DEFAULT_CONJUNTO_CODE` | Login code for that community | `principal` |
| `VIE_GITHUB_TOKEN` | Token for publishing support reports; without it they stay pending | empty |
| `VIE_GITHUB_REPO` | Repository where support issues are created | `mapacho314/VIE` |
| `VIE_FEEDBACK_DIR` | Local attachments folder, outside `app/static` | `data/feedback` |
| `VIE_DEVELOPER_EMAIL` | Address that receives captures sent to support from `/developer` | `soporte@vie-app.co` |
| `VIE_AGENTE_API_KEY` | Support assistant model key as a fallback when none is saved in the panel; without either one the assistant responds unavailable | empty |
| `VIE_AGENTE_MODELO` | Assistant model | `deepseek-v4.1-flash` |
| `VIE_AGENTE_URL` | OpenAI-compatible provider base URL | `https://opencode.ai/inference/go/openai/v1` |
| `VIE_AGENTE_VISION` | `1` only if the configured model accepts images; photos go to a vision model and otherwise stay for the Support draft | `0` |
| `VIE_WIKI_DIR` | Injectable local wiki directory (tests/local operation) | empty |
| `VIE_WIKI_REMOTE` | Git repository of the wiki the assistant reads | `https://github.com/mapacho314/VIE.wiki.git` |
| `VIE_WIKI_BRANCH` | Wiki branch | `master` |
| `VIE_WIKI_ALLOW_LOCAL` | Tests/development only: `1` allows `file://`/`http://` remotes and local paths outside production | `0` |
| `VIE_WIKI_CACHE_DIR` | Cache directory for the wiki clone | system temp |

Messaging is configured from `/plataforma → Message integrations`. The `VIE_SMTP_*` and `VIE_WHATSAPP_*` variables are only imported once at startup if the database does not yet have credentials; the complete guide is in [docs/integraciones.md](docs/integraciones.md). On Railway Free, Trial, and Hobby plans, outbound SMTP is blocked; Pro and above enables it after redeploying the service.

## Mobile demo

To test the scanner on a phone, the app must be served over HTTPS: the camera only works in a secure context. Locally, uvicorn uses a self-signed certificate issued for the LAN IP (`192.168.x.x`). The browser shows a non-private connection warning ("Connection is not secure", "La conexión no es privada") because the certificate was signed by your PC, not by a certificate authority the browser recognizes. **This is expected and not an app failure.**

In production (Railway), the certificate is issued by a public CA and the browser validates it without warning. The warning only exists in the local demo.

### Remove the warning with mkcert

[mkcert](https://github.com/FiloSottile/mkcert) creates a local CA, installs it on the PC, and issues a certificate for the IP. The phone must trust that same CA.

With the phone and PC on the **same Wi-Fi network**:

1. Install mkcert on the PC (`choco install mkcert` or the binary from [releases](https://github.com/FiloSottile/mkcert/releases)) and create the local CA:

   ```powershell
   mkcert -install
   ```

2. Issue the certificate for the PC IP. Change `192.168.1.50` to the one shown by `ipconfig` (IPv4 Address). The files go outside the repository, in your profile:

   ```powershell
   mkdir $env:USERPROFILE\certs -Force
   mkcert -key-file $env:USERPROFILE\certs\192.168.1.50-key.pem `
     -cert-file $env:USERPROFILE\certs\192.168.1.50.pem `
     192.168.1.50
   ```

3. Copy the CA to the phone and install it as a trusted certificate. `mkcert -CAROOT` shows the folder; the file is `rootCA.pem`.
   - **Android**: Settings → Security → Encryption and credentials → Install a certificate → CA certificate → choose `rootCA.pem`. The path varies by manufacturer.
   - **iOS**: send `rootCA.pem` by AirDrop or Mail, install it in Settings → Downloaded Profile, then enable it in Settings → General → About → Certificate Trust Settings.

4. Restart uvicorn with those files, listening on the network:

   ```powershell
   .venv\Scripts\python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-proxy-headers `
     --ssl-keyfile $env:USERPROFILE\certs\192.168.1.50-key.pem `
     --ssl-certfile $env:USERPROFILE\certs\192.168.1.50.pem
   ```

5. Open `https://192.168.1.50:8000` on the phone. The warning disappears and the camera works.

If the phone cannot load the page, check that it is on the same network (a guest network or VLAN may isolate it) and that the PC firewall allows port 8000. The certificate is valid for that IP: if the router changes the PC's IP, issue it again.

### What not to do

Do not disable TLS verification to remove the warning: neither `verify=False` in code, nor `curl -k`, nor browser flags like `--ignore-certificate-errors`, nor marking Chrome's permanent exception ("You have chosen to turn off security warnings for this site"). That weakens the connection and hides a real problem; the mkcert CA is the solution.

`VIE_COOKIE_SECURE=1` stays set in the HTTPS demo: with that variable, session cookies only travel over HTTPS. Do not set it to `0` to get around the warning (the warning is from the certificate, not the cookie): the mkcert certificate allows using HTTPS without warning. In the HTTP flow of [Run locally](#run-locally), however, the variable is `0`: the browser does not send `Secure` cookies over HTTP and login fails.

## Free deployment

Railway runs the service and the project's Postgres. The repo includes [`railpack.json`](railpack.json), which fixes the uvicorn start command with `--no-proxy-headers`, and [`.python-version`](.python-version), which pins Python 3.15.3. Railpack detects `pyproject.toml` and `uv.lock` and builds the image with uv without a custom `Dockerfile`. Railway's Free plan costs USD 0 per month, includes USD 5 of monthly usage, and suspends services after 5–10 minutes without outbound traffic; the next request wakes them.

> **SMTP email on the free plan.** On Railway, Free, Trial, and Hobby plans block outbound SMTP; Pro and above enables it and requires redeploying the service. `Test connection` and SMTP sends fail even if Gmail is configured correctly, and invitations remain available as a manual link. For automatic email, upgrade to Pro or integrate an HTTPS API provider, which is not implemented today. Gmail requirements and alternatives in [docs/integraciones.md](docs/integraciones.md#requisitos-del-proveedor-y-de-red).

### Step 1 — Project and database on Railway

1. Create an account at [railway.com](https://railway.com) with your GitHub account and a new project.
2. In the project, **New → Database → PostgreSQL**. Railway creates the Postgres service with `DATABASE_URL` on the private network and `DATABASE_PUBLIC_URL` on the public TCP proxy.
3. Note the Postgres service name (default `Postgres`). You will use it in the web service reference `${{Postgres.DATABASE_URL}}`.

### Step 2 — Create the web service from the repo

1. In the project, **New → GitHub Repo** → select `mapacho314/VIE`. Railway builds with Railpack using `railpack.json`.
2. In **Settings → Networking → Public Networking**, click **Generate Domain**. Railway assigns a URL like `https://vie-production-xxxx.up.railway.app` and exposes `RAILWAY_PUBLIC_DOMAIN` without a scheme: the app prefixes `https://` and uses it as a fallback for invitation links even if you do not save a URL. To confirm a URL or use a custom domain, save it in `/plataforma → Message integrations`; the saved URL has priority over Railway's domain.
3. In the web service's **Variables**, define:
   - `VIE_DATABASE_URL` = `${{Postgres.DATABASE_URL}}` (reference to the Postgres service; adjust the name if you changed it).
   - `VIE_SECRET`, `VIE_CREDENTIALS_KEY`, and `VIE_PII_KEY`: generate each one with `python -c "import secrets; print(secrets.token_urlsafe(48))"` for `VIE_SECRET` and `secrets.token_urlsafe(32)` for the other two. `VIE_CREDENTIALS_KEY` encrypts SMTP/Twilio credentials and the assistant API key; `VIE_PII_KEY` encrypts PII and must be stored outside Railway (without it PII cannot be decrypted; if missing, the app derives it from `VIE_SECRET` with a warning).
   - `VIE_COOKIE_SECURE=1`.
   - `VIE_CLIENT_IP_HEADER=x-real-ip` and `VIE_PROXY_CONFIABLE=1`: Railway terminates TLS at its edge and forwards `X-Real-IP` with the client IP (see [docs/seguridad-ddos.md](docs/seguridad-ddos.md)).
   - `VIE_GITHUB_REPO=mapacho314/VIE` and, if you want to publish support reports, `VIE_GITHUB_TOKEN` with `issues:write` and `contents:write`; without a token reports stay pending.
   - `VIE_FEEDBACK_DIR=data/feedback`. Without a volume the disk is ephemeral: to keep attachments across redeploys, mount a volume in **Settings → Volumes** and point `VIE_FEEDBACK_DIR` inside it.
   - If you use developer mode, the video and its JSON are saved in the local folder chosen in the browser; the server does not need a volume or space for captures.
   - Optional: `VIE_MERCADOPAGO_ACCESS_TOKEN_PROD`, `VIE_MERCADOPAGO_WEBHOOK_SECRET_PROD`, and the legacy `VIE_SMTP_*`, `VIE_WHATSAPP_*` variables if you come from environment-based configuration.
   - Do not set `RAILWAY_PUBLIC_DOMAIN`, `RAILWAY_GIT_COMMIT_SHA`, or `PORT`: Railway injects them. The app uses `RAILWAY_GIT_COMMIT_SHA` in `/health` and in reports.
4. In **Settings → Deploy → Healthcheck Path**, set `/health`. The endpoint checks the app, database, and commit, and does not consume the rate limit.
5. Click **Deploy**. The first build installs the dependencies pinned in `uv.lock`. HTTPS is included, so the guard's camera works. If the deploy fails, check the build logs; if the app starts but `/health` returns 503, check `VIE_DATABASE_URL` and that the Postgres service is running.

> **Variables and blueprint.** The repo does not include a Railway blueprint: build and start live in `railpack.json`, and variables and secrets are defined in the service panel. `railpack.json` installs `git` in the runtime so the support assistant can clone the wiki.

### Step 3 — Create the superadministrator

Copy `DATABASE_PUBLIC_URL` from the Postgres service (or open a tunnel with `railway connect postgres --tunnel-only` using the Railway CLI) and run from your PC:

```powershell
$env:VIE_DATABASE_URL = "<DATABASE_PUBLIC_URL from Railway>"
$env:VIE_SEED_CLAVE = "una-clave-segura"
.venv\Scripts\python seed_platform.py --usuario jefe --nombres "María" --apellidos "Pérez"
```

Without `VIE_SEED_CLAVE`, the script asks for the password on the console. `--clave` still exists for automation, but leaves the password in the shell history and process list.

Sign in with code `plataforma` and create the organization, community, and its first administrator by invitation from `/plataforma`. That administrator then signs in with the community code.

> The seed migrates the schema (columns and indexes). Stop the service before running it against a database in use.

### Migrate data from Neon

If you already have data on Neon, export it before switching traffic to the new service:

1. Take a logical dump with `pg_dump` from your PC: `pg_dump "<Neon connection string>" --format=custom --no-owner --file=vie-neon.dump`.
2. Create an empty database on Railway and restore: `pg_restore --no-owner --dbname="<Railway DATABASE_PUBLIC_URL>" vie-neon.dump`.
3. Stop the web service during the final copy so no writes are lost, then point Railway to Postgres with `VIE_DATABASE_URL`. If you use Mercado Pago webhooks, update the public URL in its panel.

> Restoring over a database in use is a destructive operation: it requires prior approval from the human maintainer per operation (`AGENTS.md`). The backup procedure and verification are in [docs/runbook-respaldos.md](docs/runbook-respaldos.md).

## Import users from CSV

Administration → "Import users from CSV". There is an example file ready to copy in the app itself: `/static/ejemplo_usuarios.csv`.

### Format

The first row must be exactly the header, in this order:

| Column | Required | Rules |
|---|---|---|
| `nombres` | Yes | First names |
| `apellidos` | Yes | Last names |
| `usuario` | Yes | snake_case: lowercase letters and digits, words separated by one underscore (`laura_restrepo`); 3 to 50; must not repeat within the community |
| `clave` | Yes | Minimum 8 characters. The user can change it later in "Mi clave" |
| `rol` | Yes | `residente`, `guarda`, `piscina`, or `admin` |
| `torre` | Residents only | Alphanumeric tower value such as `B`, `A1`, or `PH` (empty for guard, pool, and admin). If the building disables towers, the column must exist but its value is ignored |
| `apartamento` | Residents only | Alphanumeric apartment value such as `502`, `A1`, or `101-A` (empty for guard, pool, and admin) |
| `celular` | No | WhatsApp for package notices: 7 to 15 digits; the country profile decides the prefix and rules (Colombia: 10-digit numbers starting with 3 receive `57`; Mexico: 10-digit national numbers receive `52`; United States and Canada: 10-digit national numbers receive `1`, sharing `+1`; Brazil: 11-digit national numbers receive `55`) |
| `email` | No | Email for package notices. Only if `celular` comes before it. Stored in lowercase |

Example with 8 columns, no email:

```csv
nombres,apellidos,usuario,clave,rol,torre,apartamento
Camila,Rojas,camilar,clave123,residente,3,301
Pedro,Gómez,pgomez,clave456,guarda,,
Laura,Restrepo,lrestrepo,clave789,residente,5,1204
Sofía,Marín,smarin,clave321,piscina,,
```

With email, the file adds `celular` and `email` after `apartamento`:

```csv
nombres,apellidos,usuario,clave,rol,torre,apartamento,celular,email
Camila,Rojas,camilar,clave123,residente,3,301,300 123 4567,persona@correo.com
Pedro,Gómez,pgomez,clave456,guarda,,,,
```

### Rules and tips

- Spaces around values are tolerated, but it is cleaner not to add them.
- The username is **snake_case**: lowercase letters and digits, words separated by a single underscore. Uppercase letters become lowercase; hyphens, dots, spaces, or consecutive underscores are rejected with the line number.
- UTF-8 encoding. From Excel: "Save as → **CSV UTF-8 (comma delimited)**". Note: in Spanish Excel, do NOT use "CSV (semicolon delimited)" — the importer expects commas (it also accepts classic Windows CSV, cp1252 encoding).
- Empty lines are ignored. `celular` and `email` are optional; if you use `email`, the `celular` column must come before it. Do not add more columns or change the order.
- An invalid email rejects only that row; the rest of the file imports normally.
- The CSV creates active accounts with the specified password. For new accounts one at a time, use **Create account** in `/admin/cuentas`: they stay pending until they accept their invitation.
- A resident requires apartment; if the building uses towers, also tower. Guard, pool, and admin leave both empty. If the building disabled towers, the `torre` column must exist but may be empty (its value is ignored).
- If a row fails (duplicate username, invalid role, short password, invalid email...), the rest still imports and errors are listed at the end with their line number.

Done: sign in at `https://vie-XXXX.up.railway.app` with the community code and the invited administrator (or create residents and guards by CSV), and configure message integrations in `/plataforma` whenever you want automatic sends.

### Free service wake-up

Railway suspends the free service after 5–10 minutes without outbound traffic and wakes it on the next request; the first startup may take a while. On startup, the app opens the HTTP port without waiting for migrations: database preparation runs in the background, `/health`, `/i18n`, and `/static` respond immediately, and other routes wait until the schema is ready (or return 503 with `Retry-After` if the wait exceeds 75 seconds). The Postgres connection has a 10-second timeout, each startup attempt is cut off at 60 seconds, and connection errors are retried every 5 seconds up to 12 attempts, so a suspended Railway Postgres does not leave startup hanging without opening the port. If attempts are exhausted, routes return 503 immediately and the log records `arranque_db_fallo`.

If the service does not respond or returns `503`, check the deploy and app logs in Railway and that the Postgres service is running. The Free plan includes USD 5 of monthly usage; if it runs out, services stop until the next cycle. This app behavior does not avoid free-plan suspension.

## Import packages from CSV during an outage

If the app is unavailable, the gate records receptions on the CSV template
[`docs/plantilla-paquetes-contingencia.csv`](docs/plantilla-paquetes-contingencia.csv)
(downloadable at `/admin/paquetes/csv` with **Download CSV template**). When the service
returns, administration goes to `/admin/paquetes/csv`, uploads the file, reviews the
row-by-row preview, and confirms the import. The full guide for the gate and
administration is in
[`docs/contingencia-paquetes-csv-en.md`](docs/contingencia-paquetes-csv-en.md) and its
Spanish version in
[`docs/contingencia-paquetes-csv.md`](docs/contingencia-paquetes-csv.md).

- **Format:** UTF-8 comma-separated CSV, at most 1 MB and 1000 data rows. The header is
  `fecha_hora,destinatario,usuario,nombres,apellidos,torre,apartamento,descripcion,guia,recibido_por,estado,celular,marca_unica`.
  Date and time are written in the building's effective time zone (`YYYY-MM-DD HH:MM`).
  If the community does not use towers, `torre` may be empty or omitted; configured tower
  and apartment labels and alphanumeric values such as `A1`, `PH`, or `101-A` are accepted.
- **Residents and third parties:** a resident is identified by `usuario` or by an exact
  match of first names, last names, and location; if missing or ambiguous, the row is
  rejected. Third parties are created with `tercero=True` and the available data.
- **Status:** only receptions are imported (`estado` empty or `en_porteria`). Rows with
  `entregado`, `devuelto`, or `cancelado` are rejected with a clear reason: delivery or
  cancellation is completed at the gate through the normal flow. Imported packages remain
  `en_porteria`, appear in history, and are delivered like any other package.
- **Idempotency:** uploading the same file again does not duplicate packages. Each row is
  recognized by `marca_unica` or by a deterministic hash of its content, and a tracking
  number of a package still at the gate also prevents duplication; a tracking number from
  a delivered, cancelled, or historical package may be reused.
- **No notices:** packages imported from a contingency do not trigger immediate notices or
  automatic reminders to the resident.
- **Audit:** each confirmed import is recorded in the edit log with the user, date, how
  many rows were created, duplicated, or rejected, and the file reference; row content is
  not stored.
- **Permissions:** only the community's `admin` role can preview and import, and data
  stays isolated by `conjunto_id`.

## Security

- Passwords with bcrypt (minimum 8), signed sessions with expiration, authorization by community, role, and owner.
- Mandatory TOTP 2FA for administration and platform ([guide](docs/2fa-admin-en.md)); QR codes signed with HMAC (separate salt) and single-use.
- One session per account: completing sign-in on another device closes earlier sessions ([guide](docs/sesion-unica-en.md)); the displaced device gets a notice at `/login`, and its JSON actions respond `401` with their own message.
- Global per-IP limit (configurable token bucket, `429` with `Retry-After`), per-route limits for login, 2FA, invitations, scans, password changes, and integrations, and a maximum request size (`413`) with bounded memory or an optional Redis backend (`VIE_REDIS_URL`, `fail_closed` by default on critical routes). The client IP is resolved with a proxy policy for Railway (`X-Real-IP` and uvicorn without proxy headers); see [docs/seguridad-ddos.md](docs/seguridad-ddos.md).
- Read-only monitoring of PostgreSQL `INT4` sequences (`/api/plataforma/secuencias` and periodic maintenance) with an opt-in `BIGINT` migration script and runbook; see [docs/runbook-bigint.md](docs/runbook-bigint.md).
- Optional S3/Cloudflare R2/MinIO object storage (`VIE_STORAGE_BACKEND=s3`) using AWS SigV4 over `httpx`, with pre-upload PII encryption guards, dual-read fallback, transactional delete queue (`storage_delete_queue`), and `ETag`/`304` logo caching; see [docs/almacenamiento-objetos.md](docs/almacenamiento-objetos.md).
- Security headers (CSP, HSTS...), validated photos without EXIF.
- Single-use invitations with HMAC token and 72-hour expiration; active links created before this change are still verified until regenerated.
- PII encrypted at rest and keyed HMAC for exact searches, with idempotent migration, key rotation, and log redaction ([policy](docs/pii-en.md)).
- JSON logs, `/health`, 12-month retention for visits and packages, 30 days for package photos, and 12 months for encrypted document support photos, CI with pytest, Bun (lint, check, test, and format), and pip-audit, plus verified backups.

**Static analysis.** CodeQL reviews `main` with [Code Scanning](https://github.com/mapacho314/VIE/security/code-scanning). After each merge, open alerts are reviewed: they are fixed or dismissed with the technical justification recorded in the alert. `codeql[...]` comments in code do not silence analysis.

Full audit and SOC 2 / Law 1581 mapping in [auditoria_seguridad.md](auditoria_seguridad.md). How to report a vulnerability: [SECURITY.md](SECURITY.md).

## Tests and CI

```powershell
.venv\Scripts\python -m pytest
bun install
bun run hooks:install
bun test
bun lint
bun check
bun fmt --check
```

`bun run hooks:install` configures `core.hooksPath=.githooks` locally in the clone. From
then on, `.githooks/pre-commit` runs `bun install --frozen-lockfile --ignore-scripts` and
`bun run precommit` (`bun fmt --check`, `bun lint`, `bun check`, and `bun test`) on every
commit, the same checks as the `js` job; it does not run `pytest` so the full suite does
not block the commit, and that suite still runs in CI. If `bun fmt --check` fails, run
`bun fmt`, stage the changes, and retry the commit. The hook can be skipped with
`git commit --no-verify`; CI remains the final gate.

Every push and every PR runs the full `pytest` suite against SQLite and PostgreSQL, the JavaScript/TypeScript checks with Bun (`js`: `bun fmt --check`, `bun lint`, `bun check`, `bun test`), and `pip-audit` in [`.github/workflows/ci.yml`](.github/workflows/ci.yml). Required checks are `tests` and `pip-audit`: a dependency update that breaks PostgreSQL or introduces a known vulnerability does not merge. `pip-audit` runs after `tests` and `js` (`needs: [tests, js]`) and, if it finished more than 10 minutes ago or `main` received new commits, CI is re-run on the PR SHA before merging; GitHub does not offer a merge queue for personal-account repositories. Actions are pinned by SHA and Dependabot enables auto-merge on its PRs; its workflow auto-approves them unless a person requested changes, and merge waits for those checks.

While Pillow 13.0.0 has no published patched release for `CVE-2026-137940`, `pip-audit` ignores that ID with a justified exception in `ci.yml`, documented in [`SECURITY.md`](SECURITY.md); issue #293 tracks its removal.

The workflow enabling that auto-merge, [`.github/workflows/dependabot-auto-merge.yml`](.github/workflows/dependabot-auto-merge.yml), uses `pull_request_target` because it needs the base repo's write token and does not execute PR code. Since December 2, 2026, GitHub blocks that event by default on public repositories; the repo allows it only for that file with an Actions policy (`Permitir pull_request_target en dependabot-auto-merge`) that does not live in Git. If it is missing, each run ends in `startup_failure`, with 0 jobs and no logs. To recreate it, and to see why `pull_request` and `workflow_run` were discarded, see [`docs/dependabot-auto-merge.md`](docs/dependabot-auto-merge.md).

[OpenCodeReview](https://open-codereview.ai/) also reviews the diff of a PR and publishes findings as comments (`.github/workflows/ocr-review.yml`). The review is invoked with an explicit comment: opening or updating a PR does not trigger it by itself, because each run consumes model budget. Only a repository maintainer with `admin`, `maintain`, or `write` permission —or an agent or orchestrator authorized by them that comments with their account— invokes it by writing `/open-code-review` or `@open-code-review` on the PR. The maintainer preauthorizes their agents to do so after every PR opening, update, or push, without intervening in each round; the flow is automatic for their agents. The guardrail is that only a maintainer account can invoke it: the workflow checks permission with the GitHub API and ignores bots, comments outside a PR, and authors without maintainer permission. To enable it, configure in GitHub → *Settings → Secrets and variables → Actions*:

| Type | Name | Value |
|---|---|---|
| Secret | `OCR_LLM_URL` | Model endpoint (for example, `https://api.openai.com/v1/chat/completions`) |
| Secret | `OCR_LLM_AUTH_TOKEN` | Provider token |
| Variable | `OCR_LLM_MODEL` | Model name |
| Variable | `OCR_LLM_USE_ANTHROPIC` | `true` for Claude; `false` or empty for OpenAI-compatible |

Without those credentials the OCR job is skipped with a warning and CI stays green. OpenCodeReview reviews the diff with a model; it does not run the app or replace tests. Details on triggering, permission verification, and the cost-control reason are in [`docs/revision-opencode-review.md`](docs/revision-opencode-review.md).

If you use **OpenCode Go**, the endpoint is `https://opencode.ai/inference/go/openai/v1/chat/completions`, the model is `deepseek-v4.1-flash`, and `OCR_LLM_USE_ANTHROPIC=false`. Create a **service account key** in OpenCode Console for CI. The workflow already sends the `x-opencode-session` header that Go requires.

## Contributing

Anyone can open an issue or a PR; prior authorization is not needed. People without write permission work from a fork.

The project follows these rules:

- **Issue and PR**: every change starts from an issue. The PR links it with `Closes #N` and follows the [template](.github/PULL_REQUEST_TEMPLATE.md). Never push directly to `main`.
- **Documentation in the same PR**: `README.md`, `docs/`, `.env.example`, and `/acerca` are updated when the change affects them. If they do not apply, the PR says so with the reason.
- **Quality**: before asking for review, CI must pass and OpenCodeReview must have no pending findings (the maintainer's authorized agent invokes it with `/open-code-review` on the PR). After each merge, [Code Scanning](#security) alerts are reviewed and fixed or dismissed with justification.
- **Frontend**: Jinja2 and vanilla JavaScript, no bundler or framework, with the Zen of Python as a style guide.
- **Merge**: only the maintainer (`@mapacho314`) approves or merges PRs. If the maintainer requests auto-merge, that request counts as approval; the agent completes the merge once checks, Code Scanning, and OpenCodeReview are green.

The complete rules — documentation, PR stacks, assembly mode with functional profiles, and frontend — are in [AGENTS.md](AGENTS.md); the assembly protocol, templates, and evaluation plan are in [docs/modo-asamblea-en.md](docs/modo-asamblea-en.md) ([Español](docs/modo-asamblea.md)). Security issues do not go to a public issue: use [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE) — use it, adapt it, and improve it. Made with heart, for those who guard the door.
