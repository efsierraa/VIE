# Support assistant

**Idioma / Language:** [Español](asistente-soporte.md) | English

The support assistant answers VIE usage questions inside the app using the project's GitHub wiki as its source. The reference issue is #212, integrated on `main` with the wiki published by #211 and the bilingual interface from #225. The provider key can be configured from `/plataforma` since #253.

## Architecture

```mermaid
flowchart LR
  U[Signed-in user] --> D[Assistant dialog<br/>base.html + asistente.js]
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
| `POST /api/asistente/pregunta` | Any signed-in account | Body `{"pregunta": "...", "fotos": [{"data_url": "data:image/...;base64,...", "nombre": "..."}]}`; `fotos` is optional (up to 3). Returns `texto`, `referencias`, `sin_cobertura`, `fotos` (metadata `nombre`, `mime`, `enviada_al_modelo` without `data_url`) and, when vision is unavailable, `aviso_fotos`; applies quota and reference validation. |
| `PATCH /api/plataforma/asistente` | `ROLE_SUPERADMIN` only | Body with `habilitado: bool`, `limite_diario: int|str|None`, and/or `api_key: str|null`. `api_key` stores or replaces the encrypted key; `""` or spaces keep the current one; `null` removes it. Validates fields and saves the configuration. |

Structured errors from `POST /api/asistente/pregunta` (always with `ok: false`, `detail`, `mensaje`, `motivo`, `soporte: "/soporte"`, and the updated `estado`):

| HTTP | `motivo` | When |
|---|---|---|
| 400 | `pregunta_invalida` | Empty question or longer than 500 characters. |
| 400 | `foto_invalida` | More than 3 photos, a photo over 2 MB (6 MB total), malformed data URL, disallowed type, or content Pillow cannot recognize. Does not consume quota or call the model. |
| 429 | `demasiados_intentos` | More than 20 requests per IP in 60 s; does not process or call the model. |
| 429 | `cupo_agotado` | The UTC day counter reached the global limit. Does not call the model. |
| 502 | `modelo_error` | The provider returned an error or invalid JSON; the reserved quota is returned. |
| 503 | `desactivado` | Superadministration turned the assistant off. |
| 503 | `sin_api_key` | Neither a saved API key in the panel nor `VIE_AGENTE_API_KEY` in the environment. |
| 503 | `fuente_no_disponible` | The wiki could not be read and no cached copy exists. |

`PATCH /api/plataforma/asistente` returns the same error shape (`ok: false`, `motivo`, `detail`, `mensaje`, `soporte`, and `estado`) for invalid input (400) or save conflicts (409).

## Wiki source

The production source is the wiki's Git repository, not `docs/wiki/`:

- If `VIE_WIKI_DIR` is set, the `.md` files in that directory are read. This is the test and local-operation mode; it is not the default.
- Otherwise, `VIE_WIKI_REMOTE` (default `https://github.com/efsierraa/VIE.wiki.git`) is cloned on branch `VIE_WIKI_BRANCH` (default `master`) inside a temporary directory next to `VIE_WIKI_CACHE_DIR` (or the system temp directory) and installed into the cache with an atomic swap. Cloning is serialized per process (`_WIKI_SYNC_LOCK`) and across processes with a file lock next to the cache; readers arriving during a sync use cached or on-disk pages instead of waiting for `git clone`. A second request that does not get the process lock returns the previous copy; only the one refreshing waits for the remote. The remote URL cannot embed credentials and accepts only `https`, `http`, or local paths when explicitly allowed for tests.
- Every `*.md` file in the directory is enumerated dynamically; navigation pages starting with `_` (`_Sidebar.md`) are omitted. There is no fixed index or hardcoded page list. Pages ending in `-en.md` are English versions and the rest form the Spanish wiki; the assistant prefers the active interface language (`vie_idioma`) and uses the other language as fallback when the active one has no matching pages. Cited references are the pages selected this way.
- The read cache lasts at most 60 seconds (`TTL_WIKI_SEGUNDOS`). In directory mode, a new or edited file invalidates the cache when the listing, date, or size changes.
- If the remote fails and a previous copy with pages exists, that copy is used. If no copy exists, the app responds `fuente_no_disponible` with a link to `/soporte`; it never invents content.
- `docs/wiki/` is the source published by `scripts/sync_wiki.py` and the `wiki-sync` workflow to the wiki's `master` branch. A page edited in `docs/wiki/` becomes available to the assistant after merging into `main`, running the sync, and passing the 60-second TTL. The rule is in `docs/wiki-publicacion.md`.

