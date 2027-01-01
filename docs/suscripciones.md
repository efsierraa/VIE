# Suscripciones del servicio alojado

El código de VIE es MIT y se puede autoalojar gratis. La instancia oficial en
`vie-app.co` cobra una suscripción mensual **por conjunto** para sostener el
alojamiento, el mantenimiento y el desarrollo continuo. Este documento es la
guía técnica y operativa de esa suscripción.

## Modelo y reglas

- La unidad de cobro es el **conjunto residencial**. Cada conjunto tiene su propia
  fila en `suscripciones` y su propia cuenta de administración.
- Un conjunto de una misma organización se compra desde `/suscribirse` o
  `/suscripcion` hasta el tope vigente; el precio inicial es de
  **50.000 COP/mes** por conjunto. Una organización que necesita más conjuntos
  que el tope vigente (10 por defecto) se atiende por ventas en
  `mariana.vazquez@vie-app.co` y superadministración la suscribe con CSV desde
  `/plataforma` (ver **Suscripción por CSV desde plataforma**, más abajo).
- El **plan Organización** es para organizaciones con más de un conjunto. Desde
  `/suscribirse` se eligen entre 2 y el tope configurable
  `VIE_SUSCRIPCION_MAX_CONJUNTOS_ORGANIZACION` (10 por defecto, editable entre
  2 y 1000 en `/plataforma`) junto con un código de acceso de organización
  `org-...`: el alta crea **una sola cuenta `org_admin`** (un único acceso y
  un solo 2FA con selector rápido en la cabecera) en lugar de duplicar cuentas
  `admin` locales por edificio, mientras cada conjunto conserva su propia fila
  en `suscripciones`, su propio pago mensual y su propio código para
  residentes, guardas y administración local opcional. Cuando un `org_admin`
  agrega conjuntos adicionales desde `/suscripcion`, no se crean cuentas
  `admin` locales duplicadas (`Suscripcion.admin_id = None`): el nuevo conjunto
  aparece en su selector en cuanto se activa el pago. El tope de autoservicio
  no cambia: las organizaciones que necesitan más conjuntos que el tope vigente
  se atienden por ventas y CSV desde `/plataforma`.
- Cuando quien agrega conjuntos adicionales desde `/suscripcion` es una cuenta
  `admin` local de un solo conjunto (sin `org_admin`), no se auto-promueve a
  `org_admin` para evitar escalada lateral entre edificios: cada conjunto
  adicional nace con su propia cuenta `admin` local (mismo usuario, nombres,
  correo y clave, con código y 2FA propios) e inactivo hasta confirmar el pago.
- Cada conjunto admite hasta **10.000 cuentas totales** (activas e inactivas). El
  límite se aplica al alta individual, al CSV de usuarios y al alta de admin en
  plataforma, y se configura en `/plataforma`. Durante la prueba gratuita el cupo
  es de **25 cuentas totales**.
- Los conjuntos sin fila de suscripción son legados o creados por plataforma y
  quedan **exentos**. Los conjuntos vendidos desde la landing nacen pendientes y
  se activan con el pago aprobado, la activación manual o una prueba gratuita
  habilitada. Los conjuntos nuevos creados por el CSV de plataforma no son
  exentos: nacen con su fila de `Suscripcion` pendiente, como una suscripción
  pagada normal.
- **Estados guardados:** `pendiente`, `activa`, `cancelada`. El estado efectivo
  se deriva de las fechas: `pendiente`, `prueba`, `prueba_vencida`, `activa`,
  `cancelada_al_final`, `gracia`, `vencida` o `exenta`. La prueba gratuita usa
  los estados nuevos `prueba` y `prueba_vencida`.
- **Gracia:** 5 días por defecto desde el fin del periodo pagado. Durante la
  gracia se opera normal; al terminar, las páginas y la API operativas quedan
  bloqueadas (HTTP 402). Administración puede entrar solo a `/suscripcion` para
  pagar; los datos se conservan por 6 meses y se reactivan al confirmar el pago.
  Si al cumplirse esos 6 meses la suscripción sigue vencida o cancelada, la
  retención automática purga los datos operativos y PII del Conjunto (visitas,
  paquetes, piscina, cuentas, invitaciones, ediciones, fotos documentales y
  configuración del asistente) y conserva Organización, Conjunto, Suscripción,
  pagos, solicitudes manuales, feedback con adjuntos y uso/auditoría del
  asistente. Si el 100 % de los Conjuntos de una Organización ya fueron purgados
  (sin ningún Conjunto exento, activo, pendiente, en gracia ni en prueba sin
  purgar), la retención también purga las cuentas `org_admin` de esa
  Organización desvinculando sus registros retenidos. Corre al arrancar y a diario;
  `VIE_RETENCION_VENCIDA_MESES` ajusta el plazo (6 por defecto). La gracia y
  esta retención de 6 meses aplican a suscripciones pagadas, no a la prueba
  gratuita.
- **Cancelación:** se hace desde `/suscripcion` o Mercado Pago, aplica al final
  del periodo ya pagado y no genera reembolsos automáticos.
- **Precio:** las suscripciones existentes conservan el precio con el que se
  crearon; los cambios de `/plataforma` aplican a las nuevas.
