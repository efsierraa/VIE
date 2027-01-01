**Idioma / Language:** [Español](cuentas) | English | [Português](cuentas-pt) | [Français](cuentas-fr)

# Accounts and invitations

**App examples:** every described feature includes real app screenshots in this language; the support assistant can return them in its answers.

Accounts belong to one community and have one of these roles: `admin` (administration), `guarda`, `residente`, or `piscina`. Platform superadministration uses a separate access code (`plataforma`) and is not a community account. See [Security company and platform](empresa-de-seguridad-en).

| Role | Where it works | Tower/apt |
|---|---|---|
| `admin` | `/admin`, `/admin/cuentas`, `/admin/historial`, `/admin/soporte`. | Not required. |
| `guarda` | `/guarda` and `/guarda/paquetes`. | Not required. |
| `residente` | `/residente`. | Apartment required; tower if the building uses towers. |
| `piscina` | `/piscina`. | Not required. |

Administration decides in `/admin` → **Building configuration** whether the building uses towers and what the tower and apartment fields are called. Labels change forms, tables, filters, passes, messages, and exports without rewriting historical data. If towers are disabled, the field disappears from creation and editing, residents are saved with apartment only, and historical accounts keep their tower visible. See [`docs/configuracion-conjunto-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto-en.md) (Spanish: [`docs/configuracion-conjunto.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto.md)).

![Sign-in with the community code, username, password and the language selector in the header.](login-en.webp)

*App example: Sign-in with the community code, username, password and the language selector in the header.*

## Creating an account

From `/admin/cuentas` (community administration) or `/plataforma` (first administrator of a community):

1. The account is created **inactive** with first and last names, username, role, and at least one contact: email or WhatsApp-enabled mobile phone.
2. The app tries to send the invitation by **email** and, if it is missing, turned off, or fails, by **WhatsApp**. It never sends both if the first one succeeded.
3. If no channel is configured or it fails, the account is not rolled back: the invitation link is shown once with **Copy link**, **Open WhatsApp**, and **Open email**.
4. The invitee opens `/invitacion/<token>`, sets their password (8 to 72 characters; accents and emojis count as several), becomes active, and signs in at `/login` with the community code.

```mermaid
stateDiagram-v2
  [*] --> pendiente: Account created with invitation
  pendiente --> activa: Invitee sets password
  pendiente --> pendiente: Resend / new invitation (invalidates previous)
  pendiente --> inactiva: Deactivate (revokes link)
  activa --> inactiva: Deactivate
  inactiva --> activa: Activate
```

![Accounts screen /admin/cuentas with new account form and CSV user import.](admin-cuentas-en.webp)

*App example: Accounts screen /admin/cuentas with new account form and CSV user import.*

![Community account list with role, status, invitation and administration actions.](admin-cuentas-lista-en.webp)

*App example: Community account list with role, status, invitation and administration actions.*

![Invitation page where the invited person sets a password before signing in for the first time.](invitacion-en.webp)

*App example: Invitation page where the invited person sets a password before signing in for the first time.*

## Invitations

- An invitation lasts **72 hours**, works only once, and is regenerated from the same account.
- **Resend invitation** or **New invitation** generates a new link and invalidates the previous one.
- While the account is pending invitation, **you cannot assign a password manually or activate it**.
- The account list shows `pendiente de invitación`, `invitación vencida`, or `invitación revocada`.
- The account list paginates 50 per page with the total already shown in the summary, "Page X of Y," and a direct page jump; filters are kept and the view returns to **Accounts** when changing pages.
- Deactivating the account revokes the pending link.
- The invitation is sent only if there is a valid public HTTPS URL; otherwise the manual link remains (in local HTTP it uses the browser origin).
- The invitation is written in the language saved on the invited account; if it has no preference, it uses the active request language of the person sending it and, by default, Spanish. The header selector updates the account preference when signed in.

![Invitation page where the invited person sets a password before signing in for the first time.](invitacion-en.webp)

*App example: Invitation page where the invited person sets a password before signing in for the first time.*

![Accounts screen /admin/cuentas with new account form and CSV user import.](admin-cuentas-en.webp)

*App example: Accounts screen /admin/cuentas with new account form and CSV user import.*

## Password and 2FA

- The password must be between 8 and 72 characters; accents and emojis count as several. It is changed in **My profile** (`/cuenta` → **Change my password**).
- Once the account is active, administration can assign a password from **Accounts**.
- **Mandatory TOTP 2FA** for administration and platform: without a 6-digit code, you cannot enter `/admin` or `/plataforma`. Guards and residents can enable it or skip it.
- Each account that enables 2FA receives 8 single-use backup codes. Administration can reset another account's 2FA in its community with a reason; the platform superadministrator is recovered from the console (`seed_platform.py --reset-2fa`). See [`docs/2fa-admin-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/2fa-admin-en.md).

