# QA: zoom de cámara en los escáneres (issue #150)

Comprobación funcional y visual del zoom nativo de cámara en los tres visores de
portería. La función está documentada en [docs/zoom-camara.md](../../zoom-camara.md).

La prueba se ejecutó el 2026-12-14 con **Chrome 159.0.8154.59 headless** controlado por
CDP (device scale factor 1), sobre una copia de `vie_qa.db` en `ignored/vie_qa.db`. La
app corrió en `http://127.0.0.1:8765` con `VIE_SECRET=qa-zoom-150`,
`VIE_ENFORCE_ADMIN_2FA=0`, `VIE_COOKIE_SECURE=0`, `VIE_RATE_LIMIT=0` y
`VIE_DATABASE_URL=sqlite:///./ignored/vie_qa.db`. La sesión usó el conjunto Norte con el
usuario `guarda_norte` (clave `clave123`). La base `vie_qa.db` original no se tocó.

## Qué se probó y qué se simuló

- **Cámara falsa real de Chrome sin zoom**: `--use-fake-ui-for-media-stream
  --use-fake-device-for-media-stream`. La pista falsa entrega video 640 × 480 y **no**
  expone `capabilities.zoom`; por eso sirve para comprobar la ausencia de soporte.
- **Capacidad de zoom simulada**: antes de pulsar «Iniciar cámara» se envolvió
  `navigator.mediaDevices.getUserMedia` en la página para que la pista devuelta reportara
  `getCapabilities().zoom = {min: 1, max: 4, step: 0.1}` y `getSettings().zoom = 1`, y
  registrara cada llamada a `applyConstraints({advanced: [{zoom}]})`. En el caso de error
  la promesa se rechazó con `OverconstrainedError`. **No se probó hardware físico**: los
  valores de zoom y el rechazo son simulaciones documentadas.
- **Escaneo con QR real en los visores `html5-qrcode`**: se generó un pase de visita y un
  QR de paquete firmados para la copia QA, se convirtieron a video Y4M de 640 × 480 y se
  pasaron a Chrome con `--use-file-for-fake-video-capture`. `html5-qrcode` decodificó el
  video y llamó al backend real (`/guarda` registró la entrada; `#reader-pkg` encontró el
  paquete `Z55BPG` de la copia QA sin entregarlo).
- **Visor de guía (`#reader-guia`)**: Chrome headless en Windows no expuso
  `BarcodeDetector`. Se sustituyó en la página por un stub con `getSupportedFormats()` y
  un `detect()` que devuelve un código fijo (`GUIA123`) una vez, para recorrer el código
  real de `iniciarCamaraGuia()`, `mostrarOpcionesGuia()` y `detenerCamaraGuia()` con un
  stream de cámara falso. La decodificación real de códigos de barras con
  `BarcodeDetector` no se verificó aquí.
- **Gestos táctiles**: se usó `Emulation.setTouchEmulationEnabled` y
  `Input.dispatchTouchEvent` de CDP para generar `pointerup` con `pointerType: "touch"`
  reales en el navegador; el ratón se probó con `Input.dispatchMouseEvent` (doble clic
  con `clickCount: 2`). También se despacharon eventos sintéticos para comprobar que los
  controles ignoran gestos sobre botones y la píldora.

## Recorrido funcional

