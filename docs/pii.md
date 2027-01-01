[Español](pii.md) · [English](pii-en.md) · [Português](pii-pt.md) · [Français](pii-fr.md)

# Política de protección de PII (#263)

Esta política describe cómo VIE trata los datos personales que guarda, qué campos
se cifran, cuáles se buscan con HMAC ciego, cuáles quedan fuera con su justificación
y cómo se sostiene la decisión frente a SOC 2 y la Ley 1581 de Colombia. El
inventario y los controles viven en este documento; el código de la capa común está
en [`app/pii.py`](../app/pii.py).

## Actores y términos

| Término | Significado en VIE |
|---|---|
| **Titular** | Persona cuyos datos se tratan: residente, visitante, domiciliario, guarda, administrador o invitado a piscina. |
| **Responsable** | Quien decide el tratamiento. En el modelo multiempresa, la empresa de seguridad para la operación que administra; la administración y el consejo para los datos que deciden. |
| **Encargado** | Quien trata datos por cuenta del responsable. VIE es la herramienta; el proveedor que la opera es encargado y Railway es el subencargado de cómputo y base de datos. |
| **Conjunto** | Unidad operativa y frontera de datos. Cada cuenta, visita, paquete, registro de piscina y edición pertenece a un `conjunto_id`. |
| **PII** | Dato personal identificable o vinculable a una persona. Incluye nombres, apellidos, documento, celular, correo, usuario, destino, texto libre asociado, fotos y metadatos de soporte. |
| **Dato sensible** | Dato cuya divulgación puede afectar la intimidad o generar discriminación. En VIE el caso principal es la foto de soporte de documento de identidad y, de forma indirecta, la combinación de documento, nombre y destino. |
| **Credencial** | Secreto de autenticación o de integración: contraseña, código de respaldo 2FA, secreto TOTP, token de invitación y credenciales SMTP/Twilio/clave API. |
| **Seudónimo** | Identificador estable que no revela por sí solo el valor original: UUID de visita o paquete, código corto, número de guía y claves de contingencia. |

## Alcance

La política cubre las tablas de negocio de SQLite y PostgreSQL, los archivos de
evidencia, las exportaciones autorizadas, las notificaciones, la auditoría y los logs
de la aplicación. No cubre la wiki pública ni la documentación del repositorio, que
no contienen datos personales de titulares.

Los actores responsables conservan las obligaciones que no resuelve el software:
aviso de privacidad, autorización de visitantes, canal para derechos, contrato de
encargo y registro ante la SIC cuando corresponda.

## Formato de cifrado y claves

- **Cifrado reversible.** Los campos de texto se guardan como `enc:v1:` seguido de
  un token Fernet (AES-128-CBC + HMAC-SHA-256). Los binarios (foto de paquete) usan
  el mismo prefijo sobre bytes. Un valor que ya empieza por `enc:v1:` no se vuelve
  a cifrar; la migración detecta valores legados en claro y los cifra en sitio.
- **Clave actual.** `VIE_PII_KEY` es la clave dedicada recomendada. Si no está
  definida, la clave se deriva de `VIE_SECRET` con separación de dominio y se
  registra un aviso una sola vez; así una instalación existente sigue funcionando,
  pero la política recomienda la clave dedicada.
- **Clave previa.** `VIE_PII_KEY_PREVIA` permite descifrar tokens de la clave
  anterior durante una rotación y hace que las comparaciones por HMAC acepten tanto
  el hash actual como el anterior mientras la migración termina de recalcularlos. Si
  la clave anterior se derivaba de `VIE_SECRET`, se escribe el valor de `VIE_SECRET`
  en `VIE_PII_KEY_PREVIA` mientras dure la rotación; si se omite, la app usa
  `VIE_SECRET` como clave previa implícita mientras la migración re-cifra. No se
  sirven peticiones nuevas hasta que la migración completa; después se retira la
  clave previa.
- **Clave incorrecta o ausente.** Un token que no abre con la clave actual ni con la
  previa levanta `PiiDescifradoError`; la migración aborta el arranque con un mensaje
  explícito y nunca devuelve un valor incorrecto en silencio. Si faltan `VIE_PII_KEY`
  y `VIE_SECRET`, la app falla con error explícito; el secreto local de desarrollo
  solo se acepta con `VIE_DEV=1`.