- **Aviso de datos personales:** `/suscribirse` muestra el aviso compartido
  `_aviso_datos.html` al inicio de la tarjeta del formulario, antes del primer
  campo y sin casilla; enlaza a `/condiciones#datos`. El mismo parcial compacto
  se muestra al confirmar una prueba, en `/suscripcion/estado/<token>`, en la
  confirmación de compra `/suscripcion/confirmada` y en
  `/suscripcion` cuando `resumen.acceso` es verdadero, y nunca en estados sin
  acceso ni en la página pública con datos personales nuevos. El texto dice que
  la PII reversible se cifra en la base y que los controles se alinean con SOC 2,
  sin afirmar certificación ni cifrado de exportaciones; la decisión sobre una
  casilla de autorización registrada queda pendiente del responsable.
- **Aviso de ventas:** la interfaz avisa que una organización puede comprar más
  conjuntos que el tope vigente y que para ese caso debe escribir a ventas en
  `mariana.vazquez@vie-app.co`. El contacto es una constante de servidor con
  override opcional `VIE_VENTAS_EMAIL` (defecto
  `mariana.vazquez@vie-app.co`); no tiene columna ni campo editable en
  `/plataforma`. El aviso es un enlace `mailto:` y no depende de SMTP ni de
  Mercado Pago. Aparece en `/suscribirse` (plan Organización), `/suscripcion`
  (tarjeta Plan Organización y al alcanzar el tope), los errores de límite,
  `/condiciones`, la landing, la wiki y los READMEs. El tope se muestra con su
  valor vigente, no con un 10 fijo.

## Prueba gratuita de 30 días

La prueba gratuita está **apagada por defecto** (`VIE_PRUEBA_HABILITADA=0`). Se
activa en `/plataforma → Suscripciones`; la configuración inicial sale de
`VIE_PRUEBA_DIAS` (30), `VIE_PRUEBA_LIMITE_USUARIOS` (25),
`VIE_PRUEBA_DIAS_AVISO` (5) y `VIE_PRUEBA_HMAC_KEY`. Los tres primeros valores
se editan también en ese panel; la clave HMAC se lee del entorno y es
opcional (sin ella se usa la clave HMAC de PII).

```mermaid
stateDiagram-v2
  [*] --> solicitud: Alta pública con prueba habilitada, correo elegible y SMTP disponible
  solicitud --> prueba: Confirma el enlace antes de expirar
  solicitud --> [*]: Vence el enlace o falla el envío
  [*] --> pendiente: Alta pagada o correo que ya usó prueba
  pendiente --> activa: Pago aprobado o activación manual
  prueba --> activa: Pago aprobado o activación manual antes de la purga
  prueba --> prueba_vencida: Llega fin_en (sin gracia)
  prueba_vencida --> activa: Pago aprobado o activación manual antes de la purga
  prueba_vencida --> [*]: Barrido diario purga (hasta ~24 h después de fin_en)
```

### Alta y cupo

- La prueba aplica al **primer Conjunto** de un alta pública nueva. Con el
  interruptor activo y el correo elegible, el alta crea primero una solicitud
  pendiente durante `VIE_PRUEBA_VERIFICACION_HORAS` (24 por defecto) y envía por
  SMTP un enlace de confirmación. Al confirmarlo nacen la Organización, el
  primer Conjunto activo y su cuenta de administración; los Conjuntos
  adicionales del plan Organización quedan pendientes de pago e inactivos.
  Mientras no se confirme no existe Organización, Conjunto, cuenta ni consumo de
  elegibilidad.
- Un correo canónico solo puede iniciar una prueba. La canonicalización pasa a
  minúsculas, elimina la etiqueta `+` y, en Gmail/Googlemail, ignora los puntos
  y convierte `googlemail.com` en `gmail.com`. Si ese correo ya tiene una prueba
  registrada, el alta no inicia otra prueba y sigue disponible como alta pagada.
  Si existe una solicitud pendiente para el mismo correo, se regenera el enlace
  y se envía de nuevo sin crear otra solicitud ni consumir el cupo de intentos
  por IP.
- `suscripciones_prueba` guarda una fila por Conjunto en prueba con `fin_en`
  (fin exacto del acceso gratuito) y `verificada_en`, la hora en que se confirmó
  el correo. La `Suscripcion` del Conjunto sigue en `pendiente` hasta que haya
  un pago aprobado o una activación manual.
- `prueba_conjuntos_extra` enlaza cada Conjunto adicional creado en el mismo
  alta con su prueba principal. La purga usa este vínculo explícito y no borra
  Conjuntos pendientes añadidos después a la misma Organización.
- `prueba_elegibilidad` conserva un registro mínimo por prueba iniciada con
  hashes HMAC del correo canónico y señales de usuario u organización, sin
  correo, usuario ni organización en claro. El registro se conserva después de
  la purga para impedir una segunda prueba.
- Durante la prueba el Conjunto admite **25 cuentas totales** (activas e
  inactivas) y **no permite exportaciones de datos del Conjunto**.
- `solicitudes_prueba` guarda el alta pendiente con el correo y el hash del
  token cifrados, el hash de elegibilidad, los datos de la cuenta y los
  Conjuntos, el token cifrado y `expira_en`. Al confirmar se borra la solicitud;
  el barrido diario elimina las vencidas.

### Verificación de correo y avisos

- La verificación usa el SMTP configurado en `/plataforma → Integraciones` o
  importado una vez desde `VIE_SMTP_*`. Si SMTP no está configurado o falla el
  envío, el alta responde con un error visible y no deja solicitud, cuenta ni
  Organización. El alta pagada no cambia: sigue creando la cuenta pendiente de
  pago sin verificación previa. La verificación de la prueba gratuita sigue siendo
  solo SMTP y queda fuera del pase de visita por correo de #334; no se le agrega
  WhatsApp ni estado de reenvío en este cambio.