![Second factor: the app asks for the 6-digit code from your TOTP app.](login-2fa-en.webp)

*App example: Second factor: the app asks for the 6-digit code from your TOTP app.*

![First administration sign-in: QR code and secret to enable the second factor in a TOTP app.](login-2fa-setup-en.webp)

*App example: First administration sign-in: QR code and secret to enable the second factor in a TOTP app.*

![Single-use backup codes shown only once when the second factor is enabled.](login-2fa-respaldo-en.webp)

*App example: Single-use backup codes shown only once when the second factor is enabled.*

![My profile screen with personal data, contacts, community code format, 2FA and password change.](cuenta-en.webp)

*App example: My profile screen with personal data, contacts, community code format, 2FA and password change.*

## One session

- Each account has a single active session: completing sign-in on another device (password and, if 2FA is enabled, also the second factor) closes the previous session. The account is personal; do not share it at two workstations at the same time.
- The displaced device sees a notice at `/login` ("Your account signed in on another device, so this session was closed…") and, if it tries an action, the app shows a replaced-session error. Anything not saved is lost: save before switching devices.
- With 2FA enabled, entering the password alone does not displace the active session; the second factor must be completed (app code or single-use backup code).
- Signing out invalidates the session on the server. If the device is lost, signing in from another one invalidates it; if you suspect someone knows your password, change it from **My profile** to close all cookies for the account.
- Administration also closes an account's session when assigning a password, when resetting its 2FA, when deactivating it, or, on the platform, when regenerating an active administrator's invitation.
- Technical and operational details: [`docs/sesion-unica-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/sesion-unica-en.md).

![Sign-in notice when the account signed in on another device and this session was closed.](sesion-reemplazada-en.webp)

*App example: Sign-in notice when the account signed in on another device and this session was closed.*

## Importing users from CSV

Administration → **Import users from CSV** creates **active** accounts with the `clave` column; this differs from **New account**, which creates accounts pending invitation.

- Required header, in order: `nombres,apellidos,usuario,clave,rol,torre,apartamento`; optionally `celular,email` at the end (if you use `email`, `celular` must come before it).
- `usuario`: snake_case, 3 to 50 characters, unique within the community.
- `clave`: minimum 8 characters.
- `rol`: `residente`, `guarda`, `piscina`, or `admin`.
- `torre` and `apartamento`: for residents, apartment is required and tower is required only if the building uses towers; empty for other roles. With towers disabled, the `torre` column must exist but may be empty and its value is ignored.
- `celular`: 7 to 15 digits; the country profile decides the prefix and rules (Colombia: 10-digit numbers starting with 3 receive `57`; Mexico: 10-digit national numbers receive `52`; United States and Canada: 10-digit national numbers receive `1`; Brazil: 11-digit national numbers receive `55`). The United States and Canada share the `+1` prefix and are not distinguished by their digits. `email` is stored in lowercase.
- If a row fails, the rest are imported anyway and errors are listed at the end with their line number.
- UTF-8 file (or classic Windows CSV); the importer expects commas. There is an example at `/static/ejemplo_usuarios.csv` and the full format in the [README](https://github.com/mapacho314/VIE/blob/main/README.en.md#import-users-from-csv).

![Accounts screen /admin/cuentas with new account form and CSV user import.](admin-cuentas-en.webp)

*App example: Accounts screen /admin/cuentas with new account form and CSV user import.*

## Contacts and profile

Building administration sees the country read-only in `/admin/cuentas`, and each person sees it in **My profile** (`/cuenta`) when their account has a building. Only superadministration changes the country from `/plataforma`. Details in [`docs/paises-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/paises-en.md).

Each person updates their details in **My profile** (`/cuenta`):

- **My mobile phone and email:** optional in the profile. The mobile phone is the WhatsApp number for package notices and the email is the other contact for receiving them; notices to residents go to their account contacts if the channel is active, and the resident's signed QR is sent only to those contacts. Unregistered recipients may receive the notice at the email or mobile phone provided when registering the package, without using the guard's contact. Your account email is not the visitor email: the visitor email is stored per visit, encrypted, and only the owning resident sees and corrects it on active visits (the guard or administration on manual entries under their rules).
- **Format of building codes:** only building administration chooses between **barcode** (default) and **QR**. The choice applies to every visit pass and package claim in the building, regardless of role; other accounts see the current format without a control. Administration changes are recorded in edit control.
- **Two-step verification** and **Change my password**. The action buttons in each section, such as **Reconfigure second factor** and **Regenerate backup codes**, are separated and wrap without touching on mobile and desktop.

Technical details for messaging and invitations: [`docs/integraciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/integraciones.md).

![My profile screen with personal data, contacts, community code format, 2FA and password change.](cuenta-en.webp)

*App example: My profile screen with personal data, contacts, community code format, 2FA and password change.*
