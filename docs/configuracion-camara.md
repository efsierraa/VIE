# Configuración de cámara

[Español](configuracion-camara.md) | [English](configuracion-camara-en.md) | [Português](configuracion-camara-pt.md) | [Français](configuracion-camara-fr.md)

Los tres visores de portería y paquetes, la cámara de documentos y el diálogo de foto de
escritorio (paquete, documento y soporte) usan la cámara del dispositivo y comparten la
preferencia de qué cámara usar.
La preferencia de cámara, la de estabilización por ráfaga y la de restauración
experimental con IA son del dispositivo y del navegador, no de la cuenta; la
preferencia `vie_camara_id` no envía nombres de dispositivos al servidor. Las capturas
de `/developer` guardan aparte la referencia y las especificaciones de la cámara en sus
metadatos cifrados (ver [modo-developer.md](modo-developer.md)). La estabilización se aplica a los visores y a la
cámara de documentos; la restauración solo se aplica a los visores. Los visores aceptan tanto códigos QR como
códigos de barras; el formato de los pases y reclamos generados se elige en **Mi perfil**
(ver [codigos-generados.md](codigos-generados.md)).

| Pantalla | Visor | Uso |
|---|---|---|
| `/guarda` | `#reader` | Validar pases de visita y reclamos de paquete (QR o código de barras) |
| `/guarda/paquetes` | `#reader-guia` | Leer la guía del paquete (código de barras; QR si el navegador trae `BarcodeDetector`) |
| `/guarda/paquetes` | `#reader-pkg` | Leer el reclamo de un paquete (QR o código de barras) |

Los tres visores comparten el mismo lector de cámara (`EscaneoBarras`), el mismo
procesamiento de imagen, el zoom y el semáforo de foco/calidad sobre el marco de lectura.
La **cámara de documentos** (`identificacion.js`) también usa la estabilización: con el
modo activo arma la misma ráfaga antes de `jsQR`, `BarcodeDetector` (PDF417) y ZXing. En
el respaldo QR de los visores, `jsQR` decodifica el cuadro estabilizado. La restauración
experimental con IA es independiente: si está activa, se aplica al cuadro ya estabilizado.

## Cámara

El diálogo **Configuración de cámara** (`#dialogo-config-camara`, en
`app/templates/_configuracion_camara.html`) contiene:

- **Cámara para escanear**: **Automática (la que elija el navegador)** o una de las
  cámaras de video disponibles. Se guarda en `localStorage` con la clave `vie_camara_id`
  y solo contiene el `deviceId` elegido. En `/guarda`, `/guarda/paquetes`, `/developer`
  y `/admin/historial`, la acción **Configuración de cámara** está en el menú flotante
  (`menu_extra`) y abre el diálogo compartido; `/admin/historial` muestra la cámara y la
  estabilización por ráfaga y oculta la restauración experimental. En `/soporte`, la
  misma acción es un botón secundario junto a los controles de foto que abre el
  diálogo, y muestra solo la cámara (sin estabilización ni restauración); `/soporte`
  sigue sin menú flotante ni asistente. En `/developer` no se muestra la casilla de
  restauración experimental porque el laboratorio la fuerza activa en memoria, pero la
  estabilización sigue disponible. `/admin/soporte` sigue sin configuración de cámara
  porque no tiene captura con cámara. La preferencia se comparte en este
  navegador con la cámara de documentos y con el diálogo de foto de paquete, documento
  y soporte (`/guarda`, `/guarda/paquetes`, `/soporte` y `/admin/historial`), y el
  laboratorio `/developer` guarda además la referencia y las especificaciones de la
  cámara usada en los metadatos de cada captura. En móvil los visores y la cámara
  de documentos siguen usando `getUserMedia` con esta preferencia; solo el diálogo de foto
  en móvil usa la cámara nativa (`input capture`).
- **Estabilización por ráfaga**: casilla desactivada por defecto. Se guarda en
  `localStorage` con la clave `vie_estabilizacion_imagen` (`"1"` activada, `"0"`
  desactivada; si la clave no existe, está desactivada). Con el modo activo, cada intento
  de lectura de los visores y de la cámara de documentos captura 3 cuadros, estima la
  traslación entre ellos, arma la fusión alineada y usa el cuadro más nítido o la fusión
  si queda más nítida. Funciona con la restauración experimental con IA activa o
  desactivada; si está activa, la restauración se aplica sobre el cuadro estabilizado.
  Detalle técnico en [escaneo-barras.md](escaneo-barras.md).
