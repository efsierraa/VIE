# Modo developer: captura de video, logs y etiqueta del restaurador experimental

El modo developer es una superficie interna de VIE para producir capturas del
restaurador experimental Code128 con IA y enviarlas a soporte. La superadministración de
plataforma lo activa y alcanza solo a las cuentas que elige; una cuenta con el modo activo
ve un enlace **Modo developer** en la cabecera y puede entrar a `/developer`. El modo no
cambia el rol de la cuenta ni le da acceso a datos operativos de otros conjuntos.

El video y su JSON se guardan en el equipo local de la persona que captura, no en el
servidor. La base conserva solo metadatos livianos, logs acotados y estados; el servidor
recibe el video únicamente cuando la persona lo envía por correo a `soporte@vie-app.co`
(o al destino configurado en `VIE_DEVELOPER_EMAIL`) y no lo persiste. La ingesta
posterior desde la carpeta local o desde el correo se hace con
`scripts/ingerir_capturas_developer.py`, que valida los archivos, actualiza
`developer_captures` y deja el video en el equipo del operador o en un staging local
ignorado por Git.

Este documento explica el alcance, los permisos, los datos que se guardan, los límites y
el envío por correo. La investigación que fundamenta el diseño está en
[`outputs/deep-research-modo-developer-ia-2026-12-26.md`](../outputs/deep-research-modo-developer-ia-2026-12-26.md)
y su procedencia en
[`outputs/deep-research-modo-developer-ia-2026-12-26.provenance.md`](../outputs/deep-research-modo-developer-ia-2026-12-26.provenance.md).

## Actores y términos

| Término | Significado |
|---|---|
| **Superadministración** | Cuenta `superadmin` de plataforma; única que puede activar, revocar o consultar el modo developer por cuenta. |
| **Cuenta developer** | Cuenta ordinaria de un conjunto (admin, guarda, residente, piscina u otra existente) con `users.developer_mode = true`. |
| **Captura** | Paquete formado por un video WebM/MP4 (opcional si el navegador no permite grabar), un sidecar JSON con logs y metadatos, una etiqueta de guía y una fila en `developer_captures`. |
| **Etiqueta** | Texto real de la guía que se espera leer, validado con `[A-Za-z0-9-]{6,40}`. No es la lectura del lector; es el ground truth declarado por la persona. |
| **Staging de correo** | Copia local validada de los adjuntos de un correo en `ignored/ingesta-correo/<uuid>/<hash-message-id>/`, con manifiesto de procedencia; no es una tabla de la base y no entra al repositorio. |
| **Staging** | La captura registrada tal cual, con `label_status = pendiente_confirmacion`; todavía no entra al dataset curado. |
| **Dataset curado** | `datasets/escaneo-guias/` con `manifest.json`, `raw-material.json`, `real/perfiles.npz` y sus hashes y splits validados por `datasets/escaneo-guias/validar.py`. |

## Flujo

```mermaid
flowchart TD
  S[Superadministración] -->|PATCH /api/plataforma/developer| F[users.developer_mode]
  F -->|en cada petición| P[/developer y /api/developer/*]
  P --> C[Cámara + EscaneoBarras + RestauracionBarras]
  C --> L[Logs acotados en memoria]
  C --> R[MediaRecorder sobre el stream de cámara]
  L --> G[Guardar captura]
  R --> G
  G -->|sin video| B[(developer_captures: metadatos y logs)]
  G -->|video y sidecar JSON| D[Equipo local: carpeta elegida en el navegador]
  D -->|sidecar y video locales| I[Ingesta: carpeta local o correo\nscripts/ingerir_capturas_developer.py]
  D -->|marca manual opcional| H[scripts/marcar_captura_developer.py]
  H --> B
  B --> E[Enviar a soporte@vie-app.co]
  D -->|video subido solo al enviar| E
  E --> M[Correo con video + JSON adjuntos; el servidor no los conserva]
  M -->|adjuntos + cabeceras| I
  I -->|dry-run o --aplicar| B[(developer_captures)]
  I -->|--fuente correo --aplicar| Q[(Staging local ignorado\nignored/ingesta-correo)]
  I -.->|etiqueta confirmada por el mantenedor| C[Curaduría del dataset versionado]
```

## Activación y permisos

- `users.developer_mode` es un booleano independiente del rol. Nace en `false` y la
  migración de arranque `_agregar_modo_developer_usuario` lo agrega de forma
  idempotente en SQLite y PostgreSQL.
- En `/plataforma`, la tarjeta **Modo developer** permite:
  - activar o revocar el modo en las filas de administración de cada conjunto;
  - habilitar cualquier otra cuenta escribiendo su **usuario** y el **código del
    conjunto**, sin listar nombres, correos ni teléfonos;
  - ver las cuentas habilitadas con su rol, código de conjunto, quién lo habilitó y
    desde cuándo, y revocarlas.
- Solo `ROLE_SUPERADMIN` puede cambiar el flag. Las rutas `/api/plataforma/developer`
  validan origen y escriben en la bitácora estructurada. Los cambios de flag se guardan
  además en `developer_access_audit` (actor, cuenta objetivo, acción, conjunto y fecha);
  los nombres de usuario de esa tabla se cifran con la capa PII.