- **HMAC ciego.** Los campos que se igualan o se buscan por duplicado tienen una
  columna auxiliar `*_hash` con HMAC-SHA-256 de una clave derivada aparte
  (`vie-pii-hmac-v1`) y el valor normalizado por campo: usuario y correo en
  minúsculas, celular solo dígitos, documento en mayúsculas sin separadores y
  textos sin tildes ni espacios repetidos. Nunca se guarda un hash plano sin clave.
  Las comparaciones ORM `campo == valor` y `campo.in_(valores)` se traducen al índice
  ciego; las búsquedas parciales se hacen en memoria acotadas al conjunto.
- **Token de invitación.** Los tokens nuevos se guardan como `hmac:v1:` + HMAC-SHA-256;
  los enlaces activos anteriores a #263 conservan su SHA-256 legado y se siguen
  verificando hasta que se regeneren.
- **Secretos.** `VIE_PII_KEY`, `VIE_PII_KEY_PREVIA` y `VIE_SECRET` nunca se escriben
  en logs, respuestas, repositorio ni respaldos fuera del servidor.

### Rotación de `VIE_PII_KEY`

1. Define `VIE_PII_KEY` con la clave nueva y `VIE_PII_KEY_PREVIA` con la anterior.
2. Ejecuta `python scripts/rotar_clave_pii.py` con la misma `VIE_DATABASE_URL` de la
   aplicación, o arranca la app: la migración `_migrar_pii()` re-cifra los valores
   que abren con la clave previa y recalcula todos los HMAC ciegos con la clave
   nueva. Los valores que ya abren con la clave actual se conservan sin cambios.
3. Comprueba que la app arranca, permite login y muestra un registro con PII; después
   retira `VIE_PII_KEY_PREVIA`.

El script es idempotente y no imprime PII ni claves. En arranques normales,
`_ensure_schema()` guarda en `schema_migration_state` una huella HMAC-SHA-256 del
esquema PII y la clave vigente para omitir el escaneo completo cuando ya no hay
cambios pendientes; si `VIE_PII_KEY_PREVIA` está definida o se fija
`VIE_FORZAR_MIGRACION_PII=1`, la migración vuelve a recorrer todas las tablas.
Guarda una copia de la clave fuera de la base y de los respaldos: sin ella los
datos cifrados no se recuperan.

## Inventario de campos

Clasificación: **P** personal, **S** sensible, **C** credencial, **Se** seudónimo.
Tratamiento: **Cifrado** reversible `enc:v1:`, **HMAC** índice ciego, **Hash** no
reversible existente, **Excepción** documentada abajo.

