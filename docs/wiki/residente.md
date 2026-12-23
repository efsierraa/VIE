**Idioma / Language:** Español | [English](residente-en) | [Português](residente-pt) | [Français](residente-fr)

# Residente

La cuenta de residente entra por `/login` con el código del conjunto y su usuario. En `/residente` están la **Mi residencia**, **Nueva visita**, **Mis visitas**, **Mis paquetes** y los paquetes en portería.

## Visitas

1. En **Nueva visita** escribe nombres y apellidos del visitante por separado, el asunto, el celular del visitante (obligatorio, móvil con WhatsApp), el rol del visitante y, si lo tienes, la identificación.
2. Elige la vigencia: de 1 a 24 horas, o una visita extendida de 2 a 30 días para familia de visita o remodelaciones.
3. Al guardar recibes el pase para compartirlo por WhatsApp (imagen y texto) con un QR o código de barras y un código corto de 6 caracteres.
4. Mientras la visita esté `pendiente` puedes cancelarla. Si el visitante pierde el pase, puedes volver a mostrarlo en **Mis visitas** si sigue `pendiente` o `dentro`.
5. El pase es de un solo uso para la entrada. Un segundo escaneo marca la salida; si nadie la marca, la app cierra la visita automáticamente al vencer la vigencia.

El rol del visitante se elige entre Visitante, Amigo o familiar, Domiciliario o mensajero, Trabajador o técnico, Servicio doméstico, Proveedor, Salud o cuidador, Paseador de mascotas y **Otro** (con un detalle de hasta 60 caracteres). El rol solo clasifica la visita; no cambia permisos ni el flujo del pase. Detalle en [Visitas](visitas).

En la nueva visita el número de documento es opcional y, si lo escribes, queda como referencia manual: el residente no suele tener el documento físico del visitante. Si tienes cámara, también puedes escanear el código del documento. Ver [Documentos de identidad](documentos-de-identidad).

## Paquetes

- Cuando llega un paquete con tu cuenta, la app te avisa y lo muestra en **Paquetes en portería** con foto, descripción, código corto y el QR o código de barras para reclamarlo.
- **Aviso:** si tu cuenta tiene correo o celular móvil con WhatsApp y el canal está activo, recibes el aviso por correo y, si Twilio WhatsApp está activo y tu cuenta tiene celular, también por WhatsApp. El aviso incluye las instrucciones y siempre tu QR firmado; si el conjunto usa código de barras, además el Code128 del código corto. Tu QR firmado se envía solo a los contactos de tu cuenta, nunca a una dirección indicada por el guarda.
- **URL pública de reclamo:** `/reclamo/<token>` (y su imagen) muestra el código y las instrucciones sin iniciar sesión. Es equivalente a tu QR: solo sirve mientras el paquete esté en portería, no muestra nombre, documento, correo, celular ni foto, y no se indexa ni se cachea.
- Si un paquete en portería no tiene código corto al cargarse la lista, la tarjeta muestra un aviso traducido en lugar de la imagen del código; el resto de paquetes sigue disponible.
- En portería presentas tu QR (entrega segura) o tu código. Al entregar el guarda registra la entrega.
- Después de la entrega, en **Mis paquetes** puedes **confirmar la recepción** o marcar **No lo recibí**. Si marcas que no lo recibiste, el paquete pasa a `disputa` para que administración y portería lo revisen.
- Si no confirmas ni disputas en 30 días, el paquete se autoconfirma. Mientras estén pendientes de confirmar, la app muestra un recordatorio con los días restantes; puedes cerrarlo con la ✕, pero vuelve a aparecer en la siguiente carga mientras queden paquetes por confirmar.
- En una disputa ves el resultado, pero no el número ni la firma del documento de quien reclamó.

El proceso completo está en [Paquetes](paquetes).

## Perfil y códigos

En **Mi perfil** (`/cuenta`) actualizas tus datos, celular y correo, cambias tu clave y activas la verificación en dos pasos (opcional para residente). El celular (móvil con WhatsApp) y el correo son opcionales; si los registras, recibes los avisos de paquetes en los canales activos de tu cuenta.

El formato de los códigos del conjunto lo decide administración: aplica a todos los pases de visita y reclamos de paquete del conjunto, incluidos los que generas, compartes o descargas, y es el mismo para residentes, guardas y administración. En `/cuenta` ves el formato actual sin control para cambiarlo. Los visores de portería aceptan tanto código de barras como QR.

## Soporte

Cualquier cuenta autenticada puede abrir `/soporte` y enviar un reporte con capturas o un video corto. Ver [Soporte](soporte).

## Torre y etiquetas configurables

Las etiquetas de tu residencia, pases y destinos las define administración en `/admin`. Si el conjunto no usa torre, tu residencia solo requiere apartamento y los formularios ocultan la torre; si tu cuenta conserva una torre histórica, las vistas y pases la siguen mostrando. El formato de destino en los pases usa las etiquetas configuradas. Ver [`docs/configuracion-conjunto.md`](https://github.com/efsierraa/VIE/blob/main/docs/configuracion-conjunto.md).
