# VIE — Vigilancia de Ingresos y Egresos

> **El control de acceso de tu conjunto, en un escaneo.**  
> Una app gratuita, libre y hecha con el corazón: mi tío es guarda y sé lo que es anotar de noche, bajo la lluvia, en una libreta que se acaba de mojar.

---

## 1. El problema

En la mayoría de conjuntos residenciales, la portería sigue siendo 100% manual:

- El guarda anota cada visitante en una **libreta física**: lenta, ilegible, fácil de perder.
- Cada ingreso implica **llamar al apartamento** y esperar que alguien conteste.
- **Cero trazabilidad**: ¿quién autorizó ese ingreso? ¿cuánto duró la visita? Nadie lo sabe con certeza.
- Los **paquetes** se acumulan sin foto ni acuse de recibo; cuando alguien dice «no lo recibí», la discusión es palabra contra palabra.
- La información queda en papel que **nadie audita**, y la seguridad del conjunto depende de la memoria y la letra del guarda de turno.

El resultado: riesgo de seguridad real, trabajo pesado e injusto para el guarda, y nula visibilidad para administración y consejo.

## 2. La solución

**VIE** digitaliza la portería del conjunto: visitas con un pase de un solo uso, paquetes con foto y acuse de recibo, piscina e historial consultable. Funciona en el navegador del celular o del computador de portería, sin instalar nada para el visitante.

### Visitas

1. El **residente** crea una visita con nombres y apellidos del visitante, asunto, identificación opcional, celular con WhatsApp, rol del visitante y vigencia (de 2 horas a 30 días).
2. La app genera un **pase de un solo uso** —**código de barras Code128** por defecto, o **QR** si quien lo genera es administración y lo eligió en su perfil— y un **código corto de 6 caracteres**.
3. El residente lo comparte por **WhatsApp** como imagen y texto (o descarga la imagen y la envía por donde prefiera). El visitante **no instala nada**: muestra la imagen en portería o dicta el código corto.
4. El **guarda** escanea el pase o digita el código corto y registra la **entrada**. Un segundo escaneo opcional marca la **salida** y calcula la duración. Si nadie marca la salida, la app la marca automáticamente al vencer el pase y lo deja anotado.

### Paquetes

1. El **guarda** registra el paquete con foto y, si existe, el número de guía escaneado o digitado. Lo asigna a un residente o lo registra para alguien **no registrado** con su celular, torre y apartamento.
2. El residente recibe el aviso en su app —y por correo o WhatsApp si el conjunto lo tiene configurado— con foto, descripción, código corto y **QR para reclamar**.
3. En portería, el residente muestra su QR. El guarda **ve la foto**, escanea y marca la entrega. Si la entrega se hizo con el **QR firmado de un residente registrado**, queda como **entrega segura**: ante una disputa exonera al celador. El código corto, la búsqueda por código, nombre, destino, guía, celular o descripción y la cédula y el QR de un no registrado son alternativas válidas, pero no exoneran igual, y la app pide al guarda una confirmación explícita antes de usarlas.
4. El residente **confirma la recepción** o marca «No lo recibí»; en ese caso el paquete queda en disputa para administración. Si no confirma en 30 días, se autoconfirma.

### Piscina

El rol de piscina registra entradas y salidas de adultos residentes, niños —siempre con su acompañante; ni entran ni salen solos— e invitados ligados a un residente padrino, y administración lo supervisa desde el historial.

## 3. Cómo funciona, por rol

### Residente
- Genera un pase por cada visita desde su celular.
- La visita incluye el rol del visitante: Visitante, Amigo o familiar, Domiciliario o mensajero, Trabajador o técnico, Servicio doméstico, Proveedor, Salud o cuidador, Paseador de mascotas u **Otro** con su detalle.
- Comparte el pase por WhatsApp —imagen y texto— o entrega el código corto. Sin llamadas, sin bajadas a portería, sin fotos de cédulas.
- Ve sus paquetes, recibe el aviso, confirma o disputa la entrega y consulta el estado de sus visitas.

### Guarda
- **Escaneo de entrada**: la app le muestra de un vistazo si el visitante está autorizado, a qué torre y apartamento va, con qué asunto y con qué rol.
- **Escaneo de salida (opcional, recomendado)**: marca la salida del visitante para tener control de la duración de la estancia.
- **Código corto como respaldo**: si el visitante no puede mostrar la imagen, el guarda digita el código alfanumérico equivalente. La cámara lee QR y códigos de barras.
- **Paquetes**: escanea la guía, registra con foto, consulta pendientes y entregados del día y entrega con QR, código o cédula.
- **Ingresos manuales y visitas activas**: registra quien llega sin pase y consulta quién está dentro y vigente.
- El pase **es de un solo uso**: la base solo permite una entrada y una salida por visita y una entrega por paquete.