| Tabla / archivo | Campo | Clas. | Almacenamiento actual | Tratamiento | Búsqueda / índice |
|---|---|---|---|---|---|
| `users` | `username` | P | Texto cifrado | Cifrado + HMAC | Único por conjunto sobre `username_hash`; login y búsqueda |
| `users` | `nombres`, `apellidos` | P | Texto cifrado | Cifrado + HMAC | Búsqueda parcial en memoria; igualdad por hash |
| `users` | `celular`, `email` | P | Texto cifrado | Cifrado + HMAC | Igualdad por hash; búsqueda parcial en memoria |
| `users` | `tower`, `apartment` | P | Texto cifrado | Cifrado | Filtro/orden en memoria sobre el conjunto |
| `users` | `full_name` | P | Legado cifrado | Cifrado | No se consulta |
| `users` | `totp_secret` | C | Texto cifrado | Cifrado | Se descifra solo al verificar 2FA |
| `users` | `password_hash` | C | bcrypt | Hash existente | Verificación de contraseña |
| `users` | `totp_backup_hashes` | C | JSON con SHA-256 | Hash existente | Un solo uso; excepción documentada |
| `invitations` | `token_hash` | C | `hmac:v1:` + HMAC o SHA-256 legado | HMAC nuevo / legacy verificado | Búsqueda por candidatos; único |
| `visits` | `visitor_name`, `visitor_nombres`, `visitor_apellidos` | P | Texto cifrado | Cifrado + HMAC (`visitor_name`) | Búsqueda parcial en memoria |
| `visits` | `visitor_celular` | P | Texto cifrado | Cifrado + HMAC | Igualdad por hash; búsqueda parcial en memoria |
| `visits` | `visitor_email` | P | Texto cifrado | Cifrado + HMAC (`visitor_email_hash`) | Igualdad por hash; solo residente dueño, guarda en su ingreso manual editable y administración; nunca en logs ni en el control de ediciones |
| `visits` | `id_number` | S | Texto cifrado | Cifrado + HMAC | Igualdad por hash; visible solo a roles autorizados |
| `visits` | `subject`, `visitor_role_otro` | P | Texto cifrado | Cifrado | Búsqueda parcial en memoria (`subject`) |
| `visits` | `tower`, `apartment` | P | Texto cifrado | Cifrado | Filtro/orden en memoria |
| `packages` | `description` | P | Texto cifrado | Cifrado + HMAC | Búsqueda parcial en memoria; igualdad por hash |
| `packages` | `nombre_tercero`, `tercero_nombres`, `tercero_apellidos` | P | Texto cifrado | Cifrado + HMAC (`nombre_tercero`) | Búsqueda parcial en memoria |
| `packages` | `tercero_celular` | P | Texto cifrado | Cifrado + HMAC | Búsqueda parcial en memoria; igualdad por hash |
| `packages` | `tercero_email` | P | Texto cifrado | Cifrado + HMAC (`tercero_email_hash`) | Sin búsqueda actual; HMAC disponible para igualdad |
| `packages` | `cedula_tercero` | S | Texto cifrado | Cifrado + HMAC | Igualdad por hash; oculto al residente |
| `packages` | `recibido_por` | P | Texto cifrado | Cifrado | Búsqueda en memoria; sin índice |
| `packages` | `tower`, `apartment` | P | Texto cifrado | Cifrado | Filtro/orden en memoria |
| `packages` | `photo` | S | Binario `enc:v1:` | Cifrado reversible | Se descifra solo para guarda/admin; borrado a 30 días |
| `packages` | `clave_contingencia` | Se | HMAC de marca o contenido | HMAC | Índice único por conjunto |
| `document_evidence_photos` | `image` | S | Fernet legado | Cifrado existente | Solo guarda/admin; retención 12 meses |
| `suscripciones` | `payer_email`, `ultimo_error` | P | Texto cifrado | Cifrado | Solo panel de plataforma; sin búsqueda parcial |
| `suscripciones` | `checkout_token` | Se | Token aleatorio URL-safe | Sin PII; enlace público de seguimiento | Único; `/suscripcion/estado/<token>` |
| `solicitudes_prueba` | `email`, `organizacion`, `conjunto`, `extras`, `nombres`, `apellidos`, `username` | P | Texto cifrado | Cifrado + HMAC (`email_hash`) | `email_hash` único de elegibilidad; se borra al confirmar o vencer |
| `solicitudes_prueba` | `token_cifrado` | C | Texto cifrado | Cifrado | `token_hash` HMAC; enlace de un solo uso |
| `solicitudes_prueba` | `password_hash` | C | bcrypt | Hash existente | Se usa al confirmar la cuenta; no reversible |
| `pagos_suscripcion` | `registrado_por`, `detalle` | P | Texto cifrado | Cifrado | Visible solo al rol autorizado en el historial |
| `solicitudes_pago_manual` | `nota`, `atendida_por` | P | Texto cifrado | Cifrado | Solo superadministración en `/plataforma` |
| `suscripcion_config` | `actualizado_por` | P | Texto cifrado | Cifrado | Se muestra descifrado en el panel de plataforma |
| `prueba_elegibilidad` | `email_hash` y señales HMAC | Se | Solo hashes HMAC | HMAC | Antiabuso de la prueba; sin PII reversible |
| `pool_access` | `menor_nombre`, `invitado_nombre` | P | Texto cifrado | Cifrado + HMAC | Igualdad por hash; índice parcial de niño abierto |
| `pool_access` | `tower`, `apartment` | P | Texto cifrado | Cifrado | Filtro/orden en memoria |
| `notification_logs` | `destinatario`, `error` | P | Texto cifrado | Cifrado | Sin búsqueda; `clave_unica` no es PII |
| `edit_logs` | `cambios` | P | Texto cifrado | Cifrado | Solo visible en historial de administración |
| `edit_logs` | `entity_uuid` | Se/P | Texto plano | Excepción | Referencia de auditoría; ver excepciones |
| `feedback` | `username`, `title`, `description`, `page_url`, `error` | P | Texto cifrado | Cifrado | Solo admin del conjunto/superadmin; publicación con consentimiento |
| `feedback_attachments` | `filename` | P | Texto cifrado | Cifrado | Nombre aleatorio `storage_key` fuera de la base |
| `feedback` | `user_agent` | P | Texto plano | Excepción | Metadato técnico para soporte; ver excepciones |
| `asistente_config` | `api_key_cifrada` | C | Fernet con `VIE_CREDENTIALS_KEY` | Cifrado existente | Nunca se expone |
| `asistente_config` | `actualizado_por` | P | Texto cifrado | Cifrado | Se muestra descifrado en el panel |
| `asistente_config` | `export_token_hash` | C | `hmac:v1:` + HMAC o SHA-256 legado | HMAC nuevo / legacy verificado | Token aleatorio; solo hash |
| `asistente_precio` | `actualizado_por` | P | Texto cifrado | Cifrado | Se muestra descifrado en el panel |
| `asistente_usuario_politica` | `username`, `actualizado_por` | P | Texto cifrado | Cifrado + HMAC (`username`) | Único por `username_hash`; búsqueda por igualdad |
| `asistente_uso_evento` | `username` | P | Texto cifrado | Cifrado + HMAC | Agregados por `username_hash`; nunca guarda pregunta ni respuesta |
| `asistente_auditoria` | `actor`, `entidad`, `detalle` | P | Texto cifrado | Cifrado + HMAC (`actor`) | Auditoría de plataforma; `detalle` puede contener username |
| `integration_settings` | `smtp_cifrado`, `twilio_cifrado` | C | Fernet con `VIE_CREDENTIALS_KEY` | Cifrado existente | Nunca se exponen |
| `integration_settings` | `actualizado_por` | P | Texto cifrado | Cifrado | Se muestra descifrado en el panel |
| `asistente_uso_diario` | `fecha`, `solicitudes` | — | Sin identidad | Exclusión | Solo conteo diario global |
| `visitas_web_hora` | `hora_utc`, `pais`, `ciudad`, `visitas` | — | Sin identidad; agregado | Exclusión | Solo páginas públicas anónimas; no guarda IP, usuario, ruta ni query; retención 13 meses; nombres de ciudades nunca se publican en la landing |
| `estadisticas_web_config` | `actualizado_por` | P | Texto cifrado | Cifrado | Solo `superadmin`; interruptor `mostrar_en_landing` apagado por defecto |
| `marca_logos` | `imagen` | — | Binario PNG | Sin PII; `creado_por_id` se desvincula al purgar usuarios | Logo servido con sesión o token de reclamo; retención pagada lo conserva; la purga de prueba lo elimina según el ámbito |
| `auditoria_marca_organizacion` | `actor_username`, `actor_id` | P | Texto cifrado / entero | Nombre cifrado; se anonimiza al eliminar la Organización en la purga de prueba | Solo BD; `detalle` contiene temas y hashes; sin binarios |
| `developer_captures` | `username`, `email_error` | P | Texto cifrado | Cifrado | Solo dueño de la captura; `email_error` es un detalle saneado sin destinatario ni secretos |
| `developer_access_audit` | `actor_username`, `target_username` | P | Texto cifrado | Cifrado | Bitácora de plataforma; se borra en la purga de prueba del conjunto o usuario objetivo |
| `developer_captures` | `logs_json`, `metadata_json` | P/Se | Texto cifrado | Cifrado | Solo dueño de la captura y `superadmin` para el alta; logs y metadatos acotados, sin cookies ni tokens. `metadata_json` incluye la referencia y las especificaciones de la cámara de la captura (`device_id` del navegador, etiqueta del dispositivo y capacidades de la pista). El video y su JSON no se guardan en el servidor: viven en el equipo local, en el buzón `soporte@vie-app.co` y, cuando el operador ingiere el correo, en el staging local ignorado `ignored/ingesta-correo/<uuid>/<hash-message-id>/` con manifiesto de procedencia; retención del buzón y del staging: TBD de política |

