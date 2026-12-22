# QA de suscripciones y landing (#289)

Prueba local en Windows con servidor uvicorn en `http://127.0.0.1:8789` y base
SQLite aislada en `ignored/qa-289/qa.db` (ignorada por git). Variables usadas
solo en esta prueba: `VIE_ENFORCE_ADMIN_2FA=0`, `VIE_RATE_LIMIT=0`,
`VIE_COOKIE_SECURE=0`, `VIE_SECRET=qa-suscripciones-289`.

## Qué se probó

- Landing pública `/` en escritorio (1280 px) y móvil (390 px), con capturas
  reales de `/guarda`, `/guarda/paquetes`, `/residente` y `/admin` generadas
  contra la app local.
- Página de venta `/suscribirse` en escritorio y móvil.
- Alta manual real desde `/suscribirse`, solicitud registrada, activación desde
  `/api/plataforma/suscripciones/solicitudes/1/activar` con superadministración y
  entrada posterior de `admin_demo` en `/admin` y `/suscripcion`.
- Página pública de estado `/suscripcion/estado/<token>` en escritorio y móvil;
  sin sesión muestra solo estado, vigencia y referencia manual, y oculta
  organización, conjunto, cuenta y precio.
- Panel `/plataforma → Suscripciones` con configuración y solicitud manual.
- Condiciones del servicio `/condiciones`.
- Pruebas automatizadas de firma de webhook, idempotencia de pago, gracia,
  vencimiento, bloqueo de páginas y API, cancelación, activación manual, límite
  de cuentas, validación de origen, token y datos públicos, y fallback a pago manual.

## Plan Organización y correos de contacto

- `/suscribirse` muestra los dos planes: **VIE Conjunto** y **VIE Organización**
  (hasta 10 conjuntos por defecto, configurable en `/plataforma`). La nota de
  código abierto (MIT), autoalojamiento gratuito y financiamiento del desarrollo
  continuo sigue visible al ofrecer la suscripción.
- `/suscripcion` muestra el **Plan para organizaciones**, el conteo de conjuntos
  (`Conjuntos de tu organización: X de N`) y el formulario para comprar un conjunto
  adicional. Se probó por HTTP local con `vie.db`: el segundo conjunto quedó
  pendiente, creó su propia cuenta de administración con el mismo usuario y clave
  y respondió con la página pública de seguimiento; al superar el tope la compra
  se rechaza con `400`.
- El fallback manual muestra `admin@vie-app.co` y `soporte@vie-app.co` en venta,
  gestión, estado público y condiciones. Ambos correos y el tope de conjuntos se
  configuran en `/plataforma → Suscripciones` y por variables de entorno.
- La retención de datos tras el vencimiento se muestra como **6 meses** en la
  tarjeta del plan y en condiciones.
- Las capturas de landing, venta, condiciones y gestión del admin se regeneraron
  con la app local el 22/12/2026 para reflejar estos cambios.

- El webhook real en el túnel respondió `503` mientras
  `VIE_MERCADOPAGO_WEBHOOK_SECRET` está vacío; es el comportamiento esperado
  hasta cargar la firma secreta que genera el panel de Mercado Pago.

## Capturas

| Captura | Archivo |
|---|---|
| Landing escritorio | [landing-escritorio.png](landing-escritorio.png) |
| Landing móvil | [landing-movil.png](landing-movil.png) |
| Venta escritorio | [suscribirse-escritorio.png](suscribirse-escritorio.png) |
| Venta móvil | [suscribirse-movil.png](suscribirse-movil.png) |
| Estado de pago manual | [estado-manual-escritorio.png](estado-manual-escritorio.png) |
| Estado de pago manual móvil | [estado-manual-movil.png](estado-manual-movil.png) |
| Gestión del admin | [suscripcion-admin.png](suscripcion-admin.png) |
| Gestión del admin móvil | [suscripcion-admin-movil.png](suscripcion-admin-movil.png) |
| Panel de plataforma | [plataforma-suscripciones.png](plataforma-suscripciones.png) |
| Condiciones | [condiciones-escritorio.png](condiciones-escritorio.png) |

Los assets de la landing quedaron versionados en
`app/static/img/landing/` y se referencian con `estatico()` para invalidar la
caché al cambiar su contenido.

## Pendiente de la prueba real de Mercado Pago

La prueba de extremo a extremo contra Mercado Pago queda pendiente de que el
mantenedor cargue en `.env` local (o en el panel de Railway) las credenciales de prueba
`TEST-`, la firma secreta del webhook y registre la URL pública del túnel en el
panel. No se usaron credenciales de producción para generar cobros. El
procedimiento está en [`docs/suscripciones.md`](../../suscripciones.md).
