# QA escritorio — Selector de cámara (#164)

Revisión de `/guarda` y `/guarda/paquetes` a 1100 × 900 en Chromium headless (Chrome 159) sobre la rama `efsierraa/selector-camara`, con simulación de dos cámaras y de los estados de permisos. No se modificó código de la aplicación; solo se crearon archivos en `ignored/qa-config-camara/` y este reporte con sus capturas en `docs/qa/selector-camara-164/escritorio-*.png`.

Esta es la corrida final tras las correcciones de B1, B2, B3 y la decisión de producto sobre O1. Se ejecutó contra el commit `c72134f` (`fix(porteria): atiende revisión del selector de cámara`), con `app/static/js/porteria.js` de fecha 14:55:52. Se regeneraron las capturas y `ignored/qa-config-camara/resultados.json` con esta revisión.

## Metodología

- **App**: `http://127.0.0.1:8131` (uvicorn, `VIE_ENFORCE_ADMIN_2FA=0`, `VIE_COOKIE_SECURE=0`, `VIE_RATE_LIMIT=0`), sobre una copia de `vie_qa.db` en `ignored/qa-config-camara/vie_qa_config_camara.db`. No se tocó `vie_qa.db` ni el puerto 8443. Login con código `norte`, usuario `guarda_norte`, clave `clave123`.
- **Navegador**: Chrome 159 headless con perfil propio (`ignored/qa-config-camara/chrome-perfil-escritorio-v4`), CDP en el puerto 9381 y flags `--use-fake-device-for-media-stream --use-fake-ui-for-media-stream` para obtener un stream real de video falso detrás del arnés.
- **Simulación**: `ignored/qa-config-camara/injected_camara.js` se inyecta con `Page.addScriptToEvaluateOnNewDocument`. Sustituye `navigator.mediaDevices.enumerateDevices` y `getUserMedia`:
  - Enumera `cam-a` («Webcam integrada») y `cam-b` («Cámara USB»), más un `audioinput` que la app filtra.
  - Registra cada llamada a `getUserMedia` con sus restricciones, resultado y error, y puede rechazar con `NotFoundError`, `OverconstrainedError` o `NotAllowedError`.
  - Para los visores llama al `getUserMedia` original con `{video: true}` (stream falso de Chrome) cuando la restricción pasa; los fallos simulados rechazan antes.
  - Las etiquetas vacías, los `deviceId` vacíos, la ausencia de cámaras, el error de enumeración y `navigator.mediaDevices` ausente se controlan con un estado en `localStorage` (`__qa_cam_state`).
- **Script**: `ignored/qa-config-camara/run_qa.py` (resultados completos en `ignored/qa-config-camara/resultados.json`). Los clics de menú, diálogo y botones se hicieron con eventos de ratón/CDP donde importaba el foco o el cierre por backdrop; el resto con `element.click()` y esperas explícitas.
- **Verificación específica de `c72134f`**: los avisos y el botón «Permitir cámara» se muestran/ocultan solo con el atributo `hidden` y siguen siendo visibles cuando corresponde (`#aviso-camara`, `#config-camara-aviso`, `#config-camara-permitir`); en fallo total de cámara QR, el botón «Iniciar cámara» queda habilitado, la ✕ de detener permanece oculta y no se publica un escáner inválido; el foco vuelve al FAB `#menu-toggle` al cerrar el diálogo (el disparador queda oculto al cerrarse el menú); el reintento de QR conserva el `deviceId` capturado una sola vez al inicio.
- **Alcance de la simulación**: `Html5Qrcode.start` no se sustituyó; se observaron las restricciones que la librería real 2.3.8 pasa a `navigator.mediaDevices.getUserMedia`. El estado sin API se reprodujo eliminando `navigator.mediaDevices` antes de cargar la página (equivalente a un contexto no seguro; no se levantó un origen HTTP no seguro real). No se probaron cámaras físicas.

## Resultados

Resumen de la corrida final: **100 de 100 comprobaciones en verde**, sin errores de consola inesperados.

