[Español](pii.md) · [English](pii-en.md) · [Português](pii-pt.md) · [Français](pii-fr.md)

# PII protection policy (#263)

This policy describes how VIE handles the personal data it stores: which fields are
encrypted, which use a keyed blind index, which are excluded and why, and how the
decision maps to SOC 2 and Colombia's Law 1581. The shared code layer is in
[`app/pii.py`](../app/pii.py); the inventory and controls live in this document.

## Actors and terms

| Term | Meaning in VIE |
|---|---|
| **Data subject** | Person whose data is processed: resident, visitor, delivery worker, guard, administrator, or pool guest. |
| **Controller** | Who decides the processing. In the multi-community model, the security company for the operation it manages; the administration and board for the data they decide. |
| **Processor** | Who processes data on the controller's behalf. VIE is the tool; the provider operating it is a processor, and Railway is the compute and database subprocessor. |
| **Community** | Operational unit and data boundary. Every account, visit, package, pool record, and edit belongs to a `conjunto_id`. |
| **PII** | Personal data that identifies or can be linked to a person: names, surnames, ID number, phone, email, username, destination, free text, photos, and support metadata. |
| **Sensitive data** | Data whose disclosure may affect privacy or cause discrimination. In VIE the main case is the document support photo and, indirectly, the combination of ID number, name, and destination. |
| **Credential** | Authentication or integration secret: password, 2FA backup code, TOTP secret, invitation token, and SMTP/Twilio/API key credentials. |
| **Pseudonym** | Stable identifier that does not reveal the original value by itself: visit or package UUID, short code, tracking number, and contingency keys. |

## Scope

The policy covers business tables in SQLite and PostgreSQL, evidence files,
authorized exports, notifications, audit records, and application logs. It does not
cover the public wiki or repository documentation, which do not contain data
subjects' personal data.

Responsible actors keep the obligations software does not solve: privacy notice,
visitor authorization, data-subject rights channel, processing agreement, and SIC
registration where applicable.

## Encryption format and keys

- **Reversible encryption.** Text fields are stored as `enc:v1:` followed by a
  Fernet token (AES-128-CBC + HMAC-SHA-256). Binary fields (package photo) use the
  same prefix over bytes. A value already starting with `enc:v1:` is not encrypted
  twice; migration detects legacy plaintext and encrypts it in place.
- **Current key.** `VIE_PII_KEY` is the recommended dedicated key. If it is not
  defined, the key is derived from `VIE_SECRET` with domain separation and a warning
  is logged once; existing installations keep working, but the policy recommends the
  dedicated key.
- **Previous key.** `VIE_PII_KEY_PREVIA` decrypts tokens from the previous key
  during rotation and makes HMAC comparisons accept both the current and previous
  hash while migration recalculates them. If the previous key was derived from
  `VIE_SECRET`, put the `VIE_SECRET` value in `VIE_PII_KEY_PREVIA` while rotating;
  if you omit it, the app uses `VIE_SECRET` as an implicit previous key while
  migration re-encrypts. Do not serve new requests until migration completes; then
  remove the previous key.
- **Wrong or missing key.** A token that opens with neither the current nor the
  previous key raises `PiiDescifradoError`; migration aborts startup with an explicit
  message and never returns a wrong value silently. If both `VIE_PII_KEY` and
  `VIE_SECRET` are missing, the app fails explicitly; the local development secret
  is accepted only with `VIE_DEV=1`.
- **Blind HMAC.** Fields matched by equality or duplicate detection have a companion
  `*_hash` column with HMAC-SHA-256 using a separately derived key
  (`vie-pii-hmac-v1`) and a per-field normalized value: username and email in
  lowercase, phone digits only, ID number uppercase without separators, and text
  without accents or repeated spaces. A plain unkeyed hash is never stored. ORM
  comparisons `field == value` and `field.in_(values)` translate to the blind index;
  partial searches run in memory, scoped to the community.
- **Invitation token.** New tokens are stored as `hmac:v1:` + HMAC-SHA-256; active
  links created before #263 keep their legacy SHA-256 and are still verified until
  regenerated.