- `/developer` y todos los endpoints `/api/developer/*` leen `developer_mode` de la
  cuenta en cada petición. Revocar el modo corta el acceso en la siguiente petición,
  sin esperar a que caduque la cookie de sesión. La suscripción vencida no bloquea
  esta superficie interna porque no opera datos del conjunto.
- La cuenta debe estar activa y su conjunto debe estar activo, igual que en el login
  normal. El superadministrador no puede habilitarse a sí mismo por esta vía.

## Interfaz `/developer`

La página tiene dos secciones enlazadas por anclas: **IA experimental** y
**Capturas**.

En **IA experimental** la página muestra tres pasos visibles en la misma superficie
(sin asistente modal ni clics extra para avanzar):

**1. Grabar.** La persona marca la casilla de autorización: autoriza guardar la
captura y, si pulsa un botón de envío, mandar el video, sus logs y su etiqueta a
`soporte@vie-app.co` (o al correo configurado en `VIE_DEVELOPER_EMAIL`). Abre la
cámara; el laboratorio reutiliza `EscaneoBarras.crearLector` con `RestauracionBarras`
activa mediante `RestauracionBarras.forzarRestauracionIa(true)`, que fuerza la
restauración en memoria sin escribir `vie_restauracion_ia` en `localStorage`; así no
altera la preferencia compartida de `/guarda` y `/guarda/paquetes` y no necesita limpieza
al salir, y pide una cámara de 640×480 sin audio. La
cámara elegida sale de **Configuración de cámara**, acción del menú flotante que abre el
mismo diálogo compartido de `/guarda` y guarda la preferencia en `localStorage`
(`vie_camara_id`), compartida con los demás lectores del navegador; si la cámara guardada no está
disponible, `iniciarCamara` reintenta en modo automático. En `/developer` el diálogo
solo ofrece la cámara y la estabilización por ráfaga (sin la casilla de restauración
experimental, porque el laboratorio la fuerza activa en memoria). El diálogo lo controla
`app/static/js/configuracion_camara.js`, compartido con el resto de superficies;
`app/static/js/modo_developer.js` conserva la grabación de streaming y los metadatos.
Al abrir la cámara se leen la
referencia y las especificaciones de la pista (`deviceId`, etiqueta, resolución, fps,
modo frontal/trasero y rangos de capacidades cuando el navegador los expone) y se
guardan con la captura. Los modelos, umbrales y consenso son los mismos del lector de
portería; no hay una copia del decodificador. Pulsa **Grabar video**: se graba el
`MediaStream` de la cámara con
`MediaRecorder` en WebM (`vp8`/`vp9`) o MP4 si el navegador lo soporta, sin audio ni
pantalla. La grabación se detiene automáticamente al llegar a 60 s o 15 MB, y avisa
al cerrar o recargar si queda trabajo sin guardar. Si el navegador no trae
`MediaRecorder` o ningún códec soportado, muestra un aviso y permite **Guardar solo
logs** con la misma etiqueta y confirmación; el servidor acepta una captura sin video
(`has_video = false`).

**2. Revisar y editar.** Al detener la grabación aparece la vista previa local con
controles de reproducción y el bloque **Tramo a conservar**: sliders de inicio y fin
con tiempos, **Reproducir tramo**, **Restablecer tramo** y **Descartar**. El video
guardado es siempre la grabación original completa; el tramo elegido se guarda como
rango no destructivo en metadatos, columna de base, sidecar y correo, para que la
curaduría o la ingesta futura apliquen el corte. La interfaz lo dice de forma
explícita y evita recodificar el video en el navegador. **Descartar** pide
confirmación si hay una captura sin guardar y no destruye el original de una captura
que ya esté en la lista.

**3. Etiquetar y confirmar.** La etiqueta de la guía se valida con
`[A-Za-z0-9-]{6,40}` y se puede escribir o corregir antes de guardar. El campo
(`#developer-etiqueta`) acepta el **lector USB o Bluetooth de códigos de barras en modo
teclado** mediante `app/static/js/lector_usb.js`: una lectura que cumpla el patrón
llena el campo, actualiza los botones, avisa junto al campo y lo deja enfocado y
editable para corregir; una lectura que no cumpla el patrón avisa sin sobrescribir el
valor y, si el campo está bloqueado mientras la captura se guarda o envía, avisa que la
lectura no se aplicó. Sin lector disponible, el campo se escribe a mano. El lector solo llena la
etiqueta y no marca la confirmación. Es obligatoria
la casilla «Confirmo que revisé el video y que esta etiqueta es el texto real de la
guía, no la lectura del lector»; además se aceptan notas opcionales (máximo 500
caracteres) y confianza opcional (alta, media o baja). **Guardar captura**,
**Guardar y enviar a soporte** y **Enviar a soporte** solo se habilitan con
consentimiento, etiqueta válida y confirmación. Después de guardar aparece **Enviar a
soporte** si no se envió en el mismo paso y la lista propia muestra el estado de
etiqueta y de envío.

Antes de guardar, la interfaz pide elegir la **carpeta local** si el navegador soporta
File System Access API (`showDirectoryPicker`): la elección se recuerda en IndexedDB
del navegador y la cabecera de la tarjeta muestra su nombre. Si el navegador no la
soporta, avisa que el video y el JSON se descargarán a la carpeta de descargas del
equipo.