- El enlace de confirmación es de un solo uso, vence a las
  `VIE_PRUEBA_VERIFICACION_HORAS` (24 por defecto) y apunta a la URL pública
  HTTPS configurada. Si el enlace vence, la solicitud se borra, no se crea la
  cuenta y el alta puede repetirse; la elegibilidad no se consume hasta
  confirmar.
- El barrido diario envía dos recordatorios por SMTP a las pruebas activas:
  cuando faltan `prueba_dias_aviso` días (5 por defecto) y el último día. Cada
  hito se registra en `suscripciones_prueba` y se envía una sola vez; si SMTP
  falla, se reintenta en el siguiente barrido. Las pruebas ya convertidas o
  purgadas no reciben avisos.

### Estados efectivos

- `prueba`: el Conjunto tiene una prueba activa con `ahora < fin_en`; el acceso
  operativo es normal y el cupo es de 25 cuentas.
- `prueba_vencida`: se alcanzó `fin_en` y la purga aún no ha corrido; el acceso
  operativo queda bloqueado exactamente en `fin_en`, sin gracia, y la
  administración puede entrar a `/suscripcion` para completar un pago mientras
  el alta siga existiendo.
- Los estados pagados (`pendiente`, `activa`, `gracia`, `vencida`,
  `cancelada`, `cancelada_al_final`) y `exenta` conservan sus reglas. La prueba
  no crea una gracia ni usa la retención de 6 meses de las suscripciones
  pagadas.

### Pagos y conversión

- Durante la prueba la administración puede pagar con Mercado Pago o solicitar
  pago manual. Si el pago se aprueba o activa manualmente **antes de que corra
  la purga**, el Conjunto convierte a suscripción pagada y el mes pagado empieza
  en `max(hoy, fin_en)` cuando aún quedan días de prueba; no se pierden días
  gratis.
- Un pago rechazado no abre gracia durante la prueba. Una solicitud manual
  pendiente no detiene la baja si no hay pago aprobado antes de `fin_en`; la
  interfaz lo advierte en `/condiciones` y `/suscripcion`.
- Si al llegar el día 30 hay un `preapproval` pendiente, se cancela antes de
  borrar. Si no se puede cancelar, la purga se pospone al siguiente barrido.

### Vencimiento, purga y alcance

- Al llegar `fin_en`, el estado efectivo pasa a `prueba_vencida` y el acceso
  operativo se corta sin gracia. La purga corre en el barrido diario existente
  (al arrancar y cada 24 h) mediante `purgar_pruebas_vencidas(db, ahora)`,
  separada de la retención de 6 meses de suscripciones pagadas. Puede haber
  hasta ~24 h entre el corte y el borrado.
- Si no hubo pago aprobado ni activación manual, la purga borra los datos
  operativos y PII del Conjunto, las cuentas, la Organización, los Conjuntos del
  alta (incluidos los adicionales pendientes), la Suscripción y las solicitudes
  de pago, el Feedback con sus adjuntos y archivos en `VIE_FEEDBACK_DIR`. Solo
  queda el registro de elegibilidad con hashes HMAC; se liberan los nombres y
  códigos del alta.
- No se tocan los Conjuntos pagados, en gracia, exentos o legados. La retención
  de 6 meses de suscripciones pagadas vencidas o canceladas sigue siendo un
  camino separado.
- **Excepciones:** los respaldos externos (volumen/PITR de Railway y los
  `.sql.gz` fuera del repo) y los adjuntos ya publicados en issues de GitHub no
  se borran automáticamente. El alcance legal de esas copias y de los adjuntos
  publicados está pendiente de decisión del mantenedor; no se documenta como
  aprobado.
- **Avisos:** además de la verificación de correo y los dos recordatorios por
  SMTP, la app muestra el aviso y la tarjeta de días restantes en
  `/suscripcion`, el panel `/admin`, el estado público y el login con ayuda de
  soporte. La única salida de correo es SMTP y Railway bloquea SMTP en Free,
  Trial y Hobby; el plan de la instancia oficial no se verifica desde el repo.

## Rutas

