**Idioma / Language:** [Español](asistente-de-soporte) | English | [Português](asistente-de-soporte-pt) | [Français](asistente-de-soporte-fr)

# Support assistant

**App examples:** every described feature includes real app screenshots in this language; the support assistant can return them in its answers.

The app's floating button includes **Support assistant**, available to any signed-in account on screens that show the floating menu (it does not appear on login, invitation, `/soporte`, or `/admin/soporte`). It opens a dialog to answer usage questions without leaving the app. The floating menu appears on every signed-in screen with active access (or platform superadministration), except `/soporte`, the two-factor backup codes, and screens blocked by an expired subscription; on `/admin/soporte` the menu remains available without the assistant.

![Support assistant dialog with an answer, wiki references and an example app image.](asistente-dialogo-en.webp)

*App example: Support assistant dialog with an answer, wiki references and an example app image.*

## How to use it

1. Tap the floating button and choose **Support assistant**.
2. Write your question in the footer field. The microphone, photo, and send icons share the same composer. With a keyboard, `Enter` sends and `Shift+Enter` inserts a line break.
3. While the assistant answers, **Thinking…** appears with animated dots. The answer is formatted with paragraphs, bold, lists, code, and wiki links; any HTML in the response is shown as text.
4. The answer includes links to the VIE wiki pages that support it. If the wiki does not cover the question, the assistant says so and offers the link to `/soporte`.
5. On desktop, the bottom-right handle resizes the dialog with the pointer or the keyboard (arrow keys change 16 px, `Shift` + arrow 48 px, and `Home` resets); the browser remembers the size. On mobile the dialog fills the screen and the composer stays fixed at the bottom.
6. Close the dialog with **✕**, **Close**, or `Escape`.

The **Support** link remains visible inside the dialog. The assistant only guides app usage; to report an error or request a change, use the `/soporte` form. If the system has reduced motion enabled, animations do not play.

![Support assistant dialog with an answer, wiki references and an example app image.](asistente-dialogo-en.webp)

*App example: Support assistant dialog with an answer, wiki references and an example app image.*

## Voice and photos

- **Dictate the question:** the composer's microphone icon uses the browser's speech recognition (Web Speech API) when available and lights up while listening. Dictated text is inserted into the field, can be edited before sending, and no audio is recorded or sent; the microphone requires HTTPS or `localhost`. If the browser does not support it, the button is disabled with a visible notice; if permission is denied, the dialog says so and lets you type normally.
- **Photos:** the photo icon attaches up to **3 JPEG, PNG, or WebP photos**, **2 MB each** and **6 MB total**, with preview and a **Remove** button. The limits and types text appears when photos are selected or on an error, not permanently. The server verifies the real MIME and content with Pillow, re-encodes images to strip metadata, and does not store them. The model receives photos only if the platform configured a vision-capable model (`VIE_AGENTE_VISION=1`); otherwise it shows a notice, does not analyze the images, and keeps them for the Support draft.
- **Support handoff:** the **Continue in Support** link in the dialog opens `/soporte` with a `sessionStorage` draft containing the question, last answer or notice, cited references, attached photos if they fit, and the language. Nothing is published automatically: the person reviews the form and checks consent; the draft is cleared when loaded into Support or after a successful submission and expires after 30 minutes. If `sessionStorage` quota omits the photos, the form warns so they can be attached again.

![Support assistant with an attached photo, preview, Remove button and notice that the model does not analyze photos.](asistente-fotos-en.webp)

*App example: Support assistant with an attached photo, preview, Remove button and notice that the model does not analyze photos.*

## Availability and daily limit

- **Disabled:** if platform superadministration turned the assistant off, the dialog shows a persistent notice and hides the question field.
- **No quota:** the daily limit is **global across the whole platform** and resets at midnight UTC. When exhausted, the dialog warns that the daily quota is used up, keeps the typed text for copying, and offers `/soporte`. The question is not sent to the model.
- **Not configured:** if there is no API key saved in the panel and no `VIE_AGENTE_API_KEY` in the environment, the assistant responds unavailable and points to `/soporte`.
- **Wiki unavailable:** if the wiki cannot be read and there is no cached copy, the app shows a controlled error with a `/soporte` link instead of inventing an answer.

The state is checked when the dialog opens, so a configuration change or quota reset shows up when reopening it. The request counter is stored in the database and survives restarts and sign-outs.

![Global assistant settings: active switch, encrypted API key and daily limit.](plataforma-asistente-config-en.webp)

*App example: Global assistant settings: active switch, encrypted API key and daily limit.*

## Privacy

The assistant does not read or return private data about residents, visits, packages, documents, or accounts. Only the question written by the person, photos they attach when the model supports vision, and excerpts from public VIE wiki pages are sent to the model provider. Dictation sends and stores no audio; photos are not stored on the server, and the Support draft lives only in the browser session until the form is submitted with consent. The assistant performs no actions in the app.

![Support assistant with an attached photo, preview, Remove button and notice that the model does not analyze photos.](asistente-fotos-en.webp)

*App example: Support assistant with an attached photo, preview, Remove button and notice that the model does not analyze photos.*

## Answer sources

