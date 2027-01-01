**Idioma / Language:** [Español](multi-conjunto) | English | [Português](multi-conjunto-pt) | [Français](multi-conjunto-fr)

# Multi-community mode

**App examples:** every described feature includes real app screenshots in this language; the support assistant can return them in its answers.

**Multi-community mode** lets an organization operate several communities—called buildings in the selector—with a single administration account, the **organization administrator (`org_admin`)** role, one TOTP second factor, and an active-community selector in the header. It is used when a security company, real-estate agency, or multi-site administration manages more than one community and wants to avoid an `admin` account with its own 2FA for each one. It only operates active communities in its own organization and does not grant access to `/plataforma`.

## How it works

1. Sign in at `/login` with your organization code (`org-<slug>-<id>`), your username, and your password. The code is not a community code: it is the organization code.
2. Set up or enter your single 6-digit TOTP code. The label in your TOTP app is `<username>@<org.code>`.
3. The app opens the active community at `/admin`. From the header you can switch to any other active community in the organization without signing out or entering 2FA again.
4. Every operation applies to the active community and is recorded in that community's edit log.

```mermaid
flowchart LR
  A[Sign in with org-... code] --> B[Single TOTP 2FA]
  B --> C[Active community in the header]
  C --> D[Operate /admin for the active community]
  C --> E[Switch to another active community without signing in again]
```

![Active community selector in the header with the community search.](multi-conjunto-selector-en.webp)

*App example: Active community selector in the header with the community search.*

## What the org_admin account can do

- Operate any **active** community in its own organization at `/admin`, `/admin/cuentas`, `/admin/historial`, `/admin/paquetes/csv`, `/suscripcion`, `/cuenta`, and `/soporte`.
- See the organization name, its `org-...` code with a copy button, the active community, and the contact form at `/cuenta`.
- Switch communities from `/suscripcion` with **Manage this community**, or from the header selector on any screen.
- Keep the local `admin` accounts that already existed in each community. The `org_admin` account does not duplicate `admin` accounts when additional communities are purchased.

**Limits:** the `org_admin` account cannot enter `/plataforma` or the platform APIs; it cannot see or switch to communities in another organization; it cannot operate inactive communities or disable its own mandatory 2FA. `org_admin` accounts do not consume the account quota of each community.

## How to switch communities

The header has a button with the active community name. It opens the **Switch building** dialog, where you can:

- search by community name or code;
- see up to 20 active communities and type to narrow the rest;
- choose the destination community and continue on the same administrative screen.

The switch preserves your session and second factor: you do not need to sign out or re-enter the TOTP code.

## Protection between tabs

If you switch communities in another tab, the app warns you before saving changes from an outdated tab. That tab shows a notice with a reload button and rejects mutations so you do not write to the wrong community. Reload the tab and repeat the action. In `/suscripcion`, the payment, cancellation, manual payment, and community purchase forms apply the same protection.

## Special states

| Situation | What happens |
|---|---|
| The active community's subscription is expired | Opening `/admin` redirects to `/suscripcion`, but the selector remains available to switch to another current community. |
| The active community is deactivated while you work | On the next request, the app moves you to the first remaining active community and shows a notice at the top. |
| The organization has no active communities | Operational screens redirect to `/org/sin-conjuntos` and operational APIs return `403`. You keep access to `/cuenta`, `/soporte`, and your profile data. |
| The account tries to operate a community from another organization | The app returns `404`; the community does not appear in the selector. |

## How to get it

- **Self-service with the Organization plan:** at `/suscribirse`, choose **VIE Organization**, define your `org-...` code, and purchase between 2 and the current limit (10 communities by default). The app creates a single `org_admin` account instead of duplicating local administrations. You can add communities from `/suscripcion` while below the limit; when you reach it, the sales notice shows the contact email.
- **Platform onboarding:** superadministration creates the `org_admin` account at `/plataforma/organizaciones/{id}` and sends a single-use invitation valid for 72 hours. After setting their password, the user signs in with the organization code and sets up 2FA.

## See also

- [Administration](administracion-en): screens and tasks for each community.
- [Security company](empresa-de-seguridad-en): organizations, communities, and subscriptions in `/plataforma`.
- [Accounts](cuentas-en): invitations, passwords, 2FA, and role permissions.
- Technical role details in [`docs/org-admin.md`](https://github.com/mapacho314/VIE/blob/main/docs/org-admin.md).
