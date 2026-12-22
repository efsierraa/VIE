# Suscripciones del servicio alojado

El código de VIE es MIT y se puede autoalojar gratis. La instancia oficial en
`vie-app.co` cobra una suscripción mensual **por conjunto** para sostener el
alojamiento, el mantenimiento y el desarrollo continuo. Este documento es la
guía técnica y operativa de esa suscripción.

## Modelo y reglas

- La unidad de cobro es el **conjunto residencial**. Cada conjunto tiene su propia
  fila en `suscripciones` y su propia cuenta de administración.
- Un conjunto de una misma organización se compra desde `/suscripcion`; el precio
  inicial es de **50.000 COP/mes** por conjunto.
- El **plan Organización** es para organizaciones con más de un conjunto. La
  administración compra conjuntos adicionales desde `/suscripcion` hasta el tope
  configurable `VIE_SUSCRIPCION_MAX_CONJUNTOS_ORGANIZACION` (10 por defecto,
  editable entre 2 y 1000 en `/plataforma`). Cada conjunto adicional tiene su
  propia fila en `suscripciones`, su propio pago mensual y su propio código.
- Al crear un conjunto adicional se crea una cuenta de administración propia para
  ese conjunto con el mismo usuario, nombres, correo y clave de quien compra; el
  nuevo conjunto y la cuenta nacen inactivos hasta confirmar el pago. Cada cuenta
  tiene su propio 2FA, que se configura al entrar con el nuevo código.
- Cada conjunto admite hasta **10.000 cuentas totales** (activas e inactivas). El
  límite se aplica al alta individual, al CSV de usuarios y al alta de admin en
  plataforma, y se configura en `/plataforma`.
- Los conjuntos sin fila de suscripción son legados o creados por plataforma y
  quedan **exentos**. Los conjuntos vendidos desde la landing nacen pendientes y
  se activan con el pago aprobado o con activación manual.
- **Estados guardados:** `pendiente`, `activa`, `cancelada`. El estado efectivo
  se deriva de las fechas: `pendiente`, `activa`, `cancelada_al_final`, `gracia`,
  `vencida` o `exenta`.
- **Gracia:** 5 días por defecto desde el fin del periodo pagado. Durante la
  gracia se opera normal; al terminar, las páginas y la API operativas quedan
  bloqueadas (HTTP 402). Administración puede entrar solo a `/suscripcion` para
  pagar; los datos se conservan por 6 meses y se reactivan al confirmar el pago.
  Si al cumplirse esos 6 meses la suscripción sigue vencida o cancelada, la
  retención automática purga los datos operativos y PII del Conjunto (visitas,
  paquetes, piscina, cuentas, invitaciones, ediciones, fotos documentales y
  configuración del asistente) y conserva Organización, Conjunto, Suscripción,
  pagos, solicitudes manuales, feedback con adjuntos y uso/auditoría del
  asistente. Corre al arrancar y a diario; `VIE_RETENCION_VENCIDA_MESES` ajusta
  el plazo (6 por defecto).
- **Cancelación:** se hace desde `/suscripcion` o Mercado Pago, aplica al final
  del periodo ya pagado y no genera reembolsos automáticos.
- **Precio:** las suscripciones existentes conservan el precio con el que se
  crearon; los cambios de `/plataforma` aplican a las nuevas.

## Rutas

| Ruta | Uso |
|---|---|
| `/` | Landing pública; con sesión redirige al inicio del rol. |
| `/suscribirse` | Venta pública: datos del conjunto, cuenta de administración y pago. |
| `/suscripcion` | Gestión del admin: estado, pagos, cancelar, reintentar, solicitar pago manual y comprar conjuntos adicionales del plan Organización. |
| `POST /suscripcion/organizacion/conjuntos` | Compra uno o varios conjuntos adicionales para la organización actual, con pago por Mercado Pago o solicitud manual, hasta el tope configurado. |
| `/suscripcion/estado/<token>` | Seguimiento público del checkout; sin sesión muestra solo estado, vigencia y referencia manual. El token no es una credencial de acceso. |
| `/condiciones` | Condiciones del servicio en español, inglés, portugués y francés. |
| `/webhooks/mercadopago` | Webhook de Mercado Pago; valida `x-signature` y consulta el recurso real. |
| `/api/suscripcion/estado/<token>` | Estado mínimo sin datos personales para el sondeo de la página pública. |
| `/api/plataforma/suscripciones/...` | Configuración y activación manual para superadministración. |

## Flujo de compra

1. La persona completa `/suscribirse` con organización, conjunto, código, país,
   nombres, apellidos, usuario, correo y clave.