The only allowed source is VIE's GitHub wiki (`https://github.com/mapacho314/VIE/wiki`). The app reads the published wiki pages directly, without a fixed index: a new or edited page is available as soon as synchronization publishes it to the wiki branch (the read cache lasts at most 60 seconds). Source pages live in `docs/wiki/` and are published by the repository workflow; the rule is in [`docs/wiki-publicacion.md`](https://github.com/mapacho314/VIE/blob/main/docs/wiki-publicacion.md).

The assistant prefers the wiki pages in the active interface language (`*-en.md`, `*-pt.md`, `*-fr.md`, or the base pages in Spanish); if the active language has no matching pages, it falls back to the Spanish pages and, if those do not exist either, to the available ones. The model is instructed to answer in the active language, and the references it returns are validated on the server against the real wiki pages. Any nonexistent page is discarded; if no real page supports the answer, the no-coverage notice with a `/soporte` link is shown.

![Support assistant dialog with an answer, wiki references and an example app image.](asistente-dialogo-en.webp)

*App example: Support assistant dialog with an answer, wiki references and an example app image.*

## App images

When the wiki page supporting the answer includes real screenshots, the assistant can show up to three app images in the dialog, in addition to page links. Images are served from the same instance (`/api/asistente/imagen/<archivo>`) after validating that the file exists on a cited page; images are never invented and external paths are not used. Clicking an image opens it at natural size in the app's enlarged viewer; the “+”/“−” button or a click on the image toggles zoom, you can scroll or use the arrow keys to pan, and you close it with the close button, the backdrop, or Escape. For example, for more than 10 communities the wiki shows the sales notice, the CSV preview, the result with links, and the payment links dialog.

![Support assistant dialog with an answer, wiki references and an example app image.](asistente-dialogo-en.webp)

*App example: Support assistant dialog with an answer, wiki references and an example app image.*

![Support assistant with an attached photo, preview, Remove button and notice that the model does not analyze photos.](asistente-fotos-en.webp)

*App example: Support assistant with an attached photo, preview, Remove button and notice that the model does not analyze photos.*

## Building-owned key (administration)

Each building's administration can open `/admin/asistente` from the administration menu or from the **Assistant usage and costs** card on `/admin`. Until it saves its own key, the building inherits the platform key, budget, and limits, and the page shows the inherited state.

When an **OpenCode Go API key** is saved or replaced, it is stored encrypted with `VIE_CREDENTIALS_KEY`, is never shown or filled in automatically, and the building's questions start using that key and its own monthly budget (tokens and USD), per-model prices with fallback to the global ones, dynamic allowance, delays/threshold, and hard budget. The API key field has an eye button inside the field on the right that shows or hides what is typed on mobile and desktop; it never preloads the saved key. The Assistant usage and costs panel shows only that building's usage: spend, remaining, projection, daily series, usage by user, recent events, and JSON/CSV export with a revocable token scoped to the building. In the daily series, the X axis selects date labels to avoid overlap and keeps the start and end of the period visible.

The platform-wide switch remains the master control: if the superadministration disables the assistant, the own key cannot re-enable it. If the own key cannot be decrypted, the building's assistant becomes unavailable and the platform key is not used instead; replace or remove the key. Removing the key returns the building to platform inheritance and revokes its export token. The per-person daily limit and individual adjustments remain a global superadmin policy and are not edited on this page. The technical guide is in [`docs/asistente-soporte-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/asistente-soporte-en.md).

![Community support assistant usage and cost panel with summary, daily series, users and own key.](admin-asistente-en.webp)

*App example: Community support assistant usage and cost panel with summary, daily series, users and own key.*

![Community assistant cost settings: budget, prices, dynamic allowance and hard budget.](admin-asistente-config-en.webp)

*App example: Community assistant cost settings: budget, prices, dynamic allowance and hard budget.*

## Platform settings

Platform superadministration controls the assistant from `/plataforma → Assistant settings`:

- **Assistant enabled:** switch to enable or disable it across the whole platform.
- **OpenCode Go API key:** password field to save or replace the provider key. It is stored encrypted with `VIE_CREDENTIALS_KEY`, never shown, and takes priority over `VIE_AGENTE_API_KEY`. If a key is already saved, leaving the field empty keeps it; **Remove saved key** deletes it after confirmation. If `VIE_CREDENTIALS_KEY` is missing or the saved key cannot be decrypted, the panel warns and asks to save it again or remove it; the environment fallback keeps working.
- **Daily request limit:** integer between 0 and 1,000,000. `0` or empty means no limit. The panel shows how many requests have been made on the current UTC day and the **Configured**, **Configured (environment)** or **No API key** chips as appropriate.

Changes are recorded in the application log with the author and previous/new values. The technical guide, environment variables, and evaluation procedure are in [`docs/asistente-soporte-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/asistente-soporte-en.md).

![Global assistant settings: active switch, encrypted API key and daily limit.](plataforma-asistente-config-en.webp)

*App example: Global assistant settings: active switch, encrypted API key and daily limit.*

![Global assistant usage and costs with spend, remaining, projection, series and budget.](plataforma-asistente-uso-en.webp)

*App example: Global assistant usage and costs with spend, remaining, projection, series and budget.*