### Visitante / domiciliario
- Recibe el pase —imagen o código corto—, llega, lo muestra, entra.
- **Cero fricción**: no descarga la app, no se registra, no crea cuentas.

### Administración y consejo
- Son los **supervisores de los datos del conjunto**: quién autorizó cada ingreso, nombre del visitante, torre, apartamento, hora de entrada y salida.
- Tienen el historial completo, filtrable y exportable a Excel, con control de ediciones: qué cambió, quién y cuándo.
- Administran las cuentas del conjunto, crean usuarios uno a uno o por CSV, asignan claves y pueden activar o desactivar cuentas.
- En **Mi perfil**, solo administración elige si los pases que genera salen como **código de barras** (por defecto) o como **QR**. El resto de las cuentas usa siempre código de barras; los visores leen ambos formatos.
- Los paquetes entregados se confirman, disputan y resuelven; las fotos de paquetes entregados se borran solas a los 30 días y los registros de visitas y paquetes se purgan a los 12 meses.

### Piscina
- El rol `piscina` registra quién está dentro del área: adultos residentes, niños con su acompañante e invitados con su padrino. La salida de un adulto cierra también a sus niños.

### Empresa de seguridad y organización
- Una instalación sirve a varias **organizaciones**, y cada organización tiene uno o varios **conjuntos**. La frontera de datos es el conjunto.
- Una empresa de seguridad, una inmobiliaria o la administración puede operar varios conjuntos: crea sus cuentas y administra la operación, mientras la administración y el consejo de cada conjunto conservan la supervisión de sus datos.
- La **superadministración de plataforma** crea organizaciones, conjuntos y administradores por invitación, y no ve visitas, paquetes, residentes ni piscina.

## 4. Objetivo · Propósito · Impacto

| | |
|---|---|
| **Objetivo** | Digitalizar y fortalecer el control de ingresos y egresos en conjuntos residenciales, con tecnología accesible para porterías de cualquier presupuesto. |
| **Propósito** | Un proyecto **social y open source** con dos motores: mejorar el portafolio profesional de quien lo desarrolla y, sobre todo, **hacerle la vida más fácil a los guardas** — los primeros en servir y los últimos en ser escuchados. Esta app nació por mi tío, que es guarda. Es una app hecha con el corazón. |
| **Impacto** | - **Seguridad**: trazabilidad de quién entra, quién autorizó, cuánto duró la visita y con qué evidencia se entregó cada paquete.<br>- **Dignidad laboral**: menos carga manual para el guarda, menos error humano.<br>- **Comunidad**: residentes con control real sobre quién accede a su hogar y sobre sus paquetes.<br>- **Software libre**: licencia MIT; cualquier conjunto puede copiarlo, forkearlo, adaptarlo, mejorarlo y autoalojarlo gratis, sin licencias propietarias. La suscripción del servicio alojado en `vie-app.co` financia el alojamiento, el mantenimiento y el desarrollo continuo; no compra el código ni encierra los datos. |

## 5. Lo que hace hoy

- **Visitas**: pase de un solo uso en **QR o código de barras** (administración elige el formato; por defecto barras) y **código corto** de 6 caracteres; vigencia de 2 horas a 30 días; entrada y salida con cálculo de duración; salida automática al vencer; visitas activas consultables.
- **Roles del visitante**: Visitante, Amigo o familiar, Domiciliario o mensajero, Trabajador o técnico, Servicio doméstico, Proveedor, Salud o cuidador, Paseador de mascotas y «Otro» con detalle editable.
- **Paquetes**: registro con foto comprimida en el navegador, guía escaneada o digitada, aviso al residente, QR de reclamo, entrega verificada por QR firmado, confirmación o disputa, autoconfirmación a los 30 días, paquetes para no registrados y asignación posterior a residente.
- **Recordatorios de paquetes**: aviso al registrarlo y recordatorio cada 3 días mientras siga en portería, por **correo** y por **WhatsApp** (Twilio, apagado por defecto y con costo por mensaje). Sin canal configurado, no se envía.
- **Piscina**: entradas y salidas de adultos, niños con acompañante e invitados con padrino; lista de «en la piscina ahora» con buscador.
- **Administración**: métricas del día, cuentas por formulario o CSV, historial filtrable de ingresos, paquetes y piscina, exportación a Excel, control de ediciones, reemisión de pases y envío por WhatsApp.
- **Soporte**: cualquier cuenta autenticada envía reportes de error, sugerencia u otro con hasta 4 imágenes o videos. El reporte incluye conjunto, rol, pantalla y versión, y se publica como issue público de GitHub; el formulario exige consentimiento.
- **Organizaciones y conjuntos**: varias organizaciones y conjuntos en una instalación, con datos aislados por conjunto y login con código de conjunto más usuario.
- **Landing y suscripciones**: la portada pública presenta VIE, enlaza al login y a la venta, y explica que el código es open source. La suscripción mensual por conjunto se paga con Mercado Pago en COP (con renovación automática y webhook firmado) o se gestiona manualmente; al confirmarse el pago se crean las credenciales del conjunto y de su administración, con límite configurable de cuentas y periodo de gracia. El plan Organización permite comprar conjuntos adicionales para una misma organización hasta el tope configurable. Si la suscripción vence, los datos se conservan 6 meses. El servicio alojado se sostiene con esa suscripción; el autoalojamiento sigue siendo gratuito.
- **Seguridad**: claves con bcrypt, sesiones firmadas, segundo factor TOTP obligatorio para administración y plataforma, limitador de intentos, cabeceras de seguridad, fotos sin EXIF, respaldos verificados y retención automática.
- **Cámara**: escaneo de QR y códigos de barras en el navegador, zoom hasta 10× en los visores de portería, selector de cámara y restauración experimental con IA desactivada por defecto.
- **PWA**: se usa desde el navegador y se puede instalar en el celular; sin bundler ni framework.

