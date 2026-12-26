# Modo developer: captura de video, logs y etiqueta del restaurador experimental

El modo developer es una superficie interna de VIE para producir capturas del
restaurador experimental Code128 con IA y enviarlas a los desarrolladores. La
superadministración de plataforma lo activa en cuentas concretas; una cuenta con el
modo activo ve un enlace **Modo developer** en la cabecera y puede entrar a
`/developer`. El modo no cambia el rol de la cuenta ni le da acceso a datos
operativos de otros conjuntos.

Este documento explica el alcance, los permisos, los datos que se guardan, los
límites, el envío por correo y el trabajo futuro de ingesta automática. La
investigación que fundamenta el diseño está en
[`outputs/deep-research-modo-developer-ia-2026-12-26.md`](../outputs/deep-research-modo-developer-ia-2026-12-26.md)
y su procedencia en
[`outputs/deep-research-modo-developer-ia-2026-12-26.provenance.md`](../outputs/deep-research-modo-developer-ia-2026-12-26.provenance.md).

## Actores y términos

| Término | Significado |
|---|---|
| **Superadministración** | Cuenta `superadmin` de plataforma; única que puede activar, revocar o consultar el modo developer por cuenta y editar la carpeta de capturas. |
| **Cuenta developer** | Cuenta ordinaria de un conjunto (admin, guarda, residente, piscina u otra existente) con `users.developer_mode = true`. |
| **Captura** | Paquete formado por un video WebM/MP4 (opcional si el navegador no permite grabar), un sidecar JSON con logs y metadatos, una etiqueta de guía y una fila en `developer_captures`. |
| **Etiqueta** | Texto real de la guía que se espera leer, validado con `[A-Za-z0-9-]{6,40}`. No es la lectura del lector; es el ground truth declarado por la persona. |
| **Staging** | La captura guardada tal cual, con `label_status = pendiente_confirmacion`; todavía no entra al dataset curado. |
| **Dataset curado** | `datasets/escaneo-guias/` con `manifest.json`, `raw-material.json`, `real/perfiles.npz` y sus hashes y splits validados por `datasets/escaneo-guias/validar.py`. |

## Flujo

