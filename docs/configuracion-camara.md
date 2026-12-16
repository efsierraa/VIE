# Configuración de cámara

Los tres visores de portería usan la cámara del dispositivo y comparten dos preferencias
del navegador: qué cámara usar y qué tipo de código leer. La preferencia es del
dispositivo y del navegador, no de la cuenta; no se envían nombres de dispositivos al
servidor.

| Pantalla | Visor | Uso |
|---|---|---|
| `/guarda` | `#reader` | Validar pases de visita y reclamos de paquete |
| `/guarda/paquetes` | `#reader-guia` | Leer la guía del paquete |
| `/guarda/paquetes` | `#reader-pkg` | Leer el reclamo de un paquete para entregarlo |

## Cámara y tipo de código

El diálogo **Configuración de cámara** (`#dialogo-config-camara`, en
`app/templates/_configuracion_camara.html`) contiene:

- **Cámara para escanear**: **Automática (la que elija el navegador)** o una de las
  cámaras de video disponibles. Se guarda en `localStorage` con la clave `vie_camara_id`
  y solo contiene el `deviceId` elegido.
- **Tipo de código para los visores**: tres opciones excluyentes:
  - **Código de barras y QR** (valor `ambos`, por defecto): los tres visores intentan leer
    el formato que corresponda.
  - **Solo código de barras** (`barras`): los tres visores leen códigos de barras.
  - **Solo QR** (`qr`): los tres visores leen códigos QR.
  La preferencia se guarda en `localStorage` con la clave `vie_tipo_codigo`.
- El botón **Permitir cámara**, visible cuando el navegador todavía no entrega nombres o
  identificadores de dispositivos.
- Los botones **Cancelar** y **Guardar**.
- Una línea de estado (`role="status"`) y un aviso (`role="alert"`) para errores o para
  una cámara guardada que ya no está disponible.

El código de barras no exige una cámara costosa: una webcam estándar como la Brio 100
sirve. Por eso el modo **Código de barras** está disponible en los tres visores y no es
exclusivo del visor de guías. El contenido leído se procesa igual que hoy: en `/guarda` y
`#reader-pkg` el texto de un código de barras se envía como el mismo token o pase firmado
que llevaría el QR; en `#reader-guia` el texto se normaliza como número de guía.

Los cambios se aplican la próxima vez que se inicia una cámara; no reinician un visor que
ya esté abierto.

```mermaid
flowchart TD
  A[Menú flotante] -->|Configuración de cámara| B[Abrir diálogo]
  B --> C{¿API de cámara disponible?}
  C -->|No| D[Pedir HTTPS o localhost]
  C -->|Sí| E[enumerateDevices]
  E --> F{¿Hay deviceId y etiquetas?}
  F -->|Sin permiso o sin etiquetas| G[Mostrar Automática y Permitir cámara]
  G -->|Permitir cámara| H[getUserMedia temporal y detener pistas]
  H --> E
  F -->|Lista disponible| I[Seleccionar cámara guardada o Automática]
  I --> J[Elegir tipo de código: ambos, barras o qr]
  J -->|Guardar| K[localStorage vie_camara_id y vie_tipo_codigo]
  K --> L[Cerrar diálogo]
```

**Guardar** queda habilitado cuando termina la carga del diálogo, aunque no haya cámaras
disponibles o falte permiso, para que el tipo de código se pueda guardar igual. Si el
selector de cámara está deshabilitado, no se toca la cámara guardada. **Cancelar**,
`Escape` o un clic fuera cierran sin escribir ninguna preferencia.

## Cómo se aplica cada modo

| Modo | `#reader` y `#reader-pkg` | `#reader-guia` |
|---|---|---|
| `qr` | `Html5Qrcode` sobre el stream de la cámara; comportamiento anterior. | `Html5Qrcode` dentro de `#reader-guia`; el QR leído se normaliza como guía. |
| `barras` | Cámara propia con `getUserMedia` y `EscaneoBarras` en modo texto libre; el texto se entrega al mismo flujo que el QR. | Cámara propia de guías con `EscaneoBarras`, indicador rojo/verde y recuadro de lectura. |
| `ambos` | `Html5Qrcode` para QR y un bucle de `EscaneoBarras` sobre el mismo `<video>` para códigos de barras. El primero que lea entrega el texto. | `Html5Qrcode` para QR y bucle de `EscaneoBarras` sobre su `<video>` para la guía; conserva el indicador, el recuadro y el zoom. |