| Ruta | Uso |
|---|---|
| `/` | Landing pública; con sesión redirige al inicio del rol. |
| `/suscribirse` | Venta pública: datos del conjunto, cuenta de administración y pago; muestra el aviso de datos personales con enlace a `/condiciones#datos`; con la prueba habilitada y un correo elegible crea una solicitud pendiente y envía el enlace de verificación. En el plan Organización muestra el tope vigente y el aviso de ventas con enlace `mailto:`. |
| `/suscribirse/verificar/<token>` | Enlace de un solo uso que confirma el correo, crea la Organización, el primer Conjunto y la administración en prueba, y muestra el código y el usuario para iniciar sesión. |
| `/suscribirse/verificar-correo` | Aviso tras el alta con la hora de vencimiento del enlace y los pasos siguientes. |
| `/suscripcion` | Gestión del admin: estado de prueba, días restantes, aviso de vencimiento, pagos, cancelar, reintentar, solicitar pago manual y comprar conjuntos adicionales del plan Organización; muestra el tope vigente y el aviso de ventas al alcanzarlo. |
| `POST /suscripcion/organizacion/conjuntos` | Compra uno o varios conjuntos adicionales para la organización actual, con pago por Mercado Pago o solicitud manual, hasta el tope configurado; durante la prueba los adicionales quedan pendientes e inactivos. |
| `/suscripcion/estado/<token>` | Seguimiento público del checkout; sin sesión muestra solo estado (incluida la prueba), vigencia, aviso de datos personales estático cuando hay acceso y referencia manual. El token no es una credencial de acceso. |
| `/suscripcion/estado/<token>/pago` | Retorno configurado en el `back_url` de Mercado Pago. Si la suscripción está pagada, es reciente y no tiene conversión registrada, responde `303` a `/suscripcion/confirmada` con la cookie firmada `vie_confirmacion`; si no, muestra el seguimiento público sin medición. |
| `/suscripcion/confirmada` | Confirmación pública de compra con GTM y consentimiento. Exige la cookie firmada `vie_confirmacion`, no muestra token ni datos de cuenta (aunque haya sesión), marca `conversion_google_en` en la primera vista y expone `data-compra-*` para la orden `gtag('event', 'conversion', ...)` de Google Ads. Detalle en [medicion-publica.md](medicion-publica.md). |
| `/condiciones` | Condiciones del servicio en español, inglés, portugués y francés; incluye `#datos` con la política de datos personales (cifrado reversible, HMAC, exportaciones y respaldos), advierte que la prueba no tiene gracia, que una solicitud manual pendiente no detiene la baja y muestra el aviso de ventas con enlace `mailto:`. |
| `/webhooks/mercadopago` | Webhook de Mercado Pago; valida `x-signature` y consulta el recurso real. |
| `/api/suscripcion/estado/<token>` | Estado mínimo sin datos personales para el sondeo de la página pública. |
| `/api/plataforma/suscripciones/...` | Configuración (incluido el interruptor y los parámetros de prueba) y activación manual para superadministración. |
| `GET /plataforma/suscripciones/plantilla.csv` | Plantilla CSV con cabecera `conjunto,codigo,pais,precio,email_pago`; solo superadministración. |
| `POST /api/plataforma/organizaciones/{id}/suscripciones/csv/preview` | Vista previa del CSV de una Organización existente sin escritura y con errores por fila. |
| `POST /api/plataforma/organizaciones/{id}/suscripciones/csv/importar` | Importación atómica del CSV (multipart `file` y `convertir_exentos`). |
| `GET /api/plataforma/organizaciones/{id}/suscripciones/enlaces` | Tabla completa `conjunto → enlace` de la Organización. |
| `GET /api/plataforma/organizaciones/{id}/suscripciones/enlaces.csv` | Descarga de la tabla completa `conjunto → enlace` en CSV. |

## Flujo de compra

1. La persona completa `/suscribirse` con organización, conjunto, código, país,
   nombres, apellidos, usuario, correo y clave. Antes del primer campo ve el
   aviso directo de datos personales con enlace a `/condiciones#datos`; el aviso
   no bloquea el envío ni añade una casilla.
2. Con la prueba gratuita activa y un correo canónico que no haya usado prueba,
   el alta guarda una `solicitud_prueba` cifrada y envía por SMTP el enlace de
   confirmación. Al abrirlo antes de que venza, nacen la Organización, el primer
   Conjunto y su administración activos. Se crea una fila en
   `suscripciones_prueba` con `fin_en` y `verificada_en`, la `Suscripcion` queda
   `pendiente` y `prueba_elegibilidad` registra los hashes HMAC. Los Conjuntos
   adicionales del plan Organización quedan pendientes de pago e inactivos.
3. Sin prueba (interruptor apagado o correo que ya usó una), se crean la
   organización, todos los conjuntos, el admin y la suscripción **pendientes**;
   el conjunto y el admin nacen inactivos. En `/suscribirse` el plan Organización
   permite elegir la cantidad de conjuntos (2 hasta el tope) y completa nombre y
   código de cada uno. La administración también agrega uno o varios conjuntos
   adicionales desde el formulario del **plan Organización** en `/suscripcion`;
   cada conjunto queda pendiente y su pago se sigue en
   `/suscripcion/estado/<token>` o desde la lista de conjuntos de la
   organización. Si la organización necesita más conjuntos que el tope vigente,
   el autoservicio no se usa: la persona escribe a ventas y superadministración
   importa el CSV.
4. Con **Mercado Pago** se crea un `preapproval` mensual por cada conjunto en COP. El
   comprador autoriza el medio de pago en el checkout y vuelve a
   `/suscripcion/estado/<token>/pago`. El `POST` a `/suscripcion/pagar` responde con un
   redirect al checkout; la CSP de `app/main.py` permite en `form-action` los
   dominios de Mercado Pago (`https://mercadopago.com.co`,
   `https://*.mercadopago.com.co`, `https://mercadopago.com` y
   `https://*.mercadopago.com`), porque Chrome y Safari aplican `form-action` al
   destino del redirect y no solo al `action` del formulario. Si la compra incluye
   varios conjuntos, se inicia el pago del primero y los demás quedan pendientes
   para pagarlos desde la lista de la organización. Si el Conjunto está en prueba y
   el pago se aprueba antes de la purga, convierte a suscripción pagada y el mes
   empieza en `max(hoy, fin_en)`.
5. El webhook `subscription_authorized_payment` o `payment` aprobado activa la
   cuenta, extiende un mes y registra el pago. La referencia única
   `mp:<payment_id>` hace idempotentes ambos eventos y los reintentos.
6. Si Mercado Pago no está configurado, falla o el comprador elige pago manual,
   se registra una `solicitud_pago_manual` y se muestra el correo
   `soporte@vie-app.co` (configurable en `/plataforma`). Superadministración
   activa el pago desde `/plataforma`, lo que registra el pago manual y extiende
   el conjunto por un mes. Durante una prueba activa, la activación convierte el
   Conjunto y el mes empieza en `max(hoy, fin_en)`; una solicitud pendiente no
   detiene la purga al llegar `fin_en`. La activación manual no se reporta como
   conversión de Google Ads porque no pasa por el retorno de Mercado Pago.
