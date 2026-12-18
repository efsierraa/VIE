# Configuración de cámara

Los tres visores de portería usan la cámara del dispositivo y comparten la preferencia
de qué cámara usar y si se usa la restauración experimental con IA. Ambas preferencias
son del dispositivo y del navegador, no de la cuenta; no se envían nombres de
dispositivos al servidor. Los visores aceptan tanto códigos QR como códigos de barras;
el formato de los pases y reclamos generados se elige en **Mi perfil** (ver
[codigos-generados.md](codigos-generados.md)).

| Pantalla | Visor | Uso |
|---|---|---|
| `/guarda` | `#reader` | Validar pases de visita y reclamos de paquete (QR o código de barras) |
| `/guarda/paquetes` | `#reader-guia` | Leer la guía del paquete (código de barras; QR si el navegador trae `BarcodeDetector`) |
| `/guarda/paquetes` | `#reader-pkg` | Leer el reclamo de un paquete (QR o código de barras) |

## Cámara

El diálogo **Configuración de cámara** (`#dialogo-config-camara`, en
`app/templates/_configuracion_camara.html`) contiene:

- **Cámara para escanear**: **Automática (la que elija el navegador)** o una de las
  cámaras de video disponibles. Se guarda en `localStorage` con la clave `vie_camara_id`
  y solo contiene el `deviceId` elegido.
- **Restauración experimental con IA**: casilla desactivada por defecto. Se guarda en
  `localStorage` con la clave `vie_restauracion_ia` (`"1"` activada, `"0"`
  desactivada; si la clave no existe, está desactivada). La preferencia es del dispositivo
  y se aplica a los visores de `/guarda` y `/guarda/paquetes`. Mientras está desactivada,
  el lector no solicita `modelo_restauracion*.json/.bin`, no ejecuta la red neuronal y no
  crea votos ni consenso de restauración; el lector Code128, las pasadas de imagen y
  `mejorarCuadroGris` siguen disponibles. Al activarla se conserva la ruta actual de
  restauración, respaldo y consenso temporal.
- El botón **Permitir cámara**, visible cuando el navegador todavía no entrega nombres o
  identificadores de dispositivos.
- Los botones **Cancelar** y **Guardar**.
- Una línea de estado (`role="status"`) y un aviso (`role="alert"`) para errores o para
  una cámara guardada que ya no está disponible.

El cambio de cámara se aplica la próxima vez que se inicia una cámara; no reinicia un
visor que ya esté abierto. Si no hay cámara disponible o falla la enumeración, **Guardar**
sigue habilitado cuando existe la casilla de restauración: aplica solo esa preferencia y
no modifica `vie_camara_id`. El cambio de la restauración experimental se aplica en el
siguiente intento de respaldo del lector, también en un visor abierto. Cuando la
restauración está desactivada, `/guarda` y `/guarda/paquetes` muestran la línea
`#estado-restauracion`: «Restauración experimental con IA desactivada: el lector usa solo
procesamiento de imágenes.». El formato de los códigos generados (QR o código de barras
con código corto y timestamp) no se configura aquí: cada usuario lo elige en **Mi perfil**.
La evidencia de QA del interruptor está en
[docs/qa/restauracion-ia-178/README.md](qa/restauracion-ia-178/README.md).

```mermaid
flowchart TD
  A[Menú flotante] -->|Configuración de cámara| B[Abrir diálogo]
  B --> R[Leer localStorage vie_restauracion_ia]
  R --> C{¿API de cámara disponible?}
  C -->|No| D[Pedir HTTPS o localhost]
  C -->|Sí| E[enumerateDevices]
  E --> F{¿Hay deviceId y etiquetas?}
  F -->|Sin permiso o sin etiquetas| G[Mostrar Automática y Permitir cámara]
  G -->|Permitir cámara| H[getUserMedia temporal y detener pistas]
  H --> E
  F -->|Lista disponible| I[Seleccionar cámara guardada o Automática]
  I -->|Guardar| J[localStorage vie_camara_id y vie_restauracion_ia]
  J --> K[Cerrar diálogo]
```

