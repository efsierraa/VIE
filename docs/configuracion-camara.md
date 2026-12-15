# Configuración de cámara

Los tres visores de portería usan la cámara de video del dispositivo:

- `/guarda` (`#reader`): QR de visitas y paquetes con `Html5Qrcode`.
- `/guarda/paquetes` (`#reader-guia`): guía con `getUserMedia` y el lector de `escaneo_barras.js`.
- `/guarda/paquetes` (`#reader-pkg`): QR de paquetes con `Html5Qrcode`.

En un computador con varias cámaras (webcam integrada, USB o virtual), el navegador elige una por defecto. El menú **Configuración de cámara** permite elegir cuál usar. La preferencia es del dispositivo y del navegador, no de la cuenta: se guarda en `localStorage` con la clave `vie_camara_id` y solo contiene el `deviceId` de la cámara elegida.

## Dónde está el menú

En `/guarda` y `/guarda/paquetes`, el menú flotante hamburguesa incluye la entrada **Configuración de cámara**. Al pulsarla se cierra el menú y se abre el diálogo modal `#dialogo-config-camara` (`app/templates/_configuracion_camara.html`).

El diálogo contiene:

- Un selector **Cámara para escanear** con la opción **Automática (la que elija el navegador)** y las cámaras de video disponibles.
- El botón **Permitir cámara**, visible cuando el navegador todavía no entrega nombres o identificadores de dispositivos.
- Los botones **Cancelar** y **Guardar**.
- Una línea de estado (`role="status"`) y un aviso (`role="alert"`) para errores o para una cámara guardada que ya no está disponible.

El cambio se aplica la próxima vez que se inicia una cámara; no reinicia un visor que ya esté abierto.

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
  I -->|Guardar| J[localStorage vie_camara_id]
  J --> K[Cerrar diálogo]
```

## Aplicación en los visores

`app/static/js/porteria.js` expone las funciones compartidas:

- `leerCamaraGuardada()` y `guardarCamaraSeleccionada(deviceId)`: leen y escriben `localStorage` con manejo de errores (por ejemplo, modo privado).
- `restriccionesVideoCamara(opciones, usarAutomatica)`: devuelve `{deviceId: {exact: id}, ...opciones}` si hay una cámara guardada; si no, `{facingMode: "environment", ...opciones}`.
- `iniciarConCamaraSeleccionada(iniciar, opciones)`: envuelve `getUserMedia` para el visor de guías.
- `iniciarEscanerQrConRespaldo(...)`: envuelve `Html5Qrcode.start()` para los dos visores de QR.

Si la cámara guardada falla al iniciar con `OverconstrainedError` o `NotFoundError`, el visor reintenta una vez con la cámara automática (`facingMode: "environment"`), muestra el aviso **La cámara guardada no está disponible. Se usó la cámara automática.** y conserva la preferencia para que el guarda decida si la cambia en el diálogo.

## Permisos y estados

Antes de conceder permiso, `enumerateDevices()` puede devolver dispositivos sin etiqueta o sin `deviceId`. El diálogo no pide la cámara automáticamente: muestra la opción Automática y el botón **Permitir cámara**. Al pulsarlo se llama a `getUserMedia({video: true})`, se detienen las pistas de inmediato y se vuelve a enumerar.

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

El diálogo escucha `devicechange` mientras está abierto y vuelve a enumerar si cambian los dispositivos. La lista de opciones se construye con `document.createElement` y `textContent`; no se inserta HTML con nombres de dispositivos.

En error de enumeración o sin API, **Guardar** queda deshabilitado para no borrar por accidente una preferencia guardada mientras el selector no tiene opciones; el botón **Reintentar** vuelve a enumerar cuando la API está disponible.

## Accesibilidad y CSP

- El diálogo es un `<dialog>` nativo abierto con `showModal()`, con `aria-labelledby`, `aria-describedby` y foco devuelto al botón hamburguesa al cerrar.
- El botón hamburguesa es un `<button>` real con `aria-expanded` y `aria-controls`; el panel se cierra al tocar fuera o con `Escape`.
- El selector tiene etiqueta visible, los estados usan `role="status"`/`role="alert"` y los botones respetan los objetivos táctiles de 44 px.
- No hay scripts ni estilos inline: el comportamiento vive en `app/static/js/porteria.js` y `app/static/js/app.js`; los estilos en `app/static/style.css`.

## Dónde vive el código

- `app/templates/base.html`: menú flotante accesible y bloque `menu_extra`.
- `app/templates/_configuracion_camara.html`: diálogo compartido de configuración.
- `app/templates/guarda.html` y `app/templates/guarda_paquetes.html`: entrada de menú, diálogo y aviso de cámara.
- `app/static/js/porteria.js`: diálogo, enumeración, persistencia y helpers de arranque.
- `app/static/js/guarda_ingresos.js` y `app/static/js/guarda_paquetes.js`: uso de los helpers en los tres visores.
- `app/static/app.js`: apertura/cierre accesible del menú flotante.
- `app/static/style.css`: estilos del menú y del diálogo.

La verificación funcional y visual está en
[docs/qa/selector-camara-164/README.md](qa/selector-camara-164/README.md).