| Área | Caso | Esperado | Observado | Estado |
|---|---|---|---|---|
| Menú | Abrir menú flotante con clic real en `/guarda` | `aria-expanded="true"`, panel visible, entrada «Configuración de cámara» | Panel visible, botón real, texto correcto; el panel se cierra al abrir el diálogo | OK |
| Diálogo | Cámaras enumeradas | Automática + «Webcam integrada» + «Cámara USB» | Opciones y textos correctos; estado «Se encontraron 2 cámaras.»; Guardar habilitado; Permitir oculto; foco inicial en el selector | OK |
| Persistencia | Seleccionar `cam-b` y Guardar | `localStorage.vie_camara_id = "cam-b"`, diálogo cerrado, foco a `#menu-toggle` | Correcto | OK |
| Persistencia | Recargar `/guarda` y reabrir diálogo | `cam-b` sigue seleccionada | Correcto; `localStorage` conserva `cam-b` | OK |
| Visor QR `/guarda` | Iniciar cámara (`#btn-cam`) con `cam-b` | `getUserMedia` con `video.deviceId = {exact: "cam-b"}` | Registrado `{audio:false, video:{deviceId:{exact:"cam-b"}}}`; visor inicia, sin aviso | OK |
| Visor guía `/guarda/paquetes` | Iniciar (`#btn-cam-guia`) con `cam-b` | `deviceId: {exact: "cam-b"}` y opciones de resolución | Registrado `{video:{deviceId:{exact:"cam-b"}, width:{ideal:1920}, height:{ideal:1080}}, audio:false}`; inicia, sin aviso | OK |
| Visor QR paquetes | Iniciar (`#btn-cam-pkg`) con `cam-b` | `deviceId: {exact: "cam-b"}` | Registrado `{audio:false, video:{deviceId:{exact:"cam-b"}}}`; inicia, sin aviso | OK |
| Respaldo QR `/guarda` | `cam-b` falla con `NotFoundError` | Reintento con `facingMode: "environment"`, aviso `#aviso-camara`, preferencia intacta | Dos llamadas (`deviceId.exact cam-b` falla y `facingMode:"environment"` inicia); `#aviso-camara` visible con el texto documentado; `vie_camara_id` sigue en `cam-b` (`escritorio-guarda-aviso-respaldo.png`) | OK |
| Respaldo guía | `cam-b` falla con `OverconstrainedError` | Reintento con `facingMode: "environment"`, aviso, preferencia intacta | Dos llamadas (`cam-b` y `facingMode:"environment"` con width/height); aviso visible; preferencia intacta | OK |
| Respaldo QR paquetes | `cam-b` falla con `NotFoundError` | Reintento con `facingMode: "environment"`, aviso, preferencia intacta | Dos llamadas; aviso visible; `vie_camara_id` sigue en `cam-b` (`escritorio-paquetes-aviso-respaldo-pkg.png`) | OK |
| Fallo total QR `/guarda` | Ambos intentos fallan con `NotFoundError` | Error visible, sin ruido de consola por `detener escáner` | Dos intentos (cam-b y automática); error visible; **sin** `console.error` de `detener escáner` (`escritorio-guarda-fallo-total-qr.png`) | OK |
| Fallo total QR paquetes | Ambos intentos fallan con `NotFoundError` | Error visible, sin ruido de consola por `detener escáner` | Dos intentos; `#pkg-entrega` muestra «No se encontró una cámara. Digita el código del paquete.»; **sin** `console.error` de `detener escáner` (`escritorio-paquetes-fallo-total-qr.png`) | OK |
| Guardada desaparecida | Preferencia `cam-x` no listada | Aviso, Automática seleccionada, no borrar hasta Guardar | Aviso «La cámara guardada ya no está disponible. Elige otra o usa la automática.», selector en Automática, `vie_camara_id` sigue `cam-x`; Cancelar no borra; cambiar selección oculta aviso; Guardar `cam-a` actualiza; Guardar Automática borra la clave | OK |
| Permitir cámara | Etiquetas vacías con `deviceId` presente | Lista con nombres genéricos, estado pidiendo permiso, botón visible; tras permiso actualiza nombres y detiene pistas | Opciones «Cámara 1»/«Cámara 2», estado correcto, una llamada `getUserMedia({video:true})`, pistas `ended`, etiquetas reales, botón oculto, selección `cam-b` conservada | OK |
| Permitir cámara | `deviceId` y etiquetas vacíos | Solo Automática deshabilitada, estado de permiso, botón visible; tras permiso lista las 2 cámaras | Correcto; Guardar pasa de deshabilitado a habilitado | OK |
| Permiso denegado | `NotAllowedError` al pulsar Permitir | Mensaje de permiso y botón rehabilitado | Mensaje «No hay permiso para usar la cámara. Actívalo en los ajustes del navegador y vuelve a intentar.»; Permitir visible y habilitado | OK |
| Sin cámaras | Permiso concedido y enumeración vacía | «No se encontró ninguna cámara en este dispositivo.» y Permitir oculto | Correcto | OK |
| Sin API | `navigator.mediaDevices` ausente con preferencia `cam-b` guardada | Mensaje HTTPS/localhost, selector y Guardar deshabilitados para proteger la preferencia, Permitir oculto, `aria-busy="false"` | Mensaje, selector, Permitir, `aria-busy` y Guardar deshabilitado correctos; al cancelar, `vie_camara_id` sigue en `cam-b` y el foco vuelve a `#menu-toggle` (`escritorio-dialogo-sin-api.png`) | OK |
| `devicechange` | Agregar `cam-c` y despachar evento con el diálogo abierto | Lista se actualiza a 3 cámaras conservando `cam-b` | Opciones Automática, `cam-a`, `cam-b`, `cam-c`; estado «Se encontraron 3 cámaras.»; `cam-b` seleccionada | OK |
| Error de enumeración | `enumerateDevices` rechaza en carga nueva con `cam-b` guardada | Mensaje de error, `aria-busy="false"`, Guardar deshabilitado para proteger la preferencia, «Reintentar» visible | Estado «No se pudo acceder a la cámara. Intenta de nuevo.», `aria-busy="false"`, Guardar deshabilitado, preferencia intacta y botón «Reintentar» visible (`escritorio-dialogo-error-enumeracion.png`) | OK |
| Error de enumeración | Pulsar «Reintentar» cuando la enumeración vuelve a funcionar | Lista las 2 cámaras, conserva selección, restaura el botón | Lista Automática + 2 cámaras; `cam-b` seleccionada; estado «Se encontraron 2 cámaras.»; Guardar habilitado; el botón se oculta y vuelve a «Permitir cámara» (`escritorio-dialogo-error-reintentar.png`) | OK |
| Error de enumeración | Cerrar y reabrir el diálogo sin recargar tras un error | Selector limpio (solo Automática), sin opciones ni valor obsoletos | Solo Automática, `selectValue=""`, Guardar deshabilitado, preferencia `cam-b` intacta y estado de error | OK |
| Teclado / backdrop | Escape y clic fuera del diálogo | Cierre y foco a `#menu-toggle` | Ambos cierran; Escape devuelve el foco a `#menu-toggle` | OK |