## Funcionamiento de los visores

- **`#reader` y `#reader-pkg`**: usan `html5-qrcode` para el QR y un bucle de
  `EscaneoBarras` sobre el mismo `<video>` para códigos de barras lineales. El primero que
  lea entrega el texto al flujo existente; si el texto es un código corto o un código de
  barras con timestamp, se envía como `code`; si es un token firmado, se envía como
  `token`. La librería `html5-qrcode` no se descarga al entrar a la página: `porteria.js`
  la pide al abrir la cámara y verifica su integridad con SRI.
- **`#reader-guia`**: usa la cámara propia del visor con `EscaneoBarras` (Code128
  propio) y `BarcodeDetector` para formatos que el navegador soporte, incluido QR. El
  semáforo de foco rojo/amarillo/verde y el recuadro de lectura son los del visor de
  guías; el estado se calcula sobre la imagen del marco (ver
  [escaneo-barras.md](escaneo-barras.md)).

## Arranque de cámara y respaldo

`app/static/js/porteria.js` expone las funciones compartidas:

- `leerCamaraGuardada()` y `guardarCamaraSeleccionada(deviceId)`: leen y escriben
  `vie_camara_id` con manejo de errores (por ejemplo, modo privado).
- `restauracionIaPermitida()`, `guardarPreferenciaRestauracionIa(activa)`,
  `actualizarEstadoRestauracion()` y `sincronizarConfigRestauracion()`: leen, guardan y
  pintan la preferencia `vie_restauracion_ia` a través de
  `RestauracionBarras.restauracionIaActiva()` y `guardarRestauracionIa()`. La preferencia
  solo se guarda al pulsar **Guardar**; **Cancelar** descarta el cambio.
- `restriccionesVideoCamara(opciones, usarAutomatica)`: devuelve
  `{deviceId: {exact: id}, ...opciones}` si hay una cámara guardada; si no,
  `{facingMode: "environment", ...opciones}`.
- `iniciarConCamaraSeleccionada(iniciar, opciones)`: envuelve `getUserMedia` para la
  cámara propia de guías. Pide `width: {ideal: 1920}` y `height: {ideal: 1080}`.
- `iniciarEscanerQrAltaResolucion(...)`: `Html5Qrcode` con `videoConstraints` que combinan
  la cámara elegida (o `facingMode: "environment"`) con la resolución ideal
  `1920×1080`.
- `iniciarEscanerAmbos(...)`: arranca `iniciarEscanerQrAltaResolucion` y enlaza el bucle
  de `EscaneoBarras` sobre el mismo video; lo usan `#reader` y `#reader-pkg`. Antes de
  arrancar espera la carga de `html5-qrcode` y, si `vie_restauracion_ia` está activa, la
  de `restauracion_barras.js`.
- `crearBucleLectorBarras(video, opciones)`: temporizador de `150 ms` que crea el lector
  sobre un `<video>` existente y expone `iniciar`, `pausar`, `reanudar` y `detener`.
- `crearDetectorCodigo(formatos)`: crea `BarcodeDetector` con los formatos soportados o
  devuelve `null`.
- `aplicarControlesCamara(pista)`: si `getCapabilities()` expone `focusMode`,
  `exposureMode` o `whiteBalanceMode` con valor `continuous`, los aplica con
  `applyConstraints({advanced: [...]})`; si la pista no los expone o los rechaza, la
  cámara sigue funcionando igual.

El módulo `restauracion_barras.js` tampoco se descarga al entrar a `/guarda` o
`/guarda/paquetes`. Su URL versionada viaja en `data-modulo-restauracion` de
`#estado-restauracion`; `porteria.js` lo carga al abrir **Configuración de cámara** o al
iniciar una cámara con la preferencia activa. Sin el módulo, `escaneo_barras.js` sigue
leyendo Code128 con el procesamiento de imagen normal. El texto inicial de
`#estado-restauracion` se renderiza en la plantilla para que se vea sin esperar a JavaScript.

