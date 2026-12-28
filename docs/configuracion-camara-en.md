# Camera settings

[Español](configuracion-camara.md) | English | [Português](configuracion-camara-pt.md) | [Français](configuracion-camara-fr.md)

The three gate and package viewers, the document camera, and the desktop photo dialog (package, document, and support) use the device camera and share the preference for which camera to use. The camera preference, the burst stabilization preference, and the experimental AI restoration preference are per device and browser, not per account; `vie_camara_id` does not send device names to the server. `/developer` captures separately save the camera reference and specifications in their encrypted metadata (see [modo-developer.md](modo-developer.md)). Stabilization applies to the scanners and the document camera; restoration applies only to the scanners. The scanners accept both QR codes and barcodes; the format of generated passes and claims is chosen in **My profile** (see [codigos-generados-en.md](codigos-generados-en.md)).

| Screen | Scanner | Use |
|---|---|---|
| `/guarda` | `#reader` | Validate visit passes and package claims (QR or barcode) |
| `/guarda/paquetes` | `#reader-guia` | Read the package tracking number (barcode; QR if the browser has `BarcodeDetector`) |
| `/guarda/paquetes` | `#reader-pkg` | Read a package claim (QR or barcode) |

The three viewers share the same camera reader (`EscaneoBarras`), image processing, zoom, and focus/quality indicator over the scanning frame.
The **document camera** (`identificacion.js`) also uses stabilization: with the mode on it builds the same burst before `jsQR`, `BarcodeDetector` (PDF417), and ZXing. In the viewers' QR fallback, `jsQR` decodes the stabilized frame. Experimental AI restoration is independent: when enabled, it applies to the already stabilized frame.

## Camera

The **Camera settings** dialog (`#dialogo-config-camara`, in `app/templates/_configuracion_camara.html`) contains:

- **Camera to scan**: **Automatic (the one chosen by the browser)** or one of the available video cameras. It is saved in `localStorage` under key `vie_camara_id` and only contains the chosen `deviceId`. In `/guarda`, `/guarda/paquetes`, `/developer`, and `/admin/historial`, the **Camera settings** action lives in the floating menu (`menu_extra`) and opens the shared dialog; `/admin/historial` shows the camera and burst stabilization and hides experimental restoration. In `/soporte`, the same action is an inline secondary button next to the photo controls that opens the dialog, and it shows only the camera (no stabilization or restoration); `/soporte` still has no floating menu or assistant. `/developer` hides the experimental restoration checkbox because the lab forces it on in memory, while stabilization remains available. `/admin/soporte` still has no camera settings because it has no camera capture. The preference is shared in this browser with the document camera and the package, document, and support photo dialog (`/guarda`, `/guarda/paquetes`, `/soporte`, and `/admin/historial`), and `/developer` also saves the reference and specifications of the camera used in each capture's metadata. On mobile the viewers and the document camera still use `getUserMedia` with this preference; only the mobile photo dialog uses the native camera (`input capture`).
- **Burst stabilization**: checkbox off by default. It is saved in `localStorage` under key `vie_estabilizacion_imagen` (`"1"` enabled, `"0"` disabled; if the key does not exist, it is disabled). With the mode on, each reading attempt in the viewers and the document camera captures 3 frames, estimates the translation between them, builds the aligned fusion, and uses the sharpest frame or the fusion if it is sharper. It works with experimental AI restoration on or off; if restoration is on, it applies to the stabilized frame. Technical details in [escaneo-barras.md](escaneo-barras.md).
- **Experimental AI restoration**: checkbox off by default. It is saved in `localStorage` under key `vie_restauracion_ia` (`"1"` enabled, `"0"` disabled; if the key does not exist, it is disabled). The preference is per device and applies to `/guarda` and `/guarda/paquetes` scanners. While disabled, the reader does not request `modelo_lector_ctc_b*.json/.bin` or `modelo_lector_ctc_d*.json/.bin`, does not run the neural networks, and does not create reading votes or consensus; the Code128 reader, image passes, and `mejorarCuadroGris` remain available. Enabling it loads the direct CTC 1D branch (networks B and D with agreement and a validation-calibrated threshold) and keeps the temporal consensus; the previous U-Net chain remains only for the one-release rollback flag.
- The **Allow camera** button, visible when the browser does not yet provide device names or identifiers.
- The **Cancel** and **Save** buttons.
- A status line (`role="status"`) and a notice (`role="alert"`) for errors or for a saved camera that is no longer available.