- **Secrets.** `VIE_PII_KEY`, `VIE_PII_KEY_PREVIA`, and `VIE_SECRET` are never written
  to logs, responses, the repository, or backups leaving the server.

### Rotating `VIE_PII_KEY`

1. Set `VIE_PII_KEY` to the new key and `VIE_PII_KEY_PREVIA` to the previous key.
2. Run `python scripts/rotar_clave_pii.py` with the same `VIE_DATABASE_URL` as the
   app, or start the app: `_migrar_pii()` re-encrypts values that open with the
   previous key and recalculates every blind HMAC with the new key. Values already
   opening with the current key are left unchanged.
3. Verify the app starts, allows login, and shows a record with PII; then remove
   `VIE_PII_KEY_PREVIA`.

The script is idempotent and prints no PII or keys. On normal startups,
`_ensure_schema()` stores an HMAC-SHA-256 watermark of the PII schema and active
key in `schema_migration_state` to skip full table scans once already migrated;
setting `VIE_PII_KEY_PREVIA` or `VIE_FORZAR_MIGRACION_PII=1` always forces a full
pass. Keep a copy of the key outside the database and backups: without it encrypted
data cannot be recovered.

## Field inventory

Classification: **P** personal, **S** sensitive, **C** credential, **Se** pseudonym.
Treatment: **Encrypted** reversible `enc:v1:`, **HMAC** blind index, **Hash** existing
non-reversible hash, **Exception** documented below.