- **Restauración experimental con IA**: casilla desactivada por defecto. Se guarda en
  `localStorage` con la clave `vie_restauracion_ia` (`"1"` activada, `"0"`
  desactivada; si la clave no existe, está desactivada). La preferencia es del dispositivo
  y se aplica a los visores de `/guarda` y `/guarda/paquetes`. Mientras está desactivada,
  el lector no solicita `modelo_lector_ctc_b*.json/.bin` ni `modelo_lector_ctc_d*.json/.bin`,
  no ejecuta la red neuronal y no crea votos ni consenso de lectura; el lector Code128,
  las pasadas de imagen y `mejorarCuadroGris` siguen disponibles. Al activarla se carga
  la rama directa CTC 1D (redes B y D con acuerdo y umbral calibrado en validación) y
  se conserva el consenso temporal; la cadena U-Net anterior queda solo para la bandera
  de reversión de una release.
- El botón **Permitir cámara**, visible cuando el navegador todavía no entrega nombres o
  identificadores de dispositivos.
- Los botones **Cancelar** y **Guardar**.
- Una línea de estado (`role="status"`) y un aviso (`role="alert"`) para errores o para
  una cámara guardada que ya no está disponible.

El cambio de cámara se aplica la próxima vez que se inicia una cámara; no reinicia un
visor que ya esté abierto. Si no hay cámara disponible o falla la enumeración, **Guardar**
sigue habilitado cuando existe alguna casilla de preferencias (restauración o
estabilización): aplica solo esas preferencias y no modifica `vie_camara_id`. El cambio de la restauración experimental se aplica en el
siguiente intento de respaldo del lector, también en un visor abierto. Cuando la
restauración está desactivada, `/guarda` y `/guarda/paquetes` muestran la línea
`#estado-restauracion`: «Restauración experimental con IA desactivada: el lector usa solo
procesamiento de imágenes.». El formato de los códigos generados (QR o código de barras
con código corto y timestamp) no se configura aquí: la administración del conjunto lo elige
en **Mi perfil** y aplica a todos los roles del conjunto.
La evidencia de QA del interruptor está en
[docs/qa/restauracion-ia-178/README.md](qa/restauracion-ia-178/README.md).

```mermaid
flowchart TD
  A[Menú flotante] -->|Configuración de cámara| B[Abrir diálogo]
  B --> R[Leer localStorage vie_restauracion_ia y vie_estabilizacion_imagen]
  R --> C{¿API de cámara disponible?}
  C -->|No| D[Pedir HTTPS o localhost]
  C -->|Sí| E[enumerateDevices]
  E --> F{¿Hay deviceId y etiquetas?}
  F -->|Sin permiso o sin etiquetas| G[Mostrar Automática y Permitir cámara]
  G -->|Permitir cámara| H[getUserMedia temporal y detener pistas]
  H --> E
  F -->|Lista disponible| I[Seleccionar cámara guardada o Automática]
  I -->|Guardar| J[localStorage vie_camara_id, vie_restauracion_ia y vie_estabilizacion_imagen]
  J --> K[Cerrar diálogo]
```

## Funcionamiento de los visores

Los tres visores usan `iniciarEscanerAmbos()` de `porteria.js`, que abre la cámara y
opera el mismo lector `EscaneoBarras`:

- **Cámara directa con QR nativo**: si `BarcodeDetector` expone `qr_code`, la cámara se
  abre con `getUserMedia` directo (1920×1080 ideal, cámara guardada con respaldo
  automático), se aplican los controles continuos de enfoque, exposición y balance de
  blancos y el lector procesa la imagen del `<video>` para QR y códigos de barras. Es el
  mismo camino para `#reader`, `#reader-guia` y `#reader-pkg`.
- **Respaldo QR sin `BarcodeDetector`**: en `#reader` y `#reader-pkg`, `html5-qrcode`
  es dueño de la cámara para el QR y el mismo bucle de `EscaneoBarras` procesa códigos de
  barras y actualiza el semáforo sobre el `<video>`. `#reader-guia` conserva la cámara
  directa sin cargar `html5-qrcode` y lee QR solo cuando el navegador trae
  `BarcodeDetector`. `porteria.js` carga `html5-qrcode` desde
  `/static/js/vendor/html5-qrcode.min.js` (autoalojada, versión fijada) al abrir la
  cámara, no al entrar a la página; la CSP solo permite scripts del mismo origen.
