**Idioma / Language:** [Español](administracion) | English | [Português](administracion-pt) | [Français](administracion-fr)

# Administration

**App examples:** every described feature includes real app screenshots in this language; the support assistant can return them in its answers.

The administration account belongs to one community and signs in through `/login` with the community code and its username. If your organization manages several communities, there is also the **organization administrator (`org_admin`)** role: it signs in through `/login` with its organization code (`org-<slug>-<id>`), uses a single TOTP second factor, and switches between active communities in its organization from the header selector without signing out or accessing `/plataforma`. If you switch communities in another tab, the app warns you before saving changes from an outdated tab; if the organization has no active communities, you can still access `/cuenta` and `/soporte`. Technical details in [`docs/org-admin.md`](https://github.com/mapacho314/VIE/blob/main/docs/org-admin.md). The full explanation of multi-community mode is in [Multi-community mode](multi-conjunto-en). TOTP two-factor authentication is mandatory: without a 6-digit code, you cannot enter `/admin`.

![Admin /admin dashboard with open disputes, daily metrics, assistant access and outage CSV packages card.](admin-inicio-en.webp)

*App example: Admin /admin dashboard with open disputes, daily metrics, assistant access and outage CSV packages card.*

## First access and 2FA

1. Enter your username and password.
2. On your first visit, the app shows **Activate your second factor** with a QR code and a manual secret.
3. Add the account in Google Authenticator, Authy, 1Password, Bitwarden, or another TOTP app and enter the 6-digit code.
4. Save the 8 backup codes; they are shown only once and each one works only once.

For daily use, enter the current code (or a backup code). There are 5 attempts every 5 minutes; on the sixth, the app responds `429`. Administration and platform cannot disable 2FA; guards and residents use it optionally. The full guide and recovery are in [`docs/2fa-admin-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/2fa-admin-en.md).

![Sign-in with the community code, username, password and the language selector in the header.](login-en.webp)

*App example: Sign-in with the community code, username, password and the language selector in the header.*

![Second factor: the app asks for the 6-digit code from your TOTP app.](login-2fa-en.webp)

*App example: Second factor: the app asks for the 6-digit code from your TOTP app.*

![First administration sign-in: QR code and secret to enable the second factor in a TOTP app.](login-2fa-setup-en.webp)

*App example: First administration sign-in: QR code and secret to enable the second factor in a TOTP app.*

![Single-use backup codes shown only once when the second factor is enabled.](login-2fa-respaldo-en.webp)

*App example: Single-use backup codes shown only once when the second factor is enabled.*

## Home

`/admin` shows the day's metrics, alerts for **packages without a resident** and **delivered without confirmation**, and the community's channel switches:

- **Email notices and invitations**: on by default when the platform master switch and SMTP are configured. It also enables the automatic visit pass email and manual resends of visit and package passes to the saved contact.
- **WhatsApp reminders (Twilio)**: off by default. Visit passes do not use a Twilio template: **Share by WhatsApp** opens the system share sheet and does not depend on this switch.
- **Building configuration:** defines whether the building uses towers, what the tower and apartment fields are called, and the building's time zone; see the following sections.

The switches are disabled if configuration is missing or the platform global master switch is off. Every change is recorded in the edit log.

![Admin /admin dashboard with open disputes, daily metrics, assistant access and outage CSV packages card.](admin-inicio-en.webp)

*App example: Admin /admin dashboard with open disputes, daily metrics, assistant access and outage CSV packages card.*

## Tower and label configuration

In `/admin` → **Building configuration**, administration decides whether the building uses towers and what the tower and apartment fields are called (for example **Block** and **Department**; up to 40 characters, letters and spaces only). The change applies to forms, tables, filters, passes, alerts, messages, and exports, and is recorded in the edit log. It does not change stored values in historical records. The «Label for tower» and «Label for apartment» fields stack at full width on mobile (up to 560 px) and share two aligned columns from 561 px, with 44 px controls up to 700 px and visible focus.

If the building does not use towers, the field disappears from forms, filters, and validations; a resident is saved with apartment only. Existing records keep their tower and views keep showing it when present. CSV import keeps the `torre` and `apartamento` columns: with towers disabled, `torre` must exist but may be empty. The full guide is in [`docs/configuracion-conjunto-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto-en.md) (Spanish: [`docs/configuracion-conjunto.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto.md)).

![Community settings in /admin: tower use, tower and apartment labels, time zone and channels.](admin-configuracion-en.webp)

*App example: Community settings in /admin: tower use, tower and apartment labels, time zone and channels.*

## Building visual brand

In `/admin` → **Building brand**, building administration customizes the building's color theme and logo. The card shows a **Preview** of the header with the selected theme and logo before saving; the file is validated in the browser and again on the server. Static PNG, JPG, or WebP files up to 2 MB and 4 MP are accepted; the app converts them to PNG at up to 512 px per side and 256 KB, removes metadata, and rejects SVG, HTML, and animations.

Available themes are curated presets (VIE Green, Corporate blue, Teal, and Burgundy) and respect the CSP without inline styles. If the building sets no theme or logo, it inherits its organization's base brand; clearing the logo or choosing the inherit option returns to that base. An `admin` can only change their own building's brand; `guarda`, `residente`, and `piscina` have no access, and platform superadministration edits the Organization base from `/plataforma`. Every change is recorded in the building's edit log. The logo is served versioned with `nosniff`; `/reclamo/<token>` applies the brand of the building resolved by the token. `/login`, the manifest, and PWA icons keep the VIE brand.

![Community brand with color theme, logo, preview and option to inherit the organization brand.](admin-marca-en.webp)

*App example: Community brand with color theme, logo, preview and option to inherit the organization brand.*

## Building time zone

In `/admin` → **Building configuration**, building administration chooses the IANA time zone the building operates in. The **According to the country** option (empty value) inherits the country profile's zone: `America/Bogota` in Colombia, `America/Mexico_City` in Mexico, `America/New_York` in the United States, and `America/Toronto` in Canada. It can also choose another curated zone of its country (for example `America/Cancun` in Mexico, `America/Los_Angeles` in the United States, or `America/Vancouver` in Canada). Each option shows the localized label and the visible IANA identifier; if the record keeps a historical zone outside the list, it appears as a selected custom option. Below the selector, the effective zone and its origin (“according to the country” or “custom”) are shown and update when the option changes.

The effective zone is used for displayed dates and times, “today” on screens, day boundaries in history and metrics, exports, package reminders, and validation, preview, and date formatting in the contingency CSV. Stored timestamps remain in UTC: changing the zone does not modify existing instants, expirations, QR codes, or tokens. The support assistant's daily limit (#212) remains global in UTC and does not reset per building time zone.

The change is saved with the same **Save configuration** button and is recorded in the edit log. Only the building `admin` role can change it; platform superadministration, guards, residents, and pool staff cannot. A zone outside the country catalog is rejected with `400`. Technical details, catalog, and migration are in [`docs/paises-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/paises-en.md).

![Community settings in /admin: tower use, tower and apartment labels, time zone and channels.](admin-configuracion-en.webp)

*App example: Community settings in /admin: tower use, tower and apartment labels, time zone and channels.*

## Accounts

In `/admin/cuentas` you create and manage your community's accounts: `admin`, `guarda`, `residente`, and `piscina`.

- **New account:** created inactive with at least one contact (email or WhatsApp-enabled mobile phone). The app tries to send the invitation by email and, if it cannot, by WhatsApp; it always shows the manual link with **Copy link**, **Open WhatsApp**, and **Open email**.
- **Invitation:** lasts 72 hours, works only once, and is invalidated when resent or when a new one is generated. While it is pending, you cannot assign a password or activate manually. The invitee sets their password (8 to 72 characters; accents and emojis count as several) at `/invitacion/<token>` and then signs in with the community code.
- **Notice and invitation language:** a notice or invitation is written in the language saved on the recipient's account; without a preference it uses the active request language and, by default, Spanish. The header selector saves the preference on the account when signed in.
- **Resend invitation / New invitation:** generates a new link and invalidates the previous one. Deactivating the account revokes the pending link.
- **Import users from CSV:** creates active accounts with the `clave` column; check the format in the [README](https://github.com/mapacho314/VIE/blob/main/README.en.md#import-users-from-csv).
- **Activate, deactivate, assign password, and reset 2FA:** done from the same account list. Resetting 2FA requires a reason and is recorded.

Details in [Accounts](cuentas-en).

![Accounts screen /admin/cuentas with new account form and CSV user import.](admin-cuentas-en.webp)

*App example: Accounts screen /admin/cuentas with new account form and CSV user import.*

![Community account list with role, status, invitation and administration actions.](admin-cuentas-lista-en.webp)

*App example: Community account list with role, status, invitation and administration actions.*

## Packages received during an outage (CSV)

If the app was unavailable, the gate records packages on a CSV template and administration imports them when the service returns:

1. At `/admin/paquetes/csv`, download the template (**Download CSV template**), or use [`docs/plantilla-paquetes-contingencia.csv`](https://github.com/mapacho314/VIE/blob/main/docs/plantilla-paquetes-contingencia.csv). The link is also on the **Packages received during an outage (CSV)** card on `/admin`.
2. When the service returns, upload the CSV, press **Review CSV**, and review the preview: rows to create, duplicates, and rejected rows with a reason per line. Nothing is created until **Confirm import**.
3. Imported packages remain `en_porteria`, appear in history, and are delivered through the normal flow. They do not send automatic notices or reminders.
4. The import is recorded in the **Edit log** with your user, date, created/duplicate/rejected counts, and the file name and hash; it does not store row content.

Limits: 1 MB, 1000 rows, UTF-8 comma-separated. Uploading the same file again does not duplicate packages (unique mark, row hash, or a tracking number of a package still at the gate; a tracking number from a delivered or historical package may be reused). Rows with `entregado`, `devuelto`, or `cancelado` status are rejected: delivery or cancellation is completed at the gate through the normal flow. Full guide in [`docs/contingencia-paquetes-csv-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/contingencia-paquetes-csv-en.md).

![Outage package import screen with template download and CSV upload.](admin-paquetes-csv-en.webp)

*App example: Outage package import screen with template download and CSV upload.*

![CSV preview with rows to create, duplicates and rejected rows before confirming.](admin-paquetes-csv-vista-en.webp)

*App example: CSV preview with rows to create, duplicates and rejected rows before confirming.*

## History and supervision

**Long lists and pagination:** the **History** (Entries, Packages, Pool, and Edit log), **Accounts**, **Disputes**, **Assistant usage and costs**, and **Support reports** lists show the total number of results (on Accounts, Disputes, and Support reports, the screen's own counter, without duplicating it), "Page X of Y," and a direct page jump; changing pages keeps filters and returns to that list's section instead of the top. An out-of-range page number is clamped to the last valid page. On `/admin/historial` and `/guarda/paquetes`, a top index ("Sections on this page") links to the page's visible sections; in History only the sections kept by the filters appear, and the Edit control link jumps directly to that section. The index and the links to the sections of **Assistant usage and costs** use the same white bar with soft green buttons as the Platform sections.

- In `/admin/historial` you can turn one, two, or all three sections —**Entries**, **Packages**, and **Pool**— on with the filter chips; Entries and Packages are on by default, and the selection is kept while filtering, paging, and exporting. You can also filter by date, status, text, or tower (when the building uses towers) and export the visible rows to Excel with **Export to Excel**. A status applies only to its domain (visits or packages): when it hides an active section, a notice explains it and lets you clear it without losing the selection; **Pool** has no status. The visit status filter includes the effective state `vencida` for a `pendiente` visit whose pass has expired; exports keep each record's historical tower when present.
- **Document supporting photo:** in `/admin/historial`, the identification field uses the same camera capture as the gate (preview dialog on desktop, native camera on mobile, and file choice). On desktop the dialog requests the camera chosen in **Camera settings** (the dialog exists in `/guarda`, `/guarda/paquetes`, `/admin/historial` via the floating menu, and `/developer`; on `/soporte` it is an inline button next to the photo controls, and this screen has no floating menu or assistant; `/admin/soporte` has no camera settings; the preference is shared in this browser) and, if it is not available, uses the automatic camera with a warning and keeps the preference; on mobile the native picker does not accept `deviceId`.

- **Reissue passes:** for visits in `pendiente` or `dentro` status and packages in `en_porteria`, the card lets you reissue or show the code (QR or barcode according to the building format), share it by WhatsApp, download it, and resend it by email to the saved contact. Email resending does not accept an address other than the saved one and shows the notice status (`programado`, `desactivado`, `sin_configurar`, `sin_contacto` or, when creating a visit, `limitado`); **programado** is queued in the background, not confirmed delivery.
- **Visitor email:** administration sees it in tables and cards and can resend the pass to the saved email, but does not change the email of a visit created by a resident: only its owner does so. For manual entries, administration editing rules apply. Edit control records "email updated" or "email removed" without storing the address. The guard does not see the address of visits created by residents.
- **Assign packages:** you can assign a package to a resident even after delivery. Packages from unregistered recipients appear as alerts until assigned.
- **Edit control:** shows what changed, who changed it, and when, including gate edits, code format changes, 2FA resets, and dispute resolutions.
- **Edit manual entry and unregistered package:** from history you can correct data with the same identity checks, including the visitor phone and email on manual entries; a visit already exited, cancelled, or `pendiente` and expired cannot be edited.
- **Pass resending and limits:** visit and package resends share in-memory limits of the instance (10 sends every 10 minutes per route and IP, 20 every 10 minutes per account, 120 every 10 minutes per community, 3 sends per hour per visit counting the automatic one, and 3 resends per hour per package, with a 60-second wait). When a resend exceeds the limit it returns `429` with `Retry-After`; quotas are not shared across instances and reset when the process restarts.
- **Document checks in disputes:** administration and gate staff can re-analyze the document against the saved evidence; every attempt is recorded in the append-only history.
- **Pool:** administration sees pool rows with person, type, relationship, destination, entry, exit, and duration, and exports them to Excel.

States and rules for each module are in [Visits](visitas-en), [Packages](paquetes-en), and [Pool](piscina-en).

![Admin history with section index, Entries, Packages, and Pool selector with all three sections active, filters and Excel export.](admin-historial-en.webp)

*App example: Admin history with section index, Entries, Packages, and Pool selector with all three sections active, filters and Excel export.*

![Pass reissued from admin history with code, WhatsApp link, download and email resend.](admin-pase-en.webp)

*App example: Pass reissued from admin history with code, WhatsApp link, download and email resend.*

![Package claim pass reissued from history with code, share and download.](admin-pase-paquete-en.webp)

*App example: Package claim pass reissued from history with code, share and download.*

![Pool section of the history with person, type, link, destination, entry, exit and duration.](admin-historial-piscina-en.webp)

*App example: Pool section of the history with person, type, link, destination, entry, exit and duration.*

![Entries list footer with total results, Page X of Y, and direct page jump.](admin-historial-paginacion-en.webp)

*App example: Entries list footer with total results, Page X of Y, and direct page jump.*

## Dispute center

The **Open disputes** panel on `/admin` shows the total open disputes, how many await the gate and how many await the resident, the three oldest cases, and the entry to `/admin/disputas`. When there are no open disputes it shows the positive state with a link to recently resolved disputes. The floating menu includes **Disputes** with an accessible counter while open cases exist.

On `/admin/disputas`, building administration filters by status (open, gate pending, waiting on resident, and resolved within 7, 30, or 90 days), text (reference, recipient, resident, tracking number, or description), tower, apartment, delivery date, and sort order. Each card shows the reference, destination, recipient, both parties' status, age since delivery (labeled **Delivered…**), delivery method with whether it clears the guard, and available evidence. **Open case** shows the detail with delivery data, the claimant's document and its check, the package photo thumbnail (expandable in the viewer and replaced by the empty or deleted state if the photo fails), change history, and the **Confirm gate side** action.

The dispute remains two-party: administration only confirms the gate side and the resident confirms from their app; once the gate confirmed there is no button to resolve on the resident's behalf. Every confirmation is recorded in edit control. Only the building's `admin` role enters, and cases from another building respond `404`. Full guide in [`docs/centro-disputas-admin-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/centro-disputas-admin-en.md) and captures in [`docs/qa/disputas-admin-281/`](https://github.com/mapacho314/VIE/blob/main/docs/qa/disputas-admin-281/README.md), and for the photo thumbnail in [`docs/qa/disputas-preview-287/`](https://github.com/mapacho314/VIE/blob/main/docs/qa/disputas-preview-287/README.md).

![Dispute center /admin/disputas with filters and open and resolved case cards.](admin-disputas-en.webp)

*App example: Dispute center /admin/disputas with filters and open and resolved case cards.*

![Dispute case detail with delivery data, document evidence, photo, history and gate confirmation.](admin-disputa-caso-en.webp)

*App example: Dispute case detail with delivery data, document evidence, photo, history and gate confirmation.*

## Hosted service subscription

VIE's code is free (MIT) and can be copied, forked, adapted, and self-hosted for free. The official instance at `vie-app.co` is funded by a **paid** monthly subscription **per community**: initial price 50,000 COP/month, up to 10,000 accounts, and 5 grace days after the paid period ends. The **Organization plan** lets an organization subscribe 2 to the configurable limit (10 by default) from `/suscribirse` —with an `org-...` access code, a single `org_admin` account, one 2FA, and a quick switcher to operate all active communities— or buy additional communities from `/suscripcion`; if it needs more communities, it writes to sales at `mariana.vazquez@vie-app.co` and platform superadministration subscribes it from `/plataforma` with a CSV. The subscription pays for the hosted service, maintenance, and continuous development; it does not buy the code.

The **30-day free trial** is off by default and is enabled by superadministration in `/plataforma → Suscripciones`. With the trial on and SMTP configured, a new public signup whose canonical email has not used a trial stores an encrypted request for 24 hours and sends a confirmation link; confirming it activates the first community and its administration account, while additional communities from the Organization plan remain pending payment and inactive. Without SMTP or if sending fails, the signup shows an error and creates no account, organization, or community. The trial allows up to **25 total accounts** in the community and blocks data exports from the community. Expiration notices appear in the app and are sent by SMTP at the configured warning days (5 by default) and on the last day.

Community administration opens **`/suscripcion`** from the menu or the **Subscription** link in the header. There it sees:

- the plan status (including the trial), price, and active-until date;
- during the trial, the days remaining and the expiry notice;
- how many accounts the community uses against the limit;
- the history of approved payments, with provider and reference;
- buttons to pay or retry with Mercado Pago, request manual payment, and cancel automatic renewal;
- the **Organization plan** form (with a numeric quantity field, up to 50 interactive rows at a time) to buy one or more additional communities while the limit is not reached; when reached, it shows the sales notice with a `mailto:` link to `mariana.vazquez@vie-app.co` and the limit appears with its current value. When the organization has more than one community, the list includes search, status filtering, and server-side pagination;
- a personal data notice linking to `/condiciones#datos` when the subscription has access (active, canceled at the end, in grace, or in trial).

Visible states: **payment pending** (the account is not active yet), **free trial**, **trial expired**, **active**, **in grace period**, **expired**, **canceled**, and **canceled until the end of the period**. On the trial, access stops exactly at `fin_en`, with no grace; the daily sweep (at startup and every 24 h) deletes up to ~24 h later the trial's operational data, accounts, community and organization, requests, and reports with local attachments if there is no approved payment or manual activation before the purge; only an eligibility record with HMAC hashes remains. Paid, grace, exempt, or legacy communities are untouched; expired paid communities keep their data for 6 months and are reactivated when payment is confirmed before that date. If payment is approved or manually activated before the purge, the community converts and the paid month starts at `max(hoy, fin_en)` if trial days remain. A rejected payment does not open grace during the trial and a pending manual request does not stop the purge; if a preapproval is pending on day 30 it is canceled before deletion, and if it cannot be canceled the purge is deferred to the next sweep. The app shows notices in `/suscripcion`, `/admin`, and public status; there are no automatic trial emails or email verification in this delivery. If the account has already been deleted, there is no data to reactivate: the person must start a paid signup. The same canonical email can pay, but cannot start a second trial. External backups and attachments already published in GitHub issues are not deleted automatically; the scope of that exception is still pending the maintainer's decision. Canceling stops the next renewal and keeps access until the end of the period already paid, with no automatic refunds.

If Mercado Pago is unavailable or fails, the support email (`soporte@vie-app.co` by default) is shown and manual payment can be requested. Superadministration activates or extends the plan from `/plataforma`, enables or disables the trial and adjusts its length, quota, and warning days, and can disable online payments in `/plataforma → Suscripciones`; manual payment remains available. The public tracking page without a session shows only the status, validity, and manual reference; organization, community, account, and price are shown after signing in as administration. Technical details, variables, and the tunnel test are in [`docs/suscripciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/suscripciones.md).

![Community subscription management: status, term, payments and the Organization plan.](suscripcion-en.webp)

*App example: Community subscription management: status, term, payments and the Organization plan.*

![Public sales page with plans, the 30-day free trial and the personal data notice.](suscribirse-en.webp)

*App example: Public sales page with plans, the 30-day free trial and the personal data notice.*

![Manual payments in /plataforma with pending requests, activating a month and history.](plataforma-pagos-manuales-en.webp)

*App example: Manual payments in /plataforma with pending requests, activating a month and history.*

![CSV subscriptions from /plataforma: organization, file, preview and payment links.](plataforma-suscripciones-csv-en.webp)

*App example: CSV subscriptions from /plataforma: organization, file, preview and payment links.*

## Support and profile

- In `/admin/soporte` you see your community's reports and can retry those left `pendiente` or `error`.
- The floating button includes **Support assistant**, which answers usage questions from the VIE wiki and points to `/soporte` when the question is not covered. The provider key is configured from `/plataforma` or, for your building, from `/admin/asistente`; it is stored encrypted and never shown. See [Support assistant](asistente-de-soporte-en).
- In `/cuenta` (**My profile**) you update your details and contacts, change your password, manage your 2FA, and, only as administration, choose the format of codes generated in the building: **barcode** (default) or **QR**. The choice is stored on the building and applies to all visit passes and claims in the building, including those created, reissued, shared, or downloaded by residents, guards, and administration; other roles see the current format without a control. See [Visits](visitas-en) and [Packages](paquetes-en).

![Screen /admin/soporte with the community reports and the action to retry publishing them.](admin-soporte-en.webp)

*App example: Screen /admin/soporte with the community reports and the action to retry publishing them.*

![Community support assistant usage and cost panel with summary, daily series, users and own key.](admin-asistente-en.webp)

*App example: Community support assistant usage and cost panel with summary, daily series, users and own key.*

![My profile screen with personal data, contacts, community code format, 2FA and password change.](cuenta-en.webp)

*App example: My profile screen with personal data, contacts, community code format, 2FA and password change.*

![Support assistant dialog with an answer, wiki references and an example app image.](asistente-dialogo-en.webp)

*App example: Support assistant dialog with an answer, wiki references and an example app image.*
