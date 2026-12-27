# QA visual y funcional — Modo developer de captura IA

- Fecha: 2026-12-26.
- Rama: `efsierraa/ingesta-manual-developer` (base `origin/main` `dda3e7c5`).
- Entorno: Chrome headless por CDP sobre SQLite aislado en
  `ignored/qa_modo_developer/vie-qa.db`, servidor local `http://127.0.0.1:8798`.
- Datos sintéticos: organización `Organización QA`, conjunto `qadev`, cuentas
  `guarda_qa` (rol guarda con `developer_mode=true`), `admin_qa` y `jefe_qa`
  (superadmin). Sin producción, secretos ni PII real.
- Variables del servidor: `VIE_ENFORCE_ADMIN_2FA=0`, `VIE_RATE_LIMIT=0`,
  `VIE_DEVELOPER_EMAIL=soporte@vie-app.co` y claves de prueba.
- Carpeta local: Chrome headless no abre el selector nativo de carpetas, así que
  la QA sustituyó `window.showDirectoryPicker` por un manejador real de OPFS
  (`navigator.storage.getDirectory().getDirectoryHandle("test_material", {create: true})`).
  El `FileSystemDirectoryHandle` se guarda en IndexedDB, se restaura tras recargar y
  escribe archivos reales; solo el diálogo del sistema operativo y el permiso nativo
  no se ejercitan. El resto del flujo (`IndexedDB`, `Blob`, `crypto.subtle`, `fetch` y
  la interfaz) es el real.
- Cámara: dispositivo falso de Chrome (`--use-fake-device-for-media-stream`,
  `--use-fake-ui-for-media-stream`), grabación WebM con `MediaRecorder` real de
  2,2 s; no se probó una cámara física ni Safari/iOS en este equipo.
- Medidas completas: [`medidas.json`](medidas.json).

## Capturas

| Archivo | Vista | Qué demuestra |
|---|---|---|
| `escritorio-1280-inicial.png` | `/developer`, 1280×900 | Pasos `1. Grabar` y `3. Etiquetar y confirmar` visibles (el paso 2 aparece tras grabar), aviso de privacidad con guardado local, estado de carpeta local y botón `Elegir carpeta local`; Configuración de cámara ya no está en la tarjeta |
| `escritorio-1280-menu-developer.png` | `/developer`, 1280×900 | Menú flotante abierto con `Configuración de cámara` como acción del menú, después del separador y junto al asistente |
| `escritorio-1280-config-camara.png` | `/developer`, 1280×900 | Diálogo compartido abierto desde el menú (que quedó cerrado), con `fake_device_0` seleccionada, la casilla de estabilización por ráfaga marcada y sin la casilla de restauración experimental, que el laboratorio fuerza activa |
| `escritorio-1280-revision.png` | `/developer`, 1280×900 | Vista previa reproducible, tramo no destructivo con sliders y tiempos, logs plegables, etiqueta y confirmación |
| `escritorio-1280-etiquetada.png` | `/developer`, 1280×900 | Etiqueta válida, notas, confianza y botones habilitados tras marcar la confirmación |
| `escritorio-1280-guardada.png` | `/developer`, 1280×900 | Carpeta local `test_material` elegida y recordada con botón `Cambiar carpeta local`, captura guardada en la lista con estado de etiqueta, envío y **Base de datos** «Sin marcar», y acciones `Descargar JSON` y `Reenviar a soporte` sin enlace de video del servidor |
| `escritorio-1280-ingesta-manual.png` | `/developer`, 1280×900 | La misma captura tras marcar la ingesta manual en `developer_captures`: la columna **Base de datos** muestra «Ingerida (manual)» y el resto de estados no cambia |
| `movil-390-revision.png` | `/developer`, 390×844 | Revisión, tramo, etiqueta y confirmación sin desborde de página; la tabla queda en `.table-wrap` con scroll horizontal interno |
| `movil-390-menu-developer.png` | `/developer`, 390×844 | Menú flotante abierto en móvil con `Configuración de cámara`, sin desborde horizontal |
| `movil-390-config-camara.png` | `/developer`, 390×844 | Diálogo de configuración de cámara abierto desde el menú en móvil, a 356 px de ancho útil y sin desborde |
| `movil-320-revision.png` | `/developer`, 320×720 | Los tres pasos y el tramo a 320 px sin desborde |
| `movil-390-guardada.png` | `/developer`, 390×844 | Lista de capturas guardada en móvil, sin enlace de descarga de video |
| `escritorio-1280-plataforma-developer.png` | `/plataforma#modo-developer`, 1280×900 | Tarjeta de superadmin sin carpeta de servidor, ayuda de guardado local, alta por usuario+código y cuenta habilitada |
| `movil-390-plataforma-developer.png` | `/plataforma#modo-developer`, 390×844 | Tarjeta de plataforma en móvil sin desborde |

