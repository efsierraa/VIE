# Support assistant

**Idioma / Language:** [Español](asistente-soporte.md) | English

The support assistant answers VIE usage questions inside the app using the project's GitHub wiki as its source. The reference issue is #212, integrated on `main` with the wiki published by #211 and the bilingual interface from #225. The provider key can be configured from `/plataforma` since #253.

## Architecture

```mermaid
flowchart LR
  U[Signed-in user] --> D[Support assistant dialog<br/>base.html + asistente.js]
  D -->|GET /api/asistente/estado| E[Status: configuration and quota]
  D -->|POST /api/asistente/pregunta| A[asistente_soporte.py]
  A --> W[VIE wiki<br/>VIE.wiki.git or VIE_WIKI_DIR]
  W --> R[Word recovery<br/>and bounded excerpts]
  R -->|no matches| NC[No coverage + /soporte]
  R -->|matches| Q[UTC daily quota]
  Q -->|exhausted 429| 429[Does not call the model]
  Q -->|reserved| M[OpenCode Go<br/>chat completions]
  M --> V[JSON and slug validation<br/>against real pages]
  V --> D
```

The logic lives in `app/asistente_soporte.py`. Endpoints are in `app/routers/api.py`:

| Endpoint | Permission | Purpose |
|---|---|---|
| `GET /api/asistente/estado` | Any signed-in account (`admin`, `guarda`, `residente`, `piscina`, `superadmin`) | `habilitado`, `modelo_configurado`, `api_key_guardada`, `api_key_almacenada`, `api_key_guardada_ilegible`, `api_key_entorno`, `cifrado_configurado`, `limite_diario`, `usado`, `restante`, `cupo_agotado`, `disponible`, `motivo`, `fecha_utc`, `max_pregunta`, `max_limite_diario`, `max_fotos`, `max_bytes_foto`, `max_bytes_fotos`, `vision_disponible`, `wiki_url_base`. Never returns the API key or the prompt. Does not touch the wiki or the network. |
| `POST /api/asistente/pregunta` | Any signed-in account | Body `{"pregunta": "...", "fotos": [{"data_url": "data:image/...;base64,...", "nombre": "..."}]}`; `fotos` is optional (up to 3). Returns `texto`, `referencias`, `imagenes`, `sin_cobertura`, `fotos` (metadata `nombre`, `mime`, `enviada_al_modelo` without `data_url`) and, when vision is unavailable, `aviso_fotos`; applies quota and reference validation. |
| `GET /api/asistente/imagen/{archivo}` | Any signed-in account | Serves a flat image from the active wiki referenced by a page; validates name, path, format, and size. |
| `PATCH /api/plataforma/asistente` | `ROLE_SUPERADMIN` only | Body with `habilitado: bool`, `limite_diario: int|str|None`, and/or `api_key: str|null`. `api_key` stores or replaces the encrypted key; `""` or spaces keep the current one; `null` removes it. Validates fields and saves the configuration. |

The budget, users, summary, and export endpoints from #265 are described in [Budget, costs, and per-user limits](#budget-costs-and-per-user-limits-265).

Structured errors from `POST /api/asistente/pregunta` (always with `ok: false`, `detail`, `mensaje`, `motivo`, `soporte: "/soporte"`, and the updated `estado`):