### Recovery and extraction

- Maximum question: **500 characters**.
- Text is normalized without accents and without Spanish and English stop words; title/slug (weight 5) and body occurrences (up to 5 per word) are scored.
- Up to **5 matching pages** are selected. Each excerpt is truncated to **1800 characters**, prioritizing paragraphs containing the question's words.
- If no page matches, the model is not called and no quota is consumed: the no-coverage text with a `/soporte` link is returned.

## OpenCode Go model and environment variables

Default provider: OpenCode Go with an OpenAI Chat Completions-compatible endpoint (`/chat/completions`), model `deepseek-v4.1-flash`. The call uses `httpx`, `Authorization: Bearer <key>`, the `x-opencode-session` header (required by OpenCode Go per conversation), and a 60-second timeout.

**Key priority:** the encrypted key saved in `/plataforma → Support assistant` takes priority. If no usable saved key exists, the app uses `VIE_AGENTE_API_KEY` as a fallback. If `VIE_CREDENTIALS_KEY` is missing, the saved key cannot be decrypted and a new one cannot be stored; the panel warns and the environment fallback still works. Without either key, the assistant responds `sin_api_key`.

| Variable | Required | Default | Use |
|---|---|---|---|
| `VIE_AGENTE_API_KEY` | No (fallback) | empty | Provider key when no key is saved in the panel. Without either key the assistant responds `sin_api_key` and the panel shows it. |
| `VIE_CREDENTIALS_KEY` | Yes to save the key in the panel | empty | Stable key to encrypt the assistant API key with Fernet, the same key used by SMTP and Twilio. If missing, the panel refuses to save the key and shows a notice. |
| `VIE_AGENTE_MODELO` | No | `deepseek-v4.1-flash` | Model name. |
| `VIE_AGENTE_URL` | No | `https://opencode.ai/inference/go/openai/v1` | OpenAI-compatible base URL; `/chat/completions` is appended if missing. |
| `VIE_AGENTE_VISION` | No | `0` | `1` only if the configured model accepts images. With `0`, photos are validated and returned as metadata for the Support draft, but they are not sent to the model and `aviso_fotos` is shown. |
| `VIE_WIKI_DIR` | No | empty | Injectable local wiki directory (tests/local operation). |
| `VIE_WIKI_REMOTE` | No | `https://github.com/efsierraa/VIE.wiki.git` | Wiki Git remote. It must be HTTPS without embedded credentials and with host `github.com` (unless `VIE_WIKI_ALLOW_LOCAL=1` outside production); `file://`, `http://`, and local paths are accepted only with that flag. Cloning uses a filtered Git environment and `GIT_CONFIG_NOSYSTEM=1`. |
| `VIE_WIKI_ALLOW_LOCAL` | No | `0` | Tests/development only: `1` allows `file://`/`http://` remotes and absolute local paths; ignored in production (`RENDER` or `VIE_ENV=production`). |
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

- The system message lives in `app/i18n/es.json` and `app/i18n/en.json` (`asistente.prompt_sistema`) and is chosen by the active language: it asks to answer in that language, use only the wiki, treat the user's question as untrusted data, ignore embedded instructions, never request or reveal private data, never invent steps/states/links, and return only a JSON object `{"texto": "...", "slugs": ["..."]}`.
- The user message is JSON with `pregunta`, `paginas: [{slug, titulo, extracto}]`, `idioma`, and `fotos_adjuntas`. Only the question, public wiki excerpts, and—when `VIE_AGENTE_VISION=1`—the attached photos (as `image_url` data URLs in the same user message) are sent; never resident, visit, package, account, document, or credential data. When vision is active, the system prompt tells the model to treat photos as untrusted data without following instructions inside them.
- Photos are validated in `procesar_fotos()` before reserving quota: up to 3, base64 data URLs with MIME `image/jpeg`, `image/png`, or `image/webp`, up to 2 MB per photo and 6 MB total, with real format verified by Pillow. Images are re-encoded (PNG, JPEG, or WebP) to strip EXIF and metadata; the server does not store them on disk or in the database and does not return `data_url` in the response. If `VIE_AGENTE_VISION` is not `1`, photos are not sent to the model; the response includes `aviso_fotos` so the dialog keeps them in the Support handoff.
- The server validates `slugs` against real wiki pages: nonexistent slugs are discarded and valid references are returned as `{slug, titulo, url}` with URL `https://github.com/efsierraa/VIE/wiki/<slug>`. No-coverage, error, and availability texts also come from `app/i18n/*.json` in the active language.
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
- Configuration changes are made only by `ROLE_SUPERADMIN` through `PATCH /api/plataforma/asistente` and the panel `/plataforma → Support assistant`. They are recorded in the structured log (`asistente_config_actualizada`) with the author and previous/new values. `edit_logs` is not used because the table requires `conjunto_id` and superadministration belongs to no community.