Changing the camera applies the next time a camera starts; it does not restart a scanner that is already open. If no camera is available or enumeration fails, **Save** remains enabled when either preference checkbox exists: it applies only those preferences and does not change `vie_camara_id`. Changing experimental restoration applies on the next reader fallback attempt, including to an open scanner. When restoration is disabled, `/guarda` and `/guarda/paquetes` show the line `#estado-restauracion`: "Restauración experimental con IA desactivada: el lector usa solo procesamiento de imágenes.". The generated code format (QR or barcode with short code and timestamp) is not configured here: building administration chooses it in **My profile** and it applies to every role in the building. QA evidence for the switch is in [docs/qa/restauracion-ia-178/README.md](qa/restauracion-ia-178/README.md).

```mermaid
flowchart TD
  A[Floating menu] -->|Camera settings| B[Open dialog]
  B --> R[Read localStorage vie_restauracion_ia and vie_estabilizacion_imagen]
  R --> C{Camera API available?}
  C -->|No| D[Ask for HTTPS or localhost]
  C -->|Yes| E[enumerateDevices]
  E --> F{Are deviceId and labels available?}
  F -->|No permission or no labels| G[Show Automatic and Allow camera]
  G -->|Allow camera| H[Temporary getUserMedia and stop tracks]
  H --> E
  F -->|List available| I[Select saved camera or Automatic]
  I -->|Save| J[localStorage vie_camara_id, vie_restauracion_ia and vie_estabilizacion_imagen]
  J --> K[Close dialog]
```

## How the scanners work

The three viewers use `iniciarEscanerAmbos()` from `porteria.js`, which opens the camera and runs the same `EscaneoBarras` reader:

- **Direct camera with native QR**: if `BarcodeDetector` exposes `qr_code`, the camera opens directly with `getUserMedia` (1920×1080 ideal, saved camera with automatic fallback), continuous focus, exposure, and white balance controls are applied, and the reader processes the `<video>` image for QR codes and barcodes. This is the same path for `#reader`, `#reader-guia`, and `#reader-pkg`.
- **QR fallback without `BarcodeDetector`**: in `#reader` and `#reader-pkg`, `html5-qrcode` owns the camera for QR codes and the same `EscaneoBarras` loop processes barcodes and updates the indicator over the `<video>`. `#reader-guia` keeps the direct camera without loading `html5-qrcode` and reads QR codes only when the browser has `BarcodeDetector`. `porteria.js` loads `html5-qrcode` from `/static/js/vendor/html5-qrcode.min.js` (self-hosted, pinned version) when the camera opens, not on page entry; the CSP allows only same-origin scripts.
- In all three cases the first reader that delivers text passes it to the existing flow; if the text is a short code or a timestamped barcode, it is sent as `code`; if it is a signed token, it is sent as `token`. The red/yellow/green indicator and reading frame are calculated from the frame image and do not wait for a reading (see [escaneo-barras.md](escaneo-barras.md)).

## Camera startup and fallback

`app/static/js/camara_dispositivo.js`, loaded in `base.html`, exposes `window.CamaraDispositivo` with reading and writing of `vie_camara_id`, `restriccionesVideoCamara(opciones, usarAutomatica, idCamara)`, and `esErrorCamaraNoDisponible(err)`. It is used by `porteria.js`, `identificacion.js`, and `foto_camara.js`. On the normal path consumers delegate to `window.CamaraDispositivo`; if the module is not loaded (for example, a cached HTML page), they use a minimal local fallback that reads `vie_camara_id`, applies `deviceId: {exact: id}` or `facingMode: {ideal: "environment"}`, and recognizes `OverconstrainedError`/`NotFoundError` by name, and only by text when there is no name.