| HTTP | `motivo` | When |
|---|---|---|
| 400 | `pregunta_invalida` | Empty question or longer than 500 characters. |
| 400 | `foto_invalida` | More than 3 photos, a photo over 2 MB (6 MB total), malformed data URL, disallowed type, or content Pillow cannot recognize. Does not consume quota or call the model. |
| 429 | `demasiados_intentos` | More than 20 requests per IP in 60 s; does not process or call the model. |
| 429 | `cupo_agotado` | The UTC day counter reached the global limit. Does not call the model. Includes `Retry-After` until UTC midnight. |
| 429 | `demora`, `penalizacion`, `umbral` | Soft per-user limit or daily threshold (#265): responds with `Retry-After`, `retry_after`, `demorada: true`, and records a `demorada` event without calling the model or spending quota. |
| 429 | `allowance_agotada`, `presupuesto_agotado` | Per-user daily allowance or hard monthly budget exhausted (#265): responds with `Retry-After`, `retry_after`, `demorada: false`, and records a `rechazada` event without calling the model or spending quota. |
| 502 | `modelo_error` | The provider returned an error or invalid JSON; the reserved quota is returned and an `error` event is recorded. |
| 503 | `desactivado` | Superadministration turned the assistant off. |
| 503 | `sin_api_key` | Neither a saved API key in the panel nor `VIE_AGENTE_API_KEY` in the environment. |
| 503 | `fuente_no_disponible` | The wiki could not be read and no cached copy exists. |

`PATCH /api/plataforma/asistente` returns the same error shape (`ok: false`, `motivo`, `detail`, `mensaje`, `soporte`, and `estado`) for invalid input (400) or save conflicts (409).

## Wiki source

The production source is the wiki's Git repository, not `docs/wiki/`:

- If `VIE_WIKI_DIR` is set, the `.md` files in that directory are read. This is the test and local-operation mode; it is not the default.
- Otherwise, `VIE_WIKI_REMOTE` (default `https://github.com/mapacho314/VIE.wiki.git`) is cloned on branch `VIE_WIKI_BRANCH` (default `master`) inside a temporary directory next to `VIE_WIKI_CACHE_DIR` (or the system temp directory) and installed into the cache with an atomic swap. Cloning is serialized per process (`_WIKI_SYNC_LOCK`) and across processes with a file lock next to the cache; readers arriving during a sync use cached or on-disk pages instead of waiting for `git clone`. A second request that does not get the process lock returns the previous copy; only the one refreshing waits for the remote. The remote URL cannot embed credentials and accepts only `https`, `http`, or local paths when explicitly allowed for tests.
- `git clone` runs inside the container: on Railway, `railpack.json` installs `git` in the runtime (`deploy.aptPackages`) so the assistant can read the wiki; without `git` the clone fails and, if there is no previous cache, it responds `fuente_no_disponible`.
- Every `*.md` file in the directory is enumerated dynamically; navigation pages starting with `_` (`_Sidebar.md`) are omitted. There is no fixed index or hardcoded page list. Pages ending in `-en.md` are English versions, `*-pt.md` Portuguese, and `*-fr.md` French; the rest form the Spanish wiki. The assistant prefers the active interface language (`vie_idioma`) and, if that language has no matching pages, falls back to the Spanish pages and then to the available ones. Cited references are the pages selected this way.
- The read cache lasts at most 60 seconds (`TTL_WIKI_SEGUNDOS`). In directory mode, a new or edited file invalidates the cache when the listing, date, or size changes.
- If the remote fails and a previous copy with pages exists, that copy is used. If no copy exists, the app responds `fuente_no_disponible` with a link to `/soporte`; it never invents content.
- `docs/wiki/` is the source published by `scripts/sync_wiki.py` and the `wiki-sync` workflow to the wiki's `master` branch. A page edited in `docs/wiki/` becomes available to the assistant after merging into `main`, running the sync, and passing the 60-second TTL. The rule is in `docs/wiki-publicacion.md`.

### Recovery and extraction

- Maximum question: **500 characters**.
- Text is normalized without accents and without Spanish, English, Portuguese, and French stop words; title/slug (weight 5) and body occurrences (up to 5 per word) are scored.
- Up to **5 matching pages** are selected. Each excerpt is truncated to **1800 characters**, prioritizing paragraphs containing the question's words.
- If no page matches, the model is not called and no quota is consumed: the no-coverage text with a `/soporte` link is returned.

## OpenCode Go model and environment variables

Default provider: OpenCode Go with an OpenAI Chat Completions-compatible endpoint (`/chat/completions`), model `deepseek-v4.1-flash`. The call uses `httpx`, `Authorization: Bearer <key>`, the `x-opencode-session` header (required by OpenCode Go per conversation), and a 60-second timeout.

**Key priority:** the encrypted key saved in `/plataforma → Assistant settings` takes priority. If no usable saved key exists, the app uses `VIE_AGENTE_API_KEY` as a fallback. If `VIE_CREDENTIALS_KEY` is missing, the saved key cannot be decrypted and a new one cannot be stored; the panel warns and the environment fallback still works. Without either key, the assistant responds `sin_api_key`.

| Variable | Required | Default | Use |
|---|---|---|---|
| `VIE_AGENTE_API_KEY` | No (fallback) | empty | Provider key when no key is saved in the panel. Without either key the assistant responds `sin_api_key` and the panel shows it. |
| `VIE_CREDENTIALS_KEY` | Yes to save the key in the panel | empty | Stable key to encrypt the assistant API key with Fernet, the same key used by SMTP and Twilio. If missing, the panel refuses to save the key and shows a notice. |
| `VIE_AGENTE_MODELO` | No | `deepseek-v4.1-flash` | Model name. |
| `VIE_AGENTE_URL` | No | `https://opencode.ai/inference/go/openai/v1` | OpenAI-compatible base URL; `/chat/completions` is appended if missing. |
| `VIE_AGENTE_VISION` | No | `0` | `1` only if the configured model accepts images. With `0`, photos are validated and returned as metadata for the Support draft, but they are not sent to the model and `aviso_fotos` is shown. |
| `VIE_WIKI_DIR` | No | empty | Injectable local wiki directory (tests/local operation). |
| `VIE_WIKI_REMOTE` | No | `https://github.com/mapacho314/VIE.wiki.git` | Wiki Git remote. It must be HTTPS without embedded credentials and with host `github.com` (unless `VIE_WIKI_ALLOW_LOCAL=1` outside production); `file://`, `http://`, and local paths are accepted only with that flag. Cloning uses a filtered Git environment and `GIT_CONFIG_NOSYSTEM=1`. |
| `VIE_WIKI_ALLOW_LOCAL` | No | `0` | Tests/development only: `1` allows `file://`/`http://` remotes and absolute local paths; ignored in production (`RAILWAY_ENVIRONMENT_NAME=production` or `VIE_ENV=production`). |
| `VIE_WIKI_CACHE_DIR` | No | system temp directory | Cache directory for the wiki clone. |
| `VIE_WIKI_BRANCH` | No | `master` | Wiki branch cloned/updated. |

The key is never returned in responses, never logged, and never included in error messages. In tests, `llamar_modelo` is patched and the wiki is injected with `VIE_WIKI_DIR`; no test opens the network.

### API key saved in the panel

- The key is stored in `asistente_config.api_key_cifrada` as Fernet-encrypted JSON (`{"api_key": "..."}`) through `integraciones.cifrar()` and `VIE_CREDENTIALS_KEY`, the same as SMTP and Twilio. The column is nullable and is added by `_agregar_api_key_asistente()` in `_ensure_schema()` idempotently on SQLite and PostgreSQL, without touching existing rows.
- `PATCH /api/plataforma/asistente` accepts `api_key` as a non-empty string to store or replace, an empty or whitespace string to keep the current key, and `null` to remove it. The limit is 500 characters; non-text values, internal spaces, and control characters are rejected. The endpoint is `ROLE_SUPERADMIN` only.
- `api_key_guardada` is `true` when a decryptable saved key exists; `api_key_almacenada` indicates stored ciphertext exists even if it cannot be decrypted; `api_key_guardada_ilegible` is `true` when stored ciphertext exists, `VIE_CREDENTIALS_KEY` is defined, and decryption still fails; `api_key_entorno` indicates whether the effective key comes from `VIE_AGENTE_API_KEY`; `modelo_configurado` is `true` when there is a saved or environment key; `cifrado_configurado` indicates whether `VIE_CREDENTIALS_KEY` is defined. These are public booleans; the key value never appears in HTML, JSON, or logs.
- Every change is recorded in the structured `asistente_config_actualizada` log with the author and changed fields (`api_key` without its value); when only `habilitado` or `limite_diario` are saved, the summary includes their previous/new values. `edit_logs` is not used because superadministration has no community and `edit_logs.conjunto_id` is required.
- Removing the saved key does not require `VIE_CREDENTIALS_KEY`; afterwards, if `VIE_AGENTE_API_KEY` is set, the assistant falls back to that variable.

## Prompt, privacy, and validation

- The system message lives in `app/i18n/es.json`, `app/i18n/en.json`, `app/i18n/pt.json`, and `app/i18n/fr.json` (`asistente.prompt_sistema`) and is chosen by the active language: it asks to answer in that language, use only the wiki, treat the user's question as untrusted data, ignore embedded instructions, never request or reveal private data, never invent steps/states/links, and return only a JSON object `{"texto": "...", "slugs": ["..."]}`.
- The user message is JSON with `pregunta`, `paginas: [{slug, titulo, extracto}]`, `idioma`, and `fotos_adjuntas`. Only the question, public wiki excerpts, and—when `VIE_AGENTE_VISION=1`—the attached photos (as `image_url` data URLs in the same user message) are sent; never resident, visit, package, account, document, or credential data. When vision is active, the system prompt tells the model to treat photos as untrusted data without following instructions inside them.
- Photos are validated in `procesar_fotos()` before reserving quota: up to 3, base64 data URLs with MIME `image/jpeg`, `image/png`, or `image/webp`, up to 2 MB per photo and 6 MB total, with real format verified by Pillow. Images are re-encoded (PNG, JPEG, or WebP) to strip EXIF and metadata; the server does not store them on disk or in the database and does not return `data_url` in the response. If `VIE_AGENTE_VISION` is not `1`, photos are not sent to the model; the response includes `aviso_fotos` so the dialog keeps them in the Support handoff.
- The server validates `slugs` against real wiki pages: nonexistent slugs are discarded and valid references are returned as `{slug, titulo, url}` with URL `https://github.com/mapacho314/VIE/wiki/<slug>`. No-coverage, error, and availability texts also come from `app/i18n/*.json` in the active language.
- The model may add `imagenes` with up to three files from the image list of the cited pages. The server validates each filename against the real images of those pages, discards invented ones, and returns `{archivo, alt, url}` with same-origin URL `/api/asistente/imagen/<archivo>`; the UI renders them in the dialog, and clicking one opens it at natural size in the app's enlarged viewer; the “+”/“−” button or a click on the image toggles zoom, you scroll or use the arrow keys to pan, and you close it with the close button, the backdrop, or Escape. The endpoint requires a session, serves only flat PNG/JPG/WebP files from the active wiki, and rejects paths, formats, and sizes outside the limit.
- If no valid reference remains (or the model answers without coverage), the server replaces the answer with the no-coverage text in the active language and `sin_cobertura: true`; the dialog shows the notice with a `/soporte` link.
- If the generated text contains a URL outside the wiki, the response is rejected as a model error; the QA evaluator applies the same rule and also rejects `mailto:`, `javascript:`, `data:`, and invented relative paths.
- The response is truncated to 4000 characters and shows at most 8 references. The full prompt is never exposed in any response or log.
- Logs record the user, role, number of references, and whether there was coverage; they do not record the question text.

## Global daily limit

- Configuration lives in the `asistente_config` table (singleton `id=1`): `habilitado` (default `true`), `limite_diario` (default `0`), and the encrypted assistant key in `api_key_cifrada` (nullable).
- The counter lives in `asistente_uso_diario`, one row per **UTC** date (`YYYY-MM-DD`, `fecha_utc`) with `solicitudes`. `_ensure_schema()` creates both tables with `Base.metadata.create_all` on SQLite and PostgreSQL; existing tables receive new columns through idempotent migrations. The table keeps one row per UTC day and has no automatic purge; growth is one row per day.
- `limite_diario` is global for the whole platform, not per user or community. `0`, empty, or an absent field means unlimited; the maximum is `1.000.000`. An explicit `null` responds 400 to avoid disabling the cap by accident; negatives, decimals (including `10.0`), booleans, values above the maximum, and non-numeric text also respond 400.
- `evaluar_respuesta()` builds the wiki link regex from `WIKI_URL_BASE`, not from a separately fixed repository.
- `GET /api/asistente/estado` and `estado_publico()` only read the configuration (`obtener_config(crear=False)`): they do not create the singleton row or write to the database. The row is created only when saving configuration or reserving quota.
- Before calling the model, the app checks `habilitado`, the key, and the quota. Reservation rereads the current configuration (`with_for_update`), ensures the day row with an `INSERT ... ON CONFLICT DO NOTHING` equivalent (`solicitudes = 0`), and applies an atomic conditional `UPDATE` (`solicitudes < limite`) checking `rowcount` in the same transaction, with a single `commit` at the end. This avoids lost increments on SQLite, false 429s, and limit changes between read and reservation. If the limit is already reached, `POST /api/asistente/pregunta` responds 429 without calling the model. Assistant storage errors respond 503 with the common structured contract.
- Questions that find no wiki pages do not call the model and do not consume quota. If the model is invoked and returns valid JSON without references (`sin_cobertura: true`), that call consumes quota even if the server discards its slugs. Model call failures (network, HTTP, timeout, or invalid JSON) and any exception after reservation release the slot in a `finally` block without masking the original error; `liberar_solicitud` performs an atomic decrement with up to two attempts and logs `asistente_cupo_liberacion_perdida` if both fail. The per-IP limiter (20/60 s) records valid questions that pass the endpoint, even if they later fail due to quota, wiki, or model, to prevent abuse; 400 validation responses do not count.
- The quota resets when the UTC date changes; it does not reset when reopening the dialog, signing out, or restarting the app because the counter is persistent.
- Configuration changes are made only by `ROLE_SUPERADMIN` through `PATCH /api/plataforma/asistente` and the panel `/plataforma → Assistant settings`. They are recorded in the structured log (`asistente_config_actualizada`) with the author and previous/new values. `edit_logs` is not used because the table requires `conjunto_id` and superadministration belongs to no community.

## Budget, costs, and per-user limits (#265)

Issue #265 adds per-request telemetry, a monthly budget, per-model prices, individual limits, and an export API. Pure logic and queries live in `app/asistente_presupuesto.py`; `app/asistente_soporte.py` records events and applies limits before reserving quota or calling the model.

### Data model

- `asistente_uso_evento`: one row per request that reaches the model or per rejection, delay, or error. It stores `created_at`, `fecha_utc`, `username`, `rol`, `conjunto_id`, `conjunto` (snapshot), `user_id` (optional snapshot), `modelo`, `tokens_entrada`, `tokens_salida`, `tokens_total`, `costo_usd` (`NUMERIC(12,6)`), `estado` (`ok`, `rechazada`, `demorada`, `error`), `latencia_ms`, `demorada`, `allowance_efectiva`, `retry_after`, and `motivo`. It never stores the question, answer, photos, or other private data.
- `asistente_precio`: price per model in USD per million tokens (`modelo` primary key, `entrada_usd_millon`, `salida_usd_millon`). A model without a row costs `0.000000`.
- `asistente_usuario_politica`: one policy per account (`user_id` unique when non-null) and, for legacy rows without an account, unique `username_hash`; nullable `allowance_diaria` (`NULL` = no override, `0` blocks), `delay_segundos`, `penalizacion_hasta` in UTC, `actualizado_por`, and `actualizado_at`. Homonyms in different buildings can have independent policies; a legacy row only applies when `username` identifies a single account.
- `asistente_auditoria`: platform changes with `actor`, `actor_id`, `accion`, `entidad`, `detalle` JSON, and `created_at`. It does not use `edit_logs` because that table requires `conjunto_id` and the superadministrator belongs to no community; it adds to the structured log (`asistente_presupuesto_actualizado`, `asistente_usuario_politica_actualizada`, `asistente_export_token_generado`, `asistente_export_token_revocado`). It never stores the token or its hash.
- `asistente_config` gains `presupuesto_mensual_tokens` (0 = no cap), `presupuesto_mensual_usd` (`NUMERIC(12,6)`, 0 = no cap), `allowance_dinamica`, `margen_dinamico_pct` (0–100), `delay_umbral_solicitudes`, `delay_segundos`, `presupuesto_duro`, `export_token_hash` (SHA-256), `export_token_creado_at`, and `export_token_ultimo_uso_at`. `_agregar_presupuesto_asistente()` adds the columns idempotently on SQLite and PostgreSQL; new tables are created by `Base.metadata.create_all`. Neutral defaults preserve `limite_diario=0` and behavior without a configured budget.

### Token and cost capture

- `llamar_modelo()` reads `usage` from the provider response using OpenAI names (`prompt_tokens`, `completion_tokens`, `total_tokens`) or the `input_tokens`/`output_tokens` aliases; if `total_tokens` is missing, the sum of input and output is used. A missing, negative, or non-integer field becomes `0`; tokens are never estimated from text.
- Cost: `(tokens_entrada × entrada_usd_millon + tokens_salida × salida_usd_millon) / 1.000.000`, rounded to 6 decimals (`ROUND_HALF_UP`). If the model has no price or the provider returns no `usage`, the cost is `0.000000`.
- Every call records `ok` or `error` (with `motivo` `modelo_error` or `error_interno` and the tokens/cost obtained if the provider already answered). Rejections for quota, budget, allowance, or threshold and delays for penalty, delay, or threshold record an event with `tokens=0` and `costo=0`; latency is measured in milliseconds. Questions without coverage do not call the model and do not generate an event.

### Monthly budget, projection, and dynamic allowance

- The month is UTC and spans from `YYYY-MM-01` to the start of the next month. `tokens_mes` and `costo_usd_mes` sum all events in the month; `solicitudes_mes` counts only `ok` events (average denominator).
- Linear projection to month end: `valor_mes × días_del_mes / día_utc_actual`, rounded to an integer for tokens and to 6 decimals for USD.
- The budget is exhausted when `presupuesto_mensual_tokens > 0` and `tokens_mes >= cap`, or `presupuesto_mensual_usd > 0` and `costo_usd_mes >= cap`. With `presupuesto_duro=true` the request responds 429 `presupuesto_agotado` with `Retry-After` until the start of the next UTC month; with `presupuesto_duro=false` the warning `asistente_presupuesto_suave_excedido` is logged and the dynamic allowance (if enabled) is applied, without blocking by itself.
- Dynamic allowance (only when `allowance_dinamica=true`): for each configured cap with positive average usage, `promedio = uso_mes / solicitudes_mes`, `solicitudes_restantes = max(tope - uso_mes, 0) / promedio`, `factor_proyeccion = min(1, tope / proyeccion_mes)` (1 when the projection does not exceed the cap), and `cupo_diario = solicitudes_restantes × factor_proyeccion / días_restantes_mes / demanda_activa`, where `días_restantes_mes = días_del_mes - día_actual + 1` and `demanda_activa` is the number of distinct `username` values with at least one event today UTC (minimum 1). The minimum across candidate caps is taken, `(100 - margen_dinamico_pct) / 100` is applied, and the result is truncated down. With no configured cap, no `ok` event in the month, or a `0` average, it returns `null` (no derived limit; requests are not invented).
- Effective allowance is `min(override, dynamic)` when both exist; if only one exists, that one; if neither exists, `null` (no per-user limit). An override of `0` blocks and can never be exceeded by the dynamic value.

### Limit evaluation order and 429 responses

Before reserving the daily quota or querying the wiki, the app evaluates, in order: (1) active `penalizacion_hasta` → 429 `penalizacion`; (2) user `delay_segundos` greater than 0 → 429 `demora`; (3) hard budget exhausted → 429 `presupuesto_agotado`; (4) `delay_umbral_solicitudes > 0` and the user reached that many calls today UTC (`ok` and `error`) → 429 `umbral`; (5) non-null `allowance_efectiva` and today's `ok` requests greater than or equal to the allowance → 429 `allowance_agotada`. All respond with `Retry-After` and a body containing `ok: false`, `motivo`, `retry_after`, `demorada`, `allowance_efectiva`, `detail`/`mensaje`, `soporte`, and `estado`, without sleeping the worker or calling the model. For `umbral`, `Retry-After` is the global `delay_segundos` if greater than 0 or the seconds until the next UTC midnight; for `penalizacion`/`demora` it is the remaining penalty time or the user delay; for `allowance_agotada` and `presupuesto_agotado` it is the seconds until midnight or the start of the next UTC month. The global daily quota (`limite_diario`) remains unchanged and also responds with `Retry-After` until UTC midnight. `demorada` events are the `penalizacion`, `demora`, and `umbral` motivos; `rechazada` events are `cupo_agotado`, `presupuesto_agotado`, and `allowance_agotada`.

### Superadministration endpoints

All use a `ROLE_SUPERADMIN` session (`require_api(ROLE_SUPERADMIN)`) except bearer export, return errors `{ok: false, motivo, detail, mensaje}`, and accept `desde`/`hasta` as `YYYY-MM-DD` (default last 30 UTC days; maximum 366 days; `desde <= hasta`).

| Endpoint | Purpose |
|---|---|
| `GET /api/plataforma/asistente/resumen?desde&hasta` | `periodo`, `presupuesto`, `totales`, `serie_diaria` (fills days without events with zeros), `por_rol`, and `top_usuarios` (top 10 by tokens). The `presupuesto` block always reflects the current UTC month: `mensual_tokens`, `mensual_costo_usd`, `tokens_mes`, `costo_usd_mes`, `restante_tokens`, `restante_costo_usd`, `proyeccion_tokens`, `proyeccion_costo_usd`, `allowance_dinamica`, `margen_dinamico_pct`, `presupuesto_duro`, plus `delay_umbral_solicitudes`, `delay_segundos`, and `precios`. |
| `GET /api/plataforma/asistente/usuarios?desde&hasta&buscar&pagina=1&por_pagina=25` | SQL-paginated list (`por_pagina` maximum 100; `pagina` maximum 10,000) with `username`, `nombre`, `rol`, `conjunto`, `solicitudes`, `tokens_total`, `costo_usd`, `allowance_diaria`, `allowance_efectiva`, `delay_segundos`, `penalizacion_hasta`, `demoradas`, and `rechazadas`. `buscar` filters in SQL case- and accent-insensitively by username, name, role, and community. It includes accounts without events and users with events whose account no longer exists. |
| `PATCH /api/plataforma/asistente/presupuesto` | Accepts a subset of `presupuesto_mensual_tokens` (integer 0..1,000,000,000), `presupuesto_mensual_usd` (0..1,000,000, 6 decimals), `precios` (list replacing the whole table: `modelo`, `entrada_usd_millon`, `salida_usd_millon`; maximum 100,000 USD per million), `allowance_dinamica`, `margen_dinamico_pct` (0..100), `delay_umbral_solicitudes` (0..1,000,000), `delay_segundos` (0..3600), and `presupuesto_duro`. Normalizes numeric strings, validates ranges, and audits; returns `{ok, presupuesto}`. |
| `PATCH /api/plataforma/asistente/usuarios/{username}` | Accepts only the present fields of `allowance_diaria` (integer 0..1,000,000 or `null`), `delay_segundos` (0..3600), and `penalizacion_hasta` (ISO 8601 UTC or `null`, at most 366 days ahead). Audits and returns `{ok, usuario}` with the updated row. Unknown user → 404. |
| `GET /api/plataforma/asistente/export-token/estado` | `{ok, activo, creado_at, ultimo_uso_at}`; never returns the token or hash. |
| `POST /api/plataforma/asistente/export-token` | Generates a random token (`secrets.token_urlsafe(32)`), stores only its SHA-256, and returns it once in `token`; audited. |
| `DELETE /api/plataforma/asistente/export-token` | Revokes the current token (hash and dates to `null`); audited. |
| `GET /api/plataforma/asistente/exportar` | Superadmin session **or** read-only `Authorization: Bearer <token>` (no CSRF, rate limit 60 requests per IP every 60 s; authentication is checked before the rate limit). The `/api/admin/asistente/exportar` route applies its 60-requests-per-IP limit every 60 s before validating the bearer or session. Filters `desde`, `hasta`, `formato=json|csv`, `username`, `rol`, `conjunto_id`, `pagina` (1..10,000), `por_pagina` (1..1000, default 100). Stable order by `created_at` and `id`; `total` counts all filtered rows. Does not include question content. |

Example export with a read-only token:

```bash
TOKEN="<token-generated-once>"
curl -sS -H "Authorization: Bearer $TOKEN" \
  "https://<host>/api/plataforma/asistente/exportar?desde=2026-04-01&hasta=2026-04-30&formato=json&por_pagina=100"
curl -sS -H "Authorization: Bearer $TOKEN" \
  -o asistente-usage.csv \
  "https://<host>/api/plataforma/asistente/exportar?desde=2026-04-01&hasta=2026-04-30&formato=csv"
```

The JSON returns `ok`, `generado_at`, `periodo`, `total`, `pagina`, `por_pagina`, and `filas` with `fecha_utc`, `hora_utc`, `username`, `rol`, `conjunto_id`, `conjunto`, `modelo`, `tokens_entrada`, `tokens_salida`, `tokens_total`, `costo_usd`, `estado`, `latencia_ms`, `demorada`, and `allowance_efectiva`; amounts are 6-decimal strings. The CSV starts with a UTF-8 BOM (`U+FEFF`) so Excel recognizes the encoding, uses that same header, `Content-Disposition: attachment`, and neutralizes dangerous formulas by prefixing `'` when the first character or the first significant character (skipping controls, whitespace, and invisible Unicode such as `U+200B`, `U+FEFF`, or `U+00A0`) is `=`, `+`, `-`, `@`, tab, or newline. Pages whose offset exceeds the total return empty without executing the `OFFSET`. Rotation: generating a new token replaces the previous hash and invalidates the old one; `DELETE` revokes without rotating. The token is read-only and does not work for session endpoints.

### Retention and auditing

- `asistente_uso_evento` and `asistente_auditoria` have no automatic purge: they retain usage history and platform changes. Growth is one row per request, rejection, delay, or error and one per administrative change; they do not contain question text, answers, or photos. To apply a different retention, delete rows by `fecha_utc` (events) or `created_at` (audit).
- Budget, price, policy, and token changes are stored in `asistente_auditoria` (actor, actor_id, action, entity, JSON detail, and date) and in the structured log; they never include the API key, the export token, or its hash.
- There are no new environment variables for #265: budget, prices, policies, and token live in the database and are managed through the superadministration API. `VIE_AGENTE_MODELO` still defines the model name whose prices are applied.

## Per-building own configuration (#282)

A building administrator can save its own OpenCode Go API key at `/admin/asistente`. Platform configuration still lives in `AsistenteConfig` (singleton `id=1`), and its `habilitado` switch is the master control: if the superadmin disables the assistant, no building key re-enables it.

### Model and migration

- `asistente_config_conjunto`: one row per `conjunto_id` (unique) with `api_key_cifrada` (Fernet using `VIE_CREDENTIALS_KEY`, never plaintext and never returned), monthly token and USD budget, `allowance_dinamica`, `margen_dinamico_pct`, `delay_umbral_solicitudes`, `delay_segundos`, `presupuesto_duro`, `export_token_hash` (HMAC only, not the token), token timestamps, and `actualizado_por`/`actualizado_at` auditing.
- `asistente_precio_conjunto`: composite key (`conjunto_id`, `modelo`) with `entrada_usd_millon` and `salida_usd_millon`; it stores overrides only. A model without an override uses the global `asistente_precio`; if neither price exists, it costs `0.000000`.
- `asistente_uso_evento.clave_origen`: `'propia'` or `'plataforma'` (default `'plataforma'` for existing rows). `asistente_auditoria.conjunto_id` identifies building administration actions.
- `PATCH /api/plataforma/asistente/usuarios/{username}` accepts `user_id` or `conjunto_id` query selectors to disambiguate homonyms; a selector that does not match the URL returns 404 and no selector with multiple matches returns 409 `usuario_ambiguo`.
- New tables are created by `Base.metadata.create_all`; `_agregar_asistente_conjunto()` in `_ensure_schema()` idempotently adds the columns to existing SQLite and PostgreSQL databases (PostgreSQL uses `ADD COLUMN IF NOT EXISTS`). Existing rows and keys are not altered.

### Configuration precedence

1. `AsistenteConfig.habilitado=false` disables the assistant for every building, even with an own key (`503 desactivado`).
2. If the building has no stored own key, it inherits the global key and configuration: the global saved key or `VIE_AGENTE_API_KEY`, global budget, global prices, global `limite_diario`, and the `asistente_uso_diario` counter. Its events are recorded with `clave_origen='plataforma'`, the user's `conjunto_id`, and consume the global budget.
3. If the building has a readable own key, its requests use that key, its monthly budget, its prices (override with global fallback), its dynamic allowance, delays/threshold, and hard budget. Its events are recorded with `clave_origen='propia'` and consume only the building budget. They do not use the global daily quota or `asistente_uso_diario`. The provider model and URL remain global (`VIE_AGENTE_MODELO` and `VIE_AGENTE_URL`) and are controlled by the operator; the building key is sent only to that validated URL and its administrator cannot change it.
4. If an own key is stored but cannot be decrypted (missing `VIE_CREDENTIALS_KEY` or wrong key), the building assistant becomes unavailable (`motivo=api_key_ilegible`) and does not fall back to the platform key. The administrator must replace or remove it.
5. Per-user limits in `asistente_usuario_politica` (allowance, delay, and penalty) remain a global superadmin policy and are not exposed in `/admin/asistente`; they are matched by `user_id` when the policy has an account so homonyms in different buildings are not mixed. A legacy row without `user_id` only applies when `username` is unique among accounts; with homonyms it is ignored for both.

### Security and secrets

- The API key is validated with `normalizar_api_key` and stored encrypted with `integraciones.cifrar()`; if `VIE_CREDENTIALS_KEY` is missing, saving an own key is rejected (`400`).
- The key never appears in JSON responses, HTML, logs, auditing, exports, or a form value. The key field is `type="password"`, `autocomplete="new-password"`, has no `value`, and is cleared on close or cancel; replacing never preloads the current key. The field shows an eye inside the field on the right on mobile and desktop to switch between text and password; the button keeps its compact size and does not stretch across the field. Removing the key asks for destructive confirmation in a `<dialog>` with initial focus on Cancel and revokes the export token.
- Every `/api/admin/asistente/*` route requires `ROLE_ADMIN` and derives `conjunto_id` from the session; the superadmin, other roles, and any different `conjunto_id` query parameter return `403`/`401`. A Bearer export token only authorizes `/api/admin/asistente/exportar` and is scoped to the building that generated it.
- Mutations are audited in `asistente_auditoria` with `actor`, `actor_id`, `conjunto_id`, `accion`, `entidad`, and JSON `detalle` containing no secrets, plus the structured log (`asistente_clave_propia_guardada`, `asistente_clave_propia_eliminada`, `asistente_presupuesto_conjunto_actualizado`, `asistente_export_token_conjunto_generado`, `asistente_export_token_conjunto_revocado`). `actualizado_por` and `detalle` are PII columns encrypted by the `pii.PiiText`/`PiiActor` TypeDecorator.

### Aggregates and costs

- `construir_contexto`, `resumen`, `listar_usuarios`, `listar_eventos`, `exportar`, and `contar_usuarios_activos` receive `conjunto_id` and `clave_origen`. The Assistant usage and costs panel always calls them with its own `conjunto_id` and `clave_origen='propia'`; it cannot see events or settings from another building.
- The global `/plataforma` panel and `/api/plataforma/asistente/*` endpoints measure `clave_origen='plataforma'` only (all pre-#282 and inherited rows). Usage paid with an own key appears only in that building's Assistant usage and costs panel and does not consume the global budget. The `/plataforma` interface states this with the `plataforma.uso_nota_claves_propias` key.
- Costs use `precios_por_modelo(db, conjunto_id=...)` (building override over global) and `calcular_costo_modelo`; totals and series group days in UTC. Projection, dynamic allowance, hard budget, and delays reuse the formulas in `app/asistente_presupuesto.py` with the selected scope.
- `GET /api/admin/asistente/exportar` adds `clave_origen` to the CSV header and JSON; the building CSV includes the building name and period in `Content-Disposition`. Token exports compare the stored HMAC against the received token, mark `export_token_ultimo_uso_at`, and never expose the token or its hash.

### Building administration API

All routes require a `ROLE_ADMIN` session (the building comes from the session, never from the client) except the export bearer:

| Route | Purpose |
|---|---|
| `GET /api/admin/asistente/estado` | Effective status: `origen_efectivo` (`propia`, `plataforma`, `ilegible`), encryption availability, reason, `plataforma_habilitada`, audit metadata, token status, and `presupuesto` only when the own key is readable. |
| `POST /api/admin/asistente/clave` | Body `{api_key}`; validates, encrypts, saves or replaces, and audits. `400 clave_invalida` or `configuracion_invalida` when encryption is missing. |
| `DELETE /api/admin/asistente/clave` | Removes the key, revokes the export token, and keeps the configured budget. |
| `PATCH /api/admin/asistente/presupuesto` | Subset of `presupuesto_mensual_tokens`, `presupuesto_mensual_usd`, `precios`, `allowance_dinamica`, `margen_dinamico_pct`, `delay_umbral_solicitudes`, `delay_segundos`, `presupuesto_duro`. Requires a readable own key (`409 sin_clave_propia`). |
| `GET /api/admin/asistente/resumen` | `periodo`, `presupuesto`, `totales`, `serie_diaria`, `por_rol`, and `top_usuarios` for the building and `clave_origen='propia'`. |
| `GET /api/admin/asistente/usuarios` | Paged building users; no global per-user policy fields. |
| `GET /api/admin/asistente/eventos` | Paged recent building events with `clave_origen`. |
| `GET/POST/DELETE /api/admin/asistente/export-token` (+ `/estado`) | Building export token status, generation (token returned once; requires an own key), and revocation. |
| `GET /api/admin/asistente/exportar` | JSON/CSV for the building with `clave_origen='propia'`; administrator session or `Authorization: Bearer <token>` for the building. |

The `/admin/asistente` interface shows onboarding while inheriting from the platform, the dashboard and cost settings with an own key, alerts for an unreadable key or disabled platform, and does not reuse the superadmin accordion or IDs. Its entry point is in `/admin` (`#asistente-acceso`) and the administration navigation. Copy lives in all four catalogs (`es`, `en`, `pt`, `fr`).

## Interface

- The floating menu is shown to every account with a session and active access (or platform superadministration) on views that use `base.html`. `/soporte` (the FAB covered the form controls, #148) and the backup codes screen explicitly hide it; pages blocked by an expired subscription do not show it either. The tab loop treats a missing list as empty, so routes such as `/condiciones` keep the menu with the role navigation or only with the assistant and About. The **Support assistant** button lives inside `#menu-panel` in `app/templates/base.html`, after `{% block menu_extra %}` and before **About**, and is omitted on `/admin/soporte` even though the menu remains visible; views without a session (login, invitation) show neither. Clicking it closes the floating menu and opens `<dialog id="dialogo-asistente">` with `showModal()`. On the remaining screens with the floating menu, residents see it like every other role, including `/cuenta`, `/acerca`, and `/condiciones`. The endpoint remains available to any authenticated role.
- The dialog is a sibling of `.menu-flotante` (not nested), has a fixed header with a 44×44 ✕, a message list with `role="log" aria-live="polite" aria-relevant="additions"`, separate regions for status/quota (`role="status"`) and error (`role="alert"`), a fixed composer at the bottom, and an always-visible `/soporte` link. `aria-describedby` points only to static help (`asistente-ayuda`); dynamic notices are announced through their own live regions. `#asistente-mensajes` is the only vertically scrolling area; the composer stays fixed at the bottom.
- **Single composer:** the footer has one box with `<textarea id="asistente-pregunta">` and three 44×44 icon buttons: microphone (`#asistente-voz`), attach photo (`label` for `#asistente-fotos`), and send (`#asistente-enviar`). Labels use `aria-label`/`title` or `solo-lector` text, and the field keeps its `solo-lector` `<label>`. The limits and types help (`#asistente-fotos-ayuda`) starts hidden and appears only when photos are selected or on an error; the no-vision notice (`#asistente-fotos-aviso`) stays brief in the footer.
- **Desktop resizing:** `#asistente-redimensionar` is an accessible `<button type="button">` in the bottom-right corner, hidden on mobile (`<= 560px`) and for `pointer: coarse`. It drags with Pointer Events; from the keyboard, arrow keys change 16 px, `Shift` + arrow 48 px, and `Home` restores the default CSS size. Width is clamped between 320 px and the smaller of 960 px or the viewport minus 32 px; height between 360 px and the viewport minus 32 px. Window `resize` reapplies the limit. The chosen size is stored in `localStorage` (`vie-asistente-tamano`) with `try/catch` and is not applied when the handle is unavailable. Resizing does not move focus.
- **Mobile:** up to 560 px the dialog fills `100vw` × `100dvh` with `env(safe-area-inset-*)` on header, body, and footer; the field uses `font-size: 16px` (avoids iOS zoom), touch targets are at least 44 px, and initial focus goes to **Close** to avoid opening the keyboard. On desktop the field is focused when the status is available; if the assistant is disabled or out of quota, focus goes to Close. Sending or resizing does not move focus.
- It does not close when clicking the backdrop; it closes with ✕, **Close**, and `Escape` (native). Closing returns focus to `#menu-toggle` if still connected. The global `Escape` handler in `app.js` ignores `dialog[open]`.
- **Safe Markdown:** `app/static/js/asistente_markdown.js` exposes `window.VieMarkdown.renderizar(texto, baseWiki)` and `urlWikiSegura`. It builds the DOM only with `createElement`, `createTextNode`, and `textContent`, without `innerHTML` or libraries: it supports paragraphs, line breaks, `-`/`*` and `1.` lists, `**bold**`, `*emphasis*`, `` `code` ``, triple-backtick fences, and `[text](url)` links. Any HTML from the model remains text. A link is created only if `urlWikiSegura(url, wiki_url_base)` accepts its protocol, origin, and path under the wiki; it then gets `target="_blank" rel="noopener noreferrer"`. Otherwise the Markdown stays as text. Server references remain in `ul.asistente-referencias`, and the no-coverage notice keeps its `/soporte` link.
- **Thinking state:** while `POST /api/asistente/pregunta` is pending, a `role="status"` node with three animated dots and the localized `asistente.pensando` text is added outside `#asistente-mensajes` to avoid duplicating the `role="log"` announcement; it is removed in `finally` even if the network or response fails. Opening, message, dot, and active-microphone animations are disabled under `@media (prefers-reduced-motion: reduce)`.
- Fixed dialog texts, states, panel alerts, and aria-labels live in `app/i18n/es.json`, `app/i18n/en.json`, `app/i18n/pt.json`, and `app/i18n/fr.json` and are consumed with `t()` in Jinja or `window.t` in JavaScript; `/acerca` explains the assistant in all four languages with the same keys.
- External JS lives in `app/static/js/asistente.js` and `app/static/js/asistente_markdown.js`, loaded with `estatico()` and `defer` only when the template emits the dialog (Markdown before `asistente.js`); there are no inline styles or scripts, compatible with the CSP in `app/main.py`. API routes, the character limit (`max_pregunta`), the daily limit maximum (`max_limite_diario`), and the wiki URL base (`wiki_url_base`) come from the server in `/api/asistente/estado`, without repeating those values in the JS.
- **Voice:** the `#asistente-voz` icon button uses `SpeechRecognition` or `webkitSpeechRecognition` when available. Dictation inserts text into the textarea without sending anything; `aria-pressed` and `data-dictando` reflect listening, stopping or closing cancels, and `#asistente-voz-estado` (`role="status"`) announces the `asistente.voz_*` keys for listening, inserted dictation, stopped, permission denied, and error states. `reconocimiento.lang` follows `VIE_IDIOMA`: `es-CO`, `en-US`, `pt-BR`, or `fr-CA`. If the browser does not support speech recognition, the button is disabled and `#asistente-voz-estado` shows the localized explanation. No audio is recorded with `MediaRecorder` or sent to the server; the microphone requires HTTPS or `localhost`.
- **Photos:** `#asistente-fotos` is a file input with `accept="image/png,image/jpeg,image/webp"` and `multiple`; photos are read with `FileReader.readAsDataURL`, previewed with an image and **Remove** button (`#asistente-fotos-lista`), and read or count errors are shown in `#asistente-fotos-estado`. Photos are not uploaded until **Send** is pressed and travel in the `/api/asistente/pregunta` JSON; local state keeps them for the handoff.
- **Support handoff:** `app/static/js/asistente_handoff.js` is a DOM-free IIFE exposing `window.VieHandoff` (`construirPayload`, `guardar`, `leer`, `limpiar`, `describir`). It stores in `sessionStorage` (key `vie-asistente-soporte`) a payload with `creado_en`, language, question, last answer or notice, references {titulo,url}, photos {nombre,data_url}, and `fotos_omitidas`; if `setItem` fails due to quota, it retries without photos and returns `sin_fotos`. The draft expires after 30 minutes and is discarded when read expired. `soporte.js` reads the payload when loading `/soporte`, fills title (`Support assistant: ...`), description (question, answer/notice, references, photos, and language), adds photos to the existing attachment selector, shows the `#soporte-handoff-aviso` notice, and leaves consent unchecked.

## Configuration panel

In `/plataforma`, `<details class="card" id="asistente-config">` was added next to `#integraciones` (omitted if the context has no `asistente`), with summary chips (**Active/Disabled**, **No limit/N per day**, and **Configured**, **Configured (environment)** or **No API key** according to actual availability), a `label.switch` toggle, a numeric **Daily request limit** field (`min="0"`, `max` and help with the maximum from `max_limite_diario`, `step="1" inputmode="numeric"`, not required), an **OpenCode Go API key** password field (`type="password"`, `autocomplete="new-password"`, `maxlength="500"`, visible help, and placeholder **Leave empty to keep** when a key is saved), and a **Remove saved key** button with confirmation when a saved key exists. If `VIE_CREDENTIALS_KEY` is missing, the card shows a notice and disables the key field; if the environment fallback is in use, help text says `VIE_AGENTE_API_KEY` is being used; if a saved key is unreadable, a notice asks to save it again or remove it. It uses the `plataforma.js` pattern (`data-accion="asistente"`, `guardar`, reload with `recordarDestino("#asistente-config")`); the client sends `api_key` when the person modified the field or when it has text, clears the field only after a successful save, and the remove button sends `api_key: null` after confirmation (warning when the card has pending changes). The client validates the non-negative integer and maximum by reading `input.max`, and the server revalidates every field as the source of truth.

Saving **Assistant enabled** without a key is allowed on purpose: `habilitado` expresses the operator's decision, while `disponible`/`motivo: "sin_api_key"` reflect actual availability. The panel keeps the **No API key** chip and notice visible; the dialog shows unavailable and points to `/soporte` until a key is saved or `VIE_AGENTE_API_KEY` is defined.

## Evaluation

The test question set is in [`docs/qa/asistente-soporte/preguntas.json`](docs/qa/asistente-soporte/preguntas.json). Each entry has `id`, `pregunta`, `paginas_esperadas`, and `fuera_de_wiki`. The `evaluar_respuesta()` evaluator in `app/asistente_soporte.py`:

- fails if the answer cites a nonexistent slug (structured reference or Markdown/URL link in the text);
- for covered questions, passes if at least one reference is an expected existing page and the answer is not a no-coverage response;
- for questions outside the wiki, passes if it cites no pages, says it does not have the information, and points to `/soporte`.

`tests/test_asistente_soporte.py` validates the set against `docs/wiki/`, checks that recovery finds at least one expected page for every covered question, and tests the evaluator with valid, incomplete, invented, and no-coverage answers.

To add a question: add an entry to `docs/qa/asistente-soporte/preguntas.json` with the wiki page that contains the answer and run `python -m pytest tests/test_asistente_soporte.py -q`. No figures, steps, or pages are invented.

## Disable and enable

- **Turn off:** in `/plataforma → Assistant settings`, uncheck **Assistant enabled** and save. The dialog warns when opened and shows no composer and no model call.
- **Turn on:** check **Assistant enabled** and save. If there is no saved key and no `VIE_AGENTE_API_KEY`, the panel keeps the **No API key** notice and the assistant responds unavailable.
- **API key:** enter the OpenCode Go key and save; it is stored encrypted and replaces the previous key. Leave the field empty to keep the saved key. Press **Remove saved key** to delete it; if `VIE_AGENTE_API_KEY` exists, it is used as a fallback.
- **Limit:** enter an integer between 0 and 1,000,000; `0` or empty means unlimited.
