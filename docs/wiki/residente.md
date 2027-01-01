**Idioma / Language:** Español | [English](residente-en) | [Português](residente-pt) | [Français](residente-fr)

# Residente

**Ejemplos de la app:** cada funcionalidad descrita incluye capturas reales de la app en este idioma; el asistente de soporte puede devolverlas en sus respuestas.

La cuenta de residente entra por `/login` con el código del conjunto y su usuario. En `/residente` están la **Mi residencia**, **Nueva visita**, **Mis visitas**, **Mis paquetes** y los paquetes en portería.

## Visitas

Las listas **Mis visitas** y **Mis paquetes** se paginan de 25 en 25: muestran el total de resultados, «Página X de Y» y un salto directo a la página; al cambiar de página vuelven a la sección de la lista.

1. En **Nueva visita** escribe nombres y apellidos del visitante por separado, el asunto, el **rol del visitante**, la identificación (opcional) y el contacto: celular móvil con WhatsApp o **correo electrónico**. Cuando eliges el rol **Domiciliario o mensajero**, la pantalla marca **Celular (WhatsApp)** y **Correo del visitante** como **Opcional** y cambia la ayuda de cada campo; ambos pueden quedar vacíos para que descargues la imagen del pase y la envíes por el chat de la app de domicilios (como Rappi). En el resto de roles se exige al menos un celular móvil con WhatsApp o un correo.
2. Elige la vigencia: de 1 a 24 horas (si eliges **Domiciliario o mensajero** sin haber cambiado la vigencia, la pantalla sugiere `2` horas), o una visita extendida de 2 a 30 días para familia de visita o remodelaciones.
3. Al guardar recibes el pase con un QR o código de barras (la imagen PNG incluye código corto, destino y vigencia local, sin datos personales), un código corto de 6 caracteres y las acciones de envío. Si indicaste correo y el canal de correo del conjunto está activo, la app encola el envío por correo SMTP en segundo plano; verás el estado (`programado`, `desactivado`, `sin_configurar`, `sin_contacto` o, si se alcanzó el cupo al crear, `limitado`). **Programado** significa encolado, no entrega confirmada.
4. Puedes **Descargar imagen** (descarga el PNG desde el servidor en Android y escritorio; en iPhone abre la hoja nativa de archivo para elegir «Guardar imagen» en Fotos y adjuntarla en apps de domicilios), **Compartir pase** (abre la hoja del sistema con imagen y texto para cualquier app; lo hace el navegador, no el servidor), **Copiar código** o **Reenviar por correo** al correo guardado mientras esté `programado`. El envío por correo es del servidor y no acepta otra dirección distinta de la guardada.
5. Mientras la visita esté `pendiente` puedes cancelarla. En **Mis visitas** (en formato tarjetas en móvil) puedes usar **Ver código** o **Descargar imagen** directamente mientras siga `pendiente` o `dentro`; una visita `pendiente` cuyo pase ya venció se muestra como `vencida` y no ofrece acciones de pase ni cancelar. Con **Corregir contacto** en la tarjeta del pase cambias el correo o el celular de una visita activa sin cancelarla; la ayuda visible y la marca **Opcional** siguen el rol guardado de la visita. La corrección no envía el pase automáticamente y debes usar después **Reenviar por correo**.
6. El pase es de un solo uso para la entrada. Un segundo escaneo marca la salida; si nadie la marca, la app cierra la visita automáticamente al vencer la vigencia.

El rol del visitante se elige entre Visitante, Amigo o familiar, Domiciliario o mensajero, Trabajador o técnico, Servicio doméstico, Proveedor, Salud o cuidador, Paseador de mascotas y **Otro** (con un detalle de hasta 60 caracteres). El rol solo clasifica la visita; no cambia permisos ni el flujo del pase. Detalle en [Visitas](visitas).

El correo del visitante se guarda cifrado como PII junto con su hash. Solo tú lo ves y lo corriges en tus visitas activas; el guarda no ve la dirección de las visitas que creas como residente (ve si hay correo y el estado) y el guarda o la administración pueden editar el correo en ingresos manuales según sus reglas. El reenvío por correo y el envío automático comparten un cupo en memoria de la instancia: si el proceso se reinicia no hay reintento automático y los cupos se reinician; puedes reenviar manualmente mientras la visita siga activa.

En la nueva visita el número de documento es opcional y, si lo escribes, queda como referencia manual: el residente no suele tener el documento físico del visitante. Si tienes cámara, también puedes escanear el código del documento. Ver [Documentos de identidad](documentos-de-identidad).

![Pantalla /residente con el formulario Nueva visita y el rol Domiciliario o mensajero seleccionado; Celular y Correo aparecen marcados como Opcional.](residente-es.webp)

*Ejemplo de la app: Pantalla /residente con el formulario Nueva visita y el rol Domiciliario o mensajero seleccionado; Celular y Correo aparecen marcados como Opcional.*

![Pase de visita listo con código QR o de barras, código corto, vigencia y acciones para compartir o reenviar.](residente-pase-es.webp)

*Ejemplo de la app: Pase de visita listo con código QR o de barras, código corto, vigencia y acciones para compartir o reenviar.*