`app/static/js/porteria.js` exposes the shared functions, which delegate to `CamaraDispositivo` when available and use that fallback if it is missing:

- `leerCamaraGuardada()` and `guardarCamaraSeleccionada(deviceId)`: read and write `vie_camara_id` with error handling (for example, private mode).
- `restauracionIaPermitida()`, `guardarPreferenciaRestauracionIa(activa)`, `actualizarEstadoRestauracion()`, and `sincronizarConfigRestauracion()`: read, save, and paint the `vie_restauracion_ia` preference through `RestauracionBarras.restauracionIaActiva()` and `guardarRestauracionIa()`. The preference is only saved when **Save** is pressed; **Cancel** discards the change.
- `restriccionesVideoCamara(opciones, usarAutomatica, idCamara)`: returns `{...opciones, deviceId: {exact: String(id)}}` if there is a saved camera and automatic is not forced; otherwise it preserves `opciones.facingMode` when already defined and, if missing, adds `facingMode: {ideal: "environment"}`.
- `iniciarConCamaraSeleccionada(iniciar, opciones)`: wraps `getUserMedia` for the direct camera of the three viewers. It requests `width: {ideal: 1920}` and `height: {ideal: 1080}`.
- `iniciarEscanerQrAltaResolucion(...)`: `Html5Qrcode` with `videoConstraints` combining the chosen camera (or `facingMode: {ideal: "environment"}`) with the ideal `1920×1080` resolution. It is used as the QR fallback in `#reader` and `#reader-pkg` when `BarcodeDetector` does not support `qr_code`.
- `iniciarEscanerAmbos(...)`: entry point for the three viewers. If native QR is available (or the viewer does not require it, as with `#reader-guia`), it opens the direct camera, mounts the `<video>`, applies `aplicarControlesCamaraDeVideo()` and zoom, and binds `crearBucleLectorBarras()`. If there is no native QR and the viewer requires it, it starts `iniciarEscanerQrAltaResolucion()` and binds the same loop over that video. Before starting, it waits for `restauracion_barras.js` to load if `vie_restauracion_ia` is enabled.
- `crearBucleLectorBarras(video, opciones)`: `150 ms` timer that creates the reader over an existing `<video>`, delivers `alResultado` on each pass, calls `alValor` and `alError`, updates the viewer indicator, and exposes `iniciar`, `pausar`, `reanudar`, and `detener`.
- `crearDetectorCodigo(formatos)`: creates `BarcodeDetector` with supported formats or returns `null`; viewers pass the barcode formats and `qr_code`.
- `aplicarControlesCamara(pista)`: if `getCapabilities()` exposes `focusMode`, `exposureMode`, or `whiteBalanceMode` with value `continuous`, applies them with `applyConstraints({advanced: [...]})`; if the track does not expose or rejects them, the camera keeps working.
- `fijarIndicadorCamara()`, `ocultarIndicadorCamara()`, and `actualizarIndicadorCamaraResultado()`: paint the red/yellow/green indicator and frame in each viewer's `.camara-vista` with the same texts.

The `restauracion_barras.js` module is also not downloaded on entry to `/guarda` or `/guarda/paquetes`. Its versioned URL travels in `data-modulo-restauracion` of `#estado-restauracion`; `configuracion_camara.js` loads it when **Camera settings** opens and `porteria.js` loads it when starting a camera with the preference enabled. Without the module, `escaneo_barras.js` keeps reading Code128 with normal image processing. The initial text of `#estado-restauracion` is rendered in the template so it is visible without waiting for JavaScript. The `lector_ctc.js` module does ship with the gate templates (through `estatico()` after `escaneo_barras.js`) because it implements the direct CTC branch; its weights `modelo_lector_ctc_b*.json/.bin` and `modelo_lector_ctc_d*.json/.bin` are requested only when `vie_restauracion_ia` is enabled.