- En los tres casos el primer lector que entrega texto lo pasa al flujo existente; si el
  texto es un código corto o un código de barras con timestamp, se envía como `code`;
  si es un token firmado, se envía como `token`. El semáforo rojo/amarillo/verde y el
  recuadro de lectura se calculan sobre la imagen del marco y no esperan a que haya una
  lectura (ver [escaneo-barras.md](escaneo-barras.md)).

## Arranque de cámara y respaldo

`app/static/js/camara_dispositivo.js`, cargado en `base.html`, expone
`window.CamaraDispositivo` con la lectura y escritura de `vie_camara_id`,
`restriccionesVideoCamara(opciones, usarAutomatica, idCamara)` y
`esErrorCamaraNoDisponible(err)`. Lo usan `porteria.js`, `identificacion.js` y
`foto_camara.js`. En el camino normal los consumidores delegan en
`window.CamaraDispositivo`; si el módulo no está cargado (por ejemplo, un HTML cacheado),
usan un fallback mínimo local que lee `vie_camara_id`, aplica `deviceId: {exact: id}` o
`facingMode: {ideal: "environment"}` y reconoce `OverconstrainedError`/`NotFoundError`
por nombre y, solo si no hay nombre, por texto.

`app/static/js/porteria.js` expone las funciones compartidas, que delegan en
`CamaraDispositivo` cuando está disponible y usan ese fallback si falta:

- `leerCamaraGuardada()` y `guardarCamaraSeleccionada(deviceId)`: leen y escriben
  `vie_camara_id` con manejo de errores (por ejemplo, modo privado).
- `restauracionIaPermitida()`, `guardarPreferenciaRestauracionIa(activa)`,
  `actualizarEstadoRestauracion()` y `sincronizarConfigRestauracion()`: leen, guardan y
  pintan la preferencia `vie_restauracion_ia` a través de
  `RestauracionBarras.restauracionIaActiva()` y `guardarRestauracionIa()`. La preferencia
  solo se guarda al pulsar **Guardar**; **Cancelar** descarta el cambio.
- `restriccionesVideoCamara(opciones, usarAutomatica, idCamara)`: devuelve
  `{...opciones, deviceId: {exact: String(id)}}` si hay una cámara guardada y no se fuerza
  la automática; si no, conserva `opciones.facingMode` cuando ya viene definido y, si falta,
  añade `facingMode: {ideal: "environment"}`.
- `iniciarConCamaraSeleccionada(iniciar, opciones)`: envuelve `getUserMedia` para la
  cámara directa de los tres visores. Pide `width: {ideal: 1920}` y `height: {ideal: 1080}`.
- `iniciarEscanerQrAltaResolucion(...)`: `Html5Qrcode` con `videoConstraints` que combinan
  la cámara elegida (o `facingMode: {ideal: "environment"}`) con la resolución ideal
  `1920×1080`. Se usa como respaldo de QR en `#reader` y `#reader-pkg` cuando
  `BarcodeDetector` no soporta `qr_code`.
- `iniciarEscanerAmbos(...)`: punto de entrada de los tres visores. Si hay QR nativo
  (o el visor no lo exige, como `#reader-guia`), abre la cámara directa, monta el
  `<video>`, aplica `aplicarControlesCamaraDeVideo()` y el zoom, y enlaza
  `crearBucleLectorBarras()`. Si no hay QR nativo y el visor lo exige, arranca
  `iniciarEscanerQrAltaResolucion()` y enlaza el mismo bucle sobre ese video. Antes de
  arrancar espera, si `vie_restauracion_ia` está activa, la carga de
  `restauracion_barras.js`.
- `crearBucleLectorBarras(video, opciones)`: temporizador de `150 ms` que crea el lector
  sobre un `<video>` existente, entrega `alResultado` en cada vuelta, llama `alValor` y
  `alError`, actualiza el semáforo del visor y expone `iniciar`, `pausar`, `reanudar` y
  `detener`.
- `crearDetectorCodigo(formatos)`: crea `BarcodeDetector` con los formatos soportados o
  devuelve `null`; los visores le pasan los formatos de barras y `qr_code`.