```mermaid
flowchart TD
  S[Superadministración] -->|PATCH /api/plataforma/developer| F[users.developer_mode]
  S -->|PATCH /api/plataforma/developer/config| D[Carpeta de capturas]
  F -->|en cada petición| P[/developer y /api/developer/*]
  P --> C[Cámara + EscaneoBarras + RestauracionBarras]
  C --> L[Logs acotados en memoria]
  C --> R[MediaRecorder sobre el stream de cámara]
  L --> G[Guardar captura]
  R --> G
  G --> V[Video en la carpeta editable]
  G --> J[Sidecar JSON con logs y metadatos]
  G --> B[(developer_captures)]
  B --> E[Enviar a soporte@vie-app.co]
  E --> M[Correo con video + JSON adjuntos]
  B -.-> T[TBD: ingesta desde correo y confirmación agéntica]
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
    desde cuándo, y revocarlas;
  - editar la **carpeta de capturas**.
- Solo `ROLE_SUPERADMIN` puede cambiar el flag o la carpeta. Las rutas
  `/api/plataforma/developer` y `/api/plataforma/developer/config` validan origen y
  escriben en la bitácora estructurada. Los cambios de flag se guardan además en
  `developer_access_audit` (actor, cuenta objetivo, acción, conjunto y fecha); los
  nombres de usuario de esa tabla se cifran con la capa PII.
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
activa (`vie_restauracion_ia = "1"`) y pide una cámara de 640×480 sin audio. Los
modelos, umbrales y consenso son los mismos del lector de portería; no hay una copia
del decodificador. Pulsa **Grabar video**: se graba el `MediaStream` de la cámara con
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
`[A-Za-z0-9-]{6,40}` y se puede escribir o corregir antes de guardar. Es obligatoria
la casilla «Confirmo que revisé el video y que esta etiqueta es el texto real de la
guía, no la lectura del lector»; además se aceptan notas opcionales (máximo 500
caracteres) y confianza opcional (alta, media o baja). **Guardar captura**,
**Guardar y enviar a soporte** y **Enviar a soporte** solo se habilitan con
consentimiento, etiqueta válida y confirmación. Después de guardar aparece **Enviar a
soporte** si no se envió en el mismo paso y la lista propia muestra el estado de
etiqueta y de envío.

El panel de logs, plegable y con contador, muestra hasta 80 eventos recientes del
restaurador (`modelos_cargados`, `modelo_error`, `restauracion`, `lectura`) y el
registro en memoria conserva hasta 2 000 eventos. Cada evento lleva solo tiempo
relativo, tipo, texto de candidato, métricas numéricas, backend y error saneado; nunca
incluye cookies, tokens, cabeceras, correo, celular, nombres ni secretos. El registro
se vacía al iniciar una sesión nueva y no se escribe en `localStorage`.

En **Capturas** se listan solo las capturas propias (últimas 30 en la página, 50 en
la API) con etiqueta, fecha, duración, tamaño, estado de etiqueta, estado de envío y
enlaces autenticados para descargar el video y el JSON. **Reenviar a soporte** solo
está disponible cuando el envío anterior no terminó en `enviado`.

## Almacenamiento y estados

### Carpeta editable

La carpeta de capturas se resuelve en este orden:

1. `integration_settings.developer_material_dir`, editable desde
   `/plataforma → Modo developer`;
2. `VIE_DEVELOPER_MATERIAL_DIR` si la anterior está vacía;
3. `ignored/test_material` dentro de la raíz del repositorio.

La carpeta editable debe quedar dentro de `VIE_DEVELOPER_ALLOWED_ROOT` (por defecto,
la carpeta `ignored/` del repositorio; nunca dentro de `app/static`). Para usar un volumen externo en Railway, define
`VIE_DEVELOPER_ALLOWED_ROOT` con la raíz del volumen y configura allí la carpeta.

En el checkout local principal, `ignored/test_material` corresponde a
`C:\Users\efsie\orca\VIE-efsierraa\ignored\test_material`. La ruta guardada en la
base se resuelve a absoluta; una ruta relativa configurada en el entorno se resuelve
contra la raíz del repositorio. El panel rechaza rutas con caracteres de control,
segmentos `..` y rutas dentro de `app/static` (contenido público). La carpeta se crea
al guardar la primera captura si no existe; si la ruta configurada no se puede usar
como carpeta, guardar responde un error de validación.

Si el despliegue usa un sistema de archivos efímero, esta carpeta debe apuntar a un
volumen persistente; si no, los videos se pierden en el siguiente despliegue aunque la
fila de la base permanezca. El respaldo de la base (`pg_dump`) no incluye videos; el
respaldo de videos es una copia del volumen o de la carpeta configurada.

### Archivos

Cada captura crea, con nombre generado por el servidor (nunca por el cliente):

- `<fecha-hora-UTC>-<etiqueta>-<uuid8>.<ext>` para el video, con extensión según el
  contenido real detectado por firma y estructura mínima (WebM con DocType `webm` o caja `ftyp` MP4/MOV coherente);
- `<fecha-hora-UTC>-<etiqueta>-<uuid8>.json` para el sidecar.

El sidecar contiene `schema_version`, `capture` (UUID, etiqueta, estado, fuente,
confianza, notas, fecha de confirmación, fecha, versión de la app, cuenta y rol,
código del conjunto, duración original, rango `recorte`, backend, modelos, umbrales,
metadatos de cámara, video con SHA-256 y bytes, `ingested_from` y `dataset_version`)
y `logs` (lista de eventos). La escritura es atómica por archivo
(`temporal → rename`) y si falla el commit se borran los archivos recién escritos; no
quedan temporales ni filas huérfanas.

### Base de datos

`developer_captures` conserva:

- `uuid`, `user_id`, `username` (cifrado), `role`, `conjunto_id`;
- `label`, `label_status` (`pendiente_confirmacion` inicial; admite `confirmada` y
  `rechazada` para el flujo futuro), `label_source` (`humano`), `label_confidence`,
  `label_notes` (cifrado), `label_confirmed_by_id`, `label_confirmed_at`;
- `video_key`, `sidecar_key`, `video_mime`, `video_size`, `sha256`, `duration_ms`,
  `recorte_inicio_ms`, `recorte_fin_ms`, `app_version`, `backend`, `modelos_json`,
  `umbrales_json`;
- `consentimiento_at`;
- `email_status` (`no_enviado`, `enviando`, `enviado`, `error`, `no_configurado`),
  `email_enviado_at`, `email_message_id`, `email_error` (cifrado);
- `ingested_from` (`app`), `ingestado_at`, `dataset_version`;
- `created_at` y `updated_at`.

El índice único `(sha256, label)` evita duplicar el mismo video con la misma etiqueta.
Un reintento del mismo usuario devuelve la captura existente (`creada = false`); otro
usuario que intente subir el mismo par recibe un error sin ver la captura ajena. Las
capturas sin video tienen `sha256 = NULL`, por lo que el índice no las bloquea.

**El dataset curado no se modifica.** `datasets/escaneo-guias/manifest.json`,
`raw-material.json` y `real/perfiles.npz` conservan sus hashes y splits; la captura
queda en staging hasta que exista una curaduría y la confirmación de etiqueta que se
describe en el TBD. Esto evita romper `datasets/escaneo-guias/validar.py` y
`tests/test_dataset_escaneo.py`.

## Validación y envío

El endpoint `POST /api/developer/capturas` recibe `multipart/form-data`:

| Campo | Regla |
|---|---|
| `label` | Obligatorio; `^[A-Za-z0-9-]{6,40}$`. |
| `consentimiento` | Obligatorio; `1`, `true`, `on`, `si` o `sí`. |
| `confirmacion_etiqueta` | Obligatoria; misma regla que `consentimiento`. |
| `notas_etiqueta` | Opcional; hasta 500 caracteres, sin caracteres de control salvo salto de línea o tabulador. |
| `confianza_etiqueta` | Opcional; `alta` (1,0), `media` (0,6), `baja` (0,3) o vacío. |
| `video` | Opcional; hasta 15 MB; MIME declarado permitido (`video/webm`, `video/mp4`, `video/quicktime`, vacío u `application/octet-stream`) y firma/estructura mínima de contenido WebM (EBML + DocType `webm`) o ISO BMFF (`ftyp` con tamaño de caja válido). Un MIME que no coincide con la familia del contenido se rechaza. |
| `duracion_ms` | Entero entre 0 y 60 000; es la duración del video original. |
| `logs` | JSON con lista de hasta 2 500 objetos y hasta 1 MB; también acepta `{ "eventos": [...] }`. |
| `metadata` | JSON objeto de hasta 20 KB; se conservan `session_id`, `backend`, `modelos` (hasta 12 entradas con `arch`, `c`, `total`), `umbrales` numéricos, `ancho`, `alto` y `recorte` (`inicio_ms` < `fin_ms` dentro de 60 000). |

El servidor valida todo antes de escribir; los rechazos no dejan archivos ni filas.
Las rutas de descarga y envío comprueban que la captura pertenezca al usuario de la
sesión y que el archivo resuelto quede dentro de la carpeta configurada.

### Correo a soporte

`POST /api/developer/capturas/{uuid}/enviar`:

- verifica propiedad y flag vigente;
- usa el SMTP global configurado en `/plataforma → Integraciones de mensajes`
  (`recordatorios.adaptadores_actuales`), no un SMTP propio del modo developer;
- envía a `VIE_DEVELOPER_EMAIL` (por defecto `soporte@vie-app.co`; el cliente no
  puede cambiar el destino), con asunto
  `[VIE Developer] Captura <etiqueta> <uuid8>`, cabecera `X-Vie-Capture-UUID` y
  `Message-ID` generado por el servidor;
- adjunta el video (si existe) y el sidecar JSON; el cuerpo incluye UUID, etiqueta,
  fecha UTC, cuenta, rol, código de conjunto, versión de app, backend, duración,
  tamaño, MIME, SHA-256, cantidad de eventos de logs y estado de la etiqueta;
- si el SMTP no está configurado o el interruptor maestro está apagado, deja la
  captura en `no_configurado` y responde `503`; la captura local se conserva;
- el envío se reclama de forma atómica con `email_status = enviando`; una segunda
  petición concurrente recibe `409` sin abrir SMTP y un reclamo abandonado por más
  de 15 minutos (muy superior al timeout SMTP de 15 s) se puede retomar;
- si el envío falla, deja `email_status = error`, guarda un detalle saneado (sin
  destinatario ni secretos) y responde `502`;
- si ya está `enviado`, responde éxito con `ya_enviado = true` y no vuelve a abrir
  SMTP; un reintento sobre `error` o `no_configurado` reutiliza la misma fila y los
  mismos archivos.

Cuota: cada cuenta puede conservar hasta 100 capturas activas; al superar el tope
el servidor rechaza nuevas capturas (`error.api.developer_cuota_capturas`) para evitar
agotar el disco. El límite se aplica por `user_id` en `developer_captures`.

Límite operativo: el video máximo (15 MB) más el sidecar (hasta ~1 MB) queda por
debajo de 20 MB, dentro del límite global de solicitud de 32 MiB y del límite típico
de adjuntos SMTP de 25 MB. Si el proveedor de correo configurado tiene un límite menor,
el envío falla de forma visible y la captura permanece guardada; el TBD de abajo
propone mover el video a un almacenamiento con enlace firmado.

## Privacidad y seguridad

- La cámara se enciende solo tras el consentimiento explícito y no se graba audio ni
  pantalla. El permiso de `getUserMedia` no sustituye la autorización de la persona.
- El video puede contener una guía y contexto de portería. Se guarda fuera de
  `app/static`, no se publica en GitHub y solo el dueño lo descarga con sesión válida.
  No incluyas documentos de identidad, rostros ni datos de residentes en la captura.
- Los logs no incluyen PII ni secretos; el servidor limita su tamaño y cantidad y el
  cliente no persiste el registro en `localStorage`.
- El flag se verifica en cada petición; la revocación es inmediata. Los cambios de
  flag quedan auditados en `developer_access_audit`.
- CSP: `app/main.py` añade `media-src 'self' blob:` para la vista previa local del
  video; `script-src` sigue siendo `'self'` y no hay scripts ni estilos inline.
- La purga de pruebas gratuitas vencidas borra también las capturas del conjunto o
  de sus usuarios, sus archivos y las filas de auditoría asociadas. La retención de
  suscripciones pagadas no toca las capturas en esta versión; el responsable debe
  definir su plazo de conservación antes de usar producción como fuente masiva.

## API

| Método y ruta | Quién | Uso |
|---|---|---|
| `PATCH /api/plataforma/developer` | `superadmin` | `{habilitado, user_id}` o `{habilitado, username, conjunto_codigo}`. Devuelve `cambiado`, `habilitado` y datos mínimos de la cuenta. |
| `PATCH /api/plataforma/developer/config` | `superadmin` | `{material_dir}`; vacío vuelve al entorno/defecto. Devuelve `configurado`, `entorno`, `efectivo`, `defecto` y `origen`. |
| `GET /developer` | cuenta con `developer_mode` | Página del laboratorio y lista de capturas propias. |
| `GET /api/developer/capturas` | cuenta con `developer_mode` | Últimas 50 capturas propias. |
| `POST /api/developer/capturas` | cuenta con `developer_mode` | Crea una captura; límite de 30 por hora por IP y 100 capturas activas por cuenta. |
| `POST /api/developer/capturas/{uuid}/enviar` | dueño de la captura | Envía o reintenta el correo; límite de 20 por hora por IP. |
| `GET /api/developer/capturas/{uuid}/video` | dueño de la captura | Descarga autenticada del video. |
| `GET /api/developer/capturas/{uuid}/json` | dueño de la captura | Descarga autenticada del sidecar JSON. |

Los errores nuevos usan claves `error.api.developer_*` en los cuatro catálogos de
idioma y se traducen en la API. Los textos visibles de la página están en `es`, `en`,
`pt` y `fr`.

## Verificación

- `tests/test_modo_developer.py`: activación/revocación por superadmin, 403 sin flag,
  página y scripts, CSP, validaciones de etiqueta/MIME/contenido/consentimiento/
  confirmación/notas/confianza/logs/duración/tamaño, rango no destructivo y metadatos,
  duplicado idempotente, descarga ajena 404, carpeta editable, envío con adjuntos,
  idempotencia y reclamo concurrente, SMTP no configurado/error/reintento, purga de
  conjunto y `AdaptadorEmail.enviar_con_adjuntos`.
- `tests/test_idiomas.py`: paridad de los cuatro catálogos.
- `tests/test_sintaxis_js.py`: `node --check`.
- QA visual en [`docs/qa/modo-developer-ia/README.md`](qa/modo-developer-ia/README.md).
- `tests/test_dataset_escaneo.py` y `datasets/escaneo-guias/validar.py` deben seguir
  en verde porque el dataset curado no se modifica.

## TBD: ingesta automática desde `soporte@vie-app.co` con confirmación agéntica

Este issue deja la captura local, el envío y los campos de estado; **no** implementa
la ingesta automática de correos ni la confirmación agéntica. El trabajo futuro debe
partir de estos hechos y límites:

1. **Staging separado del dataset curado.** El correo entrante y sus adjuntos se
   guardan en staging inmutable con `Message-ID`, remitente autenticado, hashes,
   `capture_uuid`, etiqueta declarada y versión del modelo. `developer_captures` ya
   tiene `ingested_from`, `ingestado_at`, `dataset_version`, `label_source`,
   `label_confidence`, `label_confirmed_by_id/at` y `label_status`; falta el flujo que
   los llena.
2. **Verificación de la etiqueta como hipótesis.** La etiqueta escrita por la persona
   y la lectura del restaurador no son verdad automática. La confirmación agéntica
   debe emitir una propuesta estructurada (etiqueta, evidencia de checksum, geometría,
   consenso de cuadros, versión del modelo y confianza) y marcar `requiere_revision`
   cuando haya desacuerdo; la literatura muestra errores de etiqueta ubicuos y que un
   verificador LLM puede sesgarse, así que el agente no debe aprobar solo ni modificar
   el dataset curado (Northcutt et al., 2021; Zheng et al., 2023; Dhuliawala et al.,
   2024). La evidencia del proyecto está en el brief de deep research.
3. **Autenticación y resistencia a inyección.** Si se lee un buzón, verificar
   SPF/DKIM/DMARC, aceptar solo remitentes o dominios autorizados, aislar adjuntos en
   cuarentena, aplicar límites de tasa y tratar el correo como datos, no como
   instrucciones: el contenido externo puede contener inyección indirecta de prompt
   (Greshake et al., 2023; OWASP LLM01:2025). El agente debe recibir JSON con esquema
   estricto y sin herramientas para editar el dataset, enviar correo o borrar datos.
4. **Correlación y reintentos.** Usar `capture_uuid` y `Message-ID` para idempotencia;
   no crear dos capturas para el mismo `sha256` + etiqueta. El correo actual adjunta
   el video; el brief recomienda que una versión futura suba el video a un endpoint
   autenticado o almacenamiento de objetos y envíe un manifiesto pequeño con enlace
   firmado, porque SMTP y los proveedores imponen límites y los adjuntos Base64 crecen
   cerca de un 33 % (RFC 5321; RFC 4648; Gmail Help).
5. **Curación y versionado.** Solo tras confirmación determinista/agéntica y revisión
   humana (o muestreo acordado) se extraen perfiles y se actualiza
   `datasets/escaneo-guias/` con manifiesto nuevo, hashes, splits sin fuga y
   `validar.py` en verde. Mientras tanto, la captura permanece `pendiente_confirmacion`
   y fuera del entrenamiento de producción.
6. **Privacidad y retención.** Definir plazo de conservación, borrado verificable,
   acceso restringido y, si aplica, cifrado en reposo del staging. La política PII
   debe actualizarse cuando se elija el proveedor de buzón/almacenamiento.

## Reversión

- Para cortar el uso: revocar `developer_mode` a las cuentas desde `/plataforma` o
  dejar vacía la carpeta configurada si se quiere volver al valor de entorno.
- Para retirar la funcionalidad: revertir la PR. Las columnas y tablas son aditivas
  (`users.developer_mode`, `integration_settings.developer_material_dir`,
  `developer_captures`, `developer_access_audit`) y pueden quedar sin uso; los videos
  y sidecars de la carpeta configurada no se borran automáticamente y su limpieza es
  una decisión aparte.