## Hallazgos visuales / UX / UI (1100 × 900)

- El diálogo mide 448 × 298 px en estado normal y 359 px cuando muestra el botón «Reintentar»; queda centrado con backdrop, sin desbordes ni scroll interno a esta altura. El foco inicial cae en el selector o, si está deshabilitado, en «Reintentar»/cerrar; al cerrar vuelve a `#menu-toggle` con Guardar, Cancelar, Escape o clic fuera.
- El respaldo de cámara se ve coherente en los tres visores: el aviso ámbar «La cámara guardada no está disponible. Se usó la cámara automática.» aparece arriba del card de escaneo y la cámara automática sí queda iniciada. En `/guarda` la vista previa ocupa la tarjeta de cámara; en `/guarda/paquetes` el aviso queda encima de los cards.
- En el menú flotante, «Configuración de cámara» se parte en dos líneas porque el panel mide 11 rem; se lee completo y no se solapa con el pie ni con el FAB. Es aceptable.
- Los estados con etiquetas vacías se entienden: el selector muestra «Cámara 1»/«Cámara 2», el texto explica que hay que permitir la cámara y el botón «Permitir cámara» queda visible encima de la fila Cancelar/Guardar. Tras conceder permiso, los nombres reales reemplazan a los genéricos sin perder la selección.
- En «sin API» y en error de enumeración, Guardar queda deshabilitado y la preferencia guardada no se toca; en error de enumeración se ofrece «Reintentar». Es coherente con la decisión de producto de priorizar no borrar la preferencia desde un selector deshabilitado.
- Si se abre el diálogo con éxito, se cierra y se vuelve a abrir con error de enumeración, el selector aparece únicamente con Automática (deshabilitado), sin restos de la lista anterior; el mensaje de error explica la situación.
- El mensaje de error de fallo total sigue siendo distinto entre visores: `/guarda` muestra el texto genérico y `/guarda/paquetes` muestra «No se encontró una cámara». No es un problema grave.

## Bugs y seguimiento

### B1 (Alta, resuelto y confirmado): respaldo de los dos visores QR

- **Dónde estaba**: `app/static/js/porteria.js:76-77` (`esErrorCamaraNoDisponible`) y `iniciarEscanerQrConRespaldo` (`app/static/js/porteria.js:99-127`).
- **Estado actual**: `esErrorCamaraNoDisponible` reconoce `err.name` y el texto de error de `Html5Qrcode` (`NotFoundError`/`OverconstrainedError` en `String(err)`). En `/guarda` y `/guarda/paquetes`, con `cam-b` guardada y `NotFoundError`, se registran dos llamadas: `{audio:false, video:{deviceId:{exact:"cam-b"}}}` (rechazada) y `{audio:false, video:{facingMode:"environment"}}` (aceptada); `#aviso-camara` se muestra con el texto documentado y `vie_camara_id` sigue en `cam-b`. El visor de guía sigue funcionando con `OverconstrainedError`.
- **Evidencia**: `escritorio-guarda-aviso-respaldo.png`, `escritorio-paquetes-aviso-respaldo-pkg.png`, `escritorio-paquetes-aviso-respaldo-guia.png` y `resultados.json` (`guarda_fallback_notfound`, `pkg_fallback_notfound`, `guia_fallback_overconstrained`).