![Lista Mis visitas con una visita pendiente vigente y una visita vencida; la vencida no ofrece acciones.](residente-visitas-es.webp)

*Ejemplo de la app: Lista Mis visitas con una visita pendiente vigente y una visita vencida; la vencida no ofrece acciones.*

## Paquetes

- Cuando llega un paquete con tu cuenta, la app te avisa y lo muestra en **Paquetes en portería** con foto, descripción, código corto y el QR o código de barras para reclamarlo.
- **Aviso:** si tu cuenta tiene correo o celular móvil con WhatsApp y el canal está activo, recibes el aviso por correo y, si Twilio WhatsApp está activo y tu cuenta tiene celular, también por WhatsApp. El aviso incluye las instrucciones y siempre tu QR firmado; si el conjunto usa código de barras, además el Code128 del código corto. Tu QR firmado se envía solo a los contactos de tu cuenta, nunca a una dirección indicada por el guarda.
- **URL pública de reclamo:** `/reclamo/<token>` (y su imagen) muestra el código y las instrucciones sin iniciar sesión. Es equivalente a tu QR: solo sirve mientras el paquete esté en portería, no muestra nombre, documento, correo, celular ni foto, y no se indexa ni se cachea.
- Si un paquete en portería no tiene código corto al cargarse la lista, la tarjeta muestra un aviso traducido en lugar de la imagen del código; el resto de paquetes sigue disponible.
- En portería presentas tu QR (entrega segura) o tu código. Al entregar el guarda registra la entrega.
- Después de la entrega, en **Mis paquetes** puedes **confirmar la recepción** o marcar **No lo recibí**. Si marcas que no lo recibiste, el paquete pasa a `disputa` para que administración y portería lo revisen.
- Si no confirmas ni disputas en 30 días, el paquete se autoconfirma. Mientras estén pendientes de confirmar, la app muestra un recordatorio con los días restantes; puedes cerrarlo con la ✕, pero vuelve a aparecer en la siguiente carga mientras queden paquetes por confirmar.
- En una disputa ves el resultado, pero no el número ni la firma del documento de quien reclamó.

En **Mis paquetes** ves los estados del paquete y confirmas o disputas la entrega. El alta y los avisos de paquetes siguen usando los canales activos de tu cuenta; el reenvío manual del pase de un paquete por correo se hace al contacto guardado, nunca a una dirección libre. El proceso completo está en [Paquetes](paquetes).

![Lista Mis paquetes con estados, método de entrega y botones para confirmar la recepción o marcar No lo recibí.](residente-paquetes-es.webp)

*Ejemplo de la app: Lista Mis paquetes con estados, método de entrega y botones para confirmar la recepción o marcar No lo recibí.*

![Página pública de reclamo con el código del paquete y las instrucciones para retirarlo sin iniciar sesión.](reclamo-paquete-es.webp)

*Ejemplo de la app: Página pública de reclamo con el código del paquete y las instrucciones para retirarlo sin iniciar sesión.*

## Perfil y códigos

En **Mi perfil** (`/cuenta`) actualizas tus datos, celular y correo, cambias tu clave y activas la verificación en dos pasos (opcional para residente). El celular (móvil con WhatsApp) y el correo son opcionales; si los registras, recibes los avisos de paquetes en los canales activos de tu cuenta. El correo de tu cuenta no se usa como correo del visitante: el del visitante se indica en cada visita y vive en la visita.

El formato de los códigos del conjunto lo decide administración: aplica a todos los pases de visita y reclamos de paquete del conjunto, incluidos los que generas, compartes o descargas, y es el mismo para residentes, guardas y administración. En `/cuenta` ves el formato actual sin control para cambiarlo. Los visores de portería aceptan tanto código de barras como QR.

![Pantalla Mi perfil con datos, contactos, formato de códigos del conjunto, 2FA y cambio de clave.](cuenta-es.webp)

*Ejemplo de la app: Pantalla Mi perfil con datos, contactos, formato de códigos del conjunto, 2FA y cambio de clave.*

## Soporte

Cualquier cuenta autenticada puede abrir `/soporte` y enviar un reporte con capturas o un video corto. Ver [Soporte](soporte).

![Formulario /soporte para enviar un error, sugerencia u otro reporte con adjuntos y consentimiento.](soporte-es.webp)

*Ejemplo de la app: Formulario /soporte para enviar un error, sugerencia u otro reporte con adjuntos y consentimiento.*

## Torre y etiquetas configurables

Las etiquetas de tu residencia, pases y destinos las define administración en `/admin`. Si el conjunto no usa torre, tu residencia solo requiere apartamento y los formularios ocultan la torre; si tu cuenta conserva una torre histórica, las vistas y pases la siguen mostrando. El formato de destino en los pases usa las etiquetas configuradas. Ver [`docs/configuracion-conjunto.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto.md).

![Configuración del conjunto en /admin: uso de torre, etiquetas de torre y apartamento, zona horaria y canales.](admin-configuracion-es.webp)

*Ejemplo de la app: Configuración del conjunto en /admin: uso de torre, etiquetas de torre y apartamento, zona horaria y canales.*