Si la cámara guardada falla al iniciar con `OverconstrainedError` o `NotFoundError`, el
visor reintenta una vez con la cámara automática (`facingMode: "environment"`), muestra el
aviso **La cámara guardada no está disponible. Se usó la cámara automática.** y conserva
la preferencia para que el guarda decida si la cambia en el diálogo.

## Permisos y estados

Antes de conceder permiso, `enumerateDevices()` puede devolver dispositivos sin etiqueta o
sin `deviceId`. El diálogo no pide la cámara automáticamente: muestra la opción Automática
y el botón **Permitir cámara**. Al pulsarlo se llama a `getUserMedia({video: true})`, se
detienen las pistas de inmediato y se vuelve a enumerar.

| Estado | Texto visible |
|---|---|
| Comprobando | `Comprobando cámaras…` |
| Permiso pendiente | `Permite el uso de la cámara para ver las cámaras disponibles.` |
| Etiquetas pendientes | `Se encontraron N cámaras. Permite el uso de la cámara para ver sus nombres.` |
| Sin permiso | `No hay permiso para usar la cámara. Actívalo en los ajustes del navegador y vuelve a intentar.` |
| Sin cámaras | `No se encontró ninguna cámara en este dispositivo.` |
| Sin API o contexto inseguro | `La cámara requiere conexión segura (HTTPS) o localhost.` |
| Cámara guardada desaparecida | `La cámara guardada ya no está disponible. Elige otra o usa la automática.` |
| Error al guardar | `No se pudo guardar la preferencia en este navegador.` |
| Error de enumeración | `No se pudo acceder a la cámara. Intenta de nuevo.` |

El diálogo escucha `devicechange` mientras está abierto y vuelve a enumerar si cambian los
dispositivos. La lista de opciones se construye con `document.createElement` y
`textContent`; no se inserta HTML con nombres de dispositivos.

## Accesibilidad y CSP

- El diálogo es un `<dialog>` nativo abierto con `showModal()`, con `aria-labelledby`,
  `aria-describedby` y foco devuelto al botón hamburguesa al cerrar.
- El botón hamburguesa es un `<button>` real con `aria-expanded` y `aria-controls`; el
  panel se cierra al tocar fuera o con `Escape`.
- El selector de cámara tiene etiqueta visible; los estados usan
  `role="status"`/`role="alert"` y los botones respetan los objetivos táctiles de 44 px.
- No hay scripts ni estilos inline: el comportamiento vive en `app/static/js/porteria.js`
  y `app/static/js/app.js`; los estilos en `app/static/style.css`.

## Dónde vive el código

- `app/templates/base.html`: menú flotante accesible y bloque `menu_extra`.
- `app/templates/_configuracion_camara.html`: diálogo compartido de configuración.
- `app/templates/guarda.html` y `app/templates/guarda_paquetes.html`: entrada de menú,
  diálogo, aviso de cámara, estado de restauración y carga de `escaneo_barras.js`.
- `app/static/js/porteria.js`: diálogo, enumeración, persistencia y helpers de arranque.
- `app/static/js/guarda_ingresos.js` y `app/static/js/guarda_paquetes.js`: uso de los
  helpers en los tres visores.
- `app/static/js/escaneo_barras.js`: lector Code128 propio, recorte del zoom y validación
  de texto libre.
- `app/static/app.js`: apertura/cierre accesible del menú flotante.
- `app/static/style.css`: estilos del menú, del diálogo y del recuadro de guía.

La verificación del selector de cámara está en
[`docs/qa/selector-camara-164/README.md`](qa/selector-camara-164/README.md). La del lector
de guías con webcam está en
[`docs/qa/escaneo-webcam-167/README.md`](qa/escaneo-webcam-167/README.md).