### B2 (Baja, resuelto y confirmado): error de consola al cerrar un escáner QR que falló

- **Dónde**: `app/static/js/porteria.js:769-778` (`cerrarEscaner`), invocado desde `app/static/js/guarda_ingresos.js:102` y `app/static/js/guarda_paquetes.js:758`.
- **Estado actual**: `scanner.stop()` está envuelto en `Promise.resolve().then(() => scanner.stop())` (línea 771), por lo que el lanzamiento síncrono `"Cannot stop, scanner is not running or paused."` entra al `.catch` y se filtra por `/not running|not paused/i`; no llega al `catch` exterior de la línea 778.
- **Evidencia**: en el fallo total (ambos intentos rechazados con `NotFoundError`) de `/guarda` y `/guarda/paquetes` ya no aparece ningún `console.error` de `detener escáner` (`resultados.json`, secciones `fallo_total_guarda` y `fallo_total_pkg`; capturas `escritorio-guarda-fallo-total-qr.png` y `escritorio-paquetes-fallo-total-qr.png`). Los 4 errores de consola restantes de la corrida son los `console.error` esperados de los estados simulados: permiso denegado (`NotAllowedError`) y tres enumeraciones fallidas (`NotReadableError`).

### B3 (Baja/Media, resuelto y confirmado): lista obsoleta al reabrir tras un error de enumeración

- **Dónde**: `app/static/js/porteria.js:194-198` en `cargarCamarasConfig`.
- **Estado actual**: al iniciar la carga del diálogo se hace `select.replaceChildren()` y se agrega solo la opción Automática antes de enumerar. Si se abre con éxito, se cierra y se reabre con `enumerateDevices` fallando, el selector queda con una sola opción (Automática), `selectValue=""`, deshabilitado y con la preferencia `cam-b` intacta.
- **Evidencia**: `resultados.json` sección `error_enumeracion_reabrir` y `escritorio-dialogo-error-enumeracion.png`.

### O1 (cerrado por decisión de producto): Guardar deshabilitado en sin API y error de enumeración

- **Decisión**: no se habilita Guardar en estos estados porque, con el selector deshabilitado, pulsar Guardar podía borrar una preferencia guardada; se prioriza conservar la preferencia y se ofrece «Reintentar» en el error de enumeración.
- **Verificación**: con `cam-b` guardada, en «sin API» y en error de enumeración, Guardar está deshabilitado, `vie_camara_id` permanece en `cam-b` al cerrar y «Reintentar» recupera la lista cuando la enumeración vuelve a funcionar. Tras la recuperación, Guardar se habilita y la selección `cam-b` se conserva. Evidencia: `escritorio-dialogo-sin-api.png`, `escritorio-dialogo-error-enumeracion.png`, `escritorio-dialogo-error-reintentar.png` y `resultados.json`.

## Capturas

Todas en `docs/qa/selector-camara-164/` a 1100 × 900:

- `escritorio-guarda-menu.png`, `escritorio-guarda-dialogo-camaras.png`, `escritorio-guarda-dialogo-seleccion-b.png`
- `escritorio-dialogo-guardada-desaparecida.png`, `escritorio-dialogo-etiquetas-vacias.png`, `escritorio-dialogo-permitir-concedido.png`
- `escritorio-dialogo-ids-vacias.png`, `escritorio-dialogo-permiso-denegado.png`, `escritorio-dialogo-sin-api.png`
- `escritorio-dialogo-devicechange.png`, `escritorio-dialogo-error-enumeracion.png`, `escritorio-dialogo-error-reintentar.png`
- `escritorio-guarda-camara-b-activa.png`, `escritorio-paquetes-dialogo-camaras.png`, `escritorio-paquetes-guia-b-activa.png`, `escritorio-paquetes-qr-b-activa.png`
- `escritorio-guarda-aviso-respaldo.png` (respaldo QR en `/guarda`), `escritorio-paquetes-aviso-respaldo-guia.png` (respaldo en guía), `escritorio-paquetes-aviso-respaldo-pkg.png` (respaldo QR en paquetes)
- `escritorio-guarda-fallo-total-qr.png`, `escritorio-paquetes-fallo-total-qr.png` (fallo total de cámara QR: error visible y sin ruido de consola)

## Conclusión

**100/100 comprobaciones en verde contra `c72134f`.** B1, B2 y B3 están corregidos y verificados; O1 queda cerrado con la decisión de mantener Guardar deshabilitado en los estados sin enumeración para no perder la preferencia guardada, ofreciendo «Reintentar». El selector de cámara, la persistencia, el respaldo de los tres visores, los estados de permiso, la limpieza de escáneres fallidos y la accesibilidad del diálogo cumplen lo esperado en escritorio, sin regresiones observadas.