En los modos con código de barras, `BarcodeDetector` se usa si el navegador lo expone, con
formatos lineales; si no existe, lee el decodificador Code128 propio. El texto libre de
los visores de QR acepta caracteres imprimibles porque un token firmado es largo y lleva
puntos, guiones y guiones bajos; el servidor sigue validando la firma, el uso único y la
vigencia.

La lectura en modo código de barras sobre los visores de QR usa la misma interfaz
`pause`/`resume`/`stop`/`clear` que `Html5Qrcode`, de modo que los botones de detener, el
cierre tras un acierto y el reintento tras un error transitorio no cambian.

## Arranque de cámara y respaldo

`app/static/js/porteria.js` expone las funciones compartidas:

- `leerCamaraGuardada()` y `guardarCamaraSeleccionada(deviceId)`: leen y escriben
  `vie_camara_id` con manejo de errores (por ejemplo, modo privado).
- `leerTipoCodigo()` y `guardarTipoCodigo(valor)`: leen y escriben `vie_tipo_codigo`;
  valores válidos `ambos`, `barras` y `qr`; sin valor válido se usa `ambos`.
- `restriccionesVideoCamara(opciones, usarAutomatica)`: devuelve
  `{deviceId: {exact: id}, ...opciones}` si hay una cámara guardada; si no,
  `{facingMode: "environment", ...opciones}`.
- `iniciarConCamaraSeleccionada(iniciar, opciones)`: envuelve `getUserMedia` para la
  cámara propia de guías y para el modo solo código de barras. Pide
  `width: {ideal: 1920}` y `height: {ideal: 1080}`.
- `iniciarEscanerQrConRespaldo(...)`: envuelve `Html5Qrcode.start()` para el modo solo QR.
- `iniciarEscanerQrAltaResolucion(...)`: `Html5Qrcode` con `videoConstraints` que combinan
  la cámara elegida (o `facingMode: "environment"`) con la resolución ideal
  `1920×1080`; se usa en los modos que también leen códigos de barras.
- `iniciarEscanerSoloBarras(...)`, `iniciarEscanerAmbos(...)` e
  `iniciarEscanerSegunModo(...)`: eligen el arranque según `leerTipoCodigo()`.
- `crearBucleLectorBarras(video, opciones)`: temporizador de `150 ms` que crea el lector
  sobre un `<video>` existente y expone `iniciar`, `pausar`, `reanudar` y `detener`.
- `crearDetectorCodigo(formatos)`: crea `BarcodeDetector` con los formatos soportados o
  devuelve `null`.
- `aplicarControlesCamara(pista)`: si `getCapabilities()` expone `focusMode`,
  `exposureMode` o `whiteBalanceMode` con valor `continuous`, los aplica con
  `applyConstraints({advanced: [...]})`; si la pista no los expone o los rechaza, la
  cámara sigue funcionando igual.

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
- El selector de cámara y el grupo de opciones de tipo de código tienen etiqueta visible;
  los estados usan `role="status"`/`role="alert"` y los botones respetan los objetivos
  táctiles de 44 px.
- No hay scripts ni estilos inline: el comportamiento vive en `app/static/js/porteria.js`
  y `app/static/js/app.js`; los estilos en `app/static/style.css`.

## Dónde vive el código

- `app/templates/base.html`: menú flotante accesible y bloque `menu_extra`.
- `app/templates/_configuracion_camara.html`: diálogo compartido de configuración.
- `app/templates/guarda.html` y `app/templates/guarda_paquetes.html`: entrada de menú,
  diálogo, aviso de cámara y carga de `escaneo_barras.js`.
- `app/static/js/porteria.js`: diálogo, enumeración, persistencia, tipo de código y
  helpers de arranque.
- `app/static/js/guarda_ingresos.js` y `app/static/js/guarda_paquetes.js`: uso de los
  helpers en los tres visores.
- `app/static/js/escaneo_barras.js`: lector Code128 propio, recorte del zoom y validación
  de texto libre.
- `app/static/app.js`: apertura/cierre accesible del menú flotante.
- `app/static/style.css`: estilos del menú, del diálogo y del recuadro de guía.

La verificación del selector de cámara está en
[`docs/qa/selector-camara-164/README.md`](qa/selector-camara-164/README.md). La del lector
de guías con webcam y el selector de tipo de código está en
[`docs/qa/escaneo-webcam-167/README.md`](qa/escaneo-webcam-167/README.md).
