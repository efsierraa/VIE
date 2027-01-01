**Idioma / Language:** Español | [English](Home-en) | [Português](Home-pt) | [Français](Home-fr)

# VIE — documentación de usuario

**Ejemplos de la app:** cada funcionalidad descrita incluye capturas reales de la app en este idioma; el asistente de soporte puede devolverlas en sus respuestas.

VIE es una app para la portería de conjuntos residenciales: visitas con pase QR, paquetes con foto y reclamo, piscina, cuentas y soporte. Esta wiki explica cómo se usa y cómo se opera la app, organizada por rol y por módulo.

Para instalar, desarrollar, desplegar, respaldar o auditar seguridad, consulta el [README del repositorio](https://github.com/mapacho314/VIE#readme) y la carpeta [`docs/`](https://github.com/mapacho314/VIE/tree/main/docs). El alcance de esta wiki frente a la documentación técnica está en [qué se publica aquí](#qué-se-publica-aquí).

![Menú flotante de la app con las secciones del rol, Asistente de soporte y Acerca de.](home-menu-es.webp)

*Ejemplo de la app: Menú flotante de la app con las secciones del rol, Asistente de soporte y Acerca de.*

## Por rol

| Rol | Qué hace | Página |
|---|---|---|
| **Guarda** | Registra ingresos y salidas de visitas, entrega paquetes y atiende disputas desde portería. | [Guarda](guarda) |
| **Administración y consejo** | Administra cuentas, supervisa el historial, controla ediciones, reemite pases y gestiona soporte. | [Administración](administracion) |
| **Administración multi conjunto** | Opera varios conjuntos de una misma organización con una sola cuenta (`org_admin`), un solo 2FA y un selector en la cabecera. | [Multi conjunto](multi-conjunto) |
| **Residente** | Crea pases de visita, comparte el código con su visitante y confirma o disputa sus paquetes. | [Residente](residente) |
| **Empresa de seguridad y plataforma** | Opera varios conjuntos: organizaciones, conjuntos, cuentas y configuración de mensajes. | [Empresa de seguridad](empresa-de-seguridad) |

![Pantalla /guarda para escanear pases de visita con lector USB o cámara, elegir Entrada o Salida y ver visitas activas.](guarda-visitas-es.webp)

*Ejemplo de la app: Pantalla /guarda para escanear pases de visita con lector USB o cámara, elegir Entrada o Salida y ver visitas activas.*

![Panel /admin con disputas abiertas, métricas del día, acceso al asistente y tarjeta de paquetes por CSV.](admin-inicio-es.webp)

*Ejemplo de la app: Panel /admin con disputas abiertas, métricas del día, acceso al asistente y tarjeta de paquetes por CSV.*

![Pantalla /residente con paquetes en portería, el formulario Nueva visita y Mis visitas.](residente-es.webp)

*Ejemplo de la app: Pantalla /residente con paquetes en portería, el formulario Nueva visita y Mis visitas.*

![Panel /plataforma del superadministrador con organizaciones, conjuntos y buscador.](plataforma-es.webp)

*Ejemplo de la app: Panel /plataforma del superadministrador con organizaciones, conjuntos y buscador.*

## Por módulo

| Módulo | Qué cubre | Página |
|---|---|---|
| **Visitas QR** | Pase de un solo uso, entrada y salida, visitas activas, edición y cierre automático. | [Visitas](visitas) |
| **Paquetes** | Recepción con foto, aviso al residente, entrega segura por QR, disputas, autoconfirmación e importación CSV de paquetes recibidos durante una caída. | [Paquetes](paquetes) |
| **Piscina** | Entradas y salidas de adultos, niños e invitados, con acompañante obligatorio. | [Piscina](piscina) |
| **Cuentas e invitaciones** | Alta de cuentas, invitaciones de 72 horas, contraseñas, 2FA y permisos por rol. | [Cuentas](cuentas) |
| **Suscripciones** | Compra, prueba gratuita de 30 días, activación, renovación, gracia y pago manual del servicio alojado; el código sigue siendo MIT y autoalojable. | [Administración](administracion) |
| **Soporte** | Reportes con capturas o video que se publican como issues de GitHub. | [Soporte](soporte) |
| **Asistente de soporte** | Preguntas de uso respondidas solo con la wiki, con voz, fotos opcionales, referencias, límite diario, clave del proveedor configurable en plataforma y borrador para Soporte. | [Asistente de soporte](asistente-de-soporte) |
| **Documentos de identidad** | Tipos por país: Colombia por código o foto; México, Estados Unidos, Canadá y Brasil con número manual y foto de soporte (incluido `PID` en Canadá). | [Documentos de identidad](documentos-de-identidad) |

![Pase de visita listo con código QR o de barras, código corto, vigencia y acciones para compartir o reenviar.](residente-pase-es.webp)

*Ejemplo de la app: Pase de visita listo con código QR o de barras, código corto, vigencia y acciones para compartir o reenviar.*

![Pantalla /guarda/paquetes con la tarjeta Escanear código y la lista de paquetes pendientes en portería.](guarda-paquetes-es.webp)

*Ejemplo de la app: Pantalla /guarda/paquetes con la tarjeta Escanear código y la lista de paquetes pendientes en portería.*

![Pantalla /piscina con los grupos actualmente en la piscina, búsqueda y el botón Salir con sus niños.](piscina-ahora-es.webp)

*Ejemplo de la app: Pantalla /piscina con los grupos actualmente en la piscina, búsqueda y el botón Salir con sus niños.*

![Pantalla /admin/cuentas con el alta de una cuenta y la importación de usuarios desde CSV.](admin-cuentas-es.webp)

*Ejemplo de la app: Pantalla /admin/cuentas con el alta de una cuenta y la importación de usuarios desde CSV.*

![Página pública de venta con planes, prueba gratuita de 30 días y aviso de datos personales.](suscribirse-es.webp)

*Ejemplo de la app: Página pública de venta con planes, prueba gratuita de 30 días y aviso de datos personales.*

![Formulario /soporte para enviar un error, sugerencia u otro reporte con adjuntos y consentimiento.](soporte-es.webp)

*Ejemplo de la app: Formulario /soporte para enviar un error, sugerencia u otro reporte con adjuntos y consentimiento.*

![Diálogo Asistente de soporte con respuesta, referencias a la wiki y una imagen de ejemplo de la app.](asistente-dialogo-es.webp)

*Ejemplo de la app: Diálogo Asistente de soporte con respuesta, referencias a la wiki y una imagen de ejemplo de la app.*

![Campo de identificación con tipo de documento, número y opciones para recibir el documento por código, foto o número manual.](documento-campo-es.webp)

*Ejemplo de la app: Campo de identificación con tipo de documento, número y opciones para recibir el documento por código, foto o número manual.*

## Límites de uso y mensajes frecuentes

- `429` con `Retry-After`: la app recibió demasiadas solicitudes en poco tiempo desde tu conexión o superaste los intentos permitidos en una ruta protegida (por ejemplo, el código 2FA). Espera los segundos que indica `Retry-After` y vuelve a intentar; no sigas enviando solicitudes.
- `413`: el envío supera el tamaño máximo permitido. Si ocurre al enviar un reporte de soporte, revisa que los adjuntos no superen 25 MB en total.

## Dispositivos y requisitos

VIE se usa desde el navegador, sin instalar apps para residentes ni visitantes.

- **Celular:** navegador actualizado; Android con Chrome, Edge o Firefox, e iPhone o iPad con Safari. La cámara exige HTTPS y permiso del navegador. En Android se puede instalar como app (PWA).
- **Computador:** portería y administración funcionan en el navegador (Chrome, Edge, Firefox o Safari actualizado).
- **Mejor desempeño en portería:** cámara web 1080p y lector USB o Bluetooth de códigos de barras en modo teclado (envía el código como teclado y termina con Enter o Tab). La cámara lee QR y códigos de barras; el código corto se puede digitar como respaldo.
- Un lector que solo use USB-COM/serie o HID POS no se puede leer: necesita modo teclado o la cámara.

![Pantalla /guarda para escanear pases de visita con lector USB o cámara, elegir Entrada o Salida y ver visitas activas.](guarda-visitas-es.webp)

*Ejemplo de la app: Pantalla /guarda para escanear pases de visita con lector USB o cámara, elegir Entrada o Salida y ver visitas activas.*

## Idioma de la interfaz

La cabecera incluye un selector con banderas (una bandera híbrida de Colombia y México para español, Estados Unidos para inglés, Brasil para portugués y Canadá para francés) y las siglas **ES**, **EN**, **PT** y **FR**. La interfaz está disponible en español neutral de Latinoamérica (LATAM), inglés de Estados Unidos, portugués de Brasil y francés de Canadá. El español es neutral de Latinoamérica (LATAM), no de España. Al elegir una opción, la pantalla se recarga en el idioma elegido sin cambiar de ruta y la preferencia queda guardada en este navegador durante un año y, si la sesión está iniciada, también en la cuenta para los avisos de paquetes y las invitaciones; el español es el idioma por defecto. El selector funciona con teclado y lector de pantalla, y el idioma activo queda resaltado.

![Inicio de sesión con código del conjunto, usuario, clave y selector de idioma en la cabecera.](login-es.webp)

*Ejemplo de la app: Inicio de sesión con código del conjunto, usuario, clave y selector de idioma en la cabecera.*

## Qué se publica aquí

- **En esta wiki:** flujos de usuario y operación por rol y por módulo, estados, requisitos, mensajes visibles, configuración operativa de alto nivel y reglas de negocio.
- **Solo en el repositorio:** desarrollo y arquitectura, despliegue, variables de entorno, respaldos y restauración, seguridad y auditoría, evidencia de QA, experimentos y configuración detallada de proveedores (SMTP, Twilio, token de GitHub).
- **Regla de actualización:** las páginas fuente viven en `docs/wiki/` del repositorio y se publican con un workflow al integrar cambios en `main`. Los cambios se hacen por PR en el repositorio; editar una página directamente en GitHub se sobrescribe en la siguiente sincronización. Detalle en [wiki-publicacion.md](https://github.com/mapacho314/VIE/blob/main/docs/wiki-publicacion.md).
