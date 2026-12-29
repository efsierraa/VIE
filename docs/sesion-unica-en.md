# One session per account

[Español](sesion-unica.md) | [English](sesion-unica-en.md) | [Português](sesion-unica-pt.md) | [Français](sesion-unica-fr.md)

Each VIE account has only one active session at a time. When the same account completes a sign-in on another device, the previous session stops working on its next request. This document explains the flow for users and support: what the displaced device sees, how it behaves with 2FA, which actions close the session, and how to revert the change.

## What "one session" means

An account is personal: it is not meant to be used at the same time at two workstations. The most recent completed sign-in wins. A sign-in counts as completed when the person enters their password and, if the account has 2FA enabled, also passes the second factor with their app or with a backup code.

When that sign-in completes, the server issues a new session and replaces the previous one. The earlier device does not find out until its next request: a page redirects it to `/login`, and a JSON action responds `401`. In both cases it must sign in again to continue; doing so closes the session that was active on the other device.

```mermaid
sequenceDiagram
  participant A as Device A
  participant S as Server
  participant B as Device B
  A->>S: Completes sign-in (password and 2FA if enabled)
  S-->>A: Active session
  Note over A,B: The account allows only one active session
  B->>S: Completes sign-in (password and 2FA)
  S-->>B: New session; the previous one is replaced
  A->>S: Next request
  S-->>A: Redirects to /login or responds 401
```

## What the displaced device sees

- On `/login`, a persistent notice with `role="alert"` appears: "Your account signed in on another device, so this session was closed. Anything you were typing was not saved. If it wasn't you, change your password."
- The notice stays visible if `/login` is reloaded or if a sign-in attempt fails. It disappears when sign-in succeeds.
- On actions that submit data without reloading the page (for example, saving a form or pressing a table button), the app shows an error explaining that the session was replaced and asks the person to sign in again; it does not present it as an ordinary session expiry.
- Anything the person was typing on that device is not saved. If they are about to switch devices in the middle of a task, they should save first.
- If they do not recognize the sign-in, they should change their password from **My profile** or ask administration to assign one; the change closes every cookie for the account.
- Signing in again lands on the role's home page, not on the screen where they were before.
- The “another device” notice only appears when the session was replaced by a complete sign-in. If the session ended because of signing out, an administrative 2FA reset, deactivation, a password change, or a cookie issued before deployment, the app asks you to sign in again without that notice.

## With 2FA enabled

When the account has 2FA, entering the password on another device does **not** displace the active session: the server only stores a short-lived pre-session to ask for the code.

The previous session is replaced only when the second factor is completed:

- with the 6-digit code from the authenticator app;
- or with a single-use backup code.

Each backup code works once. Consuming the code and creating the new session are saved together: if session creation fails, the code is not burned and can be retried.

## Signing out

- **Sign out** invalidates the session on the server in addition to removing the browser cookie. A cookie copied before sign-out no longer works afterward.
- Signing out from a displaced device does not close the account's active session: it only clears that browser's local cookie.
- The conditional sign-out only clears the session if the cookie matches the session active on the account.
- The **Sign out** link uses `GET /logout`, as before. The `SameSite=Lax` cookie is not sent on third-party requests such as `<img>`, so another site cannot invalidate the server session with a subresource; a top-level navigation from another site can still lead to `/login` and close the session (without exposing data), and the person can sign in again whenever they want.
- If the database does not respond when invalidating the server session, the browser still clears its cookie; the session hash remains until the next sign-in to the account or until the cookie expires (12 h).

## Lost device or password change

- If a device is lost, signing in from another one displaces the lost device's session as soon as the account completes sign-in.
- If someone else is suspected of knowing the password, changing it closes every session and cookie for the account; the person must sign in again with the new password.
- Administration can close an account's session without waiting for the person to use it: when assigning a password, when resetting their 2FA (from administration or the platform console), when deactivating the account, or, on the platform, when returning an active administrator to pending status with a new invitation.

| Action | Active session |
|---|---|
| Changing your own password | Closes |
| Administration assigns a password | Closes |
| Administration or platform console resets 2FA | Closes; the person must sign in again and reconfigure 2FA |
| Deactivating the account | Closes |
| Regenerating an active administrator's invitation (becomes pending) | Closes; also loses 2FA |
| Editing profile, contacts, tower, or apartment | Stays open |
| Changing language, camera, theme, or developer mode | Stays open |
| Enabling or disabling your own 2FA, or regenerating backup codes | Stays open |

## Deployment and rollback

- When this change is deployed, sessions opened before it ask the person to sign in again.
- The new data is the `users.sesion_hash` column (nullable, only the hash of the session identifier). It does not change the 12-hour expiry, 2FA, roles, or community cookies.
- To revert, revert the code change: the nullable column has no effect and there is no data to delete or migration to undo. An emergency rollback stops enforcing one session per account; cookies issued before deployment could work again for up to 12 hours with the previous code.

## Related documents

- [Accounts and invitations](https://github.com/mapacho314/VIE/wiki/cuentas-en) (wiki)
- [2FA for administration and platform](2fa-admin-en.md)
- [PII policy](pii-en.md)
