**Idioma / Language:** [Español](Home) | English | [Português](Home-pt) | [Français](Home-fr)

# VIE — user documentation

**App examples:** every described feature includes real app screenshots in this language; the support assistant can return them in its answers.

VIE is an app for residential community gates: visits with QR passes, packages with photos and claims, pool access, accounts, and support. This wiki explains how to use and operate the app, organized by role and by module.

To install, develop, deploy, back up, or audit security, see the [repository README](https://github.com/mapacho314/VIE/blob/main/README.en.md) and the [`docs/`](https://github.com/mapacho314/VIE/tree/main/docs) folder. The boundary between this wiki and technical documentation is described in [what is published here](#what-is-published-here).

![Floating app menu with the role sections, Support assistant and About.](home-menu-en.webp)

*App example: Floating app menu with the role sections, Support assistant and About.*

## By role

| Role | What it does | Page |
|---|---|---|
| **Guard** | Records visit entries and exits, delivers packages, and handles disputes at the gate. | [Guard](guarda-en) |
| **Administration and board** | Manages accounts, supervises history, controls edits, reissues passes, and handles support. | [Administration](administracion-en) |
| **Multi-community administration** | Operates several communities in the same organization with a single account (`org_admin`), one 2FA, and a header selector. | [Multi-community](multi-conjunto-en) |
| **Resident** | Creates visit passes, shares the code with the visitor, and confirms or disputes packages. | [Resident](residente-en) |
| **Security company and platform** | Operates multiple communities: organizations, communities, accounts, and messaging settings. | [Security company](empresa-de-seguridad-en) |

![Gate screen /guarda to scan visit passes with a USB reader or camera, choose Entry or Exit and see active visits.](guarda-visitas-en.webp)

*App example: Gate screen /guarda to scan visit passes with a USB reader or camera, choose Entry or Exit and see active visits.*

![Admin /admin dashboard with open disputes, daily metrics, assistant access and outage CSV packages card.](admin-inicio-en.webp)

*App example: Admin /admin dashboard with open disputes, daily metrics, assistant access and outage CSV packages card.*

![Resident screen /residente with packages at the gate, the New visit form and My visits.](residente-en.webp)

*App example: Resident screen /residente with packages at the gate, the New visit form and My visits.*

![Superadmin /plataforma panel with organizations, communities and search.](plataforma-en.webp)

*App example: Superadmin /plataforma panel with organizations, communities and search.*

## By module

| Module | What it covers | Page |
|---|---|---|
| **QR visits** | Single-use pass, entry and exit, active visits, editing, and automatic closure. | [Visits](visitas-en) |
| **Packages** | Reception with photo, resident notification, secure QR delivery, disputes, auto-confirmation, and CSV import for packages received during an outage. | [Packages](paquetes-en) |
| **Pool** | Entry and exit for adults, children, and guests, with a mandatory companion. | [Pool](piscina-en) |
| **Accounts and invitations** | Account creation, 72-hour invitations, passwords, 2FA, and role permissions. | [Accounts](cuentas-en) |
| **Subscriptions** | Purchase, 30-day free trial, activation, renewal, grace, and manual payment for the hosted service; the code remains MIT and self-hostable. | [Administration](administracion-en) |
| **Support** | Reports with screenshots or video that are published as GitHub issues. | [Support](soporte-en) |
| **Support assistant** | Usage questions answered only from the wiki, with voice, optional photos, references, a daily limit, a provider key configurable from the platform panel, and a Support draft. | [Support assistant](asistente-de-soporte-en) |
| **Identity documents** | Types by country: Colombia by code or photo; Mexico, the United States, Canada, and Brazil with a manual number and supporting photo (including `PID` in Canada). | [Identity documents](documentos-de-identidad-en) |

![Visit pass ready with QR or barcode, short code, validity and actions to share or resend.](residente-pase-en.webp)

*App example: Visit pass ready with QR or barcode, short code, validity and actions to share or resend.*

![Gate packages screen /guarda/paquetes with the Scan code card and the pending packages list.](guarda-paquetes-en.webp)

*App example: Gate packages screen /guarda/paquetes with the Scan code card and the pending packages list.*

![Pool screen /piscina with the groups currently in the pool, search and the Exit button with their children.](piscina-ahora-en.webp)

*App example: Pool screen /piscina with the groups currently in the pool, search and the Exit button with their children.*

![Accounts screen /admin/cuentas with new account form and CSV user import.](admin-cuentas-en.webp)

*App example: Accounts screen /admin/cuentas with new account form and CSV user import.*

![Public sales page with plans, the 30-day free trial and the personal data notice.](suscribirse-en.webp)

*App example: Public sales page with plans, the 30-day free trial and the personal data notice.*

![Support form /soporte to send an error, suggestion or other report with attachments and consent.](soporte-en.webp)

*App example: Support form /soporte to send an error, suggestion or other report with attachments and consent.*

![Support assistant dialog with an answer, wiki references and an example app image.](asistente-dialogo-en.webp)

*App example: Support assistant dialog with an answer, wiki references and an example app image.*

![Identity document field with document type, number and options to receive it by code, photo or manually typed number.](documento-campo-en.webp)

*App example: Identity document field with document type, number and options to receive it by code, photo or manually typed number.*

## Usage limits and common messages

- `429` with `Retry-After`: the app received too many requests from your connection in a short time, or you exceeded the allowed attempts on a protected route (for example, the 2FA code). Wait the seconds indicated in `Retry-After` and try again; do not keep sending requests.
- `413`: the submission exceeds the maximum allowed size. If it happens when sending a support report, check that attachments do not exceed 25 MB in total.

## Devices and requirements

VIE runs in the browser, with no app to install for residents or visitors.

- **Phone:** up-to-date browser; Android with Chrome, Edge, or Firefox, and iPhone or iPad with Safari. The camera requires HTTPS and browser permission. On Android it can be installed as an app (PWA).
- **Computer:** gate and administration run in the browser (up-to-date Chrome, Edge, Firefox, or Safari).
- **Best performance at the gate:** 1080p webcam and USB or Bluetooth barcode reader in keyboard mode (it sends the code as a keyboard and ends with Enter or Tab). The camera reads QR codes and barcodes; the short code can be typed as a fallback.
- A reader that only uses USB-COM/serial or HID POS cannot be read: it needs keyboard mode or the camera.

![Gate screen /guarda to scan visit passes with a USB reader or camera, choose Entry or Exit and see active visits.](guarda-visitas-en.webp)

*App example: Gate screen /guarda to scan visit passes with a USB reader or camera, choose Entry or Exit and see active visits.*

## Interface language

The header includes a selector with flags (a hybrid flag of Colombia and Mexico for Spanish, United States for English, Brazil for Portuguese, and Canada for French) and the **ES**, **EN**, **PT**, and **FR** codes. The interface is available in neutral Latin American Spanish (LATAM), English (United States), Brazilian Portuguese, and Canadian French. Spanish is neutral Latin American Spanish (LATAM), not from Spain. Choosing an option reloads the screen in that language without changing the route, and the preference is stored in this browser for one year and, when signed in, also on the account for package notices and invitations; Spanish is the default. The selector works with a keyboard and screen reader, and the active language is highlighted.

![Sign-in with the community code, username, password and the language selector in the header.](login-en.webp)

*App example: Sign-in with the community code, username, password and the language selector in the header.*

## What is published here

- **In this wiki:** user and operating flows by role and module, states, requirements, visible messages, high-level operational settings, and business rules.
- **Repository only:** development and architecture, deployment, environment variables, backups and restoration, security and auditing, QA evidence, experiments, and detailed provider configuration (SMTP, Twilio, GitHub token).
- **Update rule:** source pages live in `docs/wiki/` in the repository and are published by a workflow when changes are merged into `main`. Changes are made by PR in the repository; editing a page directly on GitHub is overwritten on the next sync. Details in [wiki-publicacion.md](https://github.com/mapacho314/VIE/blob/main/docs/wiki-publicacion.md).