| Table / file | Field | Class | Current storage | Treatment | Search / index |
|---|---|---|---|---|---|
| `users` | `username` | P | Encrypted text | Encrypted + HMAC | Unique per community on `username_hash`; login and search |
| `users` | `nombres`, `apellidos` | P | Encrypted text | Encrypted + HMAC | Partial search in memory; equality by hash |
| `users` | `celular`, `email` | P | Encrypted text | Encrypted + HMAC | Equality by hash; partial search in memory |
| `users` | `tower`, `apartment` | P | Encrypted text | Encrypted | Filter/order in memory within the community |
| `users` | `full_name` | P | Legacy encrypted | Encrypted | Not queried |
| `users` | `totp_secret` | C | Encrypted text | Encrypted | Decrypted only to verify 2FA |
| `users` | `password_hash` | C | bcrypt | Existing hash | Password verification |
| `users` | `totp_backup_hashes` | C | JSON with SHA-256 | Existing hash | Single-use; documented exception |
| `invitations` | `token_hash` | C | `hmac:v1:` + HMAC or legacy SHA-256 | New HMAC / legacy verified | Lookup by candidates; unique |
| `visits` | `visitor_name`, `visitor_nombres`, `visitor_apellidos` | P | Encrypted text | Encrypted + HMAC (`visitor_name`) | Partial search in memory |
| `visits` | `visitor_celular` | P | Encrypted text | Encrypted + HMAC | Equality by hash; partial search in memory |
| `visits` | `visitor_email` | P | Encrypted text | Encrypted + HMAC (`visitor_email_hash`) | Equality by hash; only owning resident, guard on their editable manual entry, and administration; never in logs or edit control |
| `visits` | `id_number` | S | Encrypted text | Encrypted + HMAC | Equality by hash; visible only to authorized roles |
| `visits` | `subject`, `visitor_role_otro` | P | Encrypted text | Encrypted | Partial search in memory (`subject`) |
| `visits` | `tower`, `apartment` | P | Encrypted text | Encrypted | Filter/order in memory |
| `packages` | `description` | P | Encrypted text | Encrypted + HMAC | Partial search in memory; equality by hash |
| `packages` | `nombre_tercero`, `tercero_nombres`, `tercero_apellidos` | P | Encrypted text | Encrypted + HMAC (`nombre_tercero`) | Partial search in memory |
| `packages` | `tercero_celular` | P | Encrypted text | Encrypted + HMAC | Partial search in memory; equality by hash |
| `packages` | `tercero_email` | P | Encrypted text | Encrypted + HMAC (`tercero_email_hash`) | No search currently; HMAC available for equality |
| `packages` | `cedula_tercero` | S | Encrypted text | Encrypted + HMAC | Equality by hash; hidden from residents |
| `packages` | `recibido_por` | P | Encrypted text | Encrypted | Search in memory; no index |
| `packages` | `tower`, `apartment` | P | Encrypted text | Encrypted | Filter/order in memory |
| `packages` | `photo` | S | `enc:v1:` binary | Reversible encryption | Decrypted only for guard/admin; deleted after 30 days |
| `packages` | `clave_contingencia` | Se | HMAC of mark or content | HMAC | Unique index per community |
| `document_evidence_photos` | `image` | S | Legacy Fernet | Existing encryption | Guard/admin only; 12-month retention |
| `suscripciones` | `payer_email`, `ultimo_error` | P | Encrypted text | Encrypted | Platform panel only; no partial search |
| `suscripciones` | `checkout_token` | Se | Random URL-safe token | No PII; public tracking link | Unique; `/suscripcion/estado/<token>` |
| `solicitudes_prueba` | `email`, `organizacion`, `conjunto`, `extras`, `nombres`, `apellidos`, `username` | P | Encrypted text | Encrypted + HMAC (`email_hash`) | `email_hash` unique for eligibility; deleted on confirmation or expiry |
| `solicitudes_prueba` | `token_cifrado` | C | Encrypted text | Encrypted | `token_hash` HMAC; single-use link |
| `solicitudes_prueba` | `password_hash` | C | bcrypt | Existing hash | Used to confirm the account; not reversible |
| `pagos_suscripcion` | `registrado_por`, `detalle` | P | Encrypted text | Encrypted | Visible only to authorized role in history |
| `solicitudes_pago_manual` | `nota`, `atendida_por` | P | Encrypted text | Encrypted | Superadministration only in `/plataforma` |
| `suscripcion_config` | `actualizado_por` | P | Encrypted text | Encrypted | Shown decrypted in the platform panel |
| `prueba_elegibilidad` | `email_hash` and HMAC signals | Se | HMAC hashes only | HMAC | Trial anti-abuse; no reversible PII |
| `pool_access` | `menor_nombre`, `invitado_nombre` | P | Encrypted text | Encrypted + HMAC | Equality by hash; partial unique index for open child |
| `pool_access` | `tower`, `apartment` | P | Encrypted text | Encrypted | Filter/order in memory |
| `notification_logs` | `destinatario`, `error` | P | Encrypted text | Encrypted | No search; `clave_unica` is not PII |
| `edit_logs` | `cambios` | P | Encrypted text | Encrypted | Visible only in administration history |
| `edit_logs` | `entity_uuid` | Se/P | Plain text | Exception | Audit reference; see exceptions |
| `feedback` | `username`, `title`, `description`, `page_url`, `error` | P | Encrypted text | Encrypted | Community admin/superadmin only; publication with consent |
| `feedback_attachments` | `filename` | P | Encrypted text | Encrypted | Random `storage_key` outside the database |
| `feedback` | `user_agent` | P | Plain text | Exception | Technical support metadata; see exceptions |
| `asistente_config` | `api_key_cifrada` | C | Fernet with `VIE_CREDENTIALS_KEY` | Existing encryption | Never exposed |
| `asistente_config` | `actualizado_por` | P | Encrypted text | Encrypted | Shown decrypted in the panel |
| `asistente_config` | `export_token_hash` | C | `hmac:v1:` + HMAC or legacy SHA-256 | New HMAC / legacy verified | Random token; hash only |
| `asistente_precio` | `actualizado_por` | P | Encrypted text | Encrypted | Shown decrypted in the panel |
| `asistente_usuario_politica` | `username`, `actualizado_por` | P | Encrypted text | Encrypted + HMAC (`username`) | Unique on `username_hash`; equality search |
| `asistente_uso_evento` | `username` | P | Encrypted text | Encrypted + HMAC | Aggregated by `username_hash`; never stores question or answer |
| `asistente_auditoria` | `actor`, `entidad`, `detalle` | P | Encrypted text | Encrypted + HMAC (`actor`) | Platform audit; `detalle` may contain username |
| `integration_settings` | `smtp_cifrado`, `twilio_cifrado` | C | Fernet with `VIE_CREDENTIALS_KEY` | Existing encryption | Never exposed |
| `integration_settings` | `actualizado_por` | P | Encrypted text | Encrypted | Shown decrypted in the panel |
| `asistente_uso_diario` | `fecha`, `solicitudes` | — | No identity | Exclusion | Global daily count only |
| `visitas_web_hora` | `hora_utc`, `pais`, `ciudad`, `visitas` | — | No identity; aggregate | Exclusion | Public anonymous pages only; stores no IP, user, route, or query; 13-month retention; city names are never published on the landing page |
| `estadisticas_web_config` | `actualizado_por` | P | Encrypted text | Encrypted | `superadmin` only; `mostrar_en_landing` switch off by default |
| `marca_logos` | `imagen` | — | PNG binary | No PII; `creado_por_id` is cleared when purging users | Logo served with session or claim token; paid retention keeps it; trial purge deletes it by scope |
| `auditoria_marca_organizacion` | `actor_username`, `actor_id` | P | Encrypted text / integer | Encrypted name; anonymized when the Organization is deleted in trial purge | DB only; `detalle` holds themes and hashes; no binaries |
| `developer_captures` | `username`, `email_error` | P | Encrypted text | Encrypted | Capture owner only; `email_error` is a sanitized detail without recipient or secrets |
| `developer_access_audit` | `actor_username`, `target_username` | P | Encrypted text | Encrypted | Platform audit log; deleted in the trial purge of the target community or user |
| `developer_captures` | `logs_json`, `metadata_json` | P/Se | Encrypted text | Encrypted | Capture owner only and `superadmin` for enrollment; bounded logs and metadata without cookies or tokens. `metadata_json` includes the capture camera reference and specifications (browser `device_id`, device label, and track capabilities). The video and its JSON are not stored on the server: they live on the person's local device, in the `soporte@vie-app.co` mailbox and, when the operator ingests the email, in the ignored local staging `ignored/ingesta-correo/<uuid>/<hash-message-id>/` with a provenance manifest; mailbox and staging retention: policy TBD |