7. Si el comprador vuelve de Mercado Pago a `/suscripcion/estado/<token>/pago` y
   la suscripción ya está pagada, es reciente y no tiene conversión registrada,
   la app lo lleva una vez a `/suscripcion/confirmada` con una cookie firmada.
   Esa confirmación pública no muestra datos de cuenta ni token y reporta la
   compra a Google Ads según [docs/medicion-publica.md](medicion-publica.md);
   las demás visitas al estado siguen igual.

## Suscripción por CSV desde plataforma

El CSV de `/plataforma` suscribe una **Organización existente** con varios
conjuntos desde la administración de plataforma. Es la vía para organizaciones
que superan el tope de autoservicio del plan Organización (10 por defecto) o que
ventas decide atender de forma administrativa. No crea la Organización ni su
administración, no inicia prueba gratuita, no sube el tope público de
`/suscribirse` y `/suscripcion`, y no cambia la retención, la cancelación ni el
cobro con Mercado Pago.

La tarjeta **Suscripciones por CSV** está siempre visible en `/plataforma`,
después de **Pagos manuales** y antes de la configuración de **Suscripciones**,
con el ancla `#suscripciones-csv`.

### Pasos de superadministración

1. Entra a `/plataforma` con una cuenta `superadmin` y 2FA. En la tarjeta
   **Suscripciones por CSV**, elige una **Organización existente**.
2. Descarga la plantilla con `GET /plataforma/suscripciones/plantilla.csv`
   (solo superadministración). La cabecera exacta es
   `conjunto,codigo,pais,precio,email_pago`.
3. Completa una fila por Conjunto. El archivo debe ser UTF-8 (se tolera BOM),
   separado por comas, de hasta 1 MB y 1000 filas de datos.
4. Sube el archivo y usa la **Vista previa**. La vista previa no escribe en la
   base: muestra los errores por fila y qué Conjuntos se crearían, cuáles se
   reportarían como duplicados, cuáles exentos se omitirían y cuáles se
   convertirían.
5. Si necesitas convertir Conjuntos existentes exentos, marca **Convertir
   conjuntos exentos** (`convertir_exentos`). La interfaz advierte que esos
   Conjuntos pierden su acceso hasta que se pague o se active manualmente. Sin
   esa marca, los exentos se omiten.
6. Confirma la importación. Es atómica: si alguna fila tiene error no se crea ni
   se modifica nada. Reimportar el mismo CSV es idempotente; los existentes con
   suscripción se reportan como duplicados sin modificar datos ni rotar tokens.
7. La respuesta muestra la tabla completa `conjunto → enlace` para copiar o
   descargar. La tabla permanece disponible en el botón **Enlaces de cobro** de
   cada Organización (`GET .../enlaces` y `GET .../enlaces.csv`), sin el corte a
   100 de la lista de suscripciones.
8. Si los Conjuntos importados aún no tienen administración, invítala después
   con el flujo actual de `/plataforma`; el CSV no crea usuarios. Envía a cada
   responsable el enlace público de su Conjunto.

### Columnas de la plantilla

| Columna | Obligatoria | Regla |
|---|---|---|
| `conjunto` | sí | Nombre del Conjunto, de 2 a 120 caracteres; único en la Organización y dentro del CSV. |
| `codigo` | sí | Código de acceso del Conjunto según la regla de códigos de VIE; único global y dentro del CSV. |
| `pais` | no | País del Conjunto; si falta, `CO`. |
| `precio` | no | Precio mensual en COP, entero positivo; si falta, se usa el precio global vigente. |
| `email_pago` | no | Correo del pagador; si falta, se usa el correo de una administración de la Organización. Si la Organización no tiene ninguna administración con correo, la fila es un error. |

### Qué hace cada fila

| Fila | Resultado |
|---|---|
| Conjunto nuevo | Crea el Conjunto con `active=True` y una `Suscripcion` pendiente con el precio histórico (`precio_cop`), `payer_email` y su `checkout_token` propio. El acceso sigue bloqueado por el estado pendiente hasta el pago o la activación manual. |
| Conjunto existente con `Suscripcion` | Se reporta como duplicado: no se modifica el Conjunto ni la suscripción y no se rota el token. |
| Conjunto existente sin `Suscripcion` (exento) | Por defecto se omite. Con `convertir_exentos` se convierte a una `Suscripcion` pendiente y **pierde el acceso hasta pagar**. |
| Fila con error | Impide la importación completa; se muestra la fila y el motivo en la vista previa y en la respuesta. |

Los Conjuntos nuevos no pueden superar el tope duro de 1000 Conjuntos de la
Organización (`MAX_CONJUNTOS_ORG`). Un Conjunto nuevo creado por CSV nace con
su suscripción pendiente: no queda exento ni hereda la prueba gratuita.

```mermaid
stateDiagram-v2
  [*] --> fila: CSV en vista previa
  fila --> nuevo: Conjunto nuevo
  fila --> duplicado: Conjunto existente con Suscripcion
  fila --> omitido: Conjunto existente exento sin convertir_exentos
  fila --> convertido: Conjunto existente exento con convertir_exentos
  nuevo --> pendiente: Importación confirmada
  convertido --> pendiente: Importación confirmada (pierde acceso hasta pagar)
  pendiente --> activa: Pago aprobado o activación manual
```

### Endpoints