| Comprobación | Resultado |
|---|---|
| Sin `zoom` en la pista (`/guarda`, cámara falsa real) | El control permanece `hidden` y `display: none`; la cámara abre, el video se reproduce y no hay errores de consola. |
| Aparece al abrir cámara con zoom soportado | En `#reader`, `#reader-guia` y `#reader-pkg` la píldora pasa a visible con etiqueta `1×`, niveles `[1,2,3,4]` y `−` deshabilitado en el nivel 0. |
| Botones `+` y `−` | `+` aplica `applyConstraints({advanced:[{zoom: 2}]})`, luego `3` y `4`; en `4×` `+` queda deshabilitado y `−` habilitado; `−` vuelve a `3×` y después a `1×`. La etiqueta refleja el índice (`1×`, `2×`, `3×`, `4×`). |
| Carrera durante `applyConstraints` | Con una demora simulada de 350 ms, mientras `data-aplicando="1"` ambos botones están deshabilitados; al resolver la promesa se actualiza el índice y se rehabilitan. |
| Doble clic de ratón en el video | Desde `1×` pasa a `2×` (llamada con `zoom: 2`); un segundo doble clic desde `2×` vuelve a `1×` (`zoom: 1`). Funciona en `#reader`, `#reader-guia` y `#reader-pkg`. |
| Doble toque táctil real (CDP) | Dos `pointerup` táctiles a 90 ms y el mismo punto: `1×` → `2×` con una sola llamada a `applyConstraints`; tras 850 ms el nivel sigue en `2×` (el `dblclick` sintetizado no repitió la acción); otro doble toque vuelve a `1×`. |
| Gestos ignorados en controles | Doble clic sobre `.zoom-valor` y `dblclick`/`pointerup` táctil sobre `#btn-detener-camara` y `.zoom-valor`: el nivel no cambia, no hay llamadas a `applyConstraints` y la cámara sigue abierta. En estado de error también se ignora el gesto. |
| Rechazo de `applyConstraints` | Estando en `2×`, el intento de `3×` rechaza: la etiqueta y `data-indice` vuelven a `2×`/`1`, aparece `Sin zoom` visible en `.zoom-estado`, ambos botones quedan deshabilitados, se registra `console.error("aplicar zoom de cámara: …")`, el track sigue `live`, el video sigue visible y la `✕` sigue disponible. La cámara no se cierra ni recarga. |
| Cierre con `✕` | En los tres visores el control queda `hidden`/`display: none`, se limpian los `data-*` dinámicos (solo queda `data-zoom-camara`), la etiqueta vuelve a `1×`, los botones quedan deshabilitados y el track pasa a `ended`; en los visores `html5-qrcode` el video desaparece y «Iniciar cámara» se rehabilita. |
| Cierre por escaneo | `/guarda`: un QR de visita real cierra la cámara y muestra «Entrada registrada»; el control se oculta y se limpia. `#reader-pkg`: un QR de paquete real cierra la cámara y muestra el paquete; el control se oculta y se limpia. `#reader-guia`: el `detect()` simulado devuelve `GUIA123`, se abre el panel de acciones y `detenerCamaraGuia()` oculta el control y detiene el video. |
| Reinicio al reabrir | Tras cerrar con error, una nueva apertura vuelve al índice 0, limpia `data-error` y `Sin zoom`, y muestra como etiqueta el nivel base que reporta la pista. En la simulación la pista compartida conservó `settings.zoom = 2`, así que la nueva apertura mostró `2×` con niveles `[2,4]`; con una pista nueva en 1 el base es `1×`. |
| Desborde horizontal | `document.documentElement.scrollWidth == clientWidth` (390 y 610) en los tres visores y en el estado de error. |

No hubo excepciones de JavaScript en los recorridos; los únicos `console.error` fueron
los provocados intencionalmente por el rechazo simulado de `applyConstraints`.

## Medidas

Tomadas con `getBoundingClientRect` y `getComputedStyle` en el navegador, en CSS px. El
video falso tiene relación 4:3 (640 × 480): a 390 px el `.reader` mide 324 × 243 y a
610 px mide 340 × 255.