### Exports, notifications, and logs

- **Excel/CSV exports.** The server decrypts only while building the export and only
  for the authorized role (`admin` of the community for Excel; `admin` for the
  contingency CSV import). Unauthorized roles receive 403. The exported file contains
  plaintext PII: keep it on the authorized device, do not share it or upload it to
  Git; the controller defines its deletion.
- **Notifications.** Recipient and error detail are stored encrypted in
  `notification_logs`. The message body is built in memory from the authorized
  resident's or visitor's data and is not written to logs. `detalle_error()` removes
  the recipient before persisting an error. In the visit pass email, the visitor address
  (`visits.visitor_email`, encrypted with `PiiVisitanteEmail` and its `visitor_email_hash`)
  is used only to send; it is not included in the subject, body, HTML, logs, SMTP errors,
  or `edit_logs` (which records only "email updated" or "email removed").
- **Logs.** The `vie` logger applies `redactar_pii()` before any handler: it masks
  emails, phones/ID numbers, and labelled values (`usuario=`, `residente=`,
  `invitado=`, `nombre=`, `cambios=`, etc.), replacing them with a short HMAC
  pseudonym to keep correlation without exposing the value. API error messages and
  support responses do not return PII to unauthorized roles. Client IP and peer address
  are pseudonymized in logs as well.
- **Audit.** `edit_logs.cambios` is encrypted; `entity_uuid` keeps the audit reference
  (UUID, community id, or username) so history can link the row to its entity, with
  the exception documented below.

## Search, ordering, and performance

- **Equality and uniqueness.** Resolved with the `*_hash` column: username login,
  username uniqueness per community, exact match on ID/phone/description, pool guest
  duplicate detection, and CSV duplicate detection. The username unique index is now
  `(conjunto_id, username_hash)` and the superadmin partial index uses `username_hash`;
  the open-child partial index uses `menor_nombre_hash`.