### Exportaciones, notificaciones y logs

- **Exportaciones Excel/CSV.** El servidor descifra solo en el momento de generar la
  exportación y solo para el rol autorizado (`admin` del conjunto para Excel; `admin`
  para la importación CSV de contingencia). Los roles no autorizados reciben 403.
  El archivo exportado contiene PII en claro: se guarda en el dispositivo autorizado
  y no se comparte ni se sube a Git; el responsable define su borrado.
- **Notificaciones.** El destinatario y el detalle de error se guardan cifrados en
  `notification_logs`. El texto del aviso se arma en memoria con los datos del
  residente o visitante autorizado y no se escribe en logs. `detalle_error()` elimina
  el destinatario antes de persistir el error. En el pase de visita por correo, la
  dirección del visitante (`visits.visitor_email`, cifrada con `PiiVisitanteEmail` y
  su `visitor_email_hash`) se usa solo para enviar; no se incluye en el asunto, el
  cuerpo, el HTML, los logs, los errores SMTP ni en `edit_logs` (que registra solo
  «correo actualizado» o «correo eliminado»).
- **Logs.** El logger `vie` aplica `redactar_pii()` antes de cualquier handler:
  enmascara correos, teléfonos/documentos y valores etiquetados (`usuario=`,
  `residente=`, `invitado=`, `nombre=`, `cambios=`, etc.), reemplazándolos por un
  seudónimo HMAC corto para conservar la correlación sin exponer el valor. Los
  mensajes de error de la API y las respuestas de soporte no devuelven PII a roles no
  autorizados. La IP y el puerto del cliente también se pseudonimizan en los logs.
