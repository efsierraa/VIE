**Idioma / Language:** [Español](empresa-de-seguridad) | English | [Português](empresa-de-seguridad-pt) | [Français](empresa-de-seguridad-fr)

# Security company and platform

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

## What the security company does

- Operates the gate for the communities it manages and creates its organizations and communities from the platform.
- Creates the first administrator of each community by invitation and decides the platform's messaging settings.
- Each community's administration and board supervise their own data; the company does not see or change operational data from the platform.

## Platform

**Platform superadministration** signs in through `/login` with the reserved code `plataforma` and its username. 2FA is also mandatory. From `/plataforma`:

- Creates and renames organizations, creates communities, and creates the first administrator of each community with at least one contact (email or WhatsApp-enabled mobile phone). The account is created pending and the app tries to send the invitation automatically; it also shows the manual link once.
- Chooses the building country when creating or editing it. The initial list enables Colombia (`CO`), Mexico (`MX`), the United States (`US`), Canada (`CA`), and Brazil (`BR`); changing the country does not modify saved visits, packages, accounts, documents, or history. Details in [`docs/paises-en.md`](https://github.com/efsierraa/VIE/blob/main/docs/paises-en.md).
- Configures **Message integrations**: public HTTPS URL, SMTP email, and WhatsApp/Twilio. Credentials are stored encrypted with `VIE_CREDENTIALS_KEY` and are never returned in full; you can test each connection.
- Turns the email and WhatsApp master switches on or off for the whole platform.
- Configures the assistant in the **Assistant settings** card: turns it on or off for the whole platform, saves or removes the provider API key (stored encrypted with `VIE_CREDENTIALS_KEY` and never shown; if no key is saved, `VIE_AGENTE_API_KEY` is used), and sets its global daily request limit (`0` or empty = no limit). The panel shows whether a key is configured and how many requests were made on the UTC day. See [Support assistant](asistente-de-soporte-en).
- Does not see visits, packages, residents, or pool data from the communities.

The first superadministrator is created from the console with `seed_platform.py`. If the phone and backup codes are lost, recovery is also done from the console (`seed_platform.py --reset-2fa`). Deployment steps are in the [README](https://github.com/efsierraa/VIE/blob/main/README.en.md).

## Organization brand

In `/plataforma`, each organization has an **Organization brand** card where platform superadministration sets its base color theme and logo, with a **Preview** before saving. That brand applies to every building in the organization — past, present, and future — unless the building has its own customization; the building's `admin` only edits that building's override in `/admin` and can inherit again. Organization changes are kept in their own audit log and building changes in the edit log. The logo is validated and converted to PNG on the server; static PNG, JPG, or WebP files up to 2 MB and 4 MP are accepted (at most 512 px and 256 KB of output), without SVG, HTML, or animations. `/login` keeps the VIE brand; `/reclamo/<token>` uses the building's brand.

## Isolation and login

- **Login:** community code + username. The username is unique per community; the same username can exist in two communities. The browser remembers the code after you enter it once.
- **Isolation:** visits, packages, pool, accounts, and history are filtered by community. A user from another community receives 404 or 400, never someone else's data.
- **Inactive community:** blocks login and open sessions for its users; data remains intact.
- **Legacy data:** on startup, legacy data is migrated to "Main organization / Main community" with code `principal`. Community codes are unique regardless of case.

## Messages and invitations

Each community administrator decides in `/admin` whether their community uses email and WhatsApp. The platform configures credentials and master switches:

- **Invitations** try email first and, if it is missing or fails, WhatsApp. Both are never sent if the first one succeeded. Without a valid public HTTPS URL, automatic links are not sent and the manual link remains.
- **Package notices** are sent when the package is `en_porteria`, with reminders for residents and a three-day window between actual notices: to residents with accounts through their account contacts (email and, if Twilio WhatsApp is active and a mobile phone exists, WhatsApp) and to unregistered recipients through the optional email provided at registration and, if WhatsApp is active, the package's mobile phone. The notice includes the claim code and instructions; residents always receive their signed QR (and the Code128 of the short code if the community uses a barcode). WhatsApp is the primary channel; if both channels are on and a contact exists, both are tried.
- If the channel is off for the community or master switch, the notice is neither sent nor logged; enabled without credentials or template it stays in **dry** mode in `notification_logs` without opening the network. An SMTP or Twilio error is isolated and does not revert the package.
- In production, WhatsApp requires Meta-approved templates and an approved sender. The free sandbox only delivers to numbers joined to the sandbox.
- Community switches start as follows: email on (if SMTP and the master switch are available) and WhatsApp off.

The operating guide for public URL, SMTP, Twilio, templates, costs, and diagnostics lives only in the repository: [`docs/integraciones.md`](https://github.com/efsierraa/VIE/blob/main/docs/integraciones.md) and [`docs/whatsapp-twilio.md`](https://github.com/efsierraa/VIE/blob/main/docs/whatsapp-twilio.md).

## Subscriptions and landing page

The public landing page is `/` and links to the current sign-in (`/login`) and to sales (`/suscribirse`). It explains that VIE's code is free (MIT), that anyone can copy, fork, adapt, and self-host it for free, and that the hosted-service subscription funds maintenance and continuous development. `/suscripcion` is the community administrator's management page, and `/condiciones` publishes the terms of service.

Each **community** has its own monthly subscription and its own administration account. The **Organization plan** lets an organization with more than one community buy additional communities from `/suscripcion` up to the configurable limit (10 by default). The initial price is 50,000 COP/month per community and each community supports up to 10,000 accounts. Expired paid communities keep their data for 6 months and are then purged automatically if not renewed; existing communities without a registered subscription and those created directly by the platform remain exempt.

The **30-day free trial** is off by default and is enabled in `/plataforma → Suscripciones`. With the trial on and SMTP configured, a new public signup whose canonical email has not used a trial sends a confirmation link valid for 24 hours; confirming it activates the first community and its administration, while additional communities from the Organization plan remain pending payment and inactive. Without SMTP or if sending fails, the signup creates no account, organization, or community. The trial allows up to 25 total accounts and blocks community data exports. On day 30 access stops with no grace and the daily sweep deletes the trial's operational data, accounts, community and organization, requests, and reports with local attachments if there is no approved payment or manual activation before the purge; only an eligibility record with HMAC hashes remains. Paid, grace, exempt, or legacy communities are untouched. Payment approved or manually activated before the purge converts the community and the paid month starts at `max(hoy, fin_en)` if trial days remain. Notices appear in the app (`/suscripcion`, `/admin`, and public status) and are sent by SMTP at the configured warning days and on the last day. The same canonical email cannot start two trials but can start a paid signup. External backups and attachments already published in GitHub issues are not deleted automatically; the scope of that exception is still pending the maintainer's decision.

In **`/plataforma → Subscriptions`**, superadministration:

- configures the monthly price in COP, the account limit, the maximum communities per organization, the grace days, and the support email;
- enables or disables the free trial (`prueba_habilitada`) and configures its length, account quota, and warning days;
- checks the status and active-until date of subscriptions.

Manual payment requests and their activation or discard are in `/plataforma → Manual payments`; the next subsection describes that flow.

Turning the trial switch off prevents new trials; active trials continue their cycle until `fin_en`. Rollback is additive: no tables or data are deleted when it is disabled.

Automatic payment uses Mercado Pago Suscripciones in COP and a signed webhook at `/webhooks/mercadopago`. If Mercado Pago is not configured or fails, the purchase shows `soporte@vie-app.co` and is recorded for manual activation. Mercado Pago credentials are loaded from local `.env` or Railway environment variables; they are never stored in the database or shown in the panel. The technical procedure and tunnel test are in [`docs/suscripciones.md`](https://github.com/efsierraa/VIE/blob/main/docs/suscripciones.md).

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

Technical detail and the API contract are in [`docs/suscripciones.md`](https://github.com/efsierraa/VIE/blob/main/docs/suscripciones.md).

## Staff accounts

The company and community administration create `guarda`, `piscina`, and `admin` accounts by invitation or CSV. See [Accounts](cuentas-en). For 2FA setup and recovery, see [Administration](administracion-en).
