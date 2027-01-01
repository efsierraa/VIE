**Idioma / Language:** [Español](soporte) | English | [Português](soporte-pt) | [Français](soporte-fr)

# Support

**App examples:** every described feature includes real app screenshots in this language; the support assistant can return them in its answers.

Any authenticated account can send a report from `/soporte` to report an error, suggestion, or other problem. The report is published as an issue in the project's GitHub repository, with the context needed to reproduce it.

![Support form /soporte to send an error, suggestion or other report with attachments and consent.](soporte-en.webp)

*App example: Support form /soporte to send an error, suggestion or other report with attachments and consent.*

## Sending a report

1. Open `/soporte` and choose the type: **error**, **suggestion**, or **other**.
2. Write a title and description; attach up to 4 images or videos if needed. **Take photo** opens the camera with preview on desktop and uses the native camera on mobile; you can also choose a file. On desktop the dialog requests the camera chosen in **Camera settings** (the dialog exists in `/guarda`, `/guarda/paquetes`, `/admin/historial` via the floating menu, and `/developer`; on `/soporte` it is an inline button next to the photo controls, and this screen has no floating menu or assistant; `/admin/soporte` has no camera settings; the preference is shared in this browser) and, if it is not available, uses the automatic camera with a warning and keeps the preference; on mobile the native picker does not accept `deviceId`.
3. Check the consent box. Without it, the app rejects the submission.
4. Submit the form.

The app completes the context: community, role and user, screen, deployed version, browser, and date. The report is saved before attempting to publish it, so it is not lost if GitHub is not configured or fails.

![Support form /soporte to send an error, suggestion or other report with attachments and consent.](soporte-en.webp)

*App example: Support form /soporte to send an error, suggestion or other report with attachments and consent.*

![Support form prefilled from the assistant with the question, answer, references and an attached photo.](soporte-handoff-en.webp)

*App example: Support form prefilled from the assistant with the question, answer, references and an attached photo.*

![Camera settings dialog to choose the camera, burst stabilization and AI restoration.](configuracion-camara-en.webp)

*App example: Camera settings dialog to choose the camera, burst stabilization and AI restoration.*

## Limits

| Data | Limit |
|---|---|
| Type | `error`, `sugerencia`, or `otro`. |
| Title | 5 to 160 characters. |
| Description | 20 to 6000 characters. |
| Attachments per report | 4. |
| PNG, JPEG, or WebP image | 5 MB each; verified with Pillow. |
| WebM, MP4, or MOV video | 15 MB each. |
| Total attachments | 25 MB. |
| Reports per account | 5 per hour. |

The complete form submission cannot exceed 32 MiB; if it does, the app responds `413` without saving the report.

![Support form /soporte to send an error, suggestion or other report with attachments and consent.](soporte-en.webp)

*App example: Support form /soporte to send an error, suggestion or other report with attachments and consent.*

## Privacy

- **The issue and its attachments are public.** Do not attach passwords, identity documents, or third-party data; the app cannot detect them and the warning and your review before sending are the barrier.
- `@` mentions in the title and description are neutralized so GitHub does not notify anyone.
- Files are stored outside `app/static`, with a random name, and downloading them requires an administration session for the same community (or superadministration).
- If reports belong to an account on a free trial, the day-30 purge sweep deletes local reports and attachments along with the community's data; issues and assets already published on GitHub remain public and are not deleted automatically.
- `page_url` and the user-agent are truncated; the path is stored relative, without a domain.

![Support form prefilled from the assistant with the question, answer, references and an attached photo.](soporte-handoff-en.webp)

*App example: Support form prefilled from the assistant with the question, answer, references and an attached photo.*

## States and retry

```mermaid
stateDiagram-v2
  [*] --> enviado: Issue created in GitHub
  [*] --> pendiente: No token or configuration
  [*] --> error: Issue creation failed
  pendiente --> enviado: Administration retries
  error --> enviado: Administration retries
```

| State | What it means |
|---|---|
| `pendiente` | The report is saved; the GitHub token or configuration is missing. |
| `error` | The issue could not be created; the detail is saved, truncated, and without the token. |
| `enviado` | The issue exists; `issue_number` and `issue_url` point to it. |

An attachment release failure does not prevent creating the issue: the issue is created anyway with a note in the body about attachments that could not be published. An invalid submission responds 4xx and saves nothing.

Administration reviews the community's reports in `/admin/soporte` and retries those that are `pendiente` or `error`. If a report is already `enviado`, retry returns its current state without creating another issue; attachments already published are not uploaded again. The reports list shows the total, "Page X of Y," and a direct page jump.

![Screen /admin/soporte with the community reports and the action to retry publishing them.](admin-soporte-en.webp)

*App example: Screen /admin/soporte with the community reports and the action to retry publishing them.*

## Support assistant

The app's floating button includes **Support assistant**, a dialog for usage questions that answers from the VIE wiki as its only source and cites the pages used. If the wiki does not cover the question, the assistant is disabled or out of quota, or the model or wiki fails, the **Continue in Support** link opens this form with a draft of the question, last answer or notice, references, attached photos if they fit, and the language. Nothing is published automatically: review the text, attach anything missing, and check the consent box before sending; the draft is cleared after a successful submission. The assistant only guides: it does not report errors or access resident, visit, or package data. Details in [Support assistant](asistente-de-soporte-en).

![Support assistant dialog with an answer, wiki references and an example app image.](asistente-dialogo-en.webp)

*App example: Support assistant dialog with an answer, wiki references and an example app image.*

![Support form prefilled from the assistant with the question, answer, references and an attached photo.](soporte-handoff-en.webp)

*App example: Support form prefilled from the assistant with the question, answer, references and an attached photo.*

## Publication configuration

Publication requires `VIE_GITHUB_TOKEN` in the app environment, with **Issues: Read and write** and **Contents: Read and write** permissions on `mapacho314/VIE` (or `repo` in a classic token). The repository is configured with `VIE_GITHUB_REPO` (default `mapacho314/VIE`). The token is read on each call and is never written to logs or the error field.

Without a token, reports remain `pendiente` and administration retries them once publication is configured. The full guide for permissions, the `feedback-media` release, and diagnostics lives only in the repository: [`docs/soporte-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/soporte-en.md).

![Screen /admin/soporte with the community reports and the action to retry publishing them.](admin-soporte-en.webp)

*App example: Screen /admin/soporte with the community reports and the action to retry publishing them.*