- **Auditoría.** `edit_logs.cambios` se cifra; `entity_uuid` conserva la referencia
  de auditoría (UUID, id de conjunto o username) para que el historial pueda enlazar
  la fila con su entidad, con la excepción documentada abajo.

## Búsqueda, orden y rendimiento

- **Igualdad y unicidad.** Se resuelven con la columna `*_hash`: login por usuario,
  unicidad de usuario por conjunto, detección exacta de documento/celular/descripción,
  duplicados de invitado en piscina y duplicados de CSV. El índice único de usuario
  ahora es `(conjunto_id, username_hash)` y el parcial de superadministrador usa
  `username_hash`; el índice parcial de niño abierto usa `menor_nombre_hash`.
- **Búsqueda parcial.** Las pantallas que buscaban con `ILIKE` sobre nombres,
  apellidos, descripción, asunto, destino o celular filtran ahora en memoria sobre
  las filas del conjunto que ya cumplen los filtros no cifrados (fecha, estado, rol,
  tipo). El orden y la paginación se conservan; la respuesta mantiene el mismo
  formato y los mismos límites (por ejemplo 10 resultados en residentes y paquetes
  de terceros). El costo crece con el tamaño del conjunto; para conjuntos grandes se
  recomienda evaluar un índice de prefijos con HMAC o un motor de búsqueda cifrado.
- **Orden.** Las listas que ordenaban por `username`, `tower` o `apartment` ordenan
  en memoria con la misma normalización de mayúsculas y tildes que la búsqueda. No se
  ordena por texto cifrado porque Fernet es aleatorio.
- **Filtros exactos de destino.** Las pantallas de historial, residentes, piscina y
  paquetes de terceros comparan el destino descifrado en memoria cuando hay filtro o
  búsqueda; sin filtro conservan la consulta paginada original.

## Migración y claves

- Al arrancar, `_ensure_schema()` ejecuta `_migrar_pii()` antes de crear los índices
  únicos dependientes de hash. La migración es idempotente en SQLite y PostgreSQL:
  agrega columnas `*_hash` faltantes, cifra valores legados en claro, re-cifra tokens
  de la clave previa, recalcula los HMAC y crea índices `IF NOT EXISTS`. En
  PostgreSQL amplía las columnas de texto cifrado a `TEXT` y `invitations.token_hash`
  a `VARCHAR(128)`.
- Una base nueva nace con las columnas cifradas y los índices ciegos definidos en
  los modelos. Una base existente de cualquier versión previa se migra en el
  arranque; no se vuelve a cifrar un valor que ya tiene prefijo `enc:v1:`.