## Resultados

- **Flujo de captura:** consentimiento + abrir cámara + grabar 2,2 s + detener;
  el preview muestra un `blob:` local y el tramo queda en `0,0 s – 2,2 s` antes de
  mover los sliders a `0,4 s – 1,7 s` (el video original se conserva como rango no
  destructivo). El texto de estado informa «Se conserva el video original completo».
- **Menú y Configuración de cámara:** el menú flotante de `/developer` abrió con
  `Configuración de cámara` en `#menu-panel`, precedido por `hr.menu-separador` y con
  `#lab-ia` sin botón de cámara (`en_menu: true`, `separador_antes: true`,
  `en_tarjeta: false`, texto `Configuración de cámara`). Al pulsar la acción se cerró
  el menú y se abrió `#dialogo-config-camara` con la ayuda propia, la cámara falsa
  (`fake_device_0`, `deviceId c747dd3a…`) seleccionable, la estabilización por ráfaga y
  sin la casilla `#config-camara-restauracion-ia`. Se seleccionó `fake_device_0` y se
  marcó la casilla de estabilización (`seleccion: {texto_seleccionado: "fake_device_0",
  estabilizacion_marcada: true}`); **Guardar** cerró el diálogo y devolvió el foco a
  `#menu-toggle` (`foco_toggle: true`), con `vie_camara_id = c747dd3a2330ab27d1c729b805fa390e5706aa80dd61268ab8864e4ae7cd47c1`
  y `vie_estabilizacion_imagen = "1"` en `localStorage`. El código de
  `CamaraDispositivo` aplica `deviceId: {exact: id}` a la cámara guardada; el sidecar
  de la captura registró el mismo `device_id` `c747dd3a…`. Al reabrir el diálogo desde
  el menú y pulsar `Escape`, el diálogo cerró, el foco volvió a `#menu-toggle` y
  `aria-expanded` quedó en `false`. En móvil el menú abrió a 206 px de panel y el
  diálogo quedó a 356 px, ambos sin desborde horizontal.
- **Carpeta local persistente y modificable:** al pulsar `Elegir carpeta local` el
  estado mostró `Carpeta local: test_material. El video y su JSON se guardan ahí; el
  servidor no conserva el video.` y el botón pasó a `Cambiar carpeta local`. Al pulsarlo
  se abrió de nuevo el selector (dos pedidos en total) y se conservó la misma carpeta.
  Al recargar `/developer`, el manejador se restauró desde IndexedDB (`claves:
  ["captura:2676fd30-…", "carpeta"]`): el estado siguió mostrando la carpeta
  `test_material` y el botón `Cambiar carpeta local`, sin volver a pedirla.
- **Guardado local:** al guardar se escribieron en el manejador OPFS
  `captura-2676fd30-569b-44d8-9f9f-619eee39e137.webm` (76 498 bytes, `video/webm`) y
  `captura-2676fd30-569b-44d8-9f9f-619eee39e137.json` (5 087 bytes,
  `application/json`), y el `Blob` quedó en IndexedDB con la clave
  `captura:2676fd30-569b-44d8-9f9f-619eee39e137`.
- **Cámara guardada con la captura:** el sidecar local incluyó
  `capture.metadata.camara` con `device_id` `c747dd3a…`, `etiqueta` `"fake_device_0"`,
  `ancho_px` 640, `alto_px` 480, `fps` 20, `relacion_aspecto` 1,33 y
  `capacidades` (`ancho` 1–3840, `alto` 1–2160, `fps` 0–20, `enfoque` y `exposicion`
  `manual`/`continuous`). Es el dispositivo falso de Chrome; en hardware real se
  registran la etiqueta, el `deviceId` del navegador y los rangos que exponga la pista
  (`zoom` y `facing_modes` solo si existen).