| Método y ruta | Uso |
|---|---|
| `GET /plataforma/suscripciones/plantilla.csv` | Descarga la plantilla CSV con la cabecera exacta; solo superadministración. |
| `POST /api/plataforma/organizaciones/{id}/suscripciones/csv/preview` | Vista previa sin escritura, con errores por fila y resultados por fila. |
| `POST /api/plataforma/organizaciones/{id}/suscripciones/csv/importar` | Importación atómica; multipart con `file` y `convertir_exentos`. |
| `GET /api/plataforma/organizaciones/{id}/suscripciones/enlaces` | Tabla completa `conjunto → enlace` de la Organización. |
| `GET /api/plataforma/organizaciones/{id}/suscripciones/enlaces.csv` | Descarga la misma tabla en CSV. |

### Enlaces de cobro y activación

Cada suscripción importada tiene un enlace público
`https://<host>/suscripcion/estado/<checkout_token>` por Conjunto, el mismo
mecanismo que las suscripciones creadas en `/suscribirse` o `/suscripcion`. La
página pública no muestra Organización, Conjunto ni datos personales sin sesión;
el token no es una credencial de acceso. El CSV de enlaces contiene el Conjunto y
su enlace; la tabla completa se sirve sin el corte a 100 de la lista de
suscripciones. El retorno de Mercado Pago usa `/suscripcion/estado/<token>/pago`
y la conversión de compra pública en `/suscripcion/confirmada` se describe en
[medicion-publica.md](medicion-publica.md).

El pago sigue el flujo existente:

- Con Mercado Pago configurado, el responsable abre el enlace de su Conjunto y
  autoriza el `preapproval` mensual en COP.
- Si Mercado Pago no está configurado o falla, o la persona elige pago manual,
  el enlace permite solicitar pago manual. Esto funciona aunque el Conjunto
  todavía no tenga administración.
- Superadministración activa el pago en `/plataforma → Pagos manuales`; la
  activación registra el pago manual, extiende un mes y activa el Conjunto y su
  administración si estaban pendientes. Una solicitud manual pendiente no
  detiene la purga de una prueba gratuita vencida.

### Seguridad, auditoría y reversión

- Solo `superadmin` puede descargar la plantilla, previsualizar, importar y
  consultar enlaces. Otros roles no tienen acceso a estas rutas.
- La importación multipart valida el encabezado `Origin`, respeta el límite de
  tasa y registra la operación en `EditLog`; no expone correos ni tokens
  completos en logs.
- La vista previa no modifica datos. La importación es atómica e idempotente:
  los duplicados se reportan sin rotar tokens.
- No hay migración de esquema: `email_ventas` no es una columna ni un campo de
  `/plataforma`, y se resuelve con la constante de servidor y el override
  `VIE_VENTAS_EMAIL`.
- La reversión es aditiva: quitar la tarjeta y los endpoints no afecta las
  suscripciones creadas. Limpiar un lote importado es una operación manual y
  destructiva que requiere aprobación previa del mantenedor.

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
| `VIE_SUSCRIPCION_DIAS_GRACIA` | Días de gracia iniciales de las suscripciones pagadas. | `5` |
| `VIE_SOPORTE_EMAIL` | Correo visible de soporte en el fallback manual y condiciones. | `soporte@vie-app.co` |
| `VIE_VENTAS_EMAIL` | Override opcional del correo visible de ventas para organizaciones que superan el tope de conjuntos; el aviso es un enlace `mailto:`. | `mariana.vazquez@vie-app.co` |
| `VIE_RETENCION_VENCIDA_MESES` | Meses de conservación de datos operativos tras vencer o cancelarse una suscripción pagada (no aplica a la prueba gratuita). | `6` |
| `VIE_PRUEBA_HABILITADA` | `1` enciende la prueba gratuita de 30 días al crear la configuración; después se edita con el interruptor de `/plataforma → Suscripciones`. | `0` |
| `VIE_PRUEBA_DIAS` | Duración inicial de la prueba gratuita en días. | `30` |
| `VIE_PRUEBA_LIMITE_USUARIOS` | Cupo inicial de cuentas totales por Conjunto en prueba. | `25` |
| `VIE_PRUEBA_DIAS_AVISO` | Días antes de `fin_en` para mostrar el aviso de vencimiento en la app y enviar el primer recordatorio por correo. | `5` |
| `VIE_PRUEBA_VERIFICACION_HORAS` | Horas de vigencia del enlace de confirmación del alta en prueba. | `24` |
| `VIE_PRUEBA_HMAC_KEY` | Clave HMAC opcional dedicada a los hashes de elegibilidad de la prueba. Con la variable, el backend deriva de ella la clave HMAC-SHA-256 con separación de dominio; si no se define, usa la clave HMAC de PII (`VIE_PII_KEY` o la derivada de `VIE_SECRET`). Cambiar o rotar esta clave (o la de PII cuando no hay clave dedicada) impide detectar el reuso de las pruebas ya registradas, porque no se guarda el correo en claro. | vacío |

La app elige el par `_TEST` o `_PROD` según `en_produccion(env)`
(`RAILWAY_ENVIRONMENT_NAME=production` o `VIE_ENV=production`); en local usa
`_TEST`. Las variables `VIE_MERCADOPAGO_PUBLIC_KEY_TEST` y
`VIE_MERCADOPAGO_PUBLIC_KEY_PROD` no las usa este flujo de redirección.