- **Partial search.** Screens that used `ILIKE` over names, surnames, description,
  subject, destination, or phone now filter in memory over community rows that already
  match non-encrypted filters (date, status, role, type). Ordering and pagination are
  preserved; responses keep the same shape and limits (for example 10 results for
  residents and third-party packages). Cost grows with community size; for large
  communities consider a keyed prefix index or an encrypted search engine.
- **Ordering.** Lists ordered by `username`, `tower`, or `apartment` now sort in memory
  with the same case and accent normalization as search. Ciphertext is not ordered
  because Fernet is randomized.
- **Exact destination filters.** History, residents, pool, and third-party package
  screens compare decrypted destination in memory when a filter or search is present;
  without a filter they keep the original paginated query.

## Migration and keys

- At startup, `_ensure_schema()` runs `_migrar_pii()` before creating the unique
  indexes that depend on hashes. Migration is idempotent on SQLite and PostgreSQL:
  adds missing `*_hash` columns, encrypts legacy plaintext, re-encrypts previous-key
  tokens, recalculates HMACs, and creates `IF NOT EXISTS` indexes. On PostgreSQL it
  widens encrypted text columns to `TEXT` and `invitations.token_hash` to `VARCHAR(128)`.
- A new database is born with encrypted columns and blind indexes defined in the
  models. An existing database from any previous version is migrated at startup; a
  value already carrying `enc:v1:` is not encrypted again.
- If the key cannot open an existing token, migration fails with an explicit error
  and the app does not start. Recovery is restoring the right key in `VIE_PII_KEY` or
  `VIE_PII_KEY_PREVIA`; data is never silently discarded.
- **Backups.** Database backups inherit column encryption: a dump does not contain
  reversible plaintext PII, but it does contain tokens and HMACs. If a backup leaves
  the server, encrypt it before it leaves (for example with `age` or `gpg`) and keep
  the key separately. See [`docs/runbook-respaldos.md`](runbook-respaldos.md) and
  [`docs/soc2/06-retencion-privacidad.md`](soc2/06-retencion-privacidad.md). Restoring
  requires the same `VIE_PII_KEY` (or the previous one with `VIE_PII_KEY_PREVIA`).

## Retention

The rules in [`docs/soc2/06-retencion-privacidad.md`](soc2/06-retencion-privacidad.md)
stand: package photos 30 days after delivery, terminal visits and expired `pendiente` visits 12 months, terminal packages 12 months,
document support photos 12 months, and `edit_logs`/counts as audit evidence while the
community operates. For a community with an expired or canceled subscription, operational
and PII data (including `edit_logs`) is purged automatically 6 calendar months after
effective access ends; counts and assistant usage/audit are retained. The optional email of an
unregistered recipient (`packages.tercero_email`) is deleted with the package after 12
months. The visitor email (`visits.visitor_email`) is deleted with the visit when the
12-month purge removes the row (including expired `pendiente` visits that never entered); active visits and visit data keep the existing
retention. Encryption does not change retention or deletion; deleting a row deletes its
tokens and hashes.

`visitas_web_hora` aggregates are purged after 13 months in the daily and startup sweeps;
they contain no IP or identifiers. The single `estadisticas_web_config` row keeps the last
public switch change and the encrypted actor; the landing page only receives aggregate
totals, never city names or personal data.

## SOC 2 and Law 1581 fit

SOC 2 does not literally require "encrypt all PII" nor mandate a specific technique.
Security criteria (CC6.1 logical access, CC6.7 transmission and confidentiality) and
Confidentiality criteria (C1.1, C1.2) expect the organization to define which data is
sensitive, restrict access to authorized accounts, protect data at rest and in
transit, and keep evidence that the control operates.

VIE's decision is proportional:

- fields the app must display, export, or send are encrypted with a key managed
  outside the database and with a documented rotation;
- fields only compared or searched by equality use keyed HMAC, not plain hashing;
- authentication secrets keep bcrypt/SHA-256/HMAC as appropriate and are not made
  reversible;
