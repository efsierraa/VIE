# WhatsApp con Twilio: costo, configuración y apagado

VIE envía los recordatorios de paquetes por WhatsApp con la API de Twilio. El canal es
opcional, se cobra por mensaje y está apagado por defecto. Esta guía cubre cuánto cuesta,
cómo probarlo sin gastar, qué cambia en producción y cómo apagarlo.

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
- El **celular del residente en formato internacional**. VIE interpreta 10 dígitos como
  colombianos: si empiezan por 3 les agrega `+57`; los fijos y los que no empiezan por 3 se
  descartan. Para otro país, guarda el número con su indicativo (11 a 15 dígitos). Un número
  de 7 a 9 dígitos no recibe WhatsApp.
- El **consentimiento del destinatario**. En el sandbox, el residente se une con su propio
  celular; en producción, WhatsApp exige que la persona haya aceptado recibir mensajes de
  tu negocio.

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
3. **Configura las variables** en Render o en tu `.env` local:

   ```dotenv
   VIE_WHATSAPP_SID=AC...
   VIE_WHATSAPP_TOKEN=...
   VIE_WHATSAPP_FROM=whatsapp:+...
   VIE_WHATSAPP_MODO=sandbox
   ```

   `VIE_WHATSAPP_FROM` es el número del sandbox que muestra la consola, con el prefijo
   `whatsapp:` y el indicativo. Las cuatro variables se describen en la tabla del README.
4. **Despliega o reinicia** la aplicación para que lea el entorno.
5. **Enciende el interruptor del conjunto** en `/admin`, en *Recordatorios de paquetes →
   Recordatorios por WhatsApp (Twilio)*. El interruptor está deshabilitado mientras falten
   credenciales; si acabas de configurarlas, recarga la página. Cada conjunto tiene su
   propio interruptor y nace apagado.
6. **Registra un paquete de prueba** para un residente cuyo celular esté unido al sandbox.
   Al guardar el paquete, VIE intenta un aviso inmediato. También puedes esperar el barrido
   de cada hora.
7. **Revisa el resultado** en `notification_logs` y en el log estructurado (ver
   [Verificación](#verificación)).

## Producción

Producción exige un remitente de WhatsApp Business aprobado por Meta: un número propio o
una cuenta de WhatsApp Business (WABA) con el nombre visible aprobado. Twilio documenta el
trámite en [Register WhatsApp senders using Self
Sign-up](https://www.twilio.com/docs/whatsapp/self-sign-up) y Meta en [Cómo verificar tu
negocio en Meta Business
Suite](https://www.facebook.com/business/help/2058515294227817).

Después de la aprobación:

1. Cambia `VIE_WHATSAPP_FROM` por el remitente aprobado y `VIE_WHATSAPP_MODO` por
   `produccion`. `MODO` solo etiqueta el entorno en los logs; no cambia la URL ni el
   comportamiento del envío.
2. Vuelve a desplegar y deja el interruptor del conjunto encendido.

**Plantillas y ventana de 24 horas.** WhatsApp permite texto libre dentro de las 24 horas
siguientes al último mensaje del destinatario. Fuera de esa ventana, una conversación
iniciada por el negocio necesita una **plantilla aprobada**. VIE envía texto libre: si
Twilio rechaza el mensaje por estar fuera de la ventana, el intento queda en
`notification_logs` con estado `error` y el correo sigue funcionando. VIE no envía
plantillas. Esto importa para los recordatorios de paquetes: un residente que nunca le
escribió al negocio puede no recibirlos por WhatsApp.

Referencias oficiales:

- [Conceptos clave de WhatsApp con Twilio](https://www.twilio.com/docs/whatsapp/key-concepts):
  ventana de servicio, plantillas y WABA.
- [Enviar mensajes de WhatsApp con
  plantillas](https://www.twilio.com/docs/whatsapp/tutorial/send-whatsapp-notification-messages-templates).
- [Plantillas de mensaje de
  Meta](https://developers.facebook.com/docs/whatsapp/business-management-api/message-templates).

## Apagado y costos

- El interruptor nace **apagado**, también para los conjuntos que ya existían. Con el
  interruptor apagado no hay intento, ni fila de WhatsApp, ni conexión: el correo no cambia.
- Si el interruptor está encendido pero faltan credenciales, el canal queda en **modo
  seco**: registra el intento con estado `seco` en `notification_logs` y en el log, pero no
  abre red ni genera cobro.
- **Para dejar de gastar**, apaga el interruptor del conjunto en `/admin` y, si quieres
  cortar el canal por completo, retira `VIE_WHATSAPP_SID`, `VIE_WHATSAPP_TOKEN` y
  `VIE_WHATSAPP_FROM` del entorno y vuelve a desplegar. Con el interruptor apagado no se
  envía nada aunque las credenciales sigan puestas; sin credenciales, cualquier intento
  queda en modo seco. Un envío que ya había empezado puede terminar y cobrarse.
- Cada mensaje enviado se cobra en tu cuenta de Twilio. VIE no reutiliza ni acumula
  mensajes: manda uno por residente y canal, con el total de paquetes pendientes.

## Seguridad

- El **Auth Token** vive solo en variables de entorno (el panel de Render o tu `.env` local,
  que no se rastrea). Nunca lo escribas en el repositorio, un issue, una captura ni el log.
- Si el token se filtra, **rótalo** en la consola de Twilio ([Auth Tokens and how to change
  them](https://help.twilio.com/articles/223136027-Auth-Tokens-and-How-to-Change-Them)),
  actualiza la variable y vuelve a desplegar. El token anterior deja de servir.
- El Account SID aparece en la URL de la API; no es un secreto por sí solo, pero no lo
  publiques junto con el token.
- El remitente debe ser un número de tu cuenta. No uses el número personal de un residente
  ni el de un guarda como `VIE_WHATSAPP_FROM`.

## Verificación

Cada intento de WhatsApp deja una fila en `notification_logs` con `canal = 'whatsapp'`. Las
columnas útiles son `estado`, `destinatario`, `error`, `enviado_at` y `clave_unica`.

| `estado` | Qué significa |
|---|---|
| `enviado` | Twilio aceptó la petición. La entrega final y la lectura se consultan en la consola de Twilio. |
| `error` | El envío falló. `error` guarda el detalle: `Twilio respondió <código> (<code>)` si Twilio devolvió un error, o `Twilio no respondió: ...` si fue un fallo de red. |
| `seco` | Faltan credenciales. Se registró el intento, no se abrió red y no hay cobro. |

El log estructurado (JSON) registra `recordatorio_enviado`, `recordatorio_error`,
`recordatorio_seco` y `recordatorio_omitido`, con canal, cantidad de paquetes y residente.
Un contacto inválido no crea fila de WhatsApp y deja `recordatorio_contacto_invalido`.

**No hay reintentos con backoff.** Un `error` no se reintenta de inmediato. `seco` y `error`
no cuentan como aviso entregado, así que un barrido de otro día puede volver a intentarlo;
la clave única por paquete, canal y fecha de Bogotá impide un segundo intento el mismo día
(el intento omitido deja `recordatorio_omitido`). Solo las filas `enviado` cuentan para la
ventana de tres días entre recordatorios.