Los secretos viven solo en `.env` local (ignorado) o en las variables del
servicio web en Railway; nunca se guardan en la base, en el repositorio ni en
`.env.example`. El operador carga estas variables en **Variables** del servicio
web (ver [despliegue en Railway](../README.md#despliegue-gratuito)).

El precio, el límite general, el tope de conjuntos por organización, los días de
gracia, el correo de soporte, el interruptor **Permitir pagos en línea con
Mercado Pago** y la prueba gratuita (`prueba_habilitada`, `prueba_dias`,
`prueba_limite_usuarios` y `prueba_dias_aviso`) se editan también en
`/plataforma → Suscripciones`; esa fila es la fuente para las suscripciones
nuevas una vez creada. Al desactivar los pagos en línea se ocultan los botones
de checkout, las rutas de pago automático responden con el aviso de pagos
deshabilitados y la solicitud de pago manual sigue disponible.
El tope del plan Organización se valida al comprar conjuntos adicionales desde
`/suscripcion`; las altas directas de superadministración son administrativas.
El correo de ventas no se edita en `/plataforma`: es la constante de servidor
`mariana.vazquez@vie-app.co` con override `VIE_VENTAS_EMAIL`.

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

En `/plataforma`, la tarjeta **Pagos manuales** es anterior a **Configuración del
plan** y muestra:

- el contador de solicitudes pendientes y la tabla de solicitudes con
  organización, conjunto y código, administración, precio de la suscripción,
  fecha y nota;
- el historial de pagos manuales recientes con monto, fecha, quién los registró,
  vigencia y detalle humano;
- las solicitudes atendidas y descartadas recientes, con estado, fecha, quién
  las atendió y nota.

La tabla de solicitudes pendientes y sus acciones viven solo en esta tarjeta. La
lista de **Suscripciones** conserva el estado y la vigencia de cada conjunto, y
enlaza a **Pagos manuales** cuando hay una solicitud pendiente.

**Activar un mes** abre un diálogo con el contexto de la solicitud, un campo de
referencia opcional y el monto recibido en COP. El monto se precarga con el
precio de esa suscripción, que puede ser distinto del precio global actual
porque las suscripciones conservan su precio histórico. Si el monto escrito
difiere, el diálogo lo advierte y el servidor lo registra en el detalle del pago;
la referencia admite hasta 500 caracteres y, si queda vacía, se usa el número de
la solicitud.

Al confirmar, la API registra un `PagoSuscripcion` con proveedor `manual`,
extiende un mes desde el fin vigente o desde hoy (en una prueba, desde
`max(hoy, fin_en)`), activa el conjunto y el admin si estaban pendientes,
convierte la prueba si seguía activa y marca como atendida la solicitud
seleccionada. La UI recarga la tarjeta y muestra la nueva vigencia. **Descartar**
abre su propio diálogo y solo cierra la solicitud seleccionada, sin tocar el
acceso ni los pagos.

La API recorta los espacios al inicio y al final de la referencia. Si la
referencia recortada supera 500 caracteres, responde `400` con
`suscripcion.error.referencia_larga`, no registra el pago y deja pendiente la
solicitud intentada.

Una referencia se usa una vez por pago y por suscripción. `activar_manual`
mantiene la idempotencia para llamadas directas: si la referencia ya existe,
devuelve el pago existente sin extender otro mes. La API HTTP, en cambio,
responde `400` con `suscripcion.error.referencia_duplicada`, no extiende el
periodo y deja pendiente la solicitud intentada. Una solicitud manual pendiente
no impide la purga de una prueba vencida.

## Comportamiento ante fallos

- Si `crear_preapproval` falla o no hay Access Token, la compra queda pendiente
  con solicitud manual; la página de estado muestra el correo de soporte.
- Un pago rechazado no extiende el periodo: si ya había un periodo pagado,
  abre la gracia; si era el primer pago o el Conjunto está en prueba, no abre
  gracia y la suscripción sigue pendiente o en prueba.
- Si al llegar `fin_en` hay un `preapproval` pendiente de una prueba, se intenta
  cancelar antes de borrar; si la cancelación falla, la purga se pospone al
  siguiente barrido.
- Un webhook duplicado o el mismo pago llegando por `payment` y por
  `subscription_authorized_payment` no extiende dos veces.
- Un monto o moneda distintos al precio de la suscripción no se aceptan.
- Suspender un conjunto desde plataforma sigue siendo una decisión separada: un
  pago no reactiva un conjunto desactivado por administración de plataforma.
- Un conjunto pagado vencido conserva sus datos por 6 meses; al confirmarse el
  pago dentro de ese plazo se reactiva el acceso sin perder visitas, paquetes,
  cuentas ni historial. Un Conjunto en prueba no recibe ese plazo: al llegar
  `fin_en` se corta el acceso y el siguiente barrido diario lo purga si no hubo
  pago aprobado.

## Soporte y operación de la prueba

### Verificar estado

- En la app, `/suscripcion` (administración) y `/suscripcion/estado/<token>`
  (público) muestran el estado y la vigencia; `/plataforma → Suscripciones`
  muestra el estado de cada suscripción.
- Para diagnóstico interno, `estado_efectivo` devuelve `prueba` mientras
  `ahora < fin_en` y `prueba_vencida` desde `fin_en`; `suscripciones_prueba.fin_en`
  es la fecha de corte. No confundir con `vencida` de una suscripción pagada:
  `prueba_vencida` no tiene gracia ni retención de 6 meses.
- Si el estado es `prueba_vencida`, el borrado ocurre en el siguiente barrido
  diario. Revisa pagos aprobados y solicitudes manuales antes de responder: si
  hubo pago o activación manual antes de la purga, el Conjunto convierte.

### Cuenta borrada

- Responde que la prueba terminó en `fin_en` sin pago aprobado antes de la purga
  y que el barrido eliminó los datos operativos, las cuentas, el Conjunto y la
  Organización del alta, los reportes con adjuntos locales y las solicitudes;
  solo queda el registro de elegibilidad con hashes.
- No prometas recuperación desde respaldos. Los respaldos externos y los
  adjuntos ya publicados en GitHub no se borran automáticamente; cualquier
  restauración exige aprobación previa del mantenedor.
- Para continuar, la persona puede iniciar un alta pagada. El mismo correo
  canónico puede pagar, pero no iniciar una segunda prueba.

### Elegibilidad

- Para confirmar si un correo ya usó una prueba, verifica solo la existencia
  (sí/no) de la fila de `prueba_elegibilidad` para su correo canónico. No pegues
  hashes HMAC, claves ni el correo completo en respuestas, capturas o tickets.
- La canonicalización es: minúsculas, sin etiqueta `+`, sin puntos en
  Gmail/Googlemail y `googlemail.com` se normaliza a `gmail.com`.

### Activar, desactivar y reversión

- Activa o desactiva la prueba con el interruptor de
  `/plataforma → Suscripciones` (`prueba_habilitada`) o cambia
  `VIE_PRUEBA_HABILITADA` antes de la primera creación de la configuración.
- Apagar el interruptor impide pruebas nuevas; las pruebas ya activas siguen su
  ciclo hasta `fin_en`. No borra tablas ni datos.
- Reversión segura: poner `prueba_habilitada=0` (o `VIE_PRUEBA_HABILITADA=0` y
  redesplegar si la configuración aún no existe). El esquema es aditivo
  (`suscripciones_prueba`, `prueba_conjuntos_extra`, `prueba_elegibilidad`); no
  se eliminan tablas ni columnas al revertir.

## Plan de pruebas/QA

Casos mínimos que deben cubrir las pruebas del cambio (en
`tests/test_suscripciones.py`, `tests/test_retencion_suscripciones.py` o en los
archivos nuevos del PR) y la QA visual. La verificación y los recordatorios por
correo se cubren en `tests/test_prueba_gratuita.py` y en la prueba local con un
SMTP de captura:

| Área | Caso |
|---|---|
| Alta con prueba | Interruptor apagado no activa prueba; con SMTP disponible, el alta crea una solicitud sin Organización ni Conjunto y el enlace confirmado activa solo el primer Conjunto y su admin; adicionales quedan pendientes e inactivos. Sin SMTP o con fallo de envío no deja solicitud ni tenant. |
| Verificación y recordatorios | Enlace de un solo uso, vencimiento, reenvío de solicitud pendiente, limpieza de vencidas, recordatorio a los días de aviso y el último día, y envío una sola vez por hito. |
| Elegibilidad | Canonicalización de mayúsculas, `+etiqueta` y puntos de Gmail; un segundo alta con el mismo correo canónico no inicia prueba; el alta pagada sigue disponible. |
| Cupo y exportación | El Conjunto en prueba admite hasta 25 cuentas totales y rechaza exportaciones de datos. |
| Conversión | Pago aprobado o activación manual antes de la purga convierte y el mes pagado empieza en `max(hoy, fin_en)`; pago rechazado no abre gracia; solicitud pendiente no frena la purga. |
| Vencimiento y purga | Corte exacto en `fin_en`; barrido `purgar_pruebas_vencidas` idempotente, cancela todos los preapprovals pendientes del alta (incluidos los extras) y pospone si alguno falla; borra datos, cuentas, Organización/Conjuntos, solicitudes, Feedback y adjuntos en `VIE_FEEDBACK_DIR`; conserva solo hashes de elegibilidad. |
| No regresión | No toca Conjuntos pagados, en gracia, exentos o legados; la retención de 6 meses y la gracia de suscripciones pagadas siguen igual. |
| Persistencia | Migración aditiva en SQLite y PostgreSQL; reinicio y ejecución repetida del barrido no duplican ni borran de más. |
| Interfaces | i18n en español, inglés, portugués y francés; verificación de correo, recordatorios por SMTP, avisos en `/suscripcion`, `/admin` y estado público; advertencias en `/condiciones`. |
| CSV de plataforma | Plantilla exacta, UTF-8 con BOM tolerado, coma, límites de 1 MB y 1000 filas; vista previa sin escritura y errores por fila; importación atómica e idempotente; duplicados reportados sin rotar tokens; exentos omitidos salvo `convertir_exentos`; tope duro de 1000 Conjuntos; conjunto nuevo `active=True` con suscripción pendiente, precio histórico, `payer_email` y enlace; solo superadmin, validación de `Origin`, límite de tasa y auditoría en `EditLog` sin correos ni tokens completos. |
| Aviso de ventas | Muestra el tope vigente y un enlace `mailto:` en `/suscribirse`, `/suscripcion`, errores de límite, `/condiciones`, landing, wiki y READMEs en los cuatro idiomas; `VIE_VENTAS_EMAIL` cambia el contacto sin depender de SMTP ni de Mercado Pago. |

La QA visual, las 36 capturas de escritorio y móvil y sus medidas se registran
en [`docs/qa/prueba-gratuita/README.md`](qa/prueba-gratuita/README.md). Las
capturas y medidas de la suscripción por CSV y del aviso de ventas de #346 están
en [`docs/qa/suscripciones-csv-346/README.md`](qa/suscripciones-csv-346/README.md).
