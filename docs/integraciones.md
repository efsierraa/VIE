# Integraciones de mensajes: correo, WhatsApp e invitaciones

VIE envía dos tipos de mensaje:

- **Invitaciones** para que una cuenta nueva defina su clave.
- **Avisos de paquetes** para residentes con cuenta o destinatarios sin cuenta que tienen
  paquetes en portería.

El **superadministrador de plataforma** configura la URL pública y las credenciales de correo y WhatsApp en `/plataforma → Integraciones de mensajes`. Cada **administrador de conjunto** decide qué canales usa su conjunto en `/admin`. Esta guía describe esa configuración de principio a fin.

## Flujo general

```mermaid
flowchart LR
  A["/plataforma · Integraciones"] --> B["URL pública https"]
  A --> C["SMTP guardado y probado"]
  A --> D["Twilio guardado, probado y con plantillas"]
  B --> E["Envío de invitaciones"]
  C --> F["Interruptor maestro de correo"]
  D --> G["Interruptor maestro de WhatsApp"]
  F --> H["/admin · interruptor de correo del conjunto"]
  G --> I["/admin · interruptor de WhatsApp del conjunto"]
  H --> E
  H --> J["Avisos de paquetes"]
  I --> E
  I --> J
```

La configuración no se guarda en variables de entorno una vez importada: vive en la base de datos. Las credenciales se cifran con `VIE_CREDENTIALS_KEY` y nunca se devuelven completas al navegador. La misma clave de cifrado protege la clave API del asistente que se guarda desde `/plataforma → Configuración del asistente`; ver [`docs/asistente-soporte.md`](asistente-soporte.md).

## Antes de empezar

