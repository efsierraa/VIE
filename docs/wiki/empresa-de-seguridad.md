**Idioma / Language:** Español | [English](empresa-de-seguridad-en) | [Português](empresa-de-seguridad-pt) | [Français](empresa-de-seguridad-fr)

# Empresa de seguridad y plataforma

**Ejemplos de la app:** cada funcionalidad descrita incluye capturas reales de la app en este idioma; el asistente de soporte puede devolverlas en sus respuestas.

Una instalación de VIE puede servir a varias organizaciones. La **organización** es quien opera la app: una empresa de seguridad, una inmobiliaria o la administración de un conjunto. Cada organización tiene uno o varios **conjuntos**, y cada conjunto es la frontera de datos.

```mermaid
flowchart TD
  P[Superadministración de plataforma] --> O[Organización]
  O --> C1[Conjunto A]
  O --> C2[Conjunto B]
  C1 --> U1[Cuentas: admin, guarda, residente, piscina]
  C1 --> D1[Visitas, paquetes, piscina e historial]
  C2 --> U2[Cuentas propias]
  C2 --> D2[Datos propios]
```

«Empresa de seguridad» no es un rol de la app ni una entidad en el modelo: es un tipo de organización. Las cuentas de guarda pertenecen al conjunto, no a la empresa.

![Panel /plataforma del superadministrador con organizaciones, conjuntos y buscador.](plataforma-es.webp)

*Ejemplo de la app: Panel /plataforma del superadministrador con organizaciones, conjuntos y buscador.*

## Qué hace la empresa de seguridad

- Opera la portería de los conjuntos que tiene a cargo y crea sus organizaciones y conjuntos desde la plataforma.
- Crea el primer administrador de cada conjunto por invitación y decide la configuración de mensajes de la plataforma.
- La administración y el consejo de cada conjunto supervisan sus propios datos; la empresa no ve ni modifica datos operativos desde la plataforma.

![Panel /plataforma del superadministrador con organizaciones, conjuntos y buscador.](plataforma-es.webp)

*Ejemplo de la app: Panel /plataforma del superadministrador con organizaciones, conjuntos y buscador.*

![Organización en /plataforma con marca, conjuntos, administradores e invitaciones.](plataforma-organizacion-es.webp)

*Ejemplo de la app: Organización en /plataforma con marca, conjuntos, administradores e invitaciones.*

## Plataforma

La **superadministración de plataforma** entra por `/login` con el código reservado `plataforma` y su usuario. El 2FA también es obligatorio. Desde `/plataforma`:

- Consulta el directorio paginado de organizaciones al inicio de `/plataforma` (25 por página, con `Página X de Y` y salto directo), con búsqueda por nombre de organización, nombre o código de conjunto, país o **usuario exacto** de administrador, filtro «Solo con pendientes», ordenación y accesos rápidos a los paneles globales. Los paneles de **Suscripciones**, **Pagos manuales** (solicitudes pendientes e historiales) y **Modo developer** también tienen paginación en el servidor y búsqueda donde aplica. Para seleccionar una organización o conjunto en suscripciones CSV o exportación del asistente usa un selector con búsqueda remota acotada que avisa cuando existen más coincidencias.
- Al abrir una organización (`/plataforma/organizaciones/{id}`), la renombra, gestiona su marca base, crea conjuntos nuevos directamente en esa organización, consulta sus enlaces de pago y administra sus conjuntos, sus administradores por conjunto y sus **administradores de organización (`org_admin`)** (con código propio `org-<slug>-<id>`, alta por invitación, reenvío y activación/desactivación). Los conjuntos tienen su propia búsqueda, paginación y formularios plegables para **Editar conjunto** y **Crear administrador**. El primer administrador de cada conjunto y cada `org_admin` requieren al menos un contacto (correo o celular móvil con WhatsApp); la cuenta nace pendiente y la app intenta enviar la invitación automáticamente y muestra el enlace manual una sola vez.
- Revisa **Salud de escala** en la tarjeta plegable de `/plataforma#salud-escala`, que muestra el backend del limitador de intentos (Redis o memoria local) y el porcentaje de uso de las secuencias `INT4` en PostgreSQL para anticipar migraciones a `BIGINT`. Detalle en [`docs/org-admin.md`](https://github.com/mapacho314/VIE/blob/main/docs/org-admin.md) y [`docs/runbook-bigint.md`](https://github.com/mapacho314/VIE/blob/main/docs/runbook-bigint.md).
- Elige el país del conjunto al crearlo o editarlo. La lista inicial habilita Colombia (`CO`), México (`MX`), Estados Unidos (`US`), Canadá (`CA`) y Brasil (`BR`); cambiar el país no modifica visitas, paquetes, cuentas, documentos ni historial ya guardados. Detalle en [`docs/paises.md`](https://github.com/mapacho314/VIE/blob/main/docs/paises.md).
- Configura **Integraciones de mensajes**: URL pública HTTPS, correo SMTP y WhatsApp/Twilio. Las credenciales se guardan cifradas con `VIE_CREDENTIALS_KEY` y nunca se devuelven completas; puede probar cada conexión.
- Activa los interruptores maestros de correo y WhatsApp para toda la plataforma.
- Configura el asistente en la tarjeta **Configuración del asistente**: lo enciende o apaga para toda la plataforma, guarda o elimina la clave API del proveedor (se guarda cifrada con `VIE_CREDENTIALS_KEY` y nunca se muestra; si falta una clave guardada se usa `VIE_AGENTE_API_KEY`) y fija su límite diario global de solicitudes (`0` o vacío = sin límite). El panel muestra si hay clave configurada y cuántas solicitudes van en el día UTC. Ver [Asistente de soporte](asistente-de-soporte).
- Consulta **Estadísticas web y usuarios** en la tarjeta del mismo nombre (`/plataforma#estadisticas-web`): elige una ventana móvil en UTC (últimas 24 horas, últimos 7 días, últimos 30 días o últimos 12 meses) y ve visitas de página públicas por ciudad, con el top 10 + «Otras ciudades» + «Sin ciudad» separado. Solo cuenta páginas públicas anónimas, sin guardar IP, rutas con token ni datos personales; la ciudad se estima con la base local `VIE_GEOIP_DB` o cabeceras confiables de borde. La tarjeta muestra además un bloque **Estado actual (UTC)** con suscripciones activas, en gracia, vencidas, canceladas, pendientes y exentas; pruebas activas, por vencer y vencidas; y usuarios registrados, habilitados e inactivos, sin nombres ni identificadores; esas métricas de usuarios no se publican en la landing. Los ocho bloques de suscripciones y pruebas con suscripción registrada abren la tabla de suscripciones filtrada por ese estado efectivo (`?suscripcion_estado=...#suscripciones-config`), con el total real y el filtro activo; «Exentas» y los conteos de usuarios son informativos. En el tráfico web, visitas de página lleva a la evolución y ciudades distintas y con ubicación a la tabla de ciudades; promedio, pico y variación son informativos. En la misma tarjeta activa o desactiva (apagado por defecto) un bloque público en la landing que solo muestra visitas de página de los últimos 30 días (UTC) y cantidad de ciudades distintas, sin nombres de ciudades. Detalle técnico en [`docs/estadisticas-web.md`](https://github.com/mapacho314/VIE/blob/main/docs/estadisticas-web.md).
- Habilita **Modo developer** solo en cuentas concretas: activa o revoca el permiso en las filas de administración o buscando usuario y código de conjunto (sin mostrar contactos) y revisa las cuentas habilitadas. La cuenta habilitada ve `/developer`, donde elige la cámara con **Configuración de cámara** (misma preferencia del navegador que `/guarda`, con respaldo automático), captura video, logs y etiqueta del restaurador experimental con IA —`/developer` fuerza el restaurador experimental solo en memoria, sin modificar la preferencia compartida `vie_restauracion_ia` del navegador— y, con su autorización, guarda el video y su JSON en el equipo local y envía la captura a `soporte@vie-app.co`; los metadatos de la captura guardan la referencia y las especificaciones de la cámara usada, el servidor no conserva el video y la captura queda pendiente de confirmación sin modificar el dataset curado. La etiqueta de la guía se puede llenar con el lector USB o Bluetooth de códigos de barras en modo teclado y corregir antes de confirmar; el campo sigue editable y la confirmación no se marca sola. La lista de capturas muestra si la ingesta se marcó manualmente en la base de datos; esa marca no guarda el video en la base ni confirma la etiqueta. En Chrome y Edge, el selector de carpeta no permite elegir directamente Descargas, Documentos o Escritorio completos (avisa que contienen archivos del sistema): crea y elige una subcarpeta como Descargas/VIE. Detalle técnico en [`docs/modo-developer.md`](https://github.com/mapacho314/VIE/blob/main/docs/modo-developer.md).
- No ve visitas, paquetes, residentes ni piscina de los conjuntos.

El primer superadministrador se crea por consola con `seed_platform.py`. Si pierde el teléfono y los códigos de respaldo, la recuperación también es por consola (`seed_platform.py --reset-2fa`). Los pasos de despliegue están en el [README](https://github.com/mapacho314/VIE#readme).

![Organización en /plataforma con marca, conjuntos, administradores e invitaciones.](plataforma-organizacion-es.webp)

*Ejemplo de la app: Organización en /plataforma con marca, conjuntos, administradores e invitaciones.*

![Configuración de integraciones de plataforma: URL pública, correo SMTP y WhatsApp/Twilio.](plataforma-integraciones-es.webp)

*Ejemplo de la app: Configuración de integraciones de plataforma: URL pública, correo SMTP y WhatsApp/Twilio.*

![Configuración global del asistente: activo, clave API cifrada y límite diario.](plataforma-asistente-config-es.webp)

*Ejemplo de la app: Configuración global del asistente: activo, clave API cifrada y límite diario.*

![Uso y costos globales del asistente con gasto, restante, proyección, serie y presupuesto.](plataforma-asistente-uso-es.webp)

*Ejemplo de la app: Uso y costos globales del asistente con gasto, restante, proyección, serie y presupuesto.*

![Estadísticas web y de usuarios en /plataforma con estado actual y ventana de medición.](plataforma-estadisticas-es.webp)

*Ejemplo de la app: Estadísticas web y de usuarios en /plataforma con estado actual y ventana de medición.*

![Tráfico web por periodo con visitas de página, ciudades de origen y gráfica de evolución.](plataforma-trafico-es.webp)

*Ejemplo de la app: Tráfico web por periodo con visitas de página, ciudades de origen y gráfica de evolución.*

![Modo developer en /plataforma para habilitar cuentas y revisar quién tiene el permiso.](plataforma-developer-es.webp)

*Ejemplo de la app: Modo developer en /plataforma para habilitar cuentas y revisar quién tiene el permiso.*

![Pantalla /developer con captura de cámara, etiqueta de la guía, video y envío de la captura a soporte.](developer-es.webp)

*Ejemplo de la app: Pantalla /developer con captura de cámara, etiqueta de la guía, video y envío de la captura a soporte.*

## Marca de la organización

En `/plataforma`, cada organización tiene una tarjeta **Marca de la organización** donde la superadministración define su tema de color y logo base, con **Vista previa** antes de guardar. Esa marca aplica a todos los Conjuntos de la Organización —pasados, presentes y futuros— mientras el Conjunto no tenga personalización propia; el `admin` del Conjunto solo edita el override de su Conjunto en `/admin` y puede volver a heredar. Los cambios de Organización quedan en una auditoría propia y los del Conjunto en el control de ediciones. El logo se valida y convierte a PNG en el servidor; se aceptan PNG, JPG o WebP estáticos de hasta 2 MB y 4 MP (máximo 512 px y 256 KB de salida), sin SVG, HTML ni animaciones. `/login` sigue con la marca VIE; `/reclamo/<token>` usa la marca del Conjunto.

![Organización en /plataforma con marca, conjuntos, administradores e invitaciones.](plataforma-organizacion-es.webp)

*Ejemplo de la app: Organización en /plataforma con marca, conjuntos, administradores e invitaciones.*

## Aislamiento y login

- **Login:** código del conjunto + usuario. El nombre de usuario es único por conjunto; el mismo usuario puede existir en dos conjuntos. El navegador recuerda el código después de escribirlo una vez.
- **Aislamiento:** visitas, paquetes, piscina, cuentas e historial se filtran por conjunto. Un usuario de otro conjunto recibe 404 o 400, nunca datos ajenos.
- **Conjunto inactivo:** bloquea el login y las sesiones abiertas de sus usuarios; los datos quedan intactos.
- **Datos heredados:** al arrancar se migran a «Organización principal / Conjunto principal» con código `principal`. Los códigos de conjunto son únicos sin distinguir mayúsculas.

![Inicio de sesión con código del conjunto, usuario, clave y selector de idioma en la cabecera.](login-es.webp)

*Ejemplo de la app: Inicio de sesión con código del conjunto, usuario, clave y selector de idioma en la cabecera.*

![Segundo factor: la app pide el código de 6 dígitos de la app TOTP.](login-2fa-es.webp)

*Ejemplo de la app: Segundo factor: la app pide el código de 6 dígitos de la app TOTP.*

![Primer acceso de administración: QR y secreto para activar el segundo factor en una app TOTP.](login-2fa-setup-es.webp)

*Ejemplo de la app: Primer acceso de administración: QR y secreto para activar el segundo factor en una app TOTP.*

![Códigos de respaldo de un solo uso que se muestran una sola vez al activar el segundo factor.](login-2fa-respaldo-es.webp)

*Ejemplo de la app: Códigos de respaldo de un solo uso que se muestran una sola vez al activar el segundo factor.*

## Mensajes e invitaciones

Cada administrador de conjunto decide en `/admin` si su conjunto usa correo y WhatsApp. La plataforma configura las credenciales y los maestros:

- Las **invitaciones** intentan primero correo y, si falta o falla, WhatsApp. Nunca envían ambos si el primero tuvo éxito. Si no hay URL pública HTTPS válida, no se envían enlaces automáticos y queda el enlace manual.
- Los **avisos de paquetes** se envían cuando el paquete queda `en_porteria`, con recordatorios para residentes y una ventana de tres días entre avisos reales: a residentes con cuenta por los contactos de su cuenta (correo y, si Twilio WhatsApp está activo y hay celular, WhatsApp) y a destinatarios no registrados por el correo opcional indicado al registrar y, si WhatsApp está activo, por el celular del paquete. El aviso incluye el código de reclamo y las instrucciones; el residente recibe siempre su QR firmado (y el Code128 del código corto si el conjunto usa código de barras). WhatsApp es el canal principal; si ambos canales están encendidos y hay contacto, se intentan los dos.
- Si el canal está apagado por conjunto o maestro, el aviso no se envía ni se registra; encendido sin credenciales o plantilla queda en modo **seco** en `notification_logs` sin abrir red. Un error de SMTP o Twilio queda aislado y no revierte el paquete.
- En producción WhatsApp exige plantillas aprobadas por Meta y un remitente aprobado. El sandbox gratuito solo entrega a números unidos al sandbox.
- Los interruptores por conjunto nacen así: correo encendido (si hay SMTP y maestro) y WhatsApp apagado.

La guía operativa de URL pública, SMTP, Twilio, plantillas, costos y diagnóstico está solo en el repositorio: [`docs/integraciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/integraciones.md) y [`docs/whatsapp-twilio.md`](https://github.com/mapacho314/VIE/blob/main/docs/whatsapp-twilio.md).

![Configuración de integraciones de plataforma: URL pública, correo SMTP y WhatsApp/Twilio.](plataforma-integraciones-es.webp)

*Ejemplo de la app: Configuración de integraciones de plataforma: URL pública, correo SMTP y WhatsApp/Twilio.*

![Página de invitación donde la persona invitada define su clave antes de su primer ingreso.](invitacion-es.webp)

*Ejemplo de la app: Página de invitación donde la persona invitada define su clave antes de su primer ingreso.*

## Suscripciones y landing

La portada pública está en `/` y enlaza al login actual (`/login`) y a la venta (`/suscribirse`). Explica que el código de VIE es libre (MIT), que se puede copiar, forkear, adaptar y autoalojar gratis, y que la suscripción del servicio alojado financia el mantenimiento y el desarrollo continuo. `/suscripcion` es la gestión del administrador del conjunto y `/condiciones` publica las condiciones del servicio. En `/suscribirse`, antes de llenar el formulario, se muestra un aviso directo de datos personales con enlace a `/condiciones#datos`; el mismo aviso aparece al confirmar una prueba y al aprobar o gestionar una suscripción con acceso.

Las páginas públicas anónimas `/`, `/suscribirse`, `/acerca` y `/condiciones`, y la confirmación de compra `/suscripcion/confirmada`, cargan Google Tag Manager (`GTM-M8SMKDRH`) para medir visitas y campañas de Google Ads. La confirmación no muestra datos de cuenta ni token y solo responde con la cookie firmada del retorno de pago. El contenedor carga en modo restringido y no activa cookies de medición ni analítica hasta que la persona acepta el aviso; puede rechazar o cambiar la decisión en «Preferencias de medición» del pie. No se envían datos de residentes, visitantes, cuentas, formularios ni tokens; en la confirmación de compra, y solo con la medición aceptada, se envía la conversión de compra con el valor pagado, la moneda y el número interno de la suscripción. Google recibe la IP, el navegador, la URL y datos técnicos. La app autenticada y las páginas con token no cargan la etiqueta. El detalle está en `/condiciones#medicion`.

Cada **conjunto** tiene su propia suscripción mensual y su propio código para residentes y guardas. El **plan Organización** permite contratar de 2 hasta el tope configurable (10 por defecto) desde `/suscribirse` —creando una sola cuenta multi-conjunto `org_admin` con código `org-...`, un solo 2FA y selector rápido— o comprar conjuntos adicionales desde `/suscripcion`; si necesita más conjuntos, escribe a ventas en `mariana.vazquez@vie-app.co` y la superadministración la suscribe desde `/plataforma` con un CSV. El precio inicial es de 50.000 COP/mes por conjunto y cada conjunto admite hasta 10.000 cuentas. Los conjuntos pagados vencidos conservan sus datos por 6 meses y luego se purgan automáticamente si no se renuevan (y las cuentas `org_admin` se purgan cuando el 100 % de los conjuntos de la organización ya fueron purgados); los existentes sin suscripción registrada y los creados directamente por plataforma quedan exentos. Los conjuntos nuevos del CSV de plataforma no son exentos: nacen con una suscripción pendiente.

La **prueba gratuita de 30 días** está apagada por defecto y se activa en `/plataforma → Suscripciones`. Con la prueba activa y SMTP configurado, un alta pública nueva con un correo canónico que no haya usado una prueba envía un enlace de confirmación válido por 24 horas; al confirmarlo nacen activos el primer Conjunto y su administración, y los Conjuntos adicionales del plan Organización quedan pendientes de pago e inactivos. Sin SMTP o si falla el envío, el alta no crea cuenta, Organización ni Conjunto. La prueba admite hasta 25 cuentas totales y bloquea las exportaciones de datos del Conjunto. Al llegar el día 30 el acceso se corta sin gracia y el barrido diario borra los datos operativos, las cuentas, el Conjunto y la Organización del alta, las solicitudes y los reportes con adjuntos locales si no hay pago aprobado ni activación manual antes de la purga; solo queda un registro de elegibilidad con hashes HMAC. Los Conjuntos pagados, en gracia, exentos o legados no se tocan. El pago aprobado o activado manualmente antes de la purga convierte el Conjunto y el mes pagado empieza en `max(hoy, fin_en)` si quedan días de prueba. Los avisos aparecen en la app (`/suscripcion`, `/admin` y estado público) y se envían por SMTP a los días de aviso configurados y el último día. Un mismo correo canónico no puede iniciar dos pruebas, pero puede iniciar un alta pagada. Los respaldos externos y los adjuntos ya publicados en issues de GitHub no se borran automáticamente; el alcance de esa excepción sigue pendiente de decisión del mantenedor.

En **`/plataforma → Suscripciones`** la superadministración:

- configura el precio mensual en COP, el límite de cuentas, el máximo de conjuntos por organización, los días de gracia y el correo de soporte;
- activa o desactiva la prueba gratuita (`prueba_habilitada`) y configura su duración, cupo de cuentas y días de aviso;
- consulta el estado y la vigencia de las suscripciones.

Las solicitudes de pago manual y su activación o descarte están en `/plataforma → Pagos manuales`; la subsección siguiente describe ese flujo.

Apagar el interruptor de la prueba impide pruebas nuevas; las que ya están activas siguen su ciclo hasta `fin_en`. La reversión es aditiva: no se eliminan tablas ni datos al desactivarla.

El pago automático usa Mercado Pago Suscripciones en COP y un webhook firmado en `/webhooks/mercadopago`. Si Mercado Pago no está configurado o falla, la compra muestra el correo `soporte@vie-app.co` y queda registrada para activación manual. Las credenciales de Mercado Pago se cargan en `.env` local o en las variables de Railway; nunca se guardan en la base ni se muestran en el panel. El procedimiento técnico y la prueba con túnel están en [`docs/suscripciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/suscripciones.md).

### Comprar más conjuntos que el tope

El plan Organización de autoservicio permite comprar hasta el tope vigente (10 por defecto), que se muestra con su valor actual en la pantalla. Si una organización necesita más conjuntos que ese tope, debe escribir a ventas en `mariana.vazquez@vie-app.co`. El aviso aparece en `/suscribirse` (plan Organización), en `/suscripcion` (tarjeta Plan Organización y al alcanzar el tope), en los errores de límite, en `/condiciones`, en la portada, en esta wiki y en los README. El contacto es un enlace `mailto:` que no depende de SMTP ni de Mercado Pago; el operador puede cambiarlo con `VIE_VENTAS_EMAIL` (por defecto `mariana.vazquez@vie-app.co`). La superadministración atiende estos casos con el CSV de plataforma; el autoservicio no cambia.

**Qué explicar en soporte.** Si una organización necesita más de 10 conjuntos, el autoservicio no alcanza: la persona debe escribir a ventas a `mariana.vazquez@vie-app.co`. Ventas o superadministración importa el CSV en `/plataforma → Suscripciones por CSV`, envía a cada responsable el enlace de cobro de su Conjunto y la persona paga con Mercado Pago o solicita pago manual; superadministración activa el pago en `/plataforma → Pagos manuales`. El aviso dentro de la app y el tope alcanzado se ven así:

![Aviso de ventas del plan Organización](suscripciones-mas-10-aviso.png)

![Tope de conjuntos alcanzado en la gestión de suscripción](suscripciones-tope-alcanzado.png)

### Pagos manuales para el asistente de soporte

La persona de superadministración entra por `/login` con el código `plataforma` y su 2FA. La ruta es `/plataforma → Pagos manuales`. Esta tarjeta está siempre visible y agrupa el **pago manual**, las **solicitudes** pendientes y su historial.

**Qué muestra el panel.** El contador de solicitudes pendientes; la tabla de solicitudes con organización, conjunto y código, administración, precio del plan, fecha y nota; el historial de pagos manuales con monto, fecha, quién registró, vigencia y referencia o detalle; y las solicitudes atendidas y descartadas con su estado, fecha, responsable y nota.

**Cómo activar un mes.**

1. Abre **Activar un mes** en la solicitud correcta y revisa organización, conjunto, código, administración y precio.
2. Escribe una referencia opcional (`referencia`, máximo 500 caracteres). Si la dejas vacía, se usa el número de la solicitud.
3. Revisa el monto recibido en COP. Se precarga con el precio de esa suscripción; puede ser distinto del precio global porque conserva el precio histórico. Si lo cambias, el panel avisa y el pago queda anotado con el monto escrito.
4. Confirma con **Activar por un mes**. Se registra el pago manual, se extiende un mes desde el fin vigente o desde hoy (en una prueba gratuita, desde `max(hoy, fin_en)`), se activan el conjunto y la administración si estaban pendientes, se convierte la prueba y se cierra la solicitud seleccionada. La lista se recarga con la nueva vigencia.

**Cómo descartar una solicitud.** Abre **Descartar** en la fila correcta. **Cancelar** no cambia nada. Confirmar el descarte solo cierra la solicitud: no modifica el acceso, la vigencia ni los pagos.

**Referencia duplicada y errores frecuentes.** Una referencia se usa una vez por pago dentro de la misma suscripción. Si ya existe, la API no extiende otro mes, devuelve un error y deja la solicitud pendiente; no le digas a la persona que el pago quedó aplicado. Otras respuestas frecuentes: sesión vencida (vuelve a entrar), sin permisos (la cuenta no es de superadministración), solicitud ya atendida o inexistente (recarga el panel), monto inválido (debe ser entero positivo en COP), referencia mayor a 500 caracteres y monto distinto (se acepta y queda anotado). Un conjunto desactivado por la plataforma no se reactiva con un pago manual. Una solicitud pendiente no frena la purga de una prueba gratuita vencida.

El detalle técnico y el contrato de la API están en [`docs/suscripciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/suscripciones.md).

![Pagos manuales en /plataforma con solicitudes pendientes, activación de un mes e historial.](plataforma-pagos-manuales-es.webp)

*Ejemplo de la app: Pagos manuales en /plataforma con solicitudes pendientes, activación de un mes e historial.*

### Suscripción por CSV desde plataforma

La superadministración suscribe varios conjuntos de una **Organización existente** desde `/plataforma → Suscripciones por CSV` (ancla `#suscripciones-csv`). La tarjeta está siempre visible después de **Pagos manuales** y antes de la configuración de **Suscripciones**. El CSV no crea la Organización ni administraciones, no inicia prueba gratuita y no cambia el tope público de 10 conjuntos por defecto, la retención, la cancelación ni Mercado Pago.

**Pasos de superadministración.**

1. Entra a `/plataforma` con una cuenta `superadmin` y 2FA y elige la **Organización existente**.
2. Descarga la plantilla de `GET /plataforma/suscripciones/plantilla.csv`. La cabecera exacta es `conjunto,codigo,pais,precio,email_pago`.
3. Completa una fila por Conjunto. El archivo es UTF-8 (se tolera BOM), separado por comas, de hasta 1 MB y 1000 filas.
4. Sube el archivo y usa **Vista previa**. No se guarda nada: ves errores por fila y qué conjuntos se crearían, se reportarían como duplicados, se omitirían o se convertirían.
5. Marca **Convertir conjuntos exentos** (`convertir_exentos`) solo si quieres convertir a suscripción pendiente un Conjunto existente que hoy está exento. La pantalla advierte que pierde el acceso hasta pagar. Sin la marca, los exentos se omiten.
6. Confirma la importación. Si alguna fila tiene error, no se crea ni se modifica nada. Volver a importar el mismo CSV es seguro: los conjuntos existentes con suscripción se reportan como duplicados sin modificar datos ni rotar tokens.
7. Revisa la vista previa o el resultado paginado de a 25 filas (con filtro rápido de todas, con error o listas) y copia o descarga la tabla completa `conjunto → enlace`. El botón **Enlaces de cobro** de cada Organización abre un diálogo con búsqueda, filtro por estado, paginación en el servidor (25 por página) y descarga del CSV completo en streaming.
8. Si falta la administración de un Conjunto, invítala después con el flujo actual de `/plataforma`; el CSV no crea usuarios. Envía a cada responsable el enlace público de su Conjunto.

![Vista previa del CSV de suscripciones](suscripciones-csv-vista-previa.png)

![Resultado con los enlaces de cobro](suscripciones-csv-resultado.png)

![Diálogo de enlaces de cobro de la organización](suscripciones-csv-enlaces.png)

**Columnas de la plantilla.**

| Columna | Obligatoria | Qué debe llevar |
|---|---|---|
| `conjunto` | sí | Nombre del Conjunto, de 2 a 120 caracteres; único en la Organización y en el CSV. |
| `codigo` | sí | Código de acceso del Conjunto según la regla de códigos de VIE; único global y en el CSV. |
| `pais` | no | País del Conjunto; si falta, `CO`. |
| `precio` | no | Precio mensual en COP, entero positivo; si falta, el precio global vigente. |
| `email_pago` | no | Correo del pagador; si falta, el correo de una administración de la Organización. Si no hay ninguna administración con correo, la fila es un error. |

**Qué significa cada resultado.**

- **Conjunto nuevo:** nace activo y con una `Suscripcion` pendiente, precio histórico, `payer_email` y su propio enlace de cobro. El acceso sigue bloqueado hasta el pago o la activación manual; no es un Conjunto exento ni tiene prueba gratuita.
- **Conjunto duplicado:** es un Conjunto existente que ya tiene `Suscripcion`. Se reporta como duplicado, no se modifica y no se rota su token.
- **Conjunto exento omitido:** es un Conjunto existente sin `Suscripcion` (normalmente activo). Se omite por defecto; no pierde acceso.
- **Conversión explícita:** con `convertir_exentos`, ese Conjunto exento pasa a suscripción pendiente y **pierde el acceso hasta pagar o activar el pago**. El aviso aparece en la vista previa.
- **Fila con error:** bloquea la importación completa hasta corregir el archivo.

**Enlaces, pago y activación.**

Cada Conjunto importado recibe un enlace público `/suscripcion/estado/<checkout_token>` propio; la página muestra estado, vigencia y precio y no muestra datos personales sin sesión. El responsable abre el enlace y paga con Mercado Pago o solicita pago manual; si el Conjunto aún no tiene administración, el enlace permite solicitar pago manual. Superadministración activa el pago en `/plataforma → Pagos manuales`: registra el pago manual, extiende un mes y activa el Conjunto y su administración si estaban pendientes. Una solicitud pendiente no frena la purga de una prueba gratuita vencida.

**Errores frecuentes.**

- Archivo de más de 1 MB o más de 1000 filas, cabecera distinta de `conjunto,codigo,pais,precio,email_pago`, codificación que no es UTF-8 o filas sin coma.
- Nombre de Conjunto repetido en la Organización o en el CSV, código repetido globalmente o en el CSV, código con formato inválido, precio que no es entero positivo en COP.
- `email_pago` vacío y Organización sin administración con correo.
- La importación supera el tope duro de 1000 Conjuntos de la Organización.
- Sesión vencida o cuenta sin permiso de superadministración: vuelve a entrar con la cuenta correcta; la operación no queda aplicada.
- Después de un error, corrige el archivo y vuelve a la vista previa; la importación no crea nada hasta que todas las filas sean válidas.

La operación queda auditada en `EditLog` y solo está disponible para superadministración. Quitar la tarjeta o los endpoints no afecta las suscripciones ya creadas; limpiar un lote importado es una operación manual y destructiva que requiere aprobación previa. El detalle técnico está en [`docs/suscripciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/suscripciones.md).

![Suscripción por CSV desde /plataforma: organización, archivo, vista previa y enlaces de cobro.](plataforma-suscripciones-csv-es.webp)

*Ejemplo de la app: Suscripción por CSV desde /plataforma: organización, archivo, vista previa y enlaces de cobro.*

![Página pública de venta con planes, prueba gratuita de 30 días y aviso de datos personales.](suscribirse-es.webp)

*Ejemplo de la app: Página pública de venta con planes, prueba gratuita de 30 días y aviso de datos personales.*

![Gestión de la suscripción del conjunto: estado, vigencia, pagos y plan Organización.](suscripcion-es.webp)

*Ejemplo de la app: Gestión de la suscripción del conjunto: estado, vigencia, pagos y plan Organización.*

![Pagos manuales en /plataforma con solicitudes pendientes, activación de un mes e historial.](plataforma-pagos-manuales-es.webp)

*Ejemplo de la app: Pagos manuales en /plataforma con solicitudes pendientes, activación de un mes e historial.*

## Cuentas del personal

La empresa y la administración del conjunto crean cuentas de `guarda`, `piscina` y `admin` por invitación o CSV. Ver [Cuentas](cuentas). Para la configuración de 2FA y recuperación, ver [Administración](administracion).

![Pantalla /admin/cuentas con el alta de una cuenta y la importación de usuarios desde CSV.](admin-cuentas-es.webp)

*Ejemplo de la app: Pantalla /admin/cuentas con el alta de una cuenta y la importación de usuarios desde CSV.*