- logs, errors, and audit redact or encrypt free text;
- partial searches and ordering run on the server to avoid degrading UX, with the
  documented performance cost;
- every exclusion or exception has a risk and compensating control.

For Law 1581, the controller keeps the privacy notice, authorization, data-subject
rights handling, retention, and processing agreement. This policy provides technical
evidence of the processing security measures; it does not replace legal review or SIC
registration where applicable.

## Exceptions and compensating controls

| Exception | Reason | Risk | Compensating control |
|---|---|---|---|
| `edit_logs.entity_uuid` in plain text when it is a username | It is the reference linking the edit to its entity and the UI shows it as a label; encrypting it would break history queries and label resolution | A database read access sees the username in the edit history | Only community administration/superadmin sees it; `cambios` is encrypted; password and the rest of the profile are encrypted; revisit with a reference hash in a future iteration |
| `feedback.user_agent` in plain text | Used to reproduce support issues; it is technical data | May identify a device or browser | Only community administration/superadmin sees it; the report requires consent and free-text fields are encrypted; retention is pending definition by the controller |
| `invitations.token_hash` legacy SHA-256 on older links | The original token is not stored; the HMAC cannot be recalculated without it | An active link keeps the legacy hash until regenerated | Random 32-byte token, 72 h expiry, single use, regeneration invalidates the previous one; new tokens use `hmac:v1:` |
| `asistente_config.export_token_hash` legacy SHA-256 | Export tokens created before #263 store SHA-256; both formats are verified until regenerated | An active token keeps the legacy hash | Random 32-byte token, shown once, revoked or regenerated from the panel; new tokens use `hmac:v1:` |
| `packages.clave_contingencia` with older `marca:`/`auto:` marks | The contingency CSV must recognize rows imported before #263 without reconstructing their HMAC from the stored SHA-256 | An old package keeps the legacy marker and old duplicates are recognized through the legacy candidate | Import checks both the new HMAC and the legacy marker; new rows use HMAC and the unique index per community remains active |
| `users.totp_backup_hashes` unkeyed SHA-256 | The issue keeps the current backup-code algorithm and does not make them reversible | Plain hash of single-use codes | Random single-use codes, 2FA login rate limit, removed on use or regeneration |
| `document_evidence_photos.image` Fernet derived from `VIE_SECRET` | Format predating #263; changing it without a compatibility layer would break existing photos | Key depends on `VIE_SECRET`, not `VIE_PII_KEY` | Keep `VIE_SECRET` stable; photo remains encrypted, 12-month retention, guard/admin access only; a future migration can add a prefix and rotation |
| Partial search and ordering in memory | Encryption prevents `ILIKE` and `ORDER BY` on text | CPU/memory cost on large communities | Query is scoped to the community and non-encrypted filters; result limits and pagination are preserved; evaluate a prefix index if volume grows |
| Pattern-based log redaction | Third-party free text may not match a known pattern | An atypical value could remain in a log | Code avoids logging PII fields and `cambios`; logger redacts labels and known values; Railway keeps logs 3 days on Free, 7 on Trial/Hobby, and 30 on Pro ([retention](https://docs.railway.com/observability/logs#log-retention)) |
| Downloaded Excel/CSV exports contain plaintext PII | Column encryption does not cover the exported file, downloaded for authorized use | Copy outside the authorized device without control | Only authorized admin downloads; controller defines deletion and access |
| External backup copy with lost key | Backup inherits column encryption, but the key is stored separately (`VIE_PII_KEY` or `VIE_PII_KEY_PREVIA`) | An encrypted backup may become unusable or exposed if the key leaks | Backup encrypted before leaving the server; key kept out of the backup; restoration only with the right key; controller defines access and retention |

## Verification

Policy tests live in [`tests/test_pii.py`](../tests/test_pii.py): encryption/HMAC
round trip, no double encryption, missing/wrong key, idempotent migration on legacy
and empty databases, direct database inspection, UI search and order, exports by
role, redacted logs, invitations and 2FA, and encrypted package photo.