1. **Clave de cifrado.** Define `VIE_CREDENTIALS_KEY` en el entorno de la app (en Railway, variable del servicio; en local, en `.env`). Es una clave estable: si se pierde o cambia, las credenciales guardadas y la clave API del asistente no se pueden descifrar y el panel pide reingresarlas.
2. **URL pública HTTPS.** La base de los enlaces puede venir de tres fuentes, en este orden de prioridad: la URL guardada en el panel, `RAILWAY_PUBLIC_DOMAIN` si Railway la inyecta (la app le antepone `https://`, por ejemplo, `https://vie-production-xxxx.up.railway.app`) y el origen HTTPS de la petición actual. La URL debe ser `https://`, sin ruta, query ni parámetros. El dominio de Railway no tiene costo; un dominio propio se configura en Railway y se paga al registrador.
3. **Acceso de superadministrador.** Entra con el código de plataforma `plataforma` y abre `/plataforma`. Si todavía no existe el superadministrador, créalo con `seed_platform.py` como explica el [README](../README.md#despliegue-gratuito).

> Si `VIE_CREDENTIALS_KEY` no está definida, el panel no puede guardar credenciales. La URL pública y los interruptores se pueden editar, pero los canales quedan sin configurar.

## Paso 1 — URL pública

En `/plataforma`, abre **Integraciones de mensajes** y revisa **URL pública**.

- Es la base de los enlaces que salen por correo o WhatsApp: `https://tu-dominio/invitacion/<token>`
  y, en avisos de paquete, el enlace firmado de reclamo `https://tu-dominio/reclamo/<token>`,
  la imagen del QR `https://tu-dominio/reclamo/<token>/codigo.png` y, si el conjunto usa
  `barras`, la del Code128 `https://tu-dominio/reclamo/<token>/barras.png`. El token de reclamo es el
  mismo del QR: solo vale mientras el paquete esté `en_porteria`, no muestra nombre,
  documento, correo, celular ni foto, no se cachea ni se indexa, y poseer el enlace
  equivale a poseer el QR.
- La URL efectiva se elige en este orden: la URL guardada en el panel; si no hay, `RAILWAY_PUBLIC_DOMAIN` cuando Railway la inyecta; si tampoco existe, el origen HTTPS de la petición actual. Una URL guardada de dominio propio siempre tiene prioridad sobre el dominio de Railway.
- En Railway ya no hace falta guardar la URL para usar `RAILWAY_PUBLIC_DOMAIN` como respaldo: la app le antepone `https://` y la toma automáticamente. Si quieres confirmar la URL propuesta o usar un dominio propio, pulsa **Guardar URL**.
- Si ninguna de las tres fuentes ofrece una URL HTTPS válida —sin URL guardada, sin `RAILWAY_PUBLIC_DOMAIN` y con la app abierta por HTTP local, por ejemplo—, no se envían invitaciones automáticas: el intento queda como `sin_url`. El enlace manual sigue disponible y, en HTTP local, usa el origen actual del navegador.
- Cambiar la URL no invalida invitaciones ya emitidas; solo cambia la base de los enlaces nuevos.

## Paso 2 — Correo (SMTP)

En la misma página, completa **Correo (SMTP)**:

| Campo | Qué significa |
|---|---|
| Servidor | Host SMTP del proveedor, por ejemplo `smtp.ejemplo.com` |
| Puerto | Normalmente `587` con STARTTLS |
| Usuario | Usuario de autenticación SMTP; puede quedar vacío si el servidor no exige autenticación |
| Contraseña | Contraseña o clave de aplicación. Si ya hay una guardada, déjala vacía para conservarla |
| Remitente | Dirección que aparece como `From`. Debe estar autorizada por el proveedor |
| Usar STARTTLS | Actívalo para puertos como `587`. Desactívalo solo si el proveedor usa otra configuración |

Pulsa **Guardar correo** y después **Probar conexión**. La prueba abre una conexión SMTP, hace STARTTLS si está marcado, inicia sesión si hay usuario y contraseña, y confirma la conexión; no envía un correo.

- El interruptor maestro **Activar correo para toda la plataforma** queda deshabilitado mientras no haya credenciales guardadas. Al guardar las primeras credenciales, el maestro queda encendido por defecto.
- Si el maestro está apagado o no hay SMTP, el correo figura apagado y no se envía.
- El correo no cobra por mensaje desde la app, pero el proveedor SMTP puede aplicar límites o cobros según su plan.

La configuración SMTP es global para toda la plataforma. Cada administrador de conjunto puede apagar el correo de su conjunto en `/admin`.

### Requisitos del proveedor y de red

El servidor donde corre la app necesita abrir conexiones salientes a los puertos SMTP del proveedor.

**Railway.** En los planes Free, Trial y Hobby la salida SMTP está deshabilitada: `Probar conexión` falla aunque el usuario y la contraseña sean correctos. El plan Pro y superiores la habilita; tras cambiar de plan hay que redesplegar el servicio para que el cambio se aplique. Railway recomienda proveedores con API HTTPS (Resend, SendGrid, Mailgun, Postmark) en todos los planes ([Outbound Networking](https://docs.railway.com/networking/outbound-networking)).

**Gmail gratis.** Una cuenta personal de Gmail sirve como SMTP sin costo, con verificación en dos pasos activa y una contraseña de aplicación de 16 caracteres creada en <https://myaccount.google.com/apppasswords>. No sirve la contraseña normal de la cuenta.

| Campo | Valor |
|---|---|
| Servidor | `smtp.gmail.com` |
| Puerto | `587` |
| Usuario | La dirección completa de Gmail |
| Contraseña | Contraseña de aplicación de 16 caracteres, sin espacios |
| Remitente | La misma dirección del usuario, o un alias verificado en Gmail |
| Usar STARTTLS | Activado |

Gmail limita el envío a alrededor de 500 destinatarios por día en cuentas gratuitas ([límites de Gmail](https://support.google.com/mail/answer/22839)). Si el remitente no es la cuenta autenticada ni un alias verificado, Gmail lo reescribe. Las cuentas de Google Workspace ya no aceptan usuario y contraseña en apps de terceros: exigen OAuth 2.0, que VIE no implementa.

**Alternativas en Railway:** subir el servicio al plan Pro y conservar Gmail u otro SMTP; o usar un proveedor con API HTTPS en el puerto 443 (Resend, Brevo), que exige agregar esa integración al código porque VIE solo envía por SMTP. Para comprobar solo las credenciales, `Probar conexión` funciona desde una instancia local de VIE, donde el SMTP no está bloqueado.

## Paso 3 — WhatsApp con Twilio

En **WhatsApp (Twilio)** completa:

| Campo | Valor |
|---|---|
| Account SID | El `Account SID` de Twilio (`AC...`) |
| Auth Token | El token de Twilio. Si ya hay uno guardado, déjalo vacío para conservarlo |
| Remitente | Número de Twilio en formato `whatsapp:+<indicativo><número>`, por ejemplo `whatsapp:+14155238886` |
| Modo | `Sandbox` para pruebas o `Producción` para envíos reales |
| Plantilla de invitación (SID) | SID de la plantilla aprobada para invitaciones (`HX...`); obligatoria en producción |
| Plantilla de aviso de paquete (SID) | SID de la plantilla aprobada para avisos de paquetes (`HX...`); obligatoria en producción |

Pulsa **Guardar WhatsApp** y luego **Probar conexión**. La prueba consulta la cuenta de Twilio con las credenciales guardadas; no envía un mensaje.

### Sandbox y producción

- **Sandbox:** Twilio permite texto libre, pero solo entrega a los números que se unieron al sandbox desde la consola de Twilio. Es útil para probar sin remitente aprobado; en avisos de paquete puede llevar la imagen del código o QR como `MediaUrl`. No uses sandbox para residentes reales.
- **Producción:** se necesita un remitente aprobado por Meta y plantillas de mensaje aprobadas. VIE usa siempre plantillas en producción, también para invitaciones y avisos de paquete; envía `ContentSid` y `ContentVariables`, sin `Body` ni `MediaUrl`. Si falta la plantilla correspondiente, la app no abre la conexión con Twilio; el canal queda sin configurar, el intento se registra como **seco** y se usa el respaldo (correo o enlace manual).

Los pasos de cuenta, sandbox, remitente aprobado, costos y apagado están en [`docs/whatsapp-twilio.md`](whatsapp-twilio.md).

### Plantillas y variables

La plantilla se crea y aprueba en Twilio/Meta fuera de VIE. En VIE solo se guardan los SID y se envían las variables en este orden:

| Uso | Variables posicionales |
|---|---|
| Invitación | `{{1}}` nombre del conjunto · `{{2}}` código del conjunto · `{{3}}` usuario · `{{4}}` enlace absoluto de invitación · `{{5}}` vencimiento localizado (por ejemplo, `72 horas` o `72 hours`) |
| Aviso de paquete | `{{1}}` total de paquetes sin reclamar · `{{2}}` resumen localizado de paquetes con código corto, guía y descripción separados por ` | `; incluye la URL pública firmada `/reclamo/<token>` cuando existe URL pública configurada (guardada o `RAILWAY_PUBLIC_DOMAIN`) |

Por ejemplo, una plantilla de invitación puede decir: «Hola, tu cuenta {{3}} en {{1}} (código {{2}}) está lista. Define tu clave en {{4}}; vence en {{5}}». El texto exacto lo define la plantilla aprobada; VIE solo sustituye las variables, y los valores de `{{2}}` y `{{5}}` llegan en el idioma del destinatario.

- El interruptor maestro **Activar WhatsApp para toda la plataforma** nace apagado y se habilita cuando las credenciales están configuradas; en producción también deben estar los dos SID de plantilla.
- Cada mensaje enviado se cobra en la cuenta de Twilio. Meta puede cobrar por conversación o plantilla según el país y la categoría.
- Los interruptores de WhatsApp por conjunto nacen apagados. Apagar el maestro o el interruptor del conjunto evita nuevos intentos.

## Paso 4 — Activar por conjunto

Cada administrador de conjunto entra a `/admin` y ve dos interruptores en **Recordatorios y avisos**:

- **Recordatorios por WhatsApp (Twilio)**: apagado por defecto.
- **Avisos e invitaciones por correo**: encendido por defecto, siempre que el maestro y SMTP estén configurados.

Reglas:

- Un interruptor se muestra deshabilitado si falta la configuración o el interruptor maestro global está apagado.
- Si el superadministrador apaga el maestro global, ningún conjunto usa ese canal. Al reactivarlo, se conserva la elección de cada conjunto.
- El correo y WhatsApp son independientes: se puede activar uno sin el otro. Los cambios quedan en el control de ediciones y en el log estructurado.

## Qué se envía en cada caso

### Idioma de los mensajes

Las invitaciones y los avisos de paquetes usan los mismos catálogos que la interfaz
(`es`, `en`, `pt` y `fr`) y se redactan en el idioma del destinatario:

- Un destinatario con cuenta usa `users.idioma` si tiene una preferencia guardada. El
  selector de la cabecera actualiza esa columna al elegir idioma con sesión iniciada. Las
  cuentas existentes tienen `users.idioma = NULL` hasta que eligen una vez.
- Si la cuenta no tiene preferencia, se usa el idioma de la petición que origina el aviso
  o la invitación; si no hay petición (por ejemplo, el barrido periódico en segundo
  plano), español.
- Un tercero sin cuenta no tiene preferencia propia: usa el idioma de la petición que
  originó el aviso inmediato y, en un envío sin petición, español.
- El orden y los nombres de las variables de WhatsApp no cambian: los textos de las
  variables `{{2}}` (resumen de paquetes) y `{{5}}` (vencimiento de la invitación) se
  generan ya traducidos.

### Invitaciones

Toda alta individual —desde `/admin/cuentas` o desde `/plataforma`— crea la cuenta **inactiva** y exige al menos un contacto: correo o celular móvil con WhatsApp. El CSV de administración sigue creando cuentas activas con su columna `clave`.

1. La app intenta primero **correo** si la cuenta tiene correo, el canal está encendido y SMTP está configurado.
2. Si no hay correo, el correo está apagado o el envío falla, intenta **WhatsApp** si hay celular válido y el canal está encendido.
3. Nunca envía ambos si el primero tuvo éxito.
4. Si ambos fallan o no están disponibles, no revierte la cuenta: muestra el **enlace de invitación** una sola vez con los botones **Copiar enlace**, **Abrir WhatsApp** y **Abrir correo**. Esos botones no usan la API ni cobran mensajes.
5. No hay reintentos automáticos. El administrador puede corregir el contacto o la configuración y pulsar **Reenviar invitación** (o **Nueva invitación** en plataforma); el enlace nuevo invalida el anterior.

La invitación vence a las 72 horas, sirve una sola vez y la cuenta solo se activa cuando la persona define su clave en `/invitacion/<token>`. Mientras esté pendiente no se puede asignar clave manualmente ni activar con el botón de estado.

### Avisos de paquetes

- Se avisa cuando un paquete queda `en_porteria`: un **residente con cuenta** recibe correo si `users.email` existe y, cuando WhatsApp está activo y hay celular de cuenta, también WhatsApp; un **tercero sin cuenta** recibe aviso si el guarda indicó el correo opcional del paquete o si tiene celular. No se avisa por entrega, confirmación o disputa.
- El texto, el HTML, el resumen de WhatsApp y las instrucciones se redactan en el idioma del destinatario (ver [Idioma de los mensajes](#idioma-de-los-mensajes)).
- Hay un intento inmediato al registrar el paquete y recordatorios mientras siga en portería, con una ventana de tres días entre avisos reales. Los paquetes importados de contingencia siguen sin avisos automáticos.
- Un **residente registrado** recibe siempre el **QR firmado**; si el conjunto usa `barras`, recibe además el Code128 del código corto. No existe un campo del guarda para redirigir ese QR: solo va a los contactos de su cuenta, y el guarda ve si la cuenta tiene correo (sin la dirección) y el estado del aviso.
- Un **tercero sin cuenta** recibe siempre el **QR firmado** y, si el conjunto usa `barras`, además el Code128 del código corto, junto con el código corto, guía, descripción, destino e instrucciones; al reclamar se exige documento de identidad, y su QR es una alternativa que no exonera.
- Si ambos canales están encendidos y hay contactos, se envían **WhatsApp y también correo** en cada aviso y recordatorio. WhatsApp es el canal principal; un fallo en uno no impide intentar el otro.
- El correo es `multipart/alternative`: texto plano y HTML con las imágenes PNG del código inline por `Content-ID`, sin adjuntos duplicados; el máximo es **10 paquetes con imágenes por aviso** (`MAX_IMAGENES_PAQUETES`; en modo `barras` cada paquete lleva QR y Code128), y el resto se lista con sus códigos en texto. El mensaje nunca incluye la foto del paquete.
- El formulario de guarda muestra el estado o motivo del aviso (`programado`, `desactivado`, `sin_configurar`, `sin_contacto`) y no afirma «enviado» en segundo plano.
- Un interruptor apagado por conjunto o maestro no envía ni registra. Con el canal encendido pero sin credenciales, o en producción sin la plantilla, el intento queda como **seco** en `notification_logs` y no abre red. Si el envío falla, queda como **error** con un detalle sanitizado sin destinatario ni secretos, y no revierte el paquete.
- En WhatsApp, el resumen de `{{2}}` incluye la URL pública firmada de reclamo cuando existe URL pública configurada; en sandbox la imagen del código puede ir como `MediaUrl`.
- **Reenvío de pase de paquete:** `POST /api/packages/{uuid}/enviar-correo` envía el pase o código de reclamo al contacto guardado (correo del destinatario no registrado o correo de la cuenta del residente). Solo lo usan el residente dueño, administración o el guarda para un paquete de no registrado; el guarda no accede al pase de un paquete de residente. No acepta una dirección en el cuerpo, no crea `NotificationLog` y no tiene reintento automático. `GET /api/packages/{uuid}/pass` devuelve `aviso.email` y `tiene_email`; `package_dict` solo expone `tercero_email` con `incluir_email_tercero=True` y nunca con `para_residente=True`. El guarda ve la dirección del tercero solo mientras puede editarlo en su hora de gracia (`_puede_ver_email_paquete`).

### Pases de visita por correo

- `POST /api/visits` y `POST /api/visits/manual` aceptan `visitor_email` opcional. En visitas activas se exige al menos un contacto válido: celular móvil con WhatsApp o correo válido, salvo en `POST /api/visits` y `PATCH /api/visits/{uuid}/contacto` de residente cuando el rol es `domiciliario`, donde ambos pueden quedar vacíos (`permitir_sin_contacto_domiciliario=True`); un celular histórico que no cambia se conserva al editar. `POST /api/visits/manual` y `PATCH /api/visits/{uuid}/editar` conservan la exigencia de contacto. La evidencia documental obligatoria del ingreso manual no cambia.
- Si hay correo y `recordatorios.estado_correo(...)` devuelve `programado`, la visita se guarda primero (`db.commit()`) y el envío se encola en `BackgroundTasks` con `recordatorios.notificar_pase_visita`. Un fallo o lentitud de SMTP no bloquea ni revierte la creación; el error queda aislado en el log con `detalle_error`.
- `estado_correo` devuelve solo el canal de correo (nunca WhatsApp): `sin_contacto`, `desactivado` (interruptor del conjunto o maestro apagado), `sin_configurar` (encendido sin credenciales SMTP) o `programado`. Al crear la visita, el límite de envíos puede dejarlo en `limitado` sin encolar correo; la visita igual se guarda. `programado` significa encolado en segundo plano, no entrega confirmada.
- El aviso (`recordatorios.construir_aviso_visita`) sale por `AdaptadorEmail.enviar_aviso` como `multipart/alternative` (texto y HTML) con la imagen PNG inline por `Content-ID` del QR o código de barras efectivo (`construir_aviso_visita` incluye visitante, conjunto, destino, rol, código corto y vigencia en la zona horaria efectiva). No incluye documento ni foto, no usa recursos remotos, escapa el HTML y no expone la dirección del visitante en el cuerpo. `AdaptadorEmail.enviar_paquete` delega en el mismo camino.
- En la respuesta de creación e ingreso manual, `aviso` es `{"email": estado}` y `tiene_email` indica si hay correo guardado. El idioma del aviso es el de la cuenta que origina la acción (residente o guarda), con el idioma de la petición y español como respaldo; el visitante no tiene cuenta propia.
- `PATCH /api/visits/{uuid}/contacto` permite solo al residente dueño corregir `visitor_email` o `visitor_celular` de una visita `pendiente` vigente o `dentro`, exigiendo al menos un contacto válido salvo cuando el rol guardado de la visita es `domiciliario` (misma excepción que el alta); la interfaz de `/residente` muestra la marca «Opcional» y la ayuda según ese rol, pero el servidor usa `visit.visitor_role`, no el DOM. No envía el correo automáticamente; la respuesta incluye `aviso` y `tiene_email`. El control de ediciones registra «correo actualizado» / «correo eliminado» y «celular actualizado» / «celular eliminado» sin el valor. Una visita `pendiente` vencida responde `error.api.qr_expirado` (400) y se muestra como `vencida` sin acciones de pase.
- `PATCH /api/visits/{uuid}/editar` mantiene la edición de ingresos manuales: guarda dentro de los 60 minutos de su propio ingreso y administración en manuales; admite `visitor_email` con la misma regla de contacto. Administración no cambia el correo de una visita creada por un residente. Una visita manual `pendiente` vencida tampoco se edita.
- `GET /api/visits/{uuid}/pass` devuelve `aviso.email`, `tiene_email` y el `visit` con `visitor_email` solo si `_puede_ver_email_visita` lo permite: administración del conjunto, residente dueño o guarda en un ingreso manual propio y editable. El guarda no ve la dirección de visitas creadas por residentes; puede reenviar sin conocerla. `visit_dict` conserva `status` como valor persistido y agrega `estado_efectivo`: `vencida` cuando `status` es `pendiente` y el pase ya venció (`expires_at <= ahora`).
- El límite de vigencia es `expires_at <= ahora`: en el instante exacto de expiración el pase ya no sirve para entrada ni se muestra como vigente, y el escaneo responde `error.api.qr_expirado`.
- `POST /api/visits/{uuid}/enviar-correo` reenvía solo visitas activas (`pendiente` vigente o `dentro`) y solo al `visitor_email` guardado; no acepta una dirección en el cuerpo. Devuelve `{"ok": true, "aviso": {"email": "programado"}}` o un error claro si falta destinatario, si el canal está `desactivado`/`sin_configurar` o si la visita está cancelada, expirada o terminada. El reenvío no crea `NotificationLog`.

### Límites en memoria y modo seco

- `POST /api/visits/{uuid}/enviar-correo` y `POST /api/packages/{uuid}/enviar-correo` comparten `limitador.reservar_envio_correo`: 10 envíos cada 600 s por ruta e IP, 20 cada 600 s por cuenta, 120 cada 600 s por conjunto, 3 envíos cada 3600 s por visita (contando el automático) o por paquete (reenvíos manuales) y espera de 60 s entre envíos de la misma entidad. Si se supera un límite, responden `429` con `Retry-After`; al crear una visita, si el cupo está lleno, la visita se guarda y el aviso queda `limitado` sin encolarse.
- Los cupos viven en la memoria del proceso (`_cupos_correo`, `_ultimo_correo`), se reinician al reiniciar y no se comparten entre instancias. No hay reintento automático si el proceso se reinicia; el reenvío manual sigue disponible. Para escalar a varias instancias hace falta un almacén compartido. `VIE_RATE_LIMIT=0` desactiva la limitación y no guarda estado.
- Modo seco: con el canal encendido pero sin credenciales SMTP, `estado_correo` devuelve `sin_configurar`, no se encola ni se abre red y el intento de fondo registra `pase_visita_correo_seco`; un interruptor apagado devuelve `desactivado` y ni envía ni registra. En el pase de visita no se agrega tabla de avisos nueva ni barrido de recordatorios.
- Alcance de canales en este cambio: el pase de visita usa correo SMTP y **Compartir por WhatsApp** manual del navegador; no se añade plantilla Twilio de visita. Las invitaciones conservan su propio contrato (`enviado`, `error`, `no_configurado`, `sin_url`, `sin_contacto`, `intentos`) y los avisos de paquete su envío automático existente más el reenvío manual. Piscina no usa pase ni aviso por canal, y soporte, disputas y la verificación de la prueba gratuita (solo SMTP) quedan fuera de esta PR sin cambios.

## Importación de variables heredadas

Antes de existir este panel, SMTP y Twilio se configuraban con `VIE_SMTP_*` y `VIE_WHATSAPP_*`. Al arrancar una versión nueva:

- Si la base todavía no tiene credenciales y `VIE_CREDENTIALS_KEY` está definida, la app importa una sola vez las variables de entorno que encuentre.
- Las credenciales importadas aparecen marcadas en el panel como heredadas. Al guardar el formulario correspondiente se confirman o reemplazan y dejan de ser heredadas.
- Después de la importación, la app no vuelve a leer esas variables para mensajería; el panel es la única fuente.
- El maestro de correo queda encendido si hay SMTP válido. El maestro de WhatsApp nace apagado, pero los interruptores por conjunto conservan el valor que ya tenían.

## Credenciales y auditoría

- Las credenciales SMTP y Twilio se guardan cifradas en la tabla `integration_settings` con una clave derivada de `VIE_CREDENTIALS_KEY`.
- El panel muestra los campos no secretos y deja vacíos contraseña y token; si se envían vacíos, se conserva el valor guardado. Nunca se devuelven completos por la API.
- Cada cambio queda registrado con el usuario que lo hizo y la fecha de actualización, además del log estructurado del servidor (`integracion_*`).
- Si cambia `VIE_CREDENTIALS_KEY`, las credenciales existentes no se descifran; hay que volver a ingresarlas.
- Si sospechas una filtración de Twilio, rota el Auth Token en la consola de Twilio, guárdalo en el panel y prueba la conexión.

## Diagnóstico

1. **No se envía ninguna invitación automáticamente:** el estado del intento dice `sin_url` cuando no hay ninguna URL pública HTTPS utilizable (sin URL guardada, sin `RAILWAY_PUBLIC_DOMAIN` y con la app abierta por HTTP), o `no_configurado`/`error` cuando faltan canales o fallan. Revisa la URL guardada, `RAILWAY_PUBLIC_DOMAIN` o que la app se abra por HTTPS, además del canal encendido en `/admin`, el interruptor maestro y las credenciales configuradas. El panel muestra el motivo en el estado del intento y siempre deja el enlace manual.
2. **Correo no configurado:** guarda SMTP y pulsa **Probar conexión**. Revisa host, puerto, TLS, usuario y remitente autorizado. Si en Railway la prueba falla aunque las credenciales sean correctas, revisa el plan del servicio: Free, Trial y Hobby bloquean la salida SMTP; el plan Pro la habilita tras redesplegar (ver [Requisitos del proveedor y de red](#requisitos-del-proveedor-y-de-red)).
3. **WhatsApp no configurado o falla:** revisa SID, token, remitente `whatsapp:+...`, modo y plantillas. En producción sin plantilla aprobada no se llama a Twilio.
4. **Twilio responde 401/403:** credenciales incorrectas o permisos insuficientes. **404:** remitente o cuenta no disponible. **Error de red:** revisa salida a `api.twilio.com`.
5. **Envío real falló pero el otro canal sigue:** es el comportamiento esperado; cada canal registra su propio estado.
6. **Avisos de paquete:** consulta `notification_logs` (`estado`: `enviado`, `error`, `seco`) y `clave_unica` por paquete, canal y fecha local del conjunto (su zona horaria efectiva). El formulario de guarda muestra `programado`, `desactivado`, `sin_configurar` o `sin_contacto`; no convierte un intento en «enviado». Un `error` no revierte el paquete. Revisa también si hay URL pública HTTPS para el enlace de reclamo y, en producción, si la plantilla tiene el resumen con la URL en la variable `{{2}}`.
7. **Invitaciones:** el estado de la cuenta en `/admin/cuentas` muestra `pendiente de invitación`, `invitación vencida` o `invitación revocada`. Regenera el enlace si hace falta; el anterior deja de servir.

La configuración de Soporte con GitHub es independiente de esta guía; consulta [`docs/soporte.md`](soporte.md).