Chrome y Edge no permiten seleccionar directamente las carpetas conocidas
Descargas, Documentos o Escritorio completas: muestran un aviso de que contienen
archivos del sistema (`AbortError`). La interfaz muestra la ayuda
`developer.local_ayuda` junto al botón y el error `developer.carpeta_requerida`
indica que hay que crear y elegir una subcarpeta (por ejemplo, `Descargas/VIE`); si
ya había una carpeta guardada, se conserva al cancelar o al recibir el bloqueo.

El panel de logs, plegable y con contador, muestra hasta 80 eventos recientes del
restaurador (`modelos_cargados`, `modelo_error`, `restauracion`, `lectura`) y el
registro en memoria conserva hasta 2 000 eventos. Cada evento lleva solo tiempo
relativo, tipo, texto de candidato, métricas numéricas, backend y error saneado; nunca
incluye cookies, tokens, cabeceras, correo, celular, nombres ni secretos. El registro
se vacía al iniciar una sesión nueva y no se escribe en `localStorage`.

En **Capturas** se listan solo las capturas propias, paginadas de 30 en 30 con total
de resultados, «Página X de Y», salto directo y ancla a la sección (la API de
capturas sigue devolviendo hasta 50), con etiqueta, fecha, duración, tamaño, estado
de etiqueta, estado de envío, la columna **Base de datos** (`Sin marcar`,
`Ingerida (manual)` o `Ingerida`) y un enlace autenticado **Descargar JSON**, que
reconstruye el sidecar desde la base.
El video no se descarga del servidor: vive en el equipo local donde se guardó. La
marca de ingesta es independiente del estado de etiqueta y de `email_status`; no
guarda el video en la base ni confirma la etiqueta. La página amplía su contenedor a
1080 px en escritorio para mostrar la tabla completa; en móvil la tabla conserva scroll
horizontal interno sin desbordar la página.
**Reenviar a soporte** solo está disponible cuando el envío anterior no terminó en
`enviado`; si el video sigue en IndexedDB del navegador, lo vuelve a subir.

## Almacenamiento y estados

### Equipo local y navegador

El navegador conserva el video y el sidecar JSON en el equipo de la persona:

- Con File System Access API, escribe ambos archivos en la carpeta local elegida
  (por ejemplo, `C:\Users\efsie\orca\VIE-efsierraa\ignored\test_material` en el
  checkout local del mantenedor). En macOS, Chrome y Edge bloquean `Downloads`,
  `Documents` y `Desktop` completas; hay que elegir una subcarpeta. El manejador de carpeta se guarda en IndexedDB y se
  restaura al recargar aunque el permiso de escritura esté pendiente; el permiso se
  confirma en el mismo clic de guardado sobre esa carpeta. El botón **Cambiar
  carpeta local** abre el selector para cambiar de dirección sin perder la carpeta
  anterior si se cancela. El navegador solo expone el nombre de la carpeta, no su
  ruta absoluta; la interfaz muestra ese nombre y recuerda el manejador para seguir
  escribiendo en la misma carpeta entre recargas. El hash SHA-256 del video usa
  `crypto.subtle`, disponible solo en contexto seguro (HTTPS o localhost); si falta,
  la página avisa que necesita HTTPS y no guarda el video.
- Sin esa API, descarga el video a la carpeta de descargas del navegador con un aviso
  visible que indica que el JSON queda en **Descargar JSON**, la acción de la fila.
- Mientras la captura no se envía, el video también queda en IndexedDB del navegador
  (`vie_developer_local`, clave `captura:<uuid>`) para poder subirlo al enviar o
  reintentar. Al recibir `enviado`, ese blob se borra de IndexedDB y el de capturas
  ya enviadas se limpia al cargar la página. Los archivos de la carpeta local
  permanecen en el equipo y los controla la persona: tras un envío exitoso, si el
  navegador conserva la carpeta local, la página pregunta si borra el video y el
  JSON locales; si la persona acepta se eliminan, y si no, se conservan. El correo
  a `soporte@vie-app.co` es la copia de archivo y no depende de esa decisión.

Los nombres de archivo los arma el navegador a partir del UUID de la captura:
`captura-<uuid>.<ext>` para el video y `captura-<uuid>.json` para el sidecar; el
servidor usa los mismos nombres en los adjuntos del correo. El sidecar contiene
`schema_version`, `capture` (UUID, etiqueta, estado, fuente, confianza, notas, fecha
de confirmación, fecha, versión de la app, cuenta y rol, código del conjunto, duración
original, rango `recorte`, backend, modelos, umbrales, metadatos de cámara y ficha del
video con nombre, MIME, bytes y SHA-256, `ingested_from` y `dataset_version`) y `logs`
(lista de eventos).

El servidor no escribe videos ni sidecars en disco, no los guarda en la base y no
necesita volumen para capturas. Si una persona borra los archivos locales o limpia
IndexedDB antes de enviar, la captura sigue en la lista con sus metadatos pero el
envío responde que falta el video y hay que grabar otra captura.

### Base de datos

`developer_captures` conserva:

- `uuid`, `user_id`, `username` (cifrado), `role`, `conjunto_id`;
- `label`, `label_status` (`pendiente_confirmacion` inicial; `confirmada` cuando la
  curación automática obtiene la confirmación explícita del mantenedor y actualiza el
  dataset; `rechazada` si se descarta), `label_source` (`humano`), `label_confidence`,
  `label_notes` (cifrado), `label_confirmed_by_id`, `label_confirmed_at` (atestación
  de la persona al capturar; no es la verificación de curaduría);
- `video_mime`, `video_size` y `sha256`: ficha declarada por el navegador y verificada
  contra el video real al enviar;
- `duration_ms`, `recorte_inicio_ms`, `recorte_fin_ms`, `app_version`, `backend`,
  `modelos_json`, `umbrales_json`;
- `logs_json` y `metadata_json` (cifrados): sidecar reconstruible para el correo y la
  descarga JSON;
- `consentimiento_at`;
- `email_status` (`no_enviado`, `enviando`, `enviado`, `error`, `no_configurado`),
  `email_enviado_at`, `email_message_id`, `email_error` (cifrado);
- `ingested_from` (`app` al crear la fila) y `ingestado_at`: `ingestado_at` distinto de
  `NULL` significa que la captura fue marcada como subida a la base de datos;
  `ingested_from` indica el origen de esa marca (`manual` cuando la hace un agente o
  el mantenedor); `dataset_version` solo se llena cuando la captura realmente entró
  en una versión del dataset curado;
- `created_at` y `updated_at`.

Las columnas `video_key` y `sidecar_key` quedan por compatibilidad con filas de
versiones anteriores; las filas nuevas las dejan vacías. La migración de arranque
`_agregar_columnas_captura_developer` agrega `logs_json` y `metadata_json` de forma
idempotente en SQLite y PostgreSQL.

El índice único `(sha256, label)` evita duplicar el mismo video con la misma etiqueta.
Un reintento del mismo usuario devuelve la captura existente (`creada = false`); otro
usuario que intente registrar el mismo par recibe un error sin ver la captura ajena.
Las capturas sin video tienen `sha256 = NULL`, por lo que el índice no las bloquea.

## Ingesta manual para agentes

Un agente o el mantenedor pueden marcar una captura local como ingerida en la base de
datos con el comando versionado `scripts/marcar_captura_developer.py`:

```txt
python scripts/marcar_captura_developer.py --json <ruta>/captura-<uuid>.json [--video <ruta>] [--aplicar] [--registrar] [--dataset-version <versión>] [--forzar]
```

El comando valida el sidecar (`schema_version`, UUID, `capture.label`, fechas,
metadatos, logs y ficha del video) y el archivo local (SHA-256, tamaño y MIME reales).
Por defecto hace un **dry-run** sin escribir; `--aplicar` guarda `ingestado_at` e
`ingested_from = "manual"`. `--registrar` crea la fila desde el sidecar validado si
falta, resolviendo una cuenta activa con `developer_mode` por usuario y código de
conjunto; el consentimiento se conserva con la fecha `created_at` del sidecar, que es
la misma que usó el guardado original. Un segundo `--aplicar` es idempotente; si se
indica otra `dataset_version` sobre una captura ya marcada, sin `--forzar` devuelve
conflicto; con `--forzar` se cambia la versión y se renueva `ingestado_at`.

La marca no modifica `email_status`, `label_status` ni los archivos locales, y nunca
escribe bytes del video en la base. La etiqueta de guía es `capture.label` del JSON
(por ejemplo `48921117900` en una captura real); `capture.metadata.camara.etiqueta` es
el nombre del dispositivo de cámara. El comando no lee `.env` ni secretos por su
cuenta, no imprime la URL de la base ni logs/metadatos, y opera sobre la base
configurada por `VIE_DATABASE_URL` solo con instrucción explícita del mantenedor. El
procedimiento operativo para agentes está también en `AGENTS.md`.

## Ingesta automática desde carpeta local y correo

El comando `scripts/ingerir_capturas_developer.py` unifica las dos fuentes. Por
defecto hace **dry-run** y no escribe ni la base ni el staging:

```txt
python scripts/ingerir_capturas_developer.py --fuente carpeta --carpeta <ruta> [--registrar] [--aplicar]
python scripts/ingerir_capturas_developer.py --fuente correo [--limite 20] [--registrar] [--aplicar]
```

| Fuente | Qué lee | Qué deja |
|---|---|---|
| `--fuente carpeta` | Archivos `captura-<uuid>.json` y su video en `--carpeta` (por ejemplo `ignored/test_material`). | Valida con `cargar_sidecar_manual` y marca o registra la fila; no copia archivos. |
| `--fuente correo` | Mensajes con asunto `[VIE Developer]` en las carpetas IMAP configuradas, sin marcarlos como leídos. | Valida remitente, cabeceras y adjuntos; con `--aplicar` guarda una copia inmutable en `ignored/ingesta-correo/<uuid>/<hash-message-id>/` y marca o registra la fila. |

Con `--aplicar` el comando escribe `ingestado_at` e `ingested_from = "manual"` en la
fila existente de `developer_captures`, o la crea con `--registrar` si falta, reutilizando
las validaciones y la cuenta de `scripts/marcar_captura_developer.py`. En una fila
existente no modifica `email_status`, salvo que la fuente sea `correo` y la fila no
tenga `email_message_id`: entonces completa `email_status = "enviado"`,
`email_message_id` y `email_enviado_at` si el `Message-ID` del mensaje no contradice la
fila. Al crear una fila desde correo con `--registrar` la deja con esos mismos campos.
No confirma `label_status`, no guarda el video en la base y no toca
`datasets/escaneo-guias/`. Un segundo `--aplicar` es idempotente: si la fila ya está
marcada devuelve `Sin cambios`.

