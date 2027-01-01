**Idioma / Language:** [Español](empresa-de-seguridad) | English | [Português](empresa-de-seguridad-pt) | [Français](empresa-de-seguridad-fr)

# Security company and platform

**App examples:** every described feature includes real app screenshots in this language; the support assistant can return them in its answers.

A VIE installation can serve several organizations. The **organization** operates the app: a security company, a real estate company, or a community administration. Each organization has one or more **communities**, and each community is a data boundary.

```mermaid
flowchart TD
  P[Platform superadministration] --> O[Organization]
  O --> C1[Community A]
  O --> C2[Community B]
  C1 --> U1[Accounts: admin, guard, resident, pool]
  C1 --> D1[Visits, packages, pool, and history]
  C2 --> U2[Own accounts]
  C2 --> D2[Own data]
```

"Security company" is not an app role or an entity in the model: it is a type of organization. Guard accounts belong to the community, not to the company.

![Superadmin /plataforma panel with organizations, communities and search.](plataforma-en.webp)

*App example: Superadmin /plataforma panel with organizations, communities and search.*

## What the security company does

- Operates the gate for the communities it manages and creates its organizations and communities from the platform.
- Creates the first administrator of each community by invitation and decides the platform's messaging settings.
- Each community's administration and board supervise their own data; the company does not see or change operational data from the platform.

![Superadmin /plataforma panel with organizations, communities and search.](plataforma-en.webp)

*App example: Superadmin /plataforma panel with organizations, communities and search.*

![Organization in /plataforma with brand, communities, administrators and invitations.](plataforma-organizacion-en.webp)

*App example: Organization in /plataforma with brand, communities, administrators and invitations.*

## Platform

**Platform superadministration** signs in through `/login` with the reserved code `plataforma` and its username. 2FA is also mandatory. From `/plataforma`:

- Browses the paginated organizations directory at the top of `/plataforma` (25 per page, with `Page X of Y` and direct page jump), with search by organization name, building name or code, country, or **exact admin username**, an “Only with pending items” filter, sorting, and quick jump links to global panels. The **Subscriptions**, **Manual payments** (pending requests and histories), and **Developer mode** panels also provide server-side pagination and search where applicable. Selecting an organization or building in CSV subscriptions or assistant exports uses a remote searchable combobox that indicates when more matches exist.
- Opens an organization (`/plataforma/organizaciones/{id}`) to rename it, manage its base brand, create new buildings directly under that organization, view payment links, and manage its buildings, building administrators, and **organization administrators (`org_admin`)** (with its own `org-<slug>-<id>` login code, invitation flow, resend, and enable/disable controls). Buildings include their own search, pagination, and collapsible **Edit building** and **Create administrator** forms. The first administrator of each building and each `org_admin` require at least one contact (email or WhatsApp-enabled mobile phone); the account is created pending, the app tries to send the invitation automatically, and it shows the manual link once.
- Reviews **Scale health** in the collapsible card at `/plataforma#salud-escala`, showing the rate-limiter backend (Redis or local memory) and PostgreSQL `INT4` sequence usage percentages to plan `BIGINT` migrations ahead of time. Details in [`docs/org-admin.md`](https://github.com/mapacho314/VIE/blob/main/docs/org-admin.md) and [`docs/runbook-bigint.md`](https://github.com/mapacho314/VIE/blob/main/docs/runbook-bigint.md).
- Chooses the building country when creating or editing it. The initial list enables Colombia (`CO`), Mexico (`MX`), the United States (`US`), Canada (`CA`), and Brazil (`BR`); changing the country does not modify saved visits, packages, accounts, documents, or history. Details in [`docs/paises-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/paises-en.md).
- Configures **Message integrations**: public HTTPS URL, SMTP email, and WhatsApp/Twilio. Credentials are stored encrypted with `VIE_CREDENTIALS_KEY` and are never returned in full; you can test each connection.
- Turns the email and WhatsApp master switches on or off for the whole platform.
- Configures the assistant in the **Assistant settings** card: turns it on or off for the whole platform, saves or removes the provider API key (stored encrypted with `VIE_CREDENTIALS_KEY` and never shown; if no key is saved, `VIE_AGENTE_API_KEY` is used), and sets its global daily request limit (`0` or empty = no limit). The panel shows whether a key is configured and how many requests were made on the UTC day. See [Support assistant](asistente-de-soporte-en).
- Checks **Web and user statistics** in the card of the same name (`/plataforma#estadisticas-web`): choose a rolling UTC window (last 24 hours, last 7 days, last 30 days, or last 12 months) and see public page views by city, with the top 10 + "Other cities" + separate "No city" row. Only anonymous public pages are counted, without storing IPs, token routes, or personal data; city is estimated from the local `VIE_GEOIP_DB` database or trusted edge headers. The card also shows a **Current status (UTC)** block with active, grace, expired, canceled, pending, and exempt subscriptions; active, ending-soon, and expired trials; and registered, enabled, and inactive users, without names or identifiers; those user metrics are not published on the landing page. The eight subscription and trial blocks with a recorded subscription open the subscriptions table filtered by that effective state (`?suscripcion_estado=...#suscripciones-config`), with the real total and active filter; “Exempt” and user counts are informational. In web traffic, page views leads to the trend and distinct cities and with location to the cities table; average, peak, and change are informational. In the same card it enables or disables (off by default) a public block on the landing page that only shows page views for the last 30 days (UTC) and the number of distinct cities, without city names. Technical detail in [`docs/estadisticas-web.md`](https://github.com/mapacho314/VIE/blob/main/docs/estadisticas-web.md).
- Enables **Developer mode** only on specific accounts: turns the permission on or off from admin rows or by entering a username and building code (without showing contacts), and reviews enabled accounts. The enabled account sees `/developer`, where it chooses the camera in **Camera settings** (same browser preference as `/guarda`, with automatic fallback), captures video, logs, and labels from the experimental AI restorer and, with its authorization, saves the video and its JSON on the local device and sends the capture to `soporte@vie-app.co`; the capture metadata stores the reference and specifications of the camera used, the server does not keep the video, and the capture remains pending confirmation without modifying the curated dataset. The package label can be filled with the USB or Bluetooth barcode reader in keyboard mode and corrected before confirming; the field stays editable and confirmation is not checked automatically. The capture list shows whether ingestion was marked manually in the database; that mark does not store the video in the database or confirm the label. On `/developer`, experimental restoration is forced in memory only and does not modify the shared `vie_restauracion_ia` browser preference. In Chrome and Edge, the folder picker does not allow choosing the full Downloads, Documents, or Desktop folders directly (it warns that they contain system files): create and choose a subfolder such as Downloads/VIE. Technical detail in [`docs/modo-developer.md`](https://github.com/mapacho314/VIE/blob/main/docs/modo-developer.md).
- Does not see visits, packages, residents, or pool data from the communities.

The first superadministrator is created from the console with `seed_platform.py`. If the phone and backup codes are lost, recovery is also done from the console (`seed_platform.py --reset-2fa`). Deployment steps are in the [README](https://github.com/mapacho314/VIE/blob/main/README.en.md).

![Organization in /plataforma with brand, communities, administrators and invitations.](plataforma-organizacion-en.webp)

*App example: Organization in /plataforma with brand, communities, administrators and invitations.*

![Platform integration settings: public URL, SMTP email and WhatsApp/Twilio.](plataforma-integraciones-en.webp)

*App example: Platform integration settings: public URL, SMTP email and WhatsApp/Twilio.*

![Global assistant settings: active switch, encrypted API key and daily limit.](plataforma-asistente-config-en.webp)

*App example: Global assistant settings: active switch, encrypted API key and daily limit.*

![Global assistant usage and costs with spend, remaining, projection, series and budget.](plataforma-asistente-uso-en.webp)

*App example: Global assistant usage and costs with spend, remaining, projection, series and budget.*

![Web and user statistics in /plataforma with current status and measurement window.](plataforma-estadisticas-en.webp)

*App example: Web and user statistics in /plataforma with current status and measurement window.*

![Web traffic for the period with page views, origin cities and evolution chart.](plataforma-trafico-en.webp)

*App example: Web traffic for the period with page views, origin cities and evolution chart.*

![Developer mode in /plataforma to enable accounts and review who holds the permission.](plataforma-developer-en.webp)

*App example: Developer mode in /plataforma to enable accounts and review who holds the permission.*

![Developer screen with camera capture, label reading, video and sending the capture to support.](developer-en.webp)

*App example: Developer screen with camera capture, label reading, video and sending the capture to support.*

## Organization brand

In `/plataforma`, each organization has an **Organization brand** card where platform superadministration sets its base color theme and logo, with a **Preview** before saving. That brand applies to every building in the organization — past, present, and future — unless the building has its own customization; the building's `admin` only edits that building's override in `/admin` and can inherit again. Organization changes are kept in their own audit log and building changes in the edit log. The logo is validated and converted to PNG on the server; static PNG, JPG, or WebP files up to 2 MB and 4 MP are accepted (at most 512 px and 256 KB of output), without SVG, HTML, or animations. `/login` keeps the VIE brand; `/reclamo/<token>` uses the building's brand.

![Organization in /plataforma with brand, communities, administrators and invitations.](plataforma-organizacion-en.webp)

*App example: Organization in /plataforma with brand, communities, administrators and invitations.*

## Isolation and login

- **Login:** community code + username. The username is unique per community; the same username can exist in two communities. The browser remembers the code after you enter it once.
- **Isolation:** visits, packages, pool, accounts, and history are filtered by community. A user from another community receives 404 or 400, never someone else's data.
- **Inactive community:** blocks login and open sessions for its users; data remains intact.
- **Legacy data:** on startup, legacy data is migrated to "Main organization / Main community" with code `principal`. Community codes are unique regardless of case.

![Sign-in with the community code, username, password and the language selector in the header.](login-en.webp)

*App example: Sign-in with the community code, username, password and the language selector in the header.*

![Second factor: the app asks for the 6-digit code from your TOTP app.](login-2fa-en.webp)

*App example: Second factor: the app asks for the 6-digit code from your TOTP app.*

![First administration sign-in: QR code and secret to enable the second factor in a TOTP app.](login-2fa-setup-en.webp)

*App example: First administration sign-in: QR code and secret to enable the second factor in a TOTP app.*

![Single-use backup codes shown only once when the second factor is enabled.](login-2fa-respaldo-en.webp)

*App example: Single-use backup codes shown only once when the second factor is enabled.*

## Messages and invitations

Each community administrator decides in `/admin` whether their community uses email and WhatsApp. The platform configures credentials and master switches:

- **Invitations** try email first and, if it is missing or fails, WhatsApp. Both are never sent if the first one succeeded. Without a valid public HTTPS URL, automatic links are not sent and the manual link remains.
- **Package notices** are sent when the package is `en_porteria`, with reminders for residents and a three-day window between actual notices: to residents with accounts through their account contacts (email and, if Twilio WhatsApp is active and a mobile phone exists, WhatsApp) and to unregistered recipients through the optional email provided at registration and, if WhatsApp is active, the package's mobile phone. The notice includes the claim code and instructions; residents always receive their signed QR (and the Code128 of the short code if the community uses a barcode). WhatsApp is the primary channel; if both channels are on and a contact exists, both are tried.
- If the channel is off for the community or master switch, the notice is neither sent nor logged; enabled without credentials or template it stays in **dry** mode in `notification_logs` without opening the network. An SMTP or Twilio error is isolated and does not revert the package.
- In production, WhatsApp requires Meta-approved templates and an approved sender. The free sandbox only delivers to numbers joined to the sandbox.
- Community switches start as follows: email on (if SMTP and the master switch are available) and WhatsApp off.

The operating guide for public URL, SMTP, Twilio, templates, costs, and diagnostics lives only in the repository: [`docs/integraciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/integraciones.md) and [`docs/whatsapp-twilio.md`](https://github.com/mapacho314/VIE/blob/main/docs/whatsapp-twilio.md).

![Platform integration settings: public URL, SMTP email and WhatsApp/Twilio.](plataforma-integraciones-en.webp)

*App example: Platform integration settings: public URL, SMTP email and WhatsApp/Twilio.*

![Invitation page where the invited person sets a password before signing in for the first time.](invitacion-en.webp)

*App example: Invitation page where the invited person sets a password before signing in for the first time.*

## Subscriptions and landing page

The public landing page is `/` and links to the current sign-in (`/login`) and to sales (`/suscribirse`). It explains that VIE's code is free (MIT), that anyone can copy, fork, adapt, and self-host it for free, and that the hosted-service subscription funds maintenance and continuous development. `/suscripcion` is the community administrator's management page, and `/condiciones` publishes the terms of service. On `/suscribirse`, before filling out the form, a direct personal data notice links to `/condiciones#datos`; the same notice appears when confirming a trial and when approving or managing a subscription with access.

Anonymous public pages `/`, `/suscribirse`, `/acerca`, and `/condiciones`, plus the purchase confirmation `/suscripcion/confirmada`, load Google Tag Manager (`GTM-M8SMKDRH`) to measure visits and Google Ads campaigns. The confirmation shows no account data or token and only responds with the signed cookie from the payment return. The container loads in restricted mode and does not enable measurement or analytics cookies until the visitor accepts the notice; they can decline or change the decision in “Measurement preferences” in the footer. No resident, visitor, account, form, or token data is sent; on the purchase confirmation, and only with measurement accepted, the purchase conversion is sent with the amount paid, the currency, and the internal subscription number. Google receives the IP address, browser, URL, and technical data. The authenticated app and token pages do not load the tag. Details are in `/condiciones#medicion`.

Each **community** has its own monthly subscription and its own code for residents and guards. The **Organization plan** lets an organization subscribe 2 up to the configurable limit (10 by default) from `/suscribirse` —creating a single `org_admin` multi-community account with an `org-...` code, one 2FA, and a quick switcher— or buy additional communities from `/suscripcion`; if it needs more communities, it writes to sales at `mariana.vazquez@vie-app.co` and platform superadministration subscribes it from `/plataforma` with a CSV. The initial price is 50,000 COP/month per community and each community supports up to 10,000 accounts. Expired paid communities keep their data for 6 months and are then purged automatically if not renewed (and `org_admin` accounts are purged once 100% of the organization's communities have been purged); existing communities without a registered subscription and those created directly by the platform remain exempt. New communities from the platform CSV are not exempt: they are born with a pending subscription.

The **30-day free trial** is off by default and is enabled in `/plataforma → Suscripciones`. With the trial on and SMTP configured, a new public signup whose canonical email has not used a trial sends a confirmation link valid for 24 hours; confirming it activates the first community and its administration, while additional communities from the Organization plan remain pending payment and inactive. Without SMTP or if sending fails, the signup creates no account, organization, or community. The trial allows up to 25 total accounts and blocks community data exports. On day 30 access stops with no grace and the daily sweep deletes the trial's operational data, accounts, community and organization, requests, and reports with local attachments if there is no approved payment or manual activation before the purge; only an eligibility record with HMAC hashes remains. Paid, grace, exempt, or legacy communities are untouched. Payment approved or manually activated before the purge converts the community and the paid month starts at `max(hoy, fin_en)` if trial days remain. Notices appear in the app (`/suscripcion`, `/admin`, and public status) and are sent by SMTP at the configured warning days and on the last day. The same canonical email cannot start two trials but can start a paid signup. External backups and attachments already published in GitHub issues are not deleted automatically; the scope of that exception is still pending the maintainer's decision.

In **`/plataforma → Subscriptions`**, superadministration:

- configures the monthly price in COP, the account limit, the maximum communities per organization, the grace days, and the support email;
- enables or disables the free trial (`prueba_habilitada`) and configures its length, account quota, and warning days;
- checks the status and active-until date of subscriptions.

Manual payment requests and their activation or discard are in `/plataforma → Manual payments`; the next subsection describes that flow.

Turning the trial switch off prevents new trials; active trials continue their cycle until `fin_en`. Rollback is additive: no tables or data are deleted when it is disabled.

Automatic payment uses Mercado Pago Suscripciones in COP and a signed webhook at `/webhooks/mercadopago`. If Mercado Pago is not configured or fails, the purchase shows `soporte@vie-app.co` and is recorded for manual activation. Mercado Pago credentials are loaded from local `.env` or Railway environment variables; they are never stored in the database or shown in the panel. The technical procedure and tunnel test are in [`docs/suscripciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/suscripciones.md).

### Buying more communities than the limit

The self-service Organization plan allows purchases up to the current limit (10 by default), which appears with its current value on screen. If an organization needs more communities than that limit, it must write to sales at `mariana.vazquez@vie-app.co`. The notice appears in `/suscribirse` (Organization plan), in `/suscripcion` (Organization plan card and when the limit is reached), in limit errors, in `/condiciones`, on the landing page, in this wiki, and in the READMEs. The contact is a `mailto:` link that does not depend on SMTP or Mercado Pago; the operator can change it with `VIE_VENTAS_EMAIL` (default `mariana.vazquez@vie-app.co`). Platform superadministration handles these cases with the platform CSV; self-service does not change.

**What to explain in support.** If an organization needs more than 10 communities, self-service is not enough: the person must write to sales at `mariana.vazquez@vie-app.co`. Sales or superadministration imports the CSV in `/plataforma → Subscriptions by CSV`, sends each contact their community's payment link, and the person pays with Mercado Pago or requests manual payment; superadministration activates the payment in `/plataforma → Manual payments`. The notice inside the app and the reached limit look like this:

![Organization plan sales notice](suscripciones-mas-10-aviso.png)

![Community limit reached in subscription management](suscripciones-tope-alcanzado.png)

### Manual payments for support

Superadministration signs in at `/login` with code `plataforma` and 2FA. The path is `/plataforma → Manual payments`. The card is always visible and groups **manual payments**, pending **requests**, and their history.

**What the panel shows.** The pending request counter; the requests table with organization, community and code, administration, plan price, date, and note; manual payment history with amount, date, who recorded it, end date, and reference or detail; and handled and discarded requests with status, date, handler, and note.

**How to activate one month.**

1. Open **Activate one month** on the correct request and review organization, community, code, administration, and price.
2. Enter an optional reference (`referencia`, up to 500 characters). If left blank, the request number is used.
3. Review the amount received in COP. It is prefilled with that subscription's price and may differ from the global price because the subscription keeps its historical price. If you change it, the panel warns you and the payment is recorded with the amount entered.
4. Confirm with **Activate for one month**. The manual payment is recorded, one month is added from the current end date or today (during a free trial, from `max(hoy, fin_en)`), pending community and administration are activated, the trial is converted, and the selected request is closed. The list reloads with the new end date.

**How to discard a request.** Open **Discard** on the correct row. **Cancel** changes nothing. Confirming the discard only closes the request: it does not change access, validity, or payments.

**Duplicate reference and common errors.** A reference is used once per payment within the same subscription. If it already exists, the API adds no extra month, returns an error, and leaves the request pending; do not tell the user the payment was applied. Other frequent responses: expired session (sign in again), no permission (the account is not superadministration), request already handled or nonexistent (reload the panel), invalid amount (must be a positive whole amount in COP), reference longer than 500 characters, and different amount (accepted and recorded). A community deactivated by the platform is not reactivated by a manual payment. A pending request does not stop the purge of an expired free trial.

Technical detail and the API contract are in [`docs/suscripciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/suscripciones.md).

![Manual payments in /plataforma with pending requests, activating a month and history.](plataforma-pagos-manuales-en.webp)

*App example: Manual payments in /plataforma with pending requests, activating a month and history.*

### CSV subscriptions from the platform

Platform superadministration subscribes several communities of an **existing organization** from `/plataforma → Subscriptions by CSV` (anchor `#suscripciones-csv`). The card is always visible after **Manual payments** and before the **Subscriptions** settings. The CSV does not create the organization or administrations, does not start a free trial, and does not change the public limit of 10 communities by default, retention, cancellation, or Mercado Pago.

**Superadministration steps.**

1. Sign in to `/plataforma` with a `superadmin` account and 2FA and choose the **existing organization**.
2. Download the template from `GET /plataforma/suscripciones/plantilla.csv`. The exact header is `conjunto,codigo,pais,precio,email_pago`.
3. Fill in one row per community. The file is UTF-8 (BOM tolerated), comma-separated, up to 1 MB and 1000 rows.
4. Upload the file and use **Preview**. Nothing is saved: you see per-row errors and which communities would be created, reported as duplicates, omitted, or converted.
5. Check **Convert exempt communities** (`convertir_exentos`) only if you want to convert an existing community that is currently exempt into a pending subscription. The screen warns that it loses access until payment. Without that checkbox, exempt communities are omitted.
6. Confirm the import. If any row has an error, nothing is created or changed. Reimporting the same CSV is safe: existing communities with a subscription are reported as duplicates without changing data or rotating tokens.
7. Review the preview or result paginated at 25 rows per page (with quick filters for all, with errors, or ready) and copy or download the complete `conjunto → enlace` table. Each organization's **Payment links** button opens a dialog with search, status filter, server-side pagination (25 per page), and a streaming download of the full CSV.
8. If a community has no administration yet, invite it later with the current `/plataforma` flow; the CSV does not create users. Send each contact the public link for their community.

![Subscription CSV preview](suscripciones-csv-vista-previa.png)

![Result with payment links](suscripciones-csv-resultado.png)

![Organization payment links dialog](suscripciones-csv-enlaces.png)

**Template columns.**

| Column | Required | What it must contain |
|---|---|---|
| `conjunto` | yes | Community name, 2 to 120 characters; unique in the organization and in the CSV. |
| `codigo` | yes | Community access code under VIE's code rule; unique globally and in the CSV. |
| `pais` | no | Community country; if missing, `CO`. |
| `precio` | no | Monthly price in COP, positive integer; if missing, the current global price. |
| `email_pago` | no | Payer email; if missing, the email of an organization administration. If no administration has an email, the row is an error. |

**What each result means.**

- **New community:** born active with a pending `Suscripcion`, historical price, `payer_email`, and its own payment link. Access stays blocked until payment or manual activation; it is not an exempt community and has no free trial.
- **Duplicate community:** an existing community that already has a `Suscripcion`. It is reported as a duplicate, not modified, and its token is not rotated.
- **Omitted exempt community:** an existing community without a `Suscripcion` (usually active). It is omitted by default and does not lose access.
- **Explicit conversion:** with `convertir_exentos`, that exempt community becomes a pending subscription and **loses access until payment or activation**. The warning appears in the preview.
- **Row with an error:** blocks the whole import until the file is fixed.

**Links, payment, and activation.**

Each imported community gets its own public link `/suscripcion/estado/<checkout_token>`; the page shows status, validity, and price and shows no personal data without a session. The contact opens the link and pays with Mercado Pago or requests manual payment; if the community has no administration yet, the link allows requesting manual payment. Platform superadministration activates the payment in `/plataforma → Manual payments`: it records the manual payment, extends one month, and activates the community and its administration if they were pending. A pending request does not stop the purge of an expired free trial.

**Common errors.**

- File over 1 MB or over 1000 rows, header different from `conjunto,codigo,pais,precio,email_pago`, encoding other than UTF-8, or rows without commas.
- Community name repeated in the organization or in the CSV, code repeated globally or in the CSV, invalid code format, or price that is not a positive integer in COP.
- `email_pago` empty and an organization with no administration email.
- The import exceeds the hard cap of 1000 communities for the organization.
- Expired session or account without superadministration permission: sign in again with the right account; the operation is not applied.
- After an error, fix the file and go back to the preview; the import creates nothing until every row is valid.

The operation is audited in `EditLog` and available only to superadministration. Removing the card or endpoints does not affect subscriptions already created; cleaning an imported batch is a manual, destructive operation that requires prior approval. Technical detail is in [`docs/suscripciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/suscripciones.md).

![CSV subscriptions from /plataforma: organization, file, preview and payment links.](plataforma-suscripciones-csv-en.webp)

*App example: CSV subscriptions from /plataforma: organization, file, preview and payment links.*

![Public sales page with plans, the 30-day free trial and the personal data notice.](suscribirse-en.webp)

*App example: Public sales page with plans, the 30-day free trial and the personal data notice.*

![Community subscription management: status, term, payments and the Organization plan.](suscripcion-en.webp)

*App example: Community subscription management: status, term, payments and the Organization plan.*

![Manual payments in /plataforma with pending requests, activating a month and history.](plataforma-pagos-manuales-en.webp)

*App example: Manual payments in /plataforma with pending requests, activating a month and history.*

## Staff accounts

The company and community administration create `guarda`, `piscina`, and `admin` accounts by invitation or CSV. See [Accounts](cuentas-en). For 2FA setup and recovery, see [Administration](administracion-en).

![Accounts screen /admin/cuentas with new account form and CSV user import.](admin-cuentas-en.webp)

*App example: Accounts screen /admin/cuentas with new account form and CSV user import.*