- **Base y servidor:** la fila de `developer_captures` quedó con `video_key = NULL`,
  `sidecar_key = ''`, `video_mime = video/webm`, `video_size = 76498`, `sha256` y
  `logs_json`/`metadata_json` cifrados con prefijo `enc:v1:`; `metadata_json` conserva
  la cámara saneada y se reconstruye en `GET /json` y en el correo. La carpeta
  `ignored/qa_modo_developer/material` del servidor no cambió (los archivos de la QA
  anterior siguen intactos); la captura nueva no dejó ningún archivo en el servidor.
 - **Ingesta manual en la lista:** los encabezados de la tabla son `Etiqueta`, `Fecha`,
   `Duración`, `Tamaño`, `Envío`, `Base de datos` y `Acciones`; la captura recién
   guardada muestra el chip «Sin marcar» (`pendiente`). Tras marcar la fila en
   `developer_captures` con `ingestado_at` e `ingested_from='manual'` y recargar
   `/developer`, el chip cambió a **Ingerida (manual)** (`manual`) sin cambiar etiqueta
   ni envío. La página mantuvo `scrollWidth == clientWidth` (1265/1265 en escritorio y
  390/390 en móvil) y en escritorio el `.table-wrap` midió 1014/1014 (y la tabla
  1014/1014) sin scroll horizontal interno.
 - **Etiqueta y lista:** la etiqueta `JTC000282490061`, notas y confianza alta se
   guardaron; la tabla muestra «Pendiente de confirmación», «No enviada» y «Sin
   marcar» en Base de datos. La fila tiene `data-tiene-video="1"`, muestra
   `Descargar JSON` y no tiene enlace de descarga de video.
- **Envío sin SMTP:** `Reenviar a soporte` subió el `Blob` local por el cuerpo binario
  de la petición; el servidor respondió `503` porque SMTP no está configurado en esta
  QA, la interfaz mostró el aviso correspondiente, el chip quedó en «SMTP no
  configurado» y el `Blob` siguió en IndexedDB para reintentar. Tras recargar la
  página la fila persiste y el reintento vuelve a subir el video local y recibir el
  mismo `503`. Las dos entradas de red `503` son esperadas; no hubo excepciones de
  JavaScript ni errores de consola inesperados.
- **Layout:** `scrollWidth == clientWidth` en 1280, 390 y 320 para `/developer`, y en
  1280 y 390 para `/plataforma`; los tres pasos quedan visibles en móvil en estado de
  revisión, el menú flotante móvil mide 206 px y la lista móvil de capturas queda dentro
  de `.table-wrap` con scroll horizontal interno sin desbordar la página. En escritorio
  la página usa un contenedor de 1080 px para mostrar la tabla completa sin scroll
  horizontal. También se comprobó que Guardar y Escape no lanzan excepciones de
  JavaScript.
- **Plataforma:** la tarjeta `#modo-developer` lista `guarda_qa`, no tiene
  `input[name=material_dir]` ni texto de carpeta del servidor, y explica que el video
  queda en el equipo local y se envía a soporte al mandarlo.

## Límites de esta QA

- La cámara es falsa y el video no contiene una guía Code128 real; la lectura del
  restaurador y el consenso se cubren con las pruebas automatizadas y la QA del
  lector. La sesión sí ejecuta `EscaneoBarras.crearLector`, carga
  `RestauracionBarras` y emite eventos de modelos/restauración.
- El selector de carpeta de la QA usa un manejador real de OPFS en lugar del diálogo
  nativo del sistema operativo, que Chrome headless no abre. La persistencia del
  manejador en IndexedDB, su restauración tras recargar y la escritura real de ambos
  archivos sí se ejecutaron; el permiso nativo del sistema operativo y la ruta
  absoluta visible en disco no se ejercitan porque el navegador no expone esa ruta.
  No se probó Safari/iOS/Firefox.
- La entrada de Configuración de cámara en `/guarda` y `/guarda/paquetes` no se
  volvió a ejecutar en esta QA de `/developer`; su estructura se cubre en
  `tests/test_configuracion_camara.py` y su comportamiento en la QA histórica
  `docs/qa/selector-camara-164/README.md`.
 - La QA marcó la ingesta con una actualización directa de `ingestado_at`/`ingested_from`
   en la SQLite aislada para verificar el render de la columna; el comando CLI y sus
   validaciones de sidecar/video se cubren en `tests/test_modo_developer.py` con SQLite
   aislada. La base real configurada por el mantenedor no fue accesible desde esta
   sesión y no se tocó.
 - El botón `Reenviar a soporte` de una fila con video se reemplaza por un aviso
  cuando el blob no está en este navegador; en esta QA el blob sí estaba presente.
- El modo de respaldo sin File System Access API (descarga del video a la carpeta de
  descargas del navegador y JSON desde **Descargar JSON**) no se ejecutó en esta QA.
- La pregunta posterior al envío para borrar el video y el JSON locales no se
  ejecutó porque esta QA no tiene SMTP; la lógica queda cubierta por revisión y
  `node --check`.
- No se probó Safari/iOS ni una cámara física; el flujo no recodifica el video y
  guarda el original con rango, por lo que no depende de `canvas.captureStream`.
- El envío real por SMTP con adjuntos se cubre con adaptador falso en
  `tests/test_modo_developer.py`; en esta QA local no se configuró SMTP.