### Validación del correo

- El remitente debe estar en `VIE_CORREO_REMITENTES_PERMITIDOS` (por defecto
  `notificaciones@vie-app.co`); un remitente distinto se rechaza.
- Un fallo explícito de `spf`, `dkim` o `dmarc` en `Authentication-Results` o
  `Received-SPF` (incluido `temperror`) se rechaza siempre. Si el mensaje viene del
  buzón de una cuenta que no es el propio remitente permitido, exige una prueba
  positiva emitida por el `authserv-id` confiable: `dmarc=pass` con
  `header.from`/`header.d`/`header.i` alineado o un `dkim=pass` alineado con el dominio
  del remitente; `spf=pass` por sí solo no basta. Solo la primera cabecera
  `Authentication-Results` del servidor confiable aporta el veredicto, para impedir
  inyección de cabeceras. Cuando la cuenta IMAP configurada coincide con un remitente
  permitido (por ejemplo para leer sus enviados), la procedencia del buzón basta.
- El mensaje debe tener exactamente una cabecera `X-Vie-Capture-UUID` con el UUID del
  sidecar, un `Message-ID` ASCII imprimible válido y el asunto exacto
  `[VIE Developer] Captura <etiqueta> <uuid8>`.
- El sidecar debe conservar `label_status = pendiente_confirmacion` y
  `label_source = humano`; un correo no puede registrar una etiqueta ya confirmada ni
  atribuirse otro origen.
- Solo se aceptan adjuntos con nombre `captura-<uuid>.json` y, si el sidecar declara
  video, `captura-<uuid>.webm|mp4|mov`. Se rechazan nombres con ruta, adjuntos extra,
  duplicados, tamaños sobre los límites del modo developer y hashes/MIME que no
  coincidan con el sidecar. El cuerpo del correo no se interpreta ni se guarda.
- El `Message-ID` se correlaciona con `developer_captures.email_message_id` cuando la
  fila ya lo tiene; si no coincide, no se modifica nada y se descarta el staging recién
  creado.
- El staging guarda solo el sidecar, el video y `manifiesto.json` con `Message-ID`,
  remitente, asunto, fecha del correo, UUID, etiqueta, hashes, tamaños, versión de la
  app, backend y resultado de autenticación. Si la carpeta ya existe, se reutiliza solo
  cuando manifiesto y bytes coinciden; si no, devuelve conflicto. El tamaño acumulado
  se limita con `VIE_CORREO_STAGING_MAX_BYTES`. El dry-run valida el mismo conflicto y
  cupo de staging que `--aplicar`, sin escribir archivos.

### Configuración IMAP

Variables de entorno del proceso (ver `.env.example`):

| Variable | Uso | Valor por defecto |
|---|---|---|
| `VIE_CORREO_IMAP_HOST` | Host IMAP. Si falta, se deriva del SMTP guardado en la app (`smtp.gmail.com` → `imap.gmail.com`). | vacío |
| `VIE_CORREO_IMAP_PUERTO` | Puerto IMAP con SSL. | `993` |
| `VIE_CORREO_IMAP_USUARIO` | Cuenta que abre el buzón. Si falta, se usa el usuario SMTP guardado en `integration_settings`. | vacío |
| `VIE_CORREO_IMAP_PASSWORD` | Contraseña o app password de esa cuenta; si falta, se usa la contraseña SMTP cifrada de la app. Nunca se imprime. | vacío |
| `VIE_CORREO_IMAP_CARPETAS` | Carpetas separadas por coma; por ejemplo `INBOX` o `INBOX,"[Gmail]/All Mail"`. | `INBOX` |
| `VIE_CORREO_REMITENTES_PERMITIDOS` | Remitentes aceptados, separados por coma. | `notificaciones@vie-app.co` |
| `VIE_CORREO_AUTHSERV_ID` | `authserv-id` cuyo `Authentication-Results` se acepta como prueba; si falta y el host es Gmail se usa `mx.google.com`. | `mx.google.com` en Gmail |
| `VIE_CORREO_STAGING_DIR` | Raíz del staging local. | `ignored/ingesta-correo` |
| `VIE_CORREO_STAGING_MAX_BYTES` | Tope acumulado del staging en bytes; si se supera, el correo nuevo se rechaza sin escribir. | `536870912` (512 MiB) |

Para leer la copia enviada por la app con la misma cuenta Gmail que autentica el SMTP,
basta con el usuario y el app password guardados en `/plataforma → Integraciones`; el
comando los toma de la base configurada por `VIE_DATABASE_URL` cuando no se definen las
variables `VIE_CORREO_IMAP_*`. Si el mensaje quedó en la carpeta de enviados, agrega
`"[Gmail]/Sent Mail"` o `"[Gmail]/All Mail"` a `VIE_CORREO_IMAP_CARPETAS`.

### Automatización