- Si la clave no abre un token existente, la migración falla con un error explícito
  y no arranca la app. El procedimiento de recuperación es restaurar la clave
  correcta en `VIE_PII_KEY` o `VIE_PII_KEY_PREVIA`; nunca se descarta el dato en
  silencio.
- **Respaldos.** Los respaldos de base heredan el cifrado de las columnas: un volcado
  no contiene PII reversible en claro, pero sí tokens y HMAC. Si el respaldo sale
  del servidor, se cifra antes de salir (por ejemplo con `age` o `gpg`) y se guarda
  la clave por separado. Ver [`docs/runbook-respaldos.md`](runbook-respaldos.md) y
  [`docs/soc2/06-retencion-privacidad.md`](soc2/06-retencion-privacidad.md). Al
  restaurar hace falta la misma `VIE_PII_KEY` (o la anterior con `VIE_PII_KEY_PREVIA`).

## Retención

Se mantiene lo documentado en [`docs/soc2/06-retencion-privacidad.md`](soc2/06-retencion-privacidad.md):
fotos de paquetes 30 días después de la entrega, visitas terminales y visitas `pendiente`
vencidas 12 meses, paquetes terminales 12 meses, fotos de soporte de documento 12 meses, y `edit_logs`/conteos como evidencia
de auditoría mientras el Conjunto opera. En un Conjunto con suscripción vencida o
cancelada, sus datos operativos y PII (incluidos los `edit_logs`) se purgan
automáticamente a los 6 meses calendario del fin efectivo del acceso; los conteos y el
uso/auditoría del asistente se conservan.
El correo opcional de un no registrado (`packages.tercero_email`) se borra con el paquete a
los 12 meses. El correo del visitante (`visits.visitor_email`) se borra con la visita
cuando la purga a los 12 meses elimina la fila (también en visitas `pendiente` vencidas que
nunca entraron); las visitas activas y los datos de la visita conservan la retención existente.
El cifrado no cambia los plazos ni el borrado; al borrar una fila se borran sus tokens
y hashes.

Los agregados `visitas_web_hora` se purgan a los 13 meses en el barrido diario y al
arrancar; no contienen IP ni identificadores. La fila única `estadisticas_web_config`
conserva el último cambio del interruptor público y el actor cifrado; la landing solo
recibe totales agregados, nunca nombres de ciudades ni datos personales.

## Encaje con SOC 2 y Ley 1581

SOC 2 no exige literalmente «cifrar todo el PII» ni impone una técnica concreta.
Los criterios de Seguridad (CC6.1 acceso lógico, CC6.7 transmisión y confidencialidad)
y de Confidencialidad (C1.1, C1.2) esperan que la organización defina qué datos son
sensibles, restrinja el acceso a cuentas autorizadas, proteja los datos en reposo y
en tránsito y conserve evidencia de que el control opera.

La decisión de VIE es proporcional:

- los campos que la app necesita mostrar, exportar o enviar se cifran con una clave
  gestionada fuera de la base y con rotación documentada;
- los campos que solo se comparan o buscan por igualdad usan HMAC con clave, no hash
  plano;
- los secretos de autenticación conservan bcrypt/SHA-256/HMAC según su caso y no se
  hacen reversibles;
- los logs, errores y auditoría redactan o cifran el texto libre;
- las búsquedas parciales y el orden se resuelven en el servidor para no degradar la
  UX, con el costo de rendimiento documentado;
- cada exclusión o excepción tiene riesgo y control compensatorio.

Para la Ley 1581, el responsable conserva el aviso de privacidad, la autorización,
la atención de derechos, la retención y el contrato de encargo. Esta política aporta
la evidencia técnica de las medidas de seguridad del tratamiento; no sustituye la
revisión legal ni el registro ante la SIC cuando aplique.

## Excepciones y controles compensatorios

