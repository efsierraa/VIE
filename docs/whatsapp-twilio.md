# WhatsApp con Twilio: costo, configuración y apagado

VIE usa la API de Twilio para enviar por WhatsApp invitaciones de cuentas y avisos de
paquetes. El canal es opcional, se cobra por mensaje y está apagado por defecto. Esta guía
cubre cuánto cuesta, cómo probarlo, qué cambia en producción, cómo funcionan las
plantillas y cómo apagarlo. La configuración general de mensajería —SMTP, URL pública y
credenciales cifradas— está en [`docs/integraciones.md`](integraciones.md).

## ¿Es de pago?

Sí. **Twilio cobra por cada mensaje enviado** desde tu cuenta y **Meta puede cobrar** por
conversación o por plantilla, según el país del destinatario y la categoría del mensaje.
Los precios cambian y dependen de tu cuenta y del destino. Antes de presupuestar, consulta
las páginas oficiales:

- [Precios de WhatsApp en Twilio](https://www.twilio.com/en-us/whatsapp/pricing)
- [Precios de la plataforma de WhatsApp Business (Meta)](https://developers.facebook.com/docs/whatsapp/pricing)

El **sandbox** de Twilio es gratis para pruebas, pero solo entrega a los números que se
unieron desde el celular y no es un entorno de producción.

## Requisitos

Antes de configurar el canal necesitas:

- Una [cuenta de Twilio](https://www.twilio.com/try-twilio). La consola está en
  [console.twilio.com](https://console.twilio.com).
- El **Account SID** (empieza por `AC`) y el **Auth Token** de esa cuenta.
- Un **remitente**: el número del sandbox para pruebas o un remitente de WhatsApp Business
  aprobado para producción.
- El **celular del destinatario en formato internacional**: de un residente con cuenta, o
  el guardado en el paquete de un no registrado. VIE aplica el perfil del país
  del conjunto (`app/paises.py`, ver [`docs/paises.md`](paises.md)). Colombia (`CO`)
  antepone `+57` a los 10 dígitos que empiezan por 3 y descarta fijos; México (`MX`)
  antepone `+52` a los 10 nacionales; Estados Unidos (`US`) y Canadá (`CA`) anteponen
  `+1` a los 10 nacionales. Estados Unidos y Canadá comparten el indicativo `+1`: VIE no
  puede distinguir ambos países por los dígitos, así que un número nacional de 10 dígitos
  se normaliza igual en los dos perfiles y un contacto guardado en un conjunto `US` sigue
  siendo válido en `CA` y viceversa; no se aplica validación NANP adicional solo para
  Canadá. Brasil (`BR`) antepone `+55` a los 11 nacionales que cumplen el patrón de móvil.
  Los números internacionales explícitos de 11 a 15 dígitos se conservan y un número de 7
  a 9 dígitos no recibe WhatsApp.
- El **consentimiento del destinatario**. En el sandbox, el residente se une con su propio
  celular; en producción, WhatsApp exige que la persona haya aceptado recibir mensajes de
  tu negocio.
- `VIE_CREDENTIALS_KEY` definida en el entorno para que el panel pueda cifrar las
  credenciales.

## Configuración en la app

El **superadministrador** entra a `/plataforma → Integraciones de mensajes` y completa:

| Campo | Valor |
|---|---|
| Account SID | `AC...` de Twilio |
| Auth Token | Token de Twilio (vacío al editar conserva el guardado) |
| Remitente | `whatsapp:+<indicativo><número>` |
| Modo | `sandbox` o `produccion` |
| Plantilla de invitación (SID) | SID `HX...` de la plantilla aprobada |
| Plantilla de aviso de paquete (SID) | SID `HX...` de la plantilla aprobada |

Guarda y pulsa **Probar conexión**. La prueba consulta la cuenta de Twilio; no envía un
mensaje a ningún destinatario. Después:

1. Activa el **interruptor maestro** de WhatsApp en la misma página (nace apagado). En
   producción, el maestro exige credenciales y los dos SID de plantilla.
2. Cada administrador de conjunto enciende **Recordatorios por WhatsApp (Twilio)** en
   `/admin`. El interruptor del conjunto también nace apagado.
3. Registra un paquete de prueba o crea una cuenta de prueba. El aviso o la invitación
   debe quedar registrada en los logs y, para paquetes, en `notification_logs`. En
   sandbox los avisos de paquete pueden llevar la imagen del código como `MediaUrl`.

Si las credenciales venían de las variables antiguas `VIE_WHATSAPP_*`, la app las importa
una sola vez al arrancar si la base aún no tiene credenciales. El panel las muestra como
heredadas hasta que el superadministrador las confirme o reemplace.

## Prueba con el sandbox

El sandbox permite ver el flujo completo sin un remitente aprobado. Solo reciben los
números que se unieron, así que empieza por el celular que va a recibir la prueba.

1. **Activa el entorno de prueba** en la consola de Twilio. Con una cuenta trial, usa
   *Try out WhatsApp*; el sandbox clásico se activa en la consola anterior. La consola
   muestra un número y la forma de unir el celular. La guía oficial, con la pantalla
   vigente, es [Test WhatsApp messaging with the
   Sandbox](https://www.twilio.com/docs/whatsapp/sandbox).
2. **Une el celular**: desde ese WhatsApp, envía el código de unión al número del sandbox,
   o escanea el QR que muestra la consola. Repite la unión con cada número que vaya a
   recibir pruebas.
3. **Configura Twilio en el panel** con `Modo = Sandbox`, el Account SID, el Auth Token y
   el número del sandbox como remitente. En sandbox no hacen falta SID de plantilla: VIE
   envía texto libre.
4. **Activa el maestro** de WhatsApp y el interruptor del conjunto en `/admin`.
5. **Registra un paquete de prueba** para un residente cuyo celular esté unido al sandbox.
   Al guardar el paquete, VIE intenta un aviso inmediato. También puedes esperar el
   barrido de cada hora.
6. **Revisa el resultado** en `notification_logs` y en el log estructurado (ver
   [Verificación](#verificación)).

## Producción

Producción exige un remitente de WhatsApp Business aprobado por Meta: un número propio o
una cuenta de WhatsApp Business (WABA) con el nombre visible aprobado. Twilio documenta el
trámite en [Register WhatsApp senders using Self
Sign-up](https://www.twilio.com/docs/whatsapp/self-sign-up) y Meta en [Cómo verificar tu
negocio en Meta Business
Suite](https://www.facebook.com/business/help/2058515294227817).

Después de la aprobación:

1. Crea y obtén aprobación en Twilio/Meta para dos **plantillas**: invitación y aviso de
   paquete. La aprobación se hace fuera de VIE.
2. En `/plataforma`, cambia `Modo` a `Producción`, guarda los dos SID `HX...` y prueba la
   conexión.
3. Activa el maestro de WhatsApp y deja encendidos solo los conjuntos que deben usarlo.

### Plantillas y ventana de 24 horas

WhatsApp permite texto libre dentro de las 24 horas siguientes al último mensaje del
destinatario. Fuera de esa ventana, una conversación iniciada por el negocio necesita una
**plantilla aprobada**. Para que no dependa de esa ventana, **VIE envía siempre plantillas
en producción**, tanto para invitaciones como para avisos de paquetes; el texto libre queda
solo para sandbox.

VIE pasa las variables posicionales en este orden:

| Uso | Variables |
|---|---|
| Invitación | `{{1}}` nombre del conjunto · `{{2}}` código del conjunto · `{{3}}` usuario · `{{4}}` enlace absoluto `/invitacion/<token>` · `{{5}}` vencimiento (`72 horas`) |
| Aviso de paquete | `{{1}}` total de paquetes sin reclamar · `{{2}}` resumen con código corto, guía y descripción separados por ` | `; incluye la URL pública firmada de reclamo `/reclamo/<token>` cuando existe URL pública configurada (guardada o `RAILWAY_PUBLIC_DOMAIN`) |

En **producción** VIE envía siempre `ContentSid` y `ContentVariables`, sin `Body` ni
`MediaUrl`; la plantilla debe estar aprobada por Meta. En **sandbox** envía texto libre y,
en avisos de paquete, puede añadir la imagen del código con `MediaUrl`.

Si falta el SID de la plantilla correspondiente, VIE **no abre la conexión con Twilio**:
el canal queda sin configurar, el intento se registra como `seco` y usa el respaldo
(correo en avisos de paquete; correo, WhatsApp como segundo intento o enlace manual en
invitaciones). Si Twilio rechaza el mensaje, el intento queda en `notification_logs` con
estado `error` y el otro canal sigue funcionando.

Referencias oficiales:

- [Conceptos clave de WhatsApp con Twilio](https://www.twilio.com/docs/whatsapp/key-concepts):
  ventana de servicio, plantillas y WABA.
- [Enviar mensajes de WhatsApp con
  plantillas](https://www.twilio.com/docs/whatsapp/tutorial/send-whatsapp-notification-messages-templates).
- [Plantillas de mensaje de
  Meta](https://developers.facebook.com/docs/whatsapp/business-management-api/message-templates).

## Apagado y costos

- El interruptor maestro de WhatsApp nace **apagado**, igual que el interruptor de cada
  conjunto, también para los conjuntos que ya existían. Si cualquiera de los dos está
  apagado no hay intento, ni fila de WhatsApp, ni conexión.
- Si el canal está encendido pero faltan credenciales, queda en **modo seco**: registra el
  intento con estado `seco` en `notification_logs` y en el log, pero no abre red ni genera
  cobro.
- **Para dejar de gastar**, apaga el interruptor del conjunto en `/admin` o el maestro en
  `/plataforma`. Si quieres retirar las credenciales, reemplázalas o deja el maestro
  apagado; las credenciales guardadas no se usan con el maestro apagado. Un envío que ya
  había empezado puede terminar y cobrarse.
- Cada mensaje enviado se cobra en tu cuenta de Twilio. VIE no reutiliza ni acumula
  mensajes: manda uno por destinatario y canal, con el total de paquetes pendientes; las
  invitaciones se envían de forma individual.
- En avisos de paquete, si correo y WhatsApp están encendidos y hay contactos, se envían
  **los dos**: un residente con cuenta necesita celular de cuenta, y un no registrado
  necesita el celular guardado en el paquete (el guarda puede además indicar un correo
  opcional). WhatsApp es el canal principal y el correo no evita el cobro de WhatsApp.
- El formulario de guarda muestra el estado o motivo del aviso (`programado`,
  `desactivado`, `sin_configurar`, `sin_contacto`) y no afirma «enviado» en segundo plano.

## Seguridad

- El **Auth Token** se guarda cifrado en la base con `VIE_CREDENTIALS_KEY`; el panel no lo
  devuelve completo. Nunca lo escribas en el repositorio, un issue, una captura ni el log.
- Si el token se filtra, **rótalo** en la consola de Twilio ([Auth Tokens and how to change
  them](https://help.twilio.com/articles/223136027-Auth-Tokens-and-How-to-Change-Them)),
  guárdalo en el panel y prueba la conexión. El token anterior deja de servir.
- El Account SID aparece en la URL de la API; no es un secreto por sí solo, pero no lo
  publiques junto con el token.
- El remitente debe ser un número de tu cuenta. No uses el número personal de un residente
  ni el de un guarda como remitente.

## Verificación

Cada intento de WhatsApp de un paquete deja una fila en `notification_logs` con
`canal = 'whatsapp'`, sea para un residente con cuenta o para un no registrado con
celular. Un interruptor apagado no crea fila; encendido sin credenciales o plantilla
queda `seco`; un error de Twilio queda `error` sanitizado y no revierte el paquete. Las
columnas útiles son `estado`, `destinatario`, `error`, `enviado_at` y `clave_unica`.

| `estado` | Qué significa |
|---|---|
| `enviado` | Twilio aceptó la petición. La entrega final y la lectura se consultan en la consola de Twilio. |
| `error` | El envío falló. `error` guarda el detalle: `Twilio respondió <código> (<code>)` si Twilio devolvió un error o `Twilio no respondió: ...` si fue un fallo de red. |
| `seco` | Faltan credenciales o, en producción, alguna de las dos plantillas. Se registró el intento, no se abrió red y no hay cobro. |

El log estructurado (JSON) registra `recordatorio_enviado`, `recordatorio_error`,
`recordatorio_seco` y `recordatorio_omitido`, con canal, cantidad de paquetes y residente.
Un contacto inválido no crea fila de WhatsApp y deja `recordatorio_contacto_invalido`.

Para invitaciones, el resultado del intento se devuelve al panel al crear o reenviar
(`envio.estado`, `envio.canal`, `envio.detalle`) y el log registra `invitacion_enviada` o
`invitacion_no_enviada`, sin guardar el token.

**No hay reintentos con backoff para avisos de paquete.** Un `error` no se reintenta de
inmediato. `seco` y `error` no cuentan como aviso entregado, así que un barrido de otro día
puede volver a intentarlo; la clave única por paquete, canal y fecha local del conjunto
(su zona horaria efectiva: override IANA o, si falta, la del perfil del país) impide un
segundo intento el mismo día (el intento omitido deja `recordatorio_omitido`). Solo las
filas `enviado` cuentan para la ventana de tres días entre recordatorios. Las
invitaciones no se reintentan automáticamente: el administrador debe pulsar **Reenviar
invitación** o **Nueva invitación**.