If the saved camera fails to start with `OverconstrainedError` or `NotFoundError`, the scanner retries once with the automatic camera (`facingMode: {ideal: "environment"}`), shows the notice **The saved camera is not available. The automatic camera was used.** and keeps the preference so the guard can decide whether to change it in the dialog. The document camera (`identificacion.js`) applies the same fallback, keeps `vie_camara_id`, and shows `js.id.camara_guardada_respaldo` as a warning state. The desktop photo dialog follows the same rule with a `role="status"` notice and does not delete the preference either.

## Permissions and states

Before permission is granted, `enumerateDevices()` may return devices without a label or without `deviceId`. The dialog does not request the camera automatically: it shows the Automatic option and the **Allow camera** button. Pressing it calls `getUserMedia({video: true})`, stops the tracks immediately, and enumerates again.

| State | Visible text |
|---|---|
| Checking | `Comprobando cámaras…` |
| Pending permission | `Permite el uso de la cámara para ver las cámaras disponibles.` |
| Pending labels | `Se encontraron N cámaras. Permite el uso de la cámara para ver sus nombres.` |
| No permission | `No hay permiso para usar la cámara. Actívalo en los ajustes del navegador y vuelve a intentar.` |
| No cameras | `No se encontró ninguna cámara en este dispositivo.` |
| No API or insecure context | `La cámara requiere conexión segura (HTTPS) o localhost.` |
| Saved camera missing | `La cámara guardada ya no está disponible. Elige otra o usa la automática.` |
| Save error | `No se pudo guardar la preferencia en este navegador.` |
| Enumeration error | `No se pudo acceder a la cámara. Intenta de nuevo.` |

The dialog listens for `devicechange` while open and enumerates again if devices change. The options list is built with `document.createElement` and `textContent`; HTML is not inserted with device names.

## Photo from the camera

The package photo (`/guarda/paquetes`), document supporting photo (`/guarda`,
`/guarda/paquetes` in the third-party package claim with `conFoto: true` in `renderTercero`,
and `/admin/historial`), and support photo (`/soporte`) forms use the shared module
`app/static/js/foto_camara.js`, loaded in `base.html` before page scripts. Its behavior
depends on the pointer:

- **Desktop (fine pointer)**: the button first stops the open camera scanner (package guide
  or delivery; document code in identification) and opens a native `<dialog>` with
  `showModal()`, `<video>` preview, and muted sound. It requests the saved camera with
  `deviceId: {exact: id}`; with no preference, or if the device fails with
  `NotFoundError`/`OverconstrainedError`, it retries once with the automatic camera
  (`facingMode: {ideal: "environment"}`), shows a notice (`role="status"`, `aria-live="polite"`)
  with the fallback text, and keeps `vie_camara_id`. A `NotAllowedError`,
  `NotReadableError`, or `SecurityError` does not retry and shows its error. The dialog has
  a surface-specific
  title, visible help, status (`role="status"`), error (`role="alert"`), and the actions
  **Capture photo**, **Choose file**, and **Cancel**, plus ✕. Focus starts on **Cancel**
  while permission is requested; once the camera is ready it moves to **Capture photo** if
  the person has not moved focus. **Capture photo** draws the frame to a `<canvas>` and
  delivers a JPEG `File` (`.jpg`, no EXIF) generated with `toBlob("image/jpeg", 0.9)` to
  each flow; it does not resize or compress: `comprimirFoto` in packages,
  `comprimirFotoDocumento` in documents, and `archivoPreparado` in support still do that.
  Closing with ✕, **Cancel**, `Escape`, or a backdrop click stops all tracks, clears
  `video.srcObject`, and returns focus to the trigger if it is still visible.
