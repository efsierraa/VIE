**Idioma / Language:** Español | [English](administracion-en) | [Português](administracion-pt) | [Français](administracion-fr)

# Administración

**Ejemplos de la app:** cada funcionalidad descrita incluye capturas reales de la app en este idioma; el asistente de soporte puede devolverlas en sus respuestas.

La cuenta de administración pertenece a un conjunto y entra por `/login` con el código del conjunto y su usuario. Si tu organización gestiona varios conjuntos, también existe el rol **administrador de organización (`org_admin`)**: entra por `/login` con el código de su organización (`org-<slug>-<id>`), usa un solo segundo factor TOTP y cambia entre los conjuntos activos de su organización desde el selector de la cabecera sin cerrar sesión ni acceder a `/plataforma`. Si cambias de conjunto en otra pestaña, la app avisa antes de guardar cambios en una pestaña desactualizada; si la organización no tiene conjuntos activos, puedes seguir entrando a `/cuenta` y `/soporte`. Detalle técnico en [`docs/org-admin.md`](https://github.com/mapacho314/VIE/blob/main/docs/org-admin.md). La explicación completa del modo multi conjunto está en [Modo multi conjunto](multi-conjunto). El segundo factor TOTP es obligatorio: sin código de 6 dígitos no se entra a `/admin`.

![Panel /admin con disputas abiertas, métricas del día, acceso al asistente y tarjeta de paquetes por CSV.](admin-inicio-es.webp)

*Ejemplo de la app: Panel /admin con disputas abiertas, métricas del día, acceso al asistente y tarjeta de paquetes por CSV.*

## Primer acceso y 2FA

1. Ingresa usuario y clave.
2. Si es tu primera vez, la app muestra **Activa tu segundo factor** con un QR y un secreto manual.
3. Agrega la cuenta en Google Authenticator, Authy, 1Password, Bitwarden u otra app TOTP y escribe el código de 6 dígitos.
4. Guarda los 8 códigos de respaldo; se muestran una sola vez y cada uno sirve una sola vez.

En el uso diario digitas el código actual (o un respaldo). Hay 5 intentos cada 5 minutos; al sexto la app responde `429`. Administración y plataforma no pueden desactivar el 2FA; guarda y residente sí lo usan de forma opcional. La guía completa y la recuperación están en [`docs/2fa-admin.md`](https://github.com/mapacho314/VIE/blob/main/docs/2fa-admin.md).

![Inicio de sesión con código del conjunto, usuario, clave y selector de idioma en la cabecera.](login-es.webp)

*Ejemplo de la app: Inicio de sesión con código del conjunto, usuario, clave y selector de idioma en la cabecera.*

![Segundo factor: la app pide el código de 6 dígitos de la app TOTP.](login-2fa-es.webp)

*Ejemplo de la app: Segundo factor: la app pide el código de 6 dígitos de la app TOTP.*

![Primer acceso de administración: QR y secreto para activar el segundo factor en una app TOTP.](login-2fa-setup-es.webp)

*Ejemplo de la app: Primer acceso de administración: QR y secreto para activar el segundo factor en una app TOTP.*

![Códigos de respaldo de un solo uso que se muestran una sola vez al activar el segundo factor.](login-2fa-respaldo-es.webp)

*Ejemplo de la app: Códigos de respaldo de un solo uso que se muestran una sola vez al activar el segundo factor.*

## Inicio

`/admin` muestra las métricas del día, los avisos de **paquetes sin residente** y **entregados sin confirmar**, y los interruptores de canales del conjunto:

- **Avisos e invitaciones por correo**: encendido por defecto cuando el maestro y SMTP están configurados. También habilita el envío automático del pase de visita por correo y los reenvíos manuales de pases de visita y de paquete al contacto guardado.
- **Recordatorios por WhatsApp (Twilio)**: apagado por defecto. El pase de visita no usa plantilla Twilio: **Compartir por WhatsApp** abre la hoja del sistema y no depende de este interruptor.
- **Configuración del conjunto:** define si el conjunto usa torre y cómo se llaman los campos de torre y apartamento, y la zona horaria del conjunto; ver las secciones siguientes.

Los interruptores se deshabilitan si falta la configuración o el maestro global de la plataforma está apagado. Cada cambio queda en el control de ediciones.

![Panel /admin con disputas abiertas, métricas del día, acceso al asistente y tarjeta de paquetes por CSV.](admin-inicio-es.webp)

*Ejemplo de la app: Panel /admin con disputas abiertas, métricas del día, acceso al asistente y tarjeta de paquetes por CSV.*

## Configuración de torre y etiquetas

En `/admin` → **Configuración del conjunto** la administración decide si el conjunto usa torre y cómo se llaman los campos de torre y apartamento (por ejemplo **Bloque** y **Departamento**; máximo 40 caracteres, solo letras y espacios). El cambio se aplica a formularios, tablas, filtros, pases, alertas, mensajes y exportación, y queda en el control de ediciones. No cambia los valores guardados de registros históricos. Los campos «Etiqueta para torre» y «Etiqueta para apartamento» se apilan a ancho completo en móvil (hasta 560 px) y comparten dos columnas alineadas desde 561 px, con controles de 44 px hasta 700 px y foco visible.

Si el conjunto no usa torre, el campo desaparece de formularios, filtros y validaciones; un residente se guarda solo con apartamento. Los registros existentes conservan su torre y las vistas la siguen mostrando cuando existe. La importación CSV mantiene las columnas `torre` y `apartamento`: con torre desactivada, `torre` debe existir pero puede ir vacía. La guía completa está en [`docs/configuracion-conjunto.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto.md) y su versión en inglés en [`docs/configuracion-conjunto-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto-en.md).

![Configuración del conjunto en /admin: uso de torre, etiquetas de torre y apartamento, zona horaria y canales.](admin-configuracion-es.webp)

*Ejemplo de la app: Configuración del conjunto en /admin: uso de torre, etiquetas de torre y apartamento, zona horaria y canales.*

## Marca visual del conjunto

En `/admin` → **Marca del conjunto** la administración personaliza el tema de color y el logo de su conjunto. La tarjeta muestra una **Vista previa** de la cabecera con el tema y el logo elegidos antes de guardar; el archivo se valida en el navegador y otra vez en el servidor. Se aceptan PNG, JPG o WebP estáticos de hasta 2 MB y 4 MP; la app los convierte a PNG de máximo 512 px por lado y 256 KB, elimina metadatos y rechaza SVG, HTML y animaciones.

Los temas disponibles son presets curados (Verde VIE, Azul corporativo, Petróleo y Granate) y respetan la CSP sin estilos inline. Si el conjunto no fija tema o logo, hereda la marca base de su organización; al quitar el logo o elegir la opción de heredar vuelve a esa base. Un `admin` solo puede cambiar la marca de su propio conjunto; `guarda`, `residente` y `piscina` no tienen acceso, y la superadministración edita la base de la Organización desde `/plataforma`. Cada cambio queda en el control de ediciones del conjunto. El logo se sirve versionado y con `nosniff`; `/reclamo/<token>` aplica la marca del conjunto resuelto por el token. `/login`, el manifest y los iconos PWA conservan la marca VIE.

![Marca del conjunto con tema de color, logo, vista previa y opción de heredar la marca de la organización.](admin-marca-es.webp)

*Ejemplo de la app: Marca del conjunto con tema de color, logo, vista previa y opción de heredar la marca de la organización.*

## Zona horaria del conjunto

En `/admin` → **Configuración del conjunto**, la administración del conjunto elige la zona horaria IANA con la que opera el edificio. La opción **Según el país** (valor vacío) hereda la zona del perfil del país: `America/Bogota` en Colombia, `America/Mexico_City` en México, `America/New_York` en Estados Unidos y `America/Toronto` en Canadá. También puede elegir otra zona curada de su país (por ejemplo `America/Cancun` en México, `America/Los_Angeles` en Estados Unidos o `America/Vancouver` en Canadá). Cada opción muestra la etiqueta localizada y el identificador IANA visible; si el registro conserva una zona histórica fuera de la lista, se muestra como opción personalizada seleccionada. Debajo del selector se indica la zona efectiva y su origen («según el país» o «personalizada») y se actualiza al cambiar la opción.

La zona efectiva se usa en las fechas y horas mostradas, el «hoy» de las pantallas, los límites de día del historial y las métricas, las exportaciones, los recordatorios de paquetes y la validación, vista previa y formato de fechas del CSV de contingencia. Las marcas guardadas siguen en UTC: cambiar la zona no modifica los instantes existentes ni los vencimientos, códigos QR o tokens. El límite diario del asistente de soporte (#212) sigue siendo global en UTC y no se reinicia por la zona del conjunto.

El cambio se guarda con el mismo botón **Guardar configuración** y queda en el control de ediciones. Solo el rol `admin` del conjunto puede cambiarlo; la superadministración, guardas, residentes y piscina no. Una zona fuera del catálogo del país se rechaza con `400`. Detalle técnico, catálogo y migración en [`docs/paises.md`](https://github.com/mapacho314/VIE/blob/main/docs/paises.md).

![Configuración del conjunto en /admin: uso de torre, etiquetas de torre y apartamento, zona horaria y canales.](admin-configuracion-es.webp)

*Ejemplo de la app: Configuración del conjunto en /admin: uso de torre, etiquetas de torre y apartamento, zona horaria y canales.*

## Cuentas

En `/admin/cuentas` creas y administras las cuentas de tu conjunto: `admin`, `guarda`, `residente` y `piscina`.

- **Nueva cuenta:** se crea inactiva con al menos un contacto (correo o celular móvil con WhatsApp). La app intenta enviar la invitación por correo y, si no puede, por WhatsApp; siempre muestra el enlace manual con **Copiar enlace**, **Abrir WhatsApp** y **Abrir correo**.
- **Invitación:** dura 72 horas, sirve una sola vez y se invalida al reenviarla o generar una nueva. Mientras está pendiente no se puede asignar clave ni activar manualmente. El invitado define su clave (8 a 72 caracteres; los acentos y emojis cuentan como varios) en `/invitacion/<token>` y luego entra con el código del conjunto.
- **Idioma de avisos e invitaciones:** un aviso o una invitación se redacta en el idioma guardado en la cuenta del destinatario; si no hay preferencia, usa el idioma activo de la petición y, por defecto, español. El selector de la cabecera guarda la preferencia en la cuenta con sesión iniciada.
- **Reenviar invitación / Nueva invitación:** genera un enlace nuevo e invalida el anterior. Desactivar la cuenta revoca el enlace pendiente.
- **Importar usuarios desde CSV:** crea cuentas activas con la columna `clave`; revisa el formato en el [README](https://github.com/mapacho314/VIE#importar-usuarios-por-csv).
- **Activar, desactivar, asignar clave y reiniciar 2FA:** se hace desde la misma lista de cuentas. El reinicio de 2FA exige un motivo y queda registrado.

Detalle en [Cuentas](cuentas).

![Pantalla /admin/cuentas con el alta de una cuenta y la importación de usuarios desde CSV.](admin-cuentas-es.webp)

*Ejemplo de la app: Pantalla /admin/cuentas con el alta de una cuenta y la importación de usuarios desde CSV.*

![Lista de cuentas del conjunto con rol, estado, invitación y acciones de administración.](admin-cuentas-lista-es.webp)

*Ejemplo de la app: Lista de cuentas del conjunto con rol, estado, invitación y acciones de administración.*

## Paquetes recibidos durante una caída (CSV)

Si la app no estaba disponible, la portería registra los paquetes en una plantilla CSV y administración los importa al volver el servicio:

1. En `/admin/paquetes/csv` descarga la plantilla (**Descargar plantilla CSV**), o usa [`docs/plantilla-paquetes-contingencia.csv`](https://github.com/mapacho314/VIE/blob/main/docs/plantilla-paquetes-contingencia.csv). El enlace también está en la tarjeta **Paquetes recibidos durante una caída (CSV)** de `/admin`.
2. Al volver el servicio, sube el CSV, pulsa **Revisar CSV** y revisa la vista previa: filas por crear, duplicadas y rechazadas con motivo por línea. No se crea nada hasta **Confirmar importación**.
3. Los paquetes importados quedan en `en_porteria`, aparecen en el historial y se entregan con el flujo normal. No envían avisos ni recordatorios automáticos.
4. La importación queda en el **Control de ediciones** con tu usuario, la fecha, los conteos de creadas, duplicadas y rechazadas, y el nombre y hash del archivo; no guarda el contenido de las filas.

Límites: 1 MB, 1000 filas, UTF-8 separado por comas. Volver a subir el mismo archivo no duplica paquetes (marca única, hash de fila o guía de un paquete que sigue en portería; una guía de un paquete entregado o histórico puede reutilizarse). Las filas con estado `entregado`, `devuelto` o `cancelado` se rechazan: la entrega o cancelación se completa en portería con el flujo normal. Guía completa en [`docs/contingencia-paquetes-csv.md`](https://github.com/mapacho314/VIE/blob/main/docs/contingencia-paquetes-csv.md).

![Pantalla de importación de paquetes recibidos durante una caída con descarga de plantilla y carga de CSV.](admin-paquetes-csv-es.webp)

*Ejemplo de la app: Pantalla de importación de paquetes recibidos durante una caída con descarga de plantilla y carga de CSV.*

![Vista previa del CSV de paquetes con filas por crear, duplicadas y rechazadas antes de confirmar.](admin-paquetes-csv-vista-es.webp)

*Ejemplo de la app: Vista previa del CSV de paquetes con filas por crear, duplicadas y rechazadas antes de confirmar.*

## Historial y supervisión

**Listas largas y paginación:** las listas de **Historial** (Ingresos, Paquetes, Piscina y Control de ediciones), **Cuentas**, **Disputas**, **Uso y costos del asistente** y **Reportes de soporte** muestran el total de resultados (en Cuentas, Disputas y Reportes de soporte, el contador propio de la pantalla, sin duplicarlo), «Página X de Y» y un salto directo a la página; al cambiar de página se conservan los filtros y la vista vuelve a la sección de esa lista, no al inicio. Un número de página fuera de rango se acota a la última válida. En `/admin/historial` y `/guarda/paquetes` un índice superior («Secciones de esta página») enlaza a las secciones visibles de la página; en Historial solo aparecen las secciones que el filtro mantiene visibles, y el enlace de Control de ediciones baja directamente a esa sección. El índice y los enlaces a las secciones de **Uso y costos del asistente** usan la misma barra blanca con botones verde suave que las secciones de Plataforma.

- En `/admin/historial` puedes activar una, dos o las tres secciones —**Ingresos**, **Paquetes** y **Piscina**— con las pastillas del filtro; por defecto se muestran Ingresos y Paquetes, y la selección se conserva al filtrar, paginar y exportar. También puedes filtrar por fecha, estado, texto o torre (cuando el conjunto usa torre) y exportar las filas visibles a Excel con **Exportar a Excel**. El estado aplica solo a su dominio (visitas o paquetes): si oculta una sección activa, un aviso lo explica y permite quitarlo sin perder la selección; **Piscina** no tiene estado. El filtro de estados de visitas incluye el estado efectivo `vencida` para una visita `pendiente` con el pase vencido; la exportación conserva la torre histórica de cada registro cuando existe.
- **Foto de soporte del documento:** en `/admin/historial`, el campo de identificación usa la misma captura de cámara que portería (diálogo con vista previa en escritorio, cámara nativa en móvil y elección de archivo). En escritorio el diálogo pide la cámara elegida en **Configuración de cámara** (el diálogo está en `/guarda`, `/guarda/paquetes`, `/admin/historial` por el menú flotante y `/developer`; en `/soporte` es un botón en línea junto a los controles de foto, y esta pantalla no tiene menú flotante ni asistente; `/admin/soporte` no tiene configuración de cámara; la preferencia se comparte en este navegador) y, si no está disponible, usa la automática con aviso y conserva la preferencia; en móvil el selector nativo no admite `deviceId`.

- **Reemitir pases:** para visitas en estado `pendiente` o `dentro` y paquetes en `en_porteria`, la tarjeta permite reemitir o mostrar el código (QR o código de barras según el formato del conjunto), compartirlo por WhatsApp, descargarlo y reenviarlo por correo al contacto guardado. El reenvío por correo no acepta una dirección distinta de la guardada y muestra el estado del aviso (`programado`, `desactivado`, `sin_configurar`, `sin_contacto` o, al crear una visita, `limitado`); **programado** es encolado en segundo plano, no entrega confirmada.
- **Correo del visitante:** administración lo ve en tablas y tarjetas y puede reenviar el pase al correo guardado, pero no cambiar el correo de una visita creada por un residente: eso solo lo hace su dueño. En ingresos manuales rige la edición de administración. El control de ediciones registra «correo actualizado» o «correo eliminado» sin guardar la dirección. El guarda no ve la dirección de visitas creadas por residentes.
- **Asignar paquetes:** puedes asignar un paquete a un residente incluso después de entregado. Los paquetes de no registrados aparecen como alerta hasta que se asignan.
- **Control de ediciones:** muestra qué cambió, quién y cuándo, incluidas las ediciones de portería, los cambios de formato de código, los reinicios de 2FA y las resoluciones de disputa.
- **Editar ingreso manual y paquete de no registrado:** desde el historial puedes corregir datos con los mismos cotejos de identidad, incluidos el celular y el correo del visitante del ingreso manual; una visita ya salida, cancelada o `pendiente` vencida no se edita.
- **Reenvío de pases y límites:** los reenvíos de visita y paquete comparten límites en memoria de la instancia (10 envíos cada 10 minutos por ruta e IP, 20 cada 10 minutos por cuenta, 120 cada 10 minutos por conjunto, 3 envíos por hora por visita contando el automático y 3 reenvíos por hora por paquete, con 60 segundos de espera). Al superar el límite de un reenvío responde `429` con `Retry-After`; los cupos no se comparten entre instancias y se reinician al reiniciar el proceso.
- **Cotejo de documentos en disputas:** administración y portería pueden volver a analizar el documento con la evidencia guardada; cada intento queda en el historial append-only.
- **Piscina:** administración ve las filas de piscina con persona, tipo, vínculo, destino, entrada, salida y duración, y las exporta a Excel.

Los estados y reglas de cada módulo están en [Visitas](visitas), [Paquetes](paquetes) y [Piscina](piscina).

![Historial de administración con índice de secciones, selector de Ingresos, Paquetes y Piscina con las tres secciones activas, filtros y exportación a Excel.](admin-historial-es.webp)

*Ejemplo de la app: Historial de administración con índice de secciones, selector de Ingresos, Paquetes y Piscina con las tres secciones activas, filtros y exportación a Excel.*

![Pase reemitido desde el historial de administración con código, enlace de WhatsApp, descarga y reenvío por correo.](admin-pase-es.webp)

*Ejemplo de la app: Pase reemitido desde el historial de administración con código, enlace de WhatsApp, descarga y reenvío por correo.*

![Pase de reclamo de un paquete reemitido desde el historial con código, compartir y descargar.](admin-pase-paquete-es.webp)

*Ejemplo de la app: Pase de reclamo de un paquete reemitido desde el historial con código, compartir y descargar.*

![Sección Piscina del historial con persona, tipo, vínculo, destino, entrada, salida y duración.](admin-historial-piscina-es.webp)

*Ejemplo de la app: Sección Piscina del historial con persona, tipo, vínculo, destino, entrada, salida y duración.*

![Pie de la lista de ingresos con total de resultados, Página X de Y y salto directo a la página.](admin-historial-paginacion-es.webp)

*Ejemplo de la app: Pie de la lista de ingresos con total de resultados, Página X de Y y salto directo a la página.*

## Centro de disputas

El panel **Disputas abiertas** de `/admin` muestra el total de disputas abiertas, cuántas esperan portería y cuántas esperan al residente, los tres casos más antiguos y el acceso a `/admin/disputas`. Cuando no hay disputas abiertas muestra el estado positivo con un enlace a las resueltas recientes. El menú flotante incluye **Disputas** con un contador accesible mientras haya casos abiertos.

En `/admin/disputas` la administración del conjunto filtra por estado (abiertas, portería pendiente, esperando residente y resueltas de 7, 30 o 90 días), texto (referencia, destinatario, residente, guía o descripción), torre, apartamento, fecha de entrega y orden. Cada tarjeta muestra la referencia, el destino, el destinatario, el estado de las dos partes, la antigüedad desde la entrega (rotulada **Entregado hace…**), el método de entrega con su exoneración y la evidencia disponible. **Abrir caso** muestra el detalle con los datos de la entrega, el documento de quien reclamó y su cotejo, la miniatura de la foto del paquete (ampliable en el visor y sustituida por el estado vacío o de borrada si la foto falla), el historial de cambios y la acción **Confirmar lado portería**.

La disputa sigue siendo de dos partes: la administración solo confirma el lado de portería y el residente confirma desde su app; si ya confirmó portería no hay botón para resolver por el residente. Cada confirmación queda en el control de ediciones. Solo entra el rol `admin` del conjunto y los casos de otro conjunto responden `404`. Guía completa en [`docs/centro-disputas-admin.md`](https://github.com/mapacho314/VIE/blob/main/docs/centro-disputas-admin.md) y capturas en [`docs/qa/disputas-admin-281/`](https://github.com/mapacho314/VIE/blob/main/docs/qa/disputas-admin-281/README.md), y de la miniatura de la foto en [`docs/qa/disputas-preview-287/`](https://github.com/mapacho314/VIE/blob/main/docs/qa/disputas-preview-287/README.md).

![Centro de disputas /admin/disputas con filtros y tarjetas de casos abiertos y resueltos.](admin-disputas-es.webp)

*Ejemplo de la app: Centro de disputas /admin/disputas con filtros y tarjetas de casos abiertos y resueltos.*

![Detalle de una disputa con datos de entrega, evidencia del documento, foto, historial y confirmación de portería.](admin-disputa-caso-es.webp)

*Ejemplo de la app: Detalle de una disputa con datos de entrega, evidencia del documento, foto, historial y confirmación de portería.*

## Suscripciones del servicio alojado

El código de VIE es libre (MIT) y se puede copiar, forkear, adaptar y autoalojar gratis. La instancia oficial en `vie-app.co` se sostiene con una suscripción mensual **pagada** por conjunto: precio inicial de 50.000 COP/mes, hasta 10.000 cuentas y 5 días de gracia tras vencer el periodo pagado. El **plan Organización** permite contratar entre 2 y el tope configurable (10 por defecto) desde `/suscribirse` —con código de acceso `org-...`, una sola cuenta `org_admin`, un solo 2FA y selector rápido para operar todos los conjuntos activos— o agregar conjuntos adicionales desde `/suscripcion`; si necesita más conjuntos, escribe a ventas en `mariana.vazquez@vie-app.co` y la superadministración la suscribe desde `/plataforma` con un CSV. La suscripción paga el servicio alojado, el mantenimiento y el desarrollo continuo; no compra el código.

La **prueba gratuita de 30 días** está apagada por defecto y la activa la superadministración en `/plataforma → Suscripciones`. Con la prueba activa y SMTP configurado, un alta pública nueva con un correo canónico que no haya usado una prueba guarda una solicitud cifrada por 24 horas y envía un enlace de confirmación; al confirmarlo nacen activos el primer Conjunto y su cuenta de administración, y los Conjuntos adicionales del plan Organización quedan pendientes de pago e inactivos. Sin SMTP o si falla el envío, el alta muestra un error y no crea cuenta, Organización ni Conjunto. La prueba admite hasta **25 cuentas totales** en el Conjunto y no permite exportar datos del Conjunto. Los avisos de vencimiento se muestran en la app y se envían por SMTP a los días de aviso configurados (5 por defecto) y el último día.

La administración del conjunto entra a **`/suscripcion`** desde el menú o desde el enlace **Suscripción** de la cabecera. Allí ve:

- el estado del plan (incluida la prueba), el precio y la fecha de vigencia;
- durante la prueba, los días restantes y el aviso de vencimiento;
- cuántas cuentas usa el conjunto frente al límite;
- el historial de pagos aprobados, con proveedor y referencia;
- los botones para pagar o reintentar con Mercado Pago, solicitar pago manual y cancelar la renovación automática;
- el formulario del **plan Organización** (con campo numérico de cantidad, hasta 50 filas interactivas a la vez) para comprar uno o varios conjuntos adicionales mientras no se alcance el tope; al alcanzarlo se muestra el aviso de ventas con enlace `mailto:` a `mariana.vazquez@vie-app.co` y el tope aparece con su valor vigente. Cuando la organización tiene más de un conjunto, la lista incluye buscador, filtro por estado y paginación en el servidor;
- un aviso de datos personales con enlace a `/condiciones#datos` cuando la suscripción tiene acceso (activa, cancelada al final, en gracia o en prueba).

Estados visibles: **pendiente de pago** (la cuenta aún no se activa), **en prueba gratuita**, **prueba vencida**, **activa**, **en periodo de gracia**, **vencida**, **cancelada** y **cancelada hasta el final del periodo**. En la prueba, el acceso se corta exactamente al llegar `fin_en`, sin gracia; el barrido diario (al arrancar y cada 24 h) borra hasta ~24 h después los datos operativos, las cuentas, el Conjunto y la Organización del alta, las solicitudes y los reportes con adjuntos locales si no hay pago aprobado ni activación manual antes de la purga; solo queda un registro de elegibilidad con hashes HMAC. Los Conjuntos pagados, en gracia, exentos o legados no se tocan; los pagados vencidos conservan sus datos por 6 meses y se reactivan al confirmar el pago antes de esa fecha. Si el pago se aprueba o activa manualmente antes de la purga, el Conjunto convierte y el mes pagado empieza en `max(hoy, fin_en)` si quedan días de prueba. Un pago rechazado no abre gracia durante la prueba y una solicitud manual pendiente no detiene la baja; si hay un preapproval pendiente al día 30 se cancela antes de borrar y, si no se puede cancelar, la baja se pospone al siguiente barrido. La app avisa en `/suscripcion`, `/admin` y el estado público; no hay correos automáticos de prueba ni verificación de correo en esta entrega. Si la cuenta ya fue borrada no hay datos que reactivar: la persona debe iniciar un alta pagada. El mismo correo canónico puede pagar, pero no iniciar una segunda prueba. Los respaldos externos y los adjuntos ya publicados en issues de GitHub no se borran automáticamente; el alcance de esa excepción sigue pendiente de decisión del mantenedor. Cancelar detiene la próxima renovación y mantiene el acceso hasta el final del periodo ya pagado, sin reembolsos automáticos.

Si Mercado Pago no está disponible o falla, se muestra el correo de soporte (`soporte@vie-app.co` por defecto) y se puede solicitar pago manual. Superadministración activa o extiende el plan desde `/plataforma`, activa o desactiva la prueba y ajusta su duración, cupo y días de aviso, y puede deshabilitar los pagos en línea en `/plataforma → Suscripciones`; el pago manual sigue disponible. La página pública de seguimiento sin sesión muestra solo el estado, la vigencia y la referencia manual; organización, conjunto, cuenta y precio se ven al entrar como administración. El detalle técnico, las variables y la prueba con túnel están en [`docs/suscripciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/suscripciones.md).

![Gestión de la suscripción del conjunto: estado, vigencia, pagos y plan Organización.](suscripcion-es.webp)

*Ejemplo de la app: Gestión de la suscripción del conjunto: estado, vigencia, pagos y plan Organización.*

![Página pública de venta con planes, prueba gratuita de 30 días y aviso de datos personales.](suscribirse-es.webp)

*Ejemplo de la app: Página pública de venta con planes, prueba gratuita de 30 días y aviso de datos personales.*

![Pagos manuales en /plataforma con solicitudes pendientes, activación de un mes e historial.](plataforma-pagos-manuales-es.webp)

*Ejemplo de la app: Pagos manuales en /plataforma con solicitudes pendientes, activación de un mes e historial.*

![Suscripción por CSV desde /plataforma: organización, archivo, vista previa y enlaces de cobro.](plataforma-suscripciones-csv-es.webp)

*Ejemplo de la app: Suscripción por CSV desde /plataforma: organización, archivo, vista previa y enlaces de cobro.*

## Soporte y perfil

- En `/admin/soporte` ves los reportes del conjunto y puedes reintentar los que quedaron `pendiente` o `error`.
- El botón flotante incluye **Asistente de soporte**, que responde dudas de uso con la wiki de VIE y enlaza a `/soporte` cuando no cubre la pregunta. La clave del proveedor se configura desde `/plataforma` o, para tu conjunto, desde `/admin/asistente`; se guarda cifrada y nunca se muestra. Ver [Asistente de soporte](asistente-de-soporte).
- En `/cuenta` (**Mi perfil**) actualizas tus datos y contactos, cambias tu clave, gestionas tu 2FA y, solo como administración, eliges el formato de los códigos generados del conjunto: **código de barras** (predeterminado) o **QR**. La elección se guarda en el conjunto y afecta todos los pases y reclamos del conjunto, incluidos los que crean, reemiten, comparten o descargan residentes, guardas y administración; el resto de los roles ve el formato actual sin control. Ver [Visitas](visitas) y [Paquetes](paquetes).

![Pantalla /admin/soporte con los reportes del conjunto y la acción para reintentar publicarlos.](admin-soporte-es.webp)

*Ejemplo de la app: Pantalla /admin/soporte con los reportes del conjunto y la acción para reintentar publicarlos.*

![Panel Uso y costos del asistente del conjunto con resumen, serie diaria, usuarios y clave propia.](admin-asistente-es.webp)

*Ejemplo de la app: Panel Uso y costos del asistente del conjunto con resumen, serie diaria, usuarios y clave propia.*

![Pantalla Mi perfil con datos, contactos, formato de códigos del conjunto, 2FA y cambio de clave.](cuenta-es.webp)

*Ejemplo de la app: Pantalla Mi perfil con datos, contactos, formato de códigos del conjunto, 2FA y cambio de clave.*

![Diálogo Asistente de soporte con respuesta, referencias a la wiki y una imagen de ejemplo de la app.](asistente-dialogo-es.webp)

*Ejemplo de la app: Diálogo Asistente de soporte con respuesta, referencias a la wiki y una imagen de ejemplo de la app.*