Un cron o una Tarea programada ejecuta el comando de correo con `--aplicar`; el
`--limite` acota cuántos mensajes se revisan por corrida y la idempotencia evita duplicar
filas o staging. La ingesta no confirma etiquetas ni cura el dataset: la curación sigue
siendo un paso separado con confirmación explícita del mantenedor
(`scripts/curar_captura_developer.py --aplicar --etiqueta-confirmada <etiqueta>`).
El procedimiento para agentes está en
[`.agents/skills/ingesta-capturas-developer/SKILL.md`](../.agents/skills/ingesta-capturas-developer/SKILL.md):
la skill exige presentar el resumen del dry-run y pedir aprobación explícita del
mantenedor antes de ejecutar `--aplicar` en `developer_captures`, además de la
confirmación de etiqueta para la curación del dataset.

**Curación automática al dataset versionado.** El script
`scripts/curar_captura_developer.py` toma el sidecar y el video locales, valida la fila
de `developer_captures` y extrae perfiles reales con el mismo pipeline determinista del
dataset (`scripts/restauracion/captura_developer.py`): filtro de calidad, splits por
bloques de 8 con guarda de vecinos, tres muestras de cámara y actualización de
`real/perfiles.npz`, `raw-material.json`, `manifest.json` y la versión del dataset.

```txt
 python scripts/curar_captura_developer.py --json <ruta>/captura-<uuid>.json --video <ruta> --aplicar --etiqueta-confirmada <etiqueta>
```

Por defecto es dry-run y muestra cuántos perfiles y splits se incorporarían. La
confirmación de la etiqueta es un paso obligatorio para aplicar: el agente debe pedir
al mantenedor que confirme que `capture.label` es correcta y solo después ejecutar con
 `--etiqueta-confirmada <etiqueta>` con el valor exacto de `capture.label`; en una
 terminal interactiva el script también acepta la etiqueta escrita por el mantenedor.
 El script actualiza `label_status = "confirmada"`,
`dataset_version = "<nueva versión>"`, `ingestado_at` e `ingested_from = "manual"`,
valida el dataset con `validar.py` y revierte los archivos si falla la base. La
confirmación de la persona al capturar (`label_confirmed_at` en el sidecar) no se
sobrescribe.

Antes de usar este script, la captura se registra o marca con
`scripts/marcar_captura_developer.py`; si falta la fila puede usarse `--registrar`. La
curación no guarda bytes del video en la base, no envía correo, no confirma etiquetas
por sí sola y no modifica `email_status`. La etiqueta confirmada y las métricas de
curación se registran en la bitácora y en la PR correspondiente; la inclusión del
video en el dataset versionado no reentrena ningún modelo.

## Validación y envío

El endpoint `POST /api/developer/capturas` recibe `multipart/form-data` sin archivo de
video:

| Campo | Regla |
|---|---|
| `label` | Obligatorio; `^[A-Za-z0-9-]{6,40}$`. |
| `consentimiento` | Obligatorio; `1`, `true`, `on`, `si` o `sí`. |
| `confirmacion_etiqueta` | Obligatoria; misma regla que `consentimiento`. |
| `notas_etiqueta` | Opcional; hasta 500 caracteres, sin caracteres de control salvo salto de línea o tabulador. |
| `confianza_etiqueta` | Opcional; `alta` (1,0), `media` (0,6), `baja` (0,3) o vacío. |
| `video_sha256` | Opcional junto con las dos siguientes; 64 hex si hay video. |
| `video_mime` | Opcional; `video/webm`, `video/mp4` o `video/quicktime` si hay video. |
| `video_size` | Opcional; entero entre 1 y 15 MB si hay video. |
| `duracion_ms` | Entero entre 0 y 60 000; es la duración del video original. |
| `logs` | JSON con lista de hasta 2 500 objetos y hasta 1 MB; también acepta `{ "eventos": [...] }`. |
| `metadata` | JSON objeto de hasta 20 KB; se conservan `session_id`, `backend`, `modelos` (hasta 12 entradas con `arch`, `c`, `total`), `umbrales` numéricos, `ancho`, `alto`, `recorte` (`inicio_ms` < `fin_ms` dentro de 60 000) y `camara` con la referencia y las especificaciones de la pista (`device_id` hasta 128, `etiqueta` hasta 120, `facing_mode`, `ancho_px`, `alto_px`, `fps`, `relacion_aspecto` y `capacidades` acotadas: rangos `ancho`, `alto`, `fps`, `zoom` y listas `facing_modes`, `enfoque`, `exposicion`, `balance_blancos`). |

El servidor valida todo antes de escribir; los rechazos no dejan filas. La respuesta
incluye la captura y el sidecar que el navegador guarda en el equipo local.

### Correo a soporte

`POST /api/developer/capturas/{uuid}/enviar` recibe `multipart/form-data` con el video
local en el campo `video` (hasta 15 MB) cuando la captura tiene video:

- verifica propiedad, flag vigente y tamaño declarado de la solicitud;
- valida el contenido real del video por firma y estructura mínima (EBML con DocType
  `webm` o caja `ftyp` MP4/QuickTime coherente) y comprueba que tamaño, SHA-256 y
  familia MIME coincidan con la ficha guardada en la fila; si falta el video, no
  coincide o no es válido, responde `400` sin tocar el estado de envío;