## 6. Adopción y plan de contingencia

VIE no llega a imponerse: llega a **acompañar**.

- **Acuerdo con la administración**: la app se implementa solo con el visto bueno de administración y consejo, dueños de la supervisión de los datos del conjunto. Si la opera una empresa de seguridad, la organización la administra y el conjunto conserva sus datos.
- **Periodo de acostumbramiento**: durante la transición, el guarda puede **digitar manualmente** todos los datos de quien ingresa si el visitante no trae pase o el residente no usa la app. Nadie queda por fuera.
- **Plan B garantizado**: si la app falla, se vuelve —sin drama— al método de siempre: llamar al apartamento y anotar. Cero costo, cero dependencia de un proveedor.
- **Mejora continua por la comunidad**: al ser gratuita y open source, VIE puede ser **mejorada y corregida por la comunidad**. Cualquier desarrollador puede reportar problemas, proponer soluciones y contribuir código — la app evoluciona al ritmo de quienes la usan, no al ritmo de un proveedor.

## 7. Privacidad y seguridad

- **Datos mínimos**: solo lo necesario para autorizar un ingreso. Nada de perfiles, publicidad ni venta de datos. El visitante no crea cuenta y la identificación es opcional.
- **Pase de un solo uso**: los códigos QR van firmados con HMAC y el servidor valida firma, vigencia y estado; la base solo permite una entrada y una salida por visita y una entrega por paquete. Los códigos de barras usan el código corto con marca de tiempo y son una alternativa válida para escanear, aunque en paquetes no equivalen a la entrega segura por QR.
- **Acceso controlado**: los datos se filtran por conjunto, por rol y por propietario. Un guarda o administrador de otro conjunto no ve datos ajenos.
- **Segundo factor**: administración y plataforma exigen TOTP; los demás roles lo pueden activar.
- **Retención**: las fotos de paquetes entregados se borran a los 30 días; las visitas y paquetes terminales se purgan a los 12 meses por defecto.
- **Open source = auditorable**: cualquiera puede revisar el código y verificar qué hace con los datos. El código está en [github.com/mapacho314/VIE](https://github.com/mapacho314/VIE) bajo licencia MIT. La transparencia es la mejor política de privacidad.

## 8. Roadmap futuro

Lo que ya está en la app —visitas, paquetes, piscina, historial, multi-conjunto— queda arriba. Lo que sigue:

- **Biometría en portería**: si el celular de portería soporta huella, registrar la huella de quien recibe un paquete; o conectarse a un **lector profesional** externo.
- **Reportes y estadísticas** más completos para administración y consejo, más allá del dashboard y la exportación a Excel actuales.

## 9. Tecnología (visión breve)

- **Backend**: Python con FastAPI y SQLAlchemy; SQLite en local y Postgres en producción.
- **Frontend**: Jinja2 y JavaScript vanilla, sin framework ni paso de build; PWA instalable en el celular. Pensada para los celulares económicos que suelen haber en portería.
- **Despliegue**: Railway en plan gratuito, con Postgres y HTTPS incluidos para que la cámara funcione. El correo SMTP exige el plan Pro o superior.
- **Calidad**: pruebas con pytest, análisis de dependencias con pip-audit y CodeQL; CI en cada push y PR.
- Arquitectura simple y mantenible por la comunidad, priorizando **funcionar sin fricción** sobre promesas de features infinitas.

## 10. Llamado a la acción

VIE es **gratuita, libre y comunitaria**: el código es MIT y se puede autoalojar sin pagar. El servicio alojado en `vie-app.co` se sostiene con una suscripción mensual por conjunto. Estamos buscando el **conjunto piloto** donde nacer, crecer y demostrar que la seguridad residencial no necesita presupuestos gigantes: necesita buena tecnología, hecha por gente que conoce el problema de cerca.

**¿Tienes un conjunto, una empresa de seguridad o una administración dispuesta a probarlo? Hablemos.**

---

*VIE: porque quien cuida la puerta merece mejores herramientas.*