| Medida | 390 × 844 | 610 × 844 |
|---|---|---|
| Video en los tres visores | 324 × 243 px | 340 × 255 px |
| Píldora `.zoom-camara` | 136 × 44 px | 136 × 44 px |
| Botones `−` y `+` | 44 × 44 px cada uno | 44 × 44 px cada uno |
| Valor `.zoom-valor` | 40 × 15,2 px | 40 × 15,2 px |
| `bottom` de la píldora respecto al video | 4 px (borde superior a 48 px del borde inferior) | 4 px (borde superior a 48 px del borde inferior) |
| Botón `✕` (`.cerrar-camara`) | 33,6 × 33,6 px, `top: 6px`, `right: 6px` | 33,6 × 33,6 px, `top: 6px`, `right: 6px` |
| Solapamiento píldora / `✕` | No | No |
| Marco de lectura de guía (`inset: 22% 6%`) | Borde inferior en y 489,65 px; borde superior de la píldora en y 495,11 px; **separación 5,5 px** | Borde inferior en y 493,45 px; borde superior de la píldora en y 501,55 px; **separación 8,1 px** |
| Píldora del estado de error (`2× Sin zoom`) | 198,5 × 44 px, dentro del video; sin desborde | No se capturó ese estado a 610 px (mismo CSS) |
| `touch-action` | `manipulation` en `.reader` y en el `<video>` | `manipulation` en `.reader` y en el `<video>` |

La píldora queda completamente dentro del video y centrada en el `.camara-contenedor`; en
el visor de guía queda por debajo del marco `::after` sin tocarlo. En los visores
`html5-qrcode` se ubica en la banda inferior del video; a 610 px el sombreado lateral del
`qrbox: 250` queda a los lados y la píldora no sale del video ni tapa la `✕`. El estado de
error ensancha la píldora a 198,5 px (390 px) pero sigue dentro del video (324 px) y no
genera desplazamiento horizontal.

## Capturas

Todas son capturas de viewport a 390 × 844 o 610 × 844 CSS px (PNG 1:1).

| Archivo | Estado |
|---|---|
| `guarda-sin-soporte-390.png` | `/guarda` con cámara abierta y pista sin `zoom`: control oculto. |
| `guarda-1x-390.png` | `/guarda`, `#reader`, zoom visible en `1×`. |
| `guarda-2x-390.png` | `/guarda`, `#reader`, zoom en `2×` tras pulsar `+`. |
| `guarda-zoom-error-390.png` | `/guarda`, `#reader`, tras rechazo de `applyConstraints`: `2× Sin zoom` y botones deshabilitados, cámara abierta. |
| `guarda-1x-610.png` | `/guarda`, `#reader`, zoom visible en `1×`. |
| `guarda-2x-610.png` | `/guarda`, `#reader`, zoom en `2×` tras pulsar `+`. |
| `paquetes-guia-1x-390.png` | `/guarda/paquetes`, `#reader-guia`, `1×`; píldora por debajo del marco de lectura. |
| `paquetes-guia-2x-390.png` | `/guarda/paquetes`, `#reader-guia`, `2×`. |
| `paquetes-guia-1x-610.png` | `/guarda/paquetes`, `#reader-guia`, `1×`. |
| `paquetes-guia-2x-610.png` | `/guarda/paquetes`, `#reader-guia`, `2×`. |
| `paquetes-pkg-1x-390.png` | `/guarda/paquetes`, `#reader-pkg`, `1×`. |
| `paquetes-pkg-2x-390.png` | `/guarda/paquetes`, `#reader-pkg`, `2×`. |
| `paquetes-pkg-1x-610.png` | `/guarda/paquetes`, `#reader-pkg`, `1×`. |
| `paquetes-pkg-2x-610.png` | `/guarda/paquetes`, `#reader-pkg`, `2×`. |

## Pruebas automáticas

- `node --check` sobre `app/static/app.js`, `app/static/sw.js` y todos los archivos de
  `app/static/js/`: sin errores (`NODE_ALL_OK`).
- `pytest -q` completo con el venv de main: **365 passed, 2 warnings** en 140,81 s.
  Incluye `tests/test_sintaxis_js.py` y `tests/test_estaticos.py`.