2. Se crean la organización (si es nueva), el conjunto, el admin y la suscripción
   **pendientes**. El conjunto y el admin nacen inactivos. En `/suscribirse` el
   plan Organización permite elegir la cantidad de conjuntos (2 hasta el tope) y
   completa nombre y código de cada uno. La administración también agrega uno o
   varios conjuntos adicionales desde el formulario del **plan Organización** en
   `/suscripcion`; cada conjunto queda pendiente y su pago se sigue en
   `/suscripcion/estado/<token>` o desde la lista de conjuntos de la
   organización.
3. Con **Mercado Pago** se crea un `preapproval` mensual por cada conjunto en COP. El
   comprador autoriza el medio de pago en el checkout y vuelve a
   `/suscripcion/estado/<token>`. Si la compra incluye varios conjuntos, se inicia el
   pago del primero y los demás quedan pendientes para pagarlos desde la lista de la
   organización.
4. El webhook `subscription_authorized_payment` o `payment` aprobado activa la
   cuenta, extiende un mes y registra el pago. La referencia única
   `mp:<payment_id>` hace idempotentes ambos eventos y los reintentos.
5. Si Mercado Pago no está configurado, falla o el comprador elige pago manual,
   se registra una `solicitud_pago_manual` y se muestra el correo
   `soporte@vie-app.co` (configurable en `/plataforma`). Superadministración
   activa el pago desde `/plataforma`, lo que registra el pago manual y extiende
   el conjunto por un mes.

## Variables de entorno

| Variable | Uso | Defecto |
|---|---|---|
| `VIE_MERCADOPAGO_ACCESS_TOKEN_TEST` | Access Token de Mercado Pago Suscripciones para pruebas; se usa fuera de producción. | vacío |
| `VIE_MERCADOPAGO_WEBHOOK_SECRET_TEST` | Firma secreta de Webhooks para pruebas; valida `x-signature`. | vacío |
| `VIE_MERCADOPAGO_ACCESS_TOKEN_PROD` | Access Token de Mercado Pago Suscripciones para producción. | vacío |
| `VIE_MERCADOPAGO_WEBHOOK_SECRET_PROD` | Firma secreta de Webhooks para producción; valida `x-signature`. | vacío |
| `VIE_SUSCRIPCION_PRECIO_COP` | Precio inicial de la fila de configuración. | `50000` |
| `VIE_SUSCRIPCION_LIMITE_USUARIOS` | Límite inicial de cuentas por conjunto. | `10000` |
| `VIE_SUSCRIPCION_MAX_CONJUNTOS_ORGANIZACION` | Tope inicial de conjuntos por organización para el plan Organización (2 a 1000). | `10` |
| `VIE_SUSCRIPCION_DIAS_GRACIA` | Días de gracia iniciales. | `5` |
| `VIE_SOPORTE_EMAIL` | Correo visible de soporte en el fallback manual y condiciones. | `soporte@vie-app.co` |
| `VIE_RETENCION_VENCIDA_MESES` | Meses de conservación de datos operativos tras vencer o cancelarse la suscripción. | `6` |

La app elige el par `_TEST` o `_PROD` según `en_produccion(env)`
(`RAILWAY_ENVIRONMENT_NAME=production` o `VIE_ENV=production`); en local usa
`_TEST`. Las variables `VIE_MERCADOPAGO_PUBLIC_KEY_TEST` y
`VIE_MERCADOPAGO_PUBLIC_KEY_PROD` no las usa este flujo de redirección.