- usa el SMTP global configurado en `/plataforma → Integraciones de mensajes`
  (`recordatorios.adaptadores_actuales`), no un SMTP propio del modo developer;
- envía a `VIE_DEVELOPER_EMAIL` (por defecto `soporte@vie-app.co`; el cliente no
  puede cambiar el destino), con asunto
  `[VIE Developer] Captura <etiqueta> <uuid8>`, cabecera `X-Vie-Capture-UUID` y
  `Message-ID` generado por el servidor;
- adjunta el video subido y el sidecar JSON reconstruido desde la base; el cuerpo
  incluye UUID, etiqueta, fecha UTC, cuenta, rol, código de conjunto, versión de app,
  backend, duración, tamaño, MIME, SHA-256, cantidad de eventos de logs y estado de
  la etiqueta;
- arma los adjuntos en memoria y no escribe archivos en el servidor; al terminar, la
  única copia queda en el equipo local y en el buzón de `soporte@vie-app.co`;
- si el SMTP no está configurado o el interruptor maestro está apagado, deja la
  captura en `no_configurado` y responde `503`; la captura local se conserva;
- el envío se reclama de forma atómica con `email_status = enviando`; una segunda
  petición concurrente recibe `409` sin abrir SMTP y un reclamo abandonado por más
  de 15 minutos (muy superior al timeout SMTP de 15 s) se puede retomar;
- si el envío falla, deja `email_status = error`, guarda un detalle saneado (sin
  destinatario ni secretos) y responde `502`;
- si ya está `enviado`, responde éxito con `ya_enviado = true` y no vuelve a abrir
  SMTP ni necesita que se suba otra vez el video; un reintento sobre `error` o
  `no_configurado` reutiliza la misma fila y vuelve a subir el video local;
- tras el envío exitoso, el navegador pregunta si borra el video y el JSON de la
  carpeta local elegida; la copia del correo en `soporte@vie-app.co` queda intacta.

Cuota: cada cuenta puede conservar hasta 100 capturas registradas; al superar el tope
el servidor rechaza nuevas capturas (`error.api.developer_cuota_capturas`). El límite
se aplica por `user_id` en `developer_captures`.

Límite operativo: el video máximo (15 MB) más el sidecar (hasta ~1 MB) queda por
debajo de 20 MB, dentro del límite global de solicitud de 32 MiB y del límite típico
de adjuntos SMTP de 25 MB. Si el proveedor de correo configurado tiene un límite menor,
el envío falla de forma visible y la captura local permanece para reintentar; el TBD
de abajo propone mover el video a un almacenamiento con enlace firmado.

## Privacidad y seguridad

- La cámara se enciende solo tras el consentimiento explícito y no se graba audio ni
  pantalla. El permiso de `getUserMedia` no sustituye la autorización de la persona.
- El video puede contener una guía y contexto de portería. No se sube al servidor al
  guardar, no se publica en GitHub y solo se transmite al enviar el correo; se queda
  en el equipo de la persona y en el buzón `soporte@vie-app.co`. No incluyas
  documentos de identidad, rostros ni datos de residentes en la captura.
- Los logs no incluyen PII ni secretos; el servidor limita su tamaño y cantidad, los
  cifra en reposo en `logs_json` y `metadata_json`, y el cliente no persiste el
  registro en `localStorage`. La referencia y las especificaciones de la cámara
  (`device_id` del navegador, etiqueta del dispositivo y capacidades de la pista) se
  guardan dentro de `metadata_json` cifrado, viajan en el sidecar local y en el
  correo de soporte; el `device_id` es el identificador que asigna el navegador a ese
  origen, no un número de serie del hardware.
- El flag se verifica en cada petición; la revocación es inmediata. Los cambios de
  flag quedan auditados en `developer_access_audit`.
- CSP: `app/main.py` añade `media-src 'self' blob:` para la vista previa local del
  video; `script-src` sigue siendo `'self'` y no hay scripts ni estilos inline.
- La purga de pruebas gratuitas vencidas borra las filas de `developer_captures` del
  conjunto o de sus usuarios y las filas de auditoría asociadas; no toca archivos
  porque el servidor no los guarda, y no puede borrar las copias del equipo local ni
  del buzón de soporte. La retención de suscripciones pagadas no toca las capturas en
  esta versión; el responsable debe definir su plazo de conservación antes de usar
  producción como fuente masiva.

## API

| Método y ruta | Quién | Uso |
|---|---|---|
| `PATCH /api/plataforma/developer` | `superadmin` | `{habilitado, user_id}` o `{habilitado, username, conjunto_codigo}`. Devuelve `cambiado`, `habilitado` y datos mínimos de la cuenta. |
| `GET /developer` | cuenta con `developer_mode` | Página del laboratorio y lista de capturas propias. |
| `GET /api/developer/capturas` | cuenta con `developer_mode` | Últimas 50 capturas propias. |
| `POST /api/developer/capturas` | cuenta con `developer_mode` | Registra metadatos y sidecar; límite de 30 por hora por IP y 100 capturas por cuenta. No recibe el video. |
| `POST /api/developer/capturas/{uuid}/enviar` | dueño de la captura | Sube el video local de forma transitoria, arma el correo y lo envía a soporte; límite de 20 por hora por IP. |
| `GET /api/developer/capturas/{uuid}/json` | dueño de la captura | Descarga el sidecar JSON reconstruido desde la base. |
| `scripts/marcar_captura_developer.py` | agente o mantenedor con acceso explícito a la base configurada | Valida sidecar/video local y marca la ingesta manual; dry-run por defecto, `--aplicar`, `--registrar`, `--forzar`. |
| `scripts/ingerir_capturas_developer.py` | agente u operador con acceso explícito a la base configurada | Ingiere una o varias capturas desde `--fuente carpeta` o `--fuente correo`; valida y deja staging de correo; dry-run por defecto, `--aplicar`, `--registrar`. |
| `scripts/curar_captura_developer.py` | agente o mantenedor con acceso explícito a la base configurada | Valida captura, pide/confirma la etiqueta, extrae perfiles, actualiza el dataset versionado y marca `label_status = confirmada` y `dataset_version`; dry-run por defecto. |