- **Mobile (`pointer: coarse`, `pointer: none`, or no `matchMedia`)**: it does not open a
  dialog or call `getUserMedia`; the first operation of the click is the synchronous
  `click()` of `<input type="file" capture="environment">`, and then the open scanner is
  stopped. The native camera and current compression do not change. The system's native
  picker does not accept `deviceId`, so the saved camera does not apply in the mobile photo
  dialog.

Camera errors appear in `role="alert"` with translatable texts: permission denied
(`NotAllowedError`), no camera (`NotFoundError`, `OverconstrainedError`), camera busy
(`NotReadableError`, `AbortError`), or no API/insecure context (`SecurityError` or missing
`mediaDevices`). A denied permission does not retry automatically and **Choose file**
remains available in one click. A failed or cancelled capture does not erase a previous
photo in the form. QA evidence is in
[`docs/qa/foto-camara-325/README.md`](qa/foto-camara-325/README.md) and for the shared
camera preference in
[`docs/qa/camara-consistencia-328/README.md`](qa/camara-consistencia-328/README.md).

## Accessibility and CSP

- The dialog is a native `<dialog>` opened with `showModal()`, with `aria-labelledby` and `aria-describedby`; when it opens from the floating menu, the menu closes and focus returns to the visible trigger or to `#menu-toggle` if it was hidden; when it opens from the inline button on `/soporte`, focus returns to that button.
- The hamburger button is a real `<button>` with `aria-expanded` and `aria-controls`; the panel closes when tapping outside or pressing `Escape`.
- The camera selector has a visible label; states use `role="status"`/`role="alert"` and buttons respect 44 px touch targets.
- There are no inline scripts or styles: behavior lives in `app/static/js/configuracion_camara.js`, `app/static/js/porteria.js`, `app/static/js/modo_developer.js`, and `app/static/js/app.js`; styles in `app/static/style.css`.

## Where the code lives

- `app/templates/base.html`: accessible floating menu and `menu_extra` block.
- `app/templates/_configuracion_camara.html`: shared settings dialog.
- `app/templates/guarda.html`, `app/templates/guarda_paquetes.html`, `app/templates/developer.html`, and `app/templates/admin_historial.html`: menu entry (`menu_extra`), inclusion of `_configuracion_camara.html`, and script loading; `developer.html` and `admin_historial.html` hide experimental restoration. `app/templates/soporte.html` includes `_configuracion_camara.html` with the inline secondary button next to the photo controls and shows only the camera; `admin_historial.html` and `soporte.html` use the `mostrar_estabilizacion_camara` flag to decide whether to show stabilization.
- `app/templates/_vista_camara.html`: shared viewer macro with the indicator and focus help; used by the three viewers.
- `app/static/js/camara_dispositivo.js`: reading, writing, and restrictions for `vie_camara_id`, and unavailable-camera detection; loaded in `base.html`.
- `app/static/js/configuracion_camara.js`: shared dialog controller (enumeration, persistence, and focus), loaded in `base.html`.
- `app/static/js/porteria.js`: viewer camera helpers (shared indicator and camera startup); `app/static/js/modo_developer.js` keeps streaming recording, metadata, and the in-memory restoration force.
- `app/static/js/guarda_ingresos.js` and `app/static/js/guarda_paquetes.js`: use of the helpers in the three scanners.
- `app/static/js/escaneo_barras.js`: custom Code128 reader, zoom crop, and free-text validation.
- `app/static/js/foto_camara.js`: photo dialog with preview on desktop and synchronous
  `capture` input trigger on mobile; used by packages, documents, and support.
- `app/static/app.js`: accessible opening/closing of the floating menu.
- `app/static/style.css`: menu, dialog, and guide box styles.

Camera selector verification is in [`docs/qa/selector-camara-164/README.md`](qa/selector-camara-164/README.md). Tracking-number scanner verification with webcam is in [`docs/qa/escaneo-webcam-167/README.md`](qa/escaneo-webcam-167/README.md).