| Excepción | Motivo | Riesgo | Control compensatorio |
|---|---|---|---|
| `edit_logs.entity_uuid` en texto plano cuando es un username | Es la referencia que enlaza la edición con la entidad y la interfaz la muestra como etiqueta; cifrarla rompería las consultas de historial y la resolución de etiquetas | Un acceso de lectura a la base ve el username en el historial de ediciones | Solo lo ve administración del conjunto/superadmin; `cambios` sí está cifrado; la contraseña y el resto del perfil están cifrados; revisar en una iteración futura con un hash de referencia |
| `feedback.user_agent` en texto plano | Se usa para reproducir problemas de soporte; es un dato técnico | Puede identificar un dispositivo o navegador | Solo lo ve administración del conjunto/superadmin; el reporte exige consentimiento y los textos libres están cifrados; retención pendiente de definir por el responsable |
| `invitations.token_hash` SHA-256 legado en enlaces anteriores | El token original no se guarda; no se puede recalcular el HMAC sin él | Un enlace activo conserva el hash legado hasta que se regenere | Token aleatorio de 32 bytes, vencimiento 72 h, un solo uso, regeneración invalida el anterior; los tokens nuevos usan `hmac:v1:` |
| `asistente_config.export_token_hash` SHA-256 legado | Los tokens de exportación creados antes de #263 guardan SHA-256; se verifican ambos formatos hasta que se regeneren | Un token activo conserva el hash legado | Token aleatorio de 32 bytes, solo se muestra una vez, se revoca o regenera desde el panel; los tokens nuevos usan `hmac:v1:` |
| `packages.clave_contingencia` con marcas `marca:`/`auto:` anteriores | El CSV de contingencia debe reconocer filas importadas antes de #263 sin poder reconstruir su HMAC desde el SHA-256 guardado | Un paquete viejo conserva el marcador legado y un duplicado antiguo se reconoce por el candidato legado | La importación compara el HMAC nuevo y el marcador legado; las filas nuevas usan HMAC y el índice único por conjunto sigue activo |
| `users.totp_backup_hashes` SHA-256 sin clave | El issue mantiene el algoritmo actual de códigos de respaldo y no los hace reversibles | Hash plano de códigos de un solo uso | Códigos aleatorios de un solo uso, límite de intentos de login 2FA, se eliminan al usarse o al regenerar |
| `document_evidence_photos.image` Fernet derivado de `VIE_SECRET` | Formato previo a #263; cambiarlo sin capa de compatibilidad rompería fotos existentes | La clave depende de `VIE_SECRET` y no de `VIE_PII_KEY` | Se conserva `VIE_SECRET` estable; la foto sigue cifrada, con retención 12 meses y acceso solo guarda/admin; una migración futura puede añadir prefijo y rotación |
| Búsqueda parcial y orden en memoria | Cifrar impide `ILIKE` y `ORDER BY` sobre el texto | Costo de CPU/memoria en conjuntos grandes | La consulta se acota al conjunto y a los filtros no cifrados; se conservan los límites de resultados y la paginación; evaluar índice de prefijos si el volumen crece |
| Logs con redacción por patrón | El texto libre de terceros puede no coincidir con un patrón conocido | Un valor atípico podría quedar en un log | El código evita registrar campos PII y `cambios`; el logger redacta etiquetas y valores conocidos; Railway conserva los logs 3 días en Free, 7 en Trial/Hobby y 30 en Pro ([retención](https://docs.railway.com/observability/logs#log-retention)) |
| Exportaciones Excel/CSV descargadas contienen PII en claro | El cifrado de columna no cubre el archivo exportado, que se descarga para uso autorizado | Copia fuera del dispositivo autorizado sin control | Solo admin autorizado descarga; el responsable define borrado y acceso |
| Copia externa de respaldo con clave extraviada | El respaldo hereda el cifrado de columnas, pero la clave se guarda separada (`VIE_PII_KEY` o `VIE_PII_KEY_PREVIA`) | Un respaldo cifrado puede quedar inutilizable o expuesto si se filtra la clave | Respaldo cifrado antes de salir del servidor; clave fuera del respaldo; restauración solo con la clave correcta; el responsable define acceso y retención |

## Verificación

Las pruebas de la política están en [`tests/test_pii.py`](../tests/test_pii.py):
ida y vuelta de cifrado/HMAC, no doble cifrado, clave ausente/incorrecta, migración
idempotente sobre base legada y vacía, inspección directa de la base, búsquedas y
orden de la interfaz, exportaciones por rol, logs redactados, invitaciones y 2FA, y
foto de paquete cifrada.