Los errores nuevos usan claves `error.api.developer_*` en los cuatro catálogos de
idioma y se traducen en la API. Los textos visibles de la página están en `es`, `en`,
`pt` y `fr`.

## Verificación

- `tests/test_curacion_captura_developer.py`: versión y splits con guarda de vecinos,
  filtros de calidad, rollback de archivos si falla la base, construcción del NPZ con
  video_id largo y muestras, confirmación obligatoria de etiqueta y flujo dry-run.
- `tests/test_ingesta_capturas_developer.py`: parser de correo (remitente, UUID,
  autenticación, asunto, adjuntos alterados), ingesta desde carpeta y desde correo con
  staging, idempotencia, correlación de `Message-ID`, `--registrar`, configuración IMAP
  y lectura con `BODY.PEEK[]` sin marcar leídos.
- `tests/test_modo_developer.py`: activación/revocación por superadmin, 403 sin flag,
  página y scripts (incluido `lector_usb.js` y `data-lector-usb` en la etiqueta), CSP,
  llenado de la etiqueta con lector USB editable, validaciones de
  etiqueta/consentimiento/confirmación/notas/
  confianza/logs/duración/tamaño, rango no destructivo y metadatos, duplicado
  idempotente, ausencia de archivos en el servidor, descarga JSON ajena 404, envío con
  video subido y adjuntos en memoria, coincidencia de SHA-256/MIME, idempotencia y
  reclamo concurrente, SMTP no configurado/error/reintento, purga de conjunto,
  marcado manual de ingesta dry-run/aplicado/idempotente/conflicto, rechazo por hash
  alterado, `--registrar`, captura solo-logs, estado en `/developer` y
  `AdaptadorEmail.enviar_con_adjuntos`.
- `tests/test_idiomas.py`: paridad de los cuatro catálogos.
- `tests/test_sintaxis_js.py`: `bun check`.
- QA visual en [`docs/qa/modo-developer-ia/README.md`](qa/modo-developer-ia/README.md).
- `tests/test_dataset_escaneo.py` y `datasets/escaneo-guias/validar.py` deben seguir
  en verde sobre la versión curada vigente.

## Límites de la ingesta y pendientes de etiqueta

La ingesta desde carpeta o correo ya es automática para validar, dejar staging y marcar
`developer_captures`, pero mantiene estos límites deliberados:

1. **La etiqueta no se confirma sola.** La etiqueta escrita por la persona no es verdad
   automática. `scripts/curar_captura_developer.py` sigue exigiendo la confirmación
   explícita del mantenedor antes de modificar el dataset curado; la ingesta deja
   `label_status = pendiente_confirmacion` y la validación de etiqueta como hipótesis
   queda en la revisión humana de la curación.
2. **Autenticación y cuarentena del correo.** La lista de remitentes permitidos, el
   `X-Vie-Capture-UUID`, el asunto exacto y los límites de tamaño y hash acotan el
   correo como datos; no se interpreta el cuerpo ni se envían respuestas. El buzón debe
   estar restringido al operador y el staging local es una copia mutable por el
   operador: su plazo de conservación y borrado verificable siguen pendientes de
   política.
3. **Ingesta acotada al equipo del operador.** El staging vive en
   `ignored/ingesta-correo/` y no se versiona. La base no guarda el video; si se pierde
   el staging o los archivos originales, la fila conserva metadatos y el video no se
   puede recuperar desde la aplicación.
4. **Tamaño del correo.** El video máximo de 15 MB más el sidecar cabe en el límite
   típico de adjuntos SMTP de 25 MB. Mantener el envío por correo evita un volumen de
   almacenamiento en el servidor; una futura subida a objeto con enlace firmado queda
   como cambio de arquitectura aparte.

## Reversión

- Para cortar el uso: revocar `developer_mode` a las cuentas desde `/plataforma`.
- Para retirar la funcionalidad: revertir la PR. Las columnas y tablas son aditivas
  (`users.developer_mode`, `developer_captures`, `developer_access_audit`) y pueden
  quedar sin uso; las columnas `logs_json` y `metadata_json` también quedan sin uso.
  Los videos y sidecars locales del equipo de la persona, el staging
  `ignored/ingesta-correo/` y los correos del buzón de soporte no se borran
  automáticamente y su limpieza es una decisión aparte. Las columnas heredadas
  `video_key`, `sidecar_key` e `integration_settings.developer_material_dir` pueden
  quedar sin uso en bases ya migradas.