- `aplicarControlesCamara(pista)`: si `getCapabilities()` expone `focusMode`,
  `exposureMode` o `whiteBalanceMode` con valor `continuous`, los aplica con
  `applyConstraints({advanced: [...]})`; si la pista no los expone o los rechaza, la
  cámara sigue funcionando igual.
- `fijarIndicadorCamara()`, `ocultarIndicadorCamara()` y
  `actualizarIndicadorCamaraResultado()`: pintan el semáforo rojo/amarillo/verde y el
  marco en el `.camara-vista` de cada visor con los mismos textos.

El módulo `restauracion_barras.js` tampoco se descarga al entrar a `/guarda` o
`/guarda/paquetes`. Su URL versionada viaja en `data-modulo-restauracion` de
`#estado-restauracion`; `configuracion_camara.js` lo carga al abrir **Configuración de
cámara** y `porteria.js` al iniciar una cámara con la preferencia activa. Sin el módulo, `escaneo_barras.js` sigue
leyendo Code128 con el procesamiento de imagen normal. El texto inicial de
`#estado-restauracion` se renderiza en la plantilla para que se vea sin esperar a JavaScript. El módulo
`lector_ctc.js` sí viaja con las plantillas de portería (con `estatico()` después de
`escaneo_barras.js`) porque implementa la rama directa CTC; sus pesos
`modelo_lector_ctc_b*.json/.bin` y `modelo_lector_ctc_d*.json/.bin` solo se solicitan al
activar `vie_restauracion_ia`.

Si la cámara guardada falla al iniciar con `OverconstrainedError` o `NotFoundError`, el
visor reintenta una vez con la cámara automática (`facingMode: {ideal: "environment"}`), muestra el
aviso **La cámara guardada no está disponible. Se usó la cámara automática.** y conserva
la preferencia para que el guarda decida si la cambia en el diálogo. La cámara de
documentos (`identificacion.js`) aplica el mismo respaldo, conserva `vie_camara_id` y
muestra `js.id.camara_guardada_respaldo` en estado de aviso. El diálogo de foto de
escritorio repite ese criterio con un aviso `role="status"` y tampoco borra la preferencia.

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

## Foto desde la cámara

Los formularios de foto de paquete (`/guarda/paquetes`), foto de soporte del documento
(`/guarda`, `/guarda/paquetes` en el reclamo de un paquete de tercero con `conFoto: true`
en `renderTercero`, y `/admin/historial`) y foto de soporte (`/soporte`) usan el módulo compartido
`app/static/js/foto_camara.js`, cargado en `base.html` antes de los scripts de página. Su
comportamiento depende del puntero:

- **Escritorio (puntero fino)**: el botón detiene primero el escáner de cámara abierto
  (guía o entrega en paquetes; código del documento en identificación) y abre un `<dialog>`
  nativo con `showModal()`, vista previa de `<video>` y sonido desactivado. Pide la cámara
  guardada con `deviceId: {exact: id}`; si no hay preferencia o el dispositivo falla con
  `NotFoundError`/`OverconstrainedError`, reintenta una vez con la automática
  (`facingMode: {ideal: "environment"}`), muestra un aviso (`role="status"`, `aria-live="polite"`)
  con el texto de respaldo y conserva `vie_camara_id`. Un `NotAllowedError`,
  `NotReadableError` o `SecurityError` no reintenta y muestra su error. El diálogo tiene
  título de la superficie, ayuda visible, estado (`role="status"`), error (`role="alert"`) y
  las acciones **Capturar foto**, **Elegir archivo** y **Cancelar**, además de la ✕. El foco
  empieza en **Cancelar** mientras se pide permiso; con la cámara lista pasa a **Capturar foto**
  si la persona no movió el foco. **Capturar foto** dibuja el cuadro en un `<canvas>` y
  entrega a cada flujo un `File` JPEG (`.jpg`, sin EXIF) generado con `toBlob("image/jpeg",
  0.9)`; no redimensiona ni comprime: eso lo sigue haciendo `comprimirFoto` en paquetes,
  `comprimirFotoDocumento` en documento y `archivoPreparado` en soporte. Cerrar con ✕,
  **Cancelar**, `Escape` o clic en el fondo detiene todas las pistas, limpia
  `video.srcObject` y devuelve el foco al disparador si sigue visible.