Los secretos viven solo en `.env` local (ignorado) o en las variables del
servicio web en Railway; nunca se guardan en la base, en el repositorio ni en
`.env.example`. El operador carga estas variables en **Variables** del servicio
web (ver [despliegue en Railway](../README.md#despliegue-gratuito)).

El precio, el límite, el tope de conjuntos por organización, los días de gracia,
el correo de soporte y el interruptor **Permitir pagos en línea con Mercado Pago**
se editan también en `/plataforma → Suscripciones`; esa fila es la fuente para
las suscripciones nuevas una vez creada. Al desactivar los pagos en línea se
ocultan los botones de checkout, las rutas de pago automático responden con el
aviso de pagos deshabilitados y la solicitud de pago manual sigue disponible.
El tope del plan Organización se valida al comprar conjuntos adicionales desde
`/suscripcion`; las altas directas de superadministración son administrativas.

## Configurar Mercado Pago

1. En **Tus integraciones → Webhooks → Configurar notificaciones**, usa la URL
   `https://<host>/webhooks/mercadopago`.
2. En pruebas, la URL debe ser un túnel HTTPS que apunte al servidor local; en
   producción, la URL pública de Railway con HTTPS (nunca un túnel).
3. Activa los eventos: **Planes y suscripciones** (entrega
   `subscription_preapproval` y `subscription_authorized_payment`) y **Pagos**
   (entrega `payment`). No se usa `subscription_preapproval_plan` porque la
   integración no crea planes: crea preapprovals sin plan asociado.
4. Guarda y copia la firma secreta al `.env` local como
   `VIE_MERCADOPAGO_WEBHOOK_SECRET_TEST` o al panel de variables de Railway
   como `VIE_MERCADOPAGO_WEBHOOK_SECRET_PROD`.
5. Carga el Access Token de la aplicación en
   `VIE_MERCADOPAGO_ACCESS_TOKEN_TEST` (local) o
   `VIE_MERCADOPAGO_ACCESS_TOKEN_PROD` (producción). En Suscripciones, las
   pruebas usan una cuenta vendedora de prueba y una compradora del mismo país;
   las credenciales de la aplicación de esa cuenta vendedora pueden verse como
   `APP_USR-...`. No uses en pruebas la cuenta real del negocio.
6. Para que el checkout regrese a la URL correcta, configura la URL pública del
   túnel en `/plataforma → Integraciones de mensajes → URL pública`. En Railway,
   si no hay URL guardada, la app usa `RAILWAY_PUBLIC_DOMAIN` como respaldo. El
   valor debe ser HTTPS y sin ruta.

El endpoint valida el manifiesto oficial `id:<data.id>;request-id:<id>;ts:<ts>;`
con HMAC-SHA256, tolera 15 minutos de desfase y rechaza con `401` una firma
inválida. Si falta la firma secreta responde `503`. Ante un evento válido,
consulta siempre el recurso en la API de Mercado Pago antes de activar, extender
o rechazar una suscripción; nunca confía en el cuerpo del webhook. Si el cobro
autorizado aún no aparece o está en `processed` sin un estado final del pago,
responde `502` para que Mercado Pago reintente la notificación; la página de
estado también concilia los cobros pendientes.

## Prueba local con Wi-Fi y túnel

El servidor local se prueba desde el celular siguiendo
[Demo desde el celular](../README.md#demo-desde-el-celular). Para el webhook hace
falta además un túnel HTTPS:

```powershell
# Servidor local con el .env cargado
.venv\Scripts\python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-proxy-headers

# En otra terminal: túnel rápido de Cloudflare (sin cuenta)
cloudflared tunnel --url http://127.0.0.1:8000
```

Cloudflare imprime una URL `https://<algo>.trycloudflare.com`. Esa es la base:

- URL de prueba del webhook: `https://<algo>.trycloudflare.com/webhooks/mercadopago`
- URL pública para `back_url`: `https://<algo>.trycloudflare.com` en
  `/plataforma → Integraciones` (en Railway, si no se guarda, la app usa
  `RAILWAY_PUBLIC_DOMAIN` como respaldo).

El túnel debe seguir abierto durante toda la prueba. El servidor local debe
levantarse de nuevo después de cambiar `.env`, porque las variables se leen al
arrancar. No uses el túnel como URL de producción.

Para verificar la firma sin depender del panel, el simulador de notificaciones de
Mercado Pago o una compra de prueba con tarjeta de prueba deben dejar `200` en
la terminal de uvicorn. El log debe mostrar el evento procesado y no incluir
tokens.

## Activar o descartar pagos manuales

En `/plataforma`, el panel **Suscripciones** lista:

- solicitudes manuales pendientes con su organización, conjunto, admin, monto y
  fecha;
- todas las suscripciones creadas desde la venta con su estado y vigencia.

**Activar un mes** registra un `PagoSuscripcion` con proveedor `manual`, extiende
el periodo desde el fin vigente o desde hoy, activa el conjunto y el admin si
estaban pendientes, y marca las solicitudes pendientes como atendidas.
**Descartar** solo cierra la solicitud, sin tocar el acceso.

## Comportamiento ante fallos

- Si `crear_preapproval` falla o no hay Access Token, la compra queda pendiente
  con solicitud manual; la página de estado muestra el correo de soporte.
- Un pago rechazado no extiende el periodo: si ya había un periodo, abre la
  gracia; si era el primer pago, la suscripción sigue pendiente.
- Un webhook duplicado o el mismo pago llegando por `payment` y por
  `subscription_authorized_payment` no extiende dos veces.
- Un monto o moneda distintos al precio de la suscripción no se aceptan.
- Suspender un conjunto desde plataforma sigue siendo una decisión separada: un
  pago no reactiva un conjunto desactivado por administración de plataforma.
- Un conjunto vencido conserva sus datos por 6 meses; al confirmarse el pago
  dentro de ese plazo se reactiva el acceso sin perder visitas, paquetes,
  cuentas ni historial.
