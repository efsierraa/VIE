# 2FA for administration and platform — enable and use

[Español](2fa-admin.md) | English | [Português](2fa-admin-pt.md) | [Français](2fa-admin-fr.md)

Administration and platform require a second factor (TOTP, 6 digits every 30 s). Without it, you cannot enter `/admin` or `/plataforma`.

## First time (enable)

1. Enter username and password at `/login`.
2. You will see **Activate your second factor** with a QR code and a secret.
3. Open your app (Google Authenticator, Authy, 1Password, Bitwarden) → add account → scan the QR. If you cannot scan, type the secret by hand.
4. Enter the 6-digit code shown by the app → **Activate and enter**.
5. Save the 8 backup codes that appear. They are shown only once. Each one works once.

Done. You are inside with a normal session (12 h).

## Daily use

1. Enter username and password at `/login`.
2. You will see **Two-step verification**.
3. Enter the current code from your app (or a backup code if you lost the phone).
4. You enter `/admin`.

You have 5 attempts every 5 min. On the 6th you will see `429`. Wait and retry.

## Backup codes

- Format: `XXXX-XXXX`. Each works once.
- They are stored with SHA-256 hash. The server never shows them again.
- Check how many remain: **My profile → Two-step verification**.
- Regenerate: same section → **Regenerate codes**. Old ones are invalidated.
- If you use one to sign in, it is deducted automatically.

## Reconfigure (you changed phones)

1. Go to **My profile → Two-step verification**.
2. Press **Activate / Reconfigure** → scan the new QR → confirm with a code.
3. You receive new backup codes.

## Rules

- Neither administration nor platform can disable 2FA. The API `POST /api/me/2fa/disable` rejects it with `400`.
- Guard and resident: optional, same flow from **My profile**.
- Entering the password on another device does not replace the active session if the account has 2FA: it only issues the pre-session to ask for the code. Completing the second factor (app or backup code) does replace the previous session; see [`docs/sesion-unica-en.md`](sesion-unica-en.md).
- Resetting 2FA (from administration or from the platform console with `--reset-2fa`) closes the account's active session and forces a new sign-in; the person reconfigures the second factor on their next sign-in (administration) or from **My profile** (other roles).
- If the platform regenerates an active admin's invitation, the account becomes pending and loses its 2FA: on next login it must configure it again.
- The secret lives in `users.totp_secret`. It is only created when setup starts. It is activated with `totp_enabled = true` after verifying a code.
- The account is registered in your app as `usuario@código-del-conjunto`. If the platform changes that code, the name shown by the app changes on the next reconfiguration; the secret and already generated codes keep working.
- 2FA pre-session: `vie_pre2fa` cookie, 5 min, HttpOnly, SameSite=Lax. It authorizes nothing. It only takes you to `/login/2fa` or `/login/2fa-setup`.
- Events in the log: `admin_sin_2fa_setup_requerido`, `setup_2fa_ok`, `login_2fa_ok`, `login_2fa_fallido`, `2fa_respaldo_regenerado`.

## If something fails

| Symptom | What to do |
|---|---|
| Code always invalid | Check the phone time (TOTP requires an exact clock). There is a ±30 s tolerance. Try the next code. |
| I lost the phone and have no backups (community administration) | Ask another admin to press **2FA** on your row in **Accounts** and enter the reason. It is recorded in the log (`2fa_reiniciado`) and in edit control (`/admin/historial`). On your next login, repeat activation. API path: `POST /api/users/{id}/2fa/reset {"motivo": "…"}`. |
| I lost the phone and have no backups (platform superadministrator) | There is no other admin to reset you: run `seed_platform.py --reset-2fa --usuario <usuario>` on the server and activate the second factor when signing in. |
| I see `429 Too many attempts; wait a few minutes` | Wait 5 min. There are 5 attempts per window for `/login/2fa`. |
| QR does not load | Use the manual secret. If it persists, check `/static` and CSP. |

## Disable in tests

Tests only: `VIE_ENFORCE_ADMIN_2FA=0`. Applies to administration and platform. In production always `1` (default value).

## Test it

```powershell
.venv\Scripts\python -m pytest tests/test_2fa.py -v
```

Covers: mandatory setup at admin login, blocking without a code, login with a valid TOTP, backup consumption, admin cannot disable, guard can use it optionally.