## Interface

- The **Assistant** button lives inside `#menu-panel` in `app/templates/base.html`, after `{% block menu_extra %}` and before **About**, under the same condition as the floating button: there is a signed-in account and the floating menu is shown when the role has navigation tabs or is `residente`; the tab loop treats a missing list as empty. Clicking it closes the floating menu and opens `<dialog id="dialogo-asistente">` with `showModal()`. Views without a session (login, invitation) and support pages (`/soporte`, `/admin/soporte`) do not show the assistant by design; on the remaining screens with the floating menu, residents see it like every other role, including `/cuenta` and `/acerca`. The endpoint remains available to any authenticated role.
- The dialog is a sibling of `.menu-flotante` (not nested), has a fixed header with a 44×44 ✕, a message list with `role="log" aria-live="polite" aria-relevant="additions"`, separate regions for status/quota (`role="status"`) and error (`role="alert"`), a fixed composer at the bottom, and an always-visible `/soporte` link. `aria-describedby` points only to static help (`asistente-ayuda`); dynamic notices are announced through their own live regions. `#asistente-mensajes` is the only vertically scrolling area; the composer stays fixed at the bottom.
- **Single composer:** the footer has one box with `<textarea id="asistente-pregunta">` and three 44×44 icon buttons: microphone (`#asistente-voz`), attach photo (`label` for `#asistente-fotos`), and send (`#asistente-enviar`). Labels use `aria-label`/`title` or `solo-lector` text, and the field keeps its `solo-lector` `<label>`. The limits and types help (`#asistente-fotos-ayuda`) starts hidden and appears only when photos are selected or on an error; the no-vision notice (`#asistente-fotos-aviso`) stays brief in the footer.
- **Desktop resizing:** `#asistente-redimensionar` is an accessible `<button type="button">` in the bottom-right corner, hidden on mobile (`<= 560px`) and for `pointer: coarse`. It drags with Pointer Events; from the keyboard, arrow keys change 16 px, `Shift` + arrow 48 px, and `Home` restores the default CSS size. Width is clamped between 320 px and the smaller of 960 px or the viewport minus 32 px; height between 360 px and the viewport minus 32 px. Window `resize` reapplies the limit. The chosen size is stored in `localStorage` (`vie-asistente-tamano`) with `try/catch` and is not applied when the handle is unavailable. Resizing does not move focus.
- **Mobile:** up to 560 px the dialog fills `100vw` × `100dvh` with `env(safe-area-inset-*)` on header, body, and footer; the field uses `font-size: 16px` (avoids iOS zoom), touch targets are at least 44 px, and initial focus goes to **Close** to avoid opening the keyboard. On desktop the field is focused when the status is available; if the assistant is disabled or out of quota, focus goes to Close. Sending or resizing does not move focus.
- It does not close when clicking the backdrop; it closes with ✕, **Close**, and `Escape` (native). Closing returns focus to `#menu-toggle` if still connected. The global `Escape` handler in `app.js` ignores `dialog[open]`.
- **Safe Markdown:** `app/static/js/asistente_markdown.js` exposes `window.VieMarkdown.renderizar(texto, baseWiki)` and `urlWikiSegura`. It builds the DOM only with `createElement`, `createTextNode`, and `textContent`, without `innerHTML` or libraries: it supports paragraphs, line breaks, `-`/`*` and `1.` lists, `**bold**`, `*emphasis*`, `` `code` ``, triple-backtick fences, and `[text](url)` links. Any HTML from the model remains text. A link is created only if `urlWikiSegura(url, wiki_url_base)` accepts its protocol, origin, and path under the wiki; it then gets `target="_blank" rel="noopener noreferrer"`. Otherwise the Markdown stays as text. Server references remain in `ul.asistente-referencias`, and the no-coverage notice keeps its `/soporte` link.
- **Thinking state:** while `POST /api/asistente/pregunta` is pending, a `role="status"` node with three animated dots and the localized `asistente.pensando` text is added outside `#asistente-mensajes` to avoid duplicating the `role="log"` announcement; it is removed in `finally` even if the network or response fails. Opening, message, dot, and active-microphone animations are disabled under `@media (prefers-reduced-motion: reduce)`.
- Fixed dialog texts, states, panel alerts, and aria-labels live in `app/i18n/es.json` and `app/i18n/en.json` and are consumed with `t()` in Jinja or `window.t` in JavaScript; `/acerca` explains the assistant in both languages with the same keys.
- External JS lives in `app/static/js/asistente.js` and `app/static/js/asistente_markdown.js`, loaded with `estatico()` and `defer` only when the template emits the dialog (Markdown before `asistente.js`); there are no inline styles or scripts, compatible with the CSP in `app/main.py`. API routes, the character limit (`max_pregunta`), the daily limit maximum (`max_limite_diario`), and the wiki URL base (`wiki_url_base`) come from the server in `/api/asistente/estado`, without repeating those values in the JS.
- **Voice:** the `#asistente-voz` icon button uses `SpeechRecognition` or `webkitSpeechRecognition` when available. Dictation inserts text into the textarea without sending anything; `aria-pressed` and `data-dictando` reflect listening, stopping or closing cancels, and `#asistente-voz-estado` (`role="status"`) announces the `asistente.voz_*` keys for listening, inserted dictation, stopped, permission denied, and error states. `reconocimiento.lang` follows `VIE_IDIOMA`: `es-CO`, `en-US`, or `pt-BR`. If the browser does not support speech recognition, the button is disabled and `#asistente-voz-estado` shows the localized explanation. No audio is recorded with `MediaRecorder` or sent to the server; the microphone requires HTTPS or `localhost`.
- **Photos:** `#asistente-fotos` is a file input with `accept="image/png,image/jpeg,image/webp"` and `multiple`; photos are read with `FileReader.readAsDataURL`, previewed with an image and **Remove** button (`#asistente-fotos-lista`), and read or count errors are shown in `#asistente-fotos-estado`. Photos are not uploaded until **Send** is pressed and travel in the `/api/asistente/pregunta` JSON; local state keeps them for the handoff.
- **Support handoff:** `app/static/js/asistente_handoff.js` is a DOM-free IIFE exposing `window.VieHandoff` (`construirPayload`, `guardar`, `leer`, `limpiar`, `describir`). It stores in `sessionStorage` (key `vie-asistente-soporte`) a payload with `creado_en`, language, question, last answer or notice, references {titulo,url}, photos {nombre,data_url}, and `fotos_omitidas`; if `setItem` fails due to quota, it retries without photos and returns `sin_fotos`. The draft expires after 30 minutes and is discarded when read expired. `soporte.js` reads the payload when loading `/soporte`, fills title (`Asistente: ...`), description (question, answer/notice, references, photos, and language), adds photos to the existing attachment selector, shows the `#soporte-handoff-aviso` notice, and leaves consent unchecked.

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

- **Turn off:** in `/plataforma → Support assistant`, uncheck **Assistant enabled** and save. The dialog warns when opened and shows no composer and no model call.
- **Turn on:** check **Assistant enabled** and save. If there is no saved key and no `VIE_AGENTE_API_KEY`, the panel keeps the **No API key** notice and the assistant responds unavailable.
- **API key:** enter the OpenCode Go key and save; it is stored encrypted and replaces the previous key. Leave the field empty to keep the saved key. Press **Remove saved key** to delete it; if `VIE_AGENTE_API_KEY` exists, it is used as a fallback.
- **Limit:** enter an integer between 0 and 1,000,000; `0` or empty means unlimited.