- **Móvil (`pointer: coarse`, `pointer: none` o sin `matchMedia`)**: no abre diálogo ni llama
  a `getUserMedia`; la primera operación del clic es el `click()` síncrono del
  `<input type="file" capture="environment">` y después se detiene el escáner abierto. La
  cámara nativa y la compresión actual no cambian. El selector nativo del sistema no
  admite `deviceId`, así que la cámara guardada no se aplica en el diálogo de foto en móvil.

Los errores de cámara se muestran en `role="alert"` con textos traducibles: permiso denegado
(`NotAllowedError`), sin cámara (`NotFoundError`, `OverconstrainedError`), cámara ocupada
(`NotReadableError`, `AbortError`), o sin API/contexto seguro (`SecurityError` o ausencia de
`mediaDevices`). Un permiso denegado no reintenta automáticamente y **Elegir archivo** sigue
disponible con un clic. Una captura fallida o cancelada no borra una foto previa del
formulario. La evidencia de QA está en
[`docs/qa/foto-camara-325/README.md`](qa/foto-camara-325/README.md) y la de la
preferencia compartida de cámara en
[`docs/qa/camara-consistencia-328/README.md`](qa/camara-consistencia-328/README.md).

## Accesibilidad y CSP

- El diálogo es un `<dialog>` nativo abierto con `showModal()`, con `aria-labelledby`,
  `aria-describedby`; al abrir desde el menú flotante, el menú se cierra y el foco
  vuelve al disparador visible o a `#menu-toggle` si quedó oculto; al abrir desde el
  botón en línea de `/soporte`, el foco vuelve a ese botón.
- El botón hamburguesa es un `<button>` real con `aria-expanded` y `aria-controls`; el
  panel se cierra al tocar fuera o con `Escape`.
- El selector de cámara tiene etiqueta visible; los estados usan
  `role="status"`/`role="alert"` y los botones respetan los objetivos táctiles de 44 px.
- No hay scripts ni estilos inline: el comportamiento vive en
  `app/static/js/configuracion_camara.js`, `app/static/js/porteria.js`,
  `app/static/js/modo_developer.js` y `app/static/js/app.js`; los estilos en
  `app/static/style.css`.

## Dónde vive el código

- `app/templates/base.html`: menú flotante accesible y bloque `menu_extra`.
- `app/templates/_configuracion_camara.html`: diálogo compartido de configuración.
- `app/templates/guarda.html`, `app/templates/guarda_paquetes.html`,
  `app/templates/developer.html` y `app/templates/admin_historial.html`: entrada de menú
  (`menu_extra`), inclusión de `_configuracion_camara.html` y carga de scripts;
  `developer.html` y `admin_historial.html` ocultan la restauración experimental.
  `app/templates/soporte.html` incluye `_configuracion_camara.html` con el botón
  secundario en línea junto a los controles de foto y muestra solo la cámara;
  `admin_historial.html` y `soporte.html` usan la bandera
  `mostrar_estabilizacion_camara` para decidir si muestran la estabilización.
- `app/templates/_vista_camara.html`: macro compartido del visor con el semáforo y la
  ayuda de foco; lo usan los tres visores.
- `app/static/js/camara_dispositivo.js`: lectura, escritura y restricciones de
  `vie_camara_id`, y reconocimiento de cámara no disponible; cargado en `base.html`.
- `app/static/js/configuracion_camara.js`: controlador compartido del diálogo
  (enumeración, persistencia y foco), cargado en `base.html`.
- `app/static/js/porteria.js`: helpers de cámara de los visores (semáforo compartido y
  arranque de cámara); `app/static/js/modo_developer.js` conserva la grabación de
  streaming, los metadatos y el forzado en memoria de la restauración.
- `app/static/js/guarda_ingresos.js` y `app/static/js/guarda_paquetes.js`: uso de los
  helpers en los tres visores.
- `app/static/js/escaneo_barras.js`: lector Code128 propio, recorte del zoom y validación
  de texto libre.
- `app/static/js/foto_camara.js`: diálogo de foto con vista previa en escritorio y disparo
  síncrono del input `capture` en móvil; lo usan paquetes, documento y soporte.
- `app/static/app.js`: apertura/cierre accesible del menú flotante.
- `app/static/style.css`: estilos del menú, del diálogo y del recuadro de guía.

La verificación del selector de cámara está en
[`docs/qa/selector-camara-164/README.md`](qa/selector-camara-164/README.md). La del lector
de guías con webcam está en
[`docs/qa/escaneo-webcam-167/README.md`](qa/escaneo-webcam-167/README.md).
