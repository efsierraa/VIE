# Support: reports with screenshots and videos

[Español](soporte.md) | English | [Português](soporte-pt.md) | [Français](soporte-fr.md)

Any authenticated account can report an error, suggestion, or other problem from `/soporte`, with up to 4 images or videos. The app saves the report and its attachments before attempting to publish it; if GitHub is not configured or fails, the report is not lost and administration retries it from `/admin/soporte`.

The issue is created in the configured repository with the context needed to reproduce the problem: type, community, role and user, screen, deployed version, browser, and date.

## Flow

1. The person fills in type, title, description, and attachments, and authorizes publication. Without that checkbox, the API rejects the submission.
2. The API validates the content and files, saves the `Feedback` and its `FeedbackAttachment` records in the database, and writes the files to `VIE_FEEDBACK_DIR`.
3. If there is a token, `app/github_issues.py` reuses or creates the `feedback-media` release, uploads attachments as assets, and creates the issue.
4. If the report was saved, the response arrives with `200`: `estado` is `enviado`, `pendiente`, or `error`, and `issue_url` stays empty until the issue exists. An invalid submission responds `4xx` and saves nothing.

In the attachments field, **Take photo** opens the camera with preview on desktop (**Capture photo** delivers a JPEG of the frame) or uses the native camera on mobile; **Choose file** is also available. On desktop the dialog requests the camera saved in **Camera settings** (that dialog exists in `/guarda`, `/guarda/paquetes`, and `/developer`, but the preference is shared in this browser); if it is not available, it uses the automatic camera, warns about it, and keeps the preference. On mobile the native picker does not accept `deviceId`. The current compression does not change: an image over 5 MB is resized before sending.

A failure creating the issue leaves the report in `error`. A release or asset failure does **not** leave it in `error`: the issue is created anyway and the body includes a note with attachments that could not be published.

## Enable publication

### GitHub token

The token needs permissions on the repository where issues are published:

| Token type | Permissions |
|---|---|
| Fine-grained | Access to repository `mapacho314/VIE`; **Issues: Read and write** and **Contents: Read and write** (release assets use Contents) |
| Classic | `repo`; if the repository is public, `public_repo` is enough |

Configure `VIE_GITHUB_TOKEN` in the environment. On Railway it is a service variable; locally, in `.env`. The token is read on each call and is never written to logs or to the report's `error` field.

`VIE_GITHUB_REPO` defines the repository and defaults to `mapacho314/VIE`. `VIE_GITHUB_API_URL` and `VIE_GITHUB_UPLOADS_URL` exist to point at a test server; in production they keep their default values (`https://api.github.com` and `https://uploads.github.com`).

### Attachments release

The module looks for the release by tag `feedback-media`. If it does not exist, it creates it as a *prerelease* with name "Adjuntos de soporte" and body "Capturas y videos de reportes.". Each asset is uploaded with the attachment MIME and name `<short uuid>-<sanitized original name>`, so two files with the same name do not collide.

The asset's public URL is stored in `public_url`. A retry uploads only attachments that do not have it yet, so already published assets are not duplicated.

## Privacy

- The issue and assets are **public**. The form warns about this and requires explicit consent on every submission.
- The description is published as-is, except for mentions: every `@` is replaced by `@` plus a zero-width space so GitHub does not notify anyone. The issue title receives the same treatment.
- Do not attach passwords, identity documents, or third-party data. The app cannot detect them; the warning and review before sending are the barrier.
- Files live in `VIE_FEEDBACK_DIR`, outside `app/static`, with a random 32-character hexadecimal name and an extension derived from the MIME. Downloading requires an administration session for the same community; the superadministrator can download those from any community.
- `page_url` and the user-agent are truncated before saving. The path is stored relative, without a domain.

## Limits

| Data | Limit |
|---|---|
| Type | `error`, `sugerencia`, or `otro` |
| Title | 5 to 160 characters |
| Description | 20 to 6000 characters |
| Attachments per report | 4 |
| PNG, JPEG, or WebP image | 5 MB each; verified with Pillow |
| WebM, MP4, or MOV video | 15 MB each |
| Total attachments | 25 MB |
| Reports per account | 5 per hour |

The saved file extension comes from the declared, allowed MIME, never from the original name. Files are read in 64 KiB chunks and the upload is cut off with `413` as soon as a file or the total exceeds its limit.

## States and retry

| State | What it means |
|---|---|
| `pendiente` | The report is saved; the token or configuration is missing. |
| `error` | The issue could not be created. The detail stays in `error`, truncated to 2000 characters. |
| `enviado` | The issue exists; `issue_number` and `issue_url` point to it. |

Administration retries from `/admin/soporte` or with `POST /api/admin/feedback/{uuid}/reintentar`. If the report is already `enviado`, the call returns its current state without creating another issue. Assets that already have `public_url` are not uploaded again.

## Endpoints

| Method and route | Role | What it does |
|---|---|---|
| `POST /api/feedback` | Any authenticated account | Receives the multipart, saves the report and its attachments, and attempts to publish it |
| `GET /api/admin/feedback` | Admin or superadministrator | Lists up to 200 reports, newest first; admin sees only their community |
| `POST /api/admin/feedback/{uuid}/reintentar` | Admin or superadministrator | Retries publication of a report in scope |
| `GET /api/feedback/{uuid}/adjunto/{adjunto_uuid}` | Admin or superadministrator | Downloads the attachment if the report is in scope |

## Diagnostics

1. Check `status` and `error` on the report. The saved message is the latest GitHub failure, without the token and truncated.
2. **401**: the token is invalid or expired. Generate another and update the variable.
3. **403**: the token lacks permissions or does not have access to the repository.
4. **404**: check `VIE_GITHUB_REPO` and that the token can see the repository. A 404 when looking up the release is normal: the module creates it afterward.
5. **Timeout or connection error**: the limit is 20 seconds per request. Check outbound access to `api.github.com` and `uploads.github.com`.
6. **Attachments are not saved**: verify that `VIE_FEEDBACK_DIR` exists or can be created and that the process has write permission.
7. **Railway deployment**: the service disk is ephemeral. A saved attachment not yet published is lost on redeploy; the issue is created anyway, with a note that it could not be uploaded. Do not use this folder as permanent storage.

To test without touching GitHub, point `VIE_GITHUB_API_URL` and `VIE_GITHUB_UPLOADS_URL` at a local server that responds with the same endpoints. The `tests/test_soporte.py` suite does this with `ThreadingHTTPServer`.

## Variables

| Variable | Description | Default |
|---|---|---|
| `VIE_GITHUB_TOKEN` | Token that publishes issues and assets | empty: reports remain pending |
| `VIE_GITHUB_REPO` | Target repository | `mapacho314/VIE` |
| `VIE_GITHUB_API_URL` | GitHub API; tests only | `https://api.github.com` |
| `VIE_GITHUB_UPLOADS_URL` | Uploads server; tests only | `https://uploads.github.com` |
| `VIE_FEEDBACK_DIR` | Local attachments folder | `data/feedback` |
| `VIE_APP_VERSION` | Version shown in the issue; if missing, `RAILWAY_GIT_COMMIT_SHA` is used | empty |

## Retention

Reports and their attachments are kept for follow-up. For paid accounts there is no automatic purge today: if the report was published, the issue and assets remain on GitHub even if the local copy is deleted. The exception is the expiry of a free trial: `purgar_pruebas_vencidas` deletes the community's local reports and attachments (including files in `VIE_FEEDBACK_DIR`) along with its data; issues and assets already published on GitHub are not deleted automatically. The owner must define a retention period and delete both sides.
