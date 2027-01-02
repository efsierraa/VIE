**Idioma / Language:** Español | [English](guarda-en) | [Português](guarda-pt) | [Français](guarda-fr)

# Guarda

**Ejemplos de la app:** cada funcionalidad descrita incluye capturas reales de la app en este idioma; el asistente de soporte puede devolverlas en sus respuestas.

La cuenta de guarda trabaja en la portería de un conjunto. Tiene dos pantallas principales: `/guarda` para visitas y `/guarda/paquetes` para paquetes. La cuenta del rol `piscina` usa `/piscina` (ver [Piscina](piscina)).

## Portería: visitas

- **Escanear pase:** en `/guarda` elige el modo **Entrada** o **Salida**, escanea el código con el lector USB (predeterminado) o con la cámara, o digita el código corto de 6 caracteres. El servidor registra la entrada o la salida.
- **Lector USB:** funciona con lectores que emulan teclado. La lectura se procesa aunque el foco no esté en el campo. Si la cámara está abierta, se detiene al llegar la lectura.
- **Cámara:** lee QR y códigos de barras. Sigue la cámara elegida en **Configuración de cámara**; si la guardada no está disponible, usa la automática y lo avisa. Si el servidor rechaza el código (4xx), la cámara se cierra y el error queda a la vista; si falla la red o hay un 5xx, puedes reintentar con la cámara abierta. Con **Estabilización por ráfaga** activa (opción activada por defecto en **Configuración de cámara**), cada intento usa una ráfaga corta de cuadros alineados para leer QR y códigos de barras.
- **Entrada manual:** registra a quien no trae pase. Pide nombres y apellidos separados, asunto, **al menos un contacto válido** (celular móvil con WhatsApp o correo electrónico), rol del visitante y, si aplica, identificación. El correo es opcional si hay móvil con WhatsApp; el móvil es opcional si hay correo. Si el documento no tiene código legible, la foto de soporte es obligatoria y la evidencia documental del ingreso manual se conserva. Si indicas correo y el canal de correo está activo, el pase se encola por correo al registrar la entrada.
- **Visitas activas:** consulta quién está dentro y vigente, con buscador y paginación. La lista muestra el total de resultados, «Página X de Y» y salto directo, conserva el texto buscado y vuelve a su sección al cambiar de página.
- **Pase de visita y reenvío:** la tarjeta del pase muestra la imagen PNG con código, destino y vigencia (sin PII), el código corto y el estado del correo (`programado`, encolado en segundo plano y no entrega confirmada; `desactivado`; `sin_configurar`; `sin_contacto`; o `limitado` al crear por cupo). **Descargar imagen** descarga el PNG autenticado; **Compartir pase** abre la hoja de compartir del navegador; **Copiar código** copia el código corto; **Reenviar por correo** envía el pase solo al correo guardado mientras el estado sea `programado`. El guarda no ve la dirección de una visita creada por un residente: ve si tiene correo y el estado del aviso, y puede reenviar sin verla. En un ingreso manual propio dentro de la hora de edición sí ve y corrige el correo.
- **Editar ingreso manual:** puedes corregir tus propios ingresos manuales mientras sigan `pendiente` vigentes o `dentro`, durante los primeros 60 minutos, incluidos el celular y el correo del visitante. Debe quedar al menos un contacto válido. Una visita manual con salida registrada, cancelada o `pendiente` vencida queda congelada. El control de ediciones registra «correo actualizado» o «correo eliminado» sin el valor.
- **Cierre automático:** si nadie marca la salida, la visita `dentro` pasa a `finalizada` cuando vence el pase y queda con la nota «salida automática».

Los detalles del pase, los estados y los roles del visitante están en [Visitas](visitas). Los límites de los reenvíos por correo y el alcance de los canales están en [`docs/integraciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/integraciones.md).

![Pantalla /guarda para escanear pases de visita con lector USB o cámara, elegir Entrada o Salida y ver visitas activas.](guarda-visitas-es.webp)

*Ejemplo de la app: Pantalla /guarda para escanear pases de visita con lector USB o cámara, elegir Entrada o Salida y ver visitas activas.*

![Resultado de escanear un pase: la app confirma la entrada registrada del visitante y su destino.](guarda-visita-resultado-es.webp)

*Ejemplo de la app: Resultado de escanear un pase: la app confirma la entrada registrada del visitante y su destino.*

![Tarjeta del pase de visita en portería con código, estado del correo y acciones para compartir, reenviar o descargar.](guarda-pase-es.webp)

*Ejemplo de la app: Tarjeta del pase de visita en portería con código, estado del correo y acciones para compartir, reenviar o descargar.*

![Formulario de ingreso manual en portería con datos del visitante, contacto, rol, destino e identificación.](guarda-ingreso-manual-es.webp)

*Ejemplo de la app: Formulario de ingreso manual en portería con datos del visitante, contacto, rol, destino e identificación.*

![Campo de identificación con tipo de documento, número y opciones para recibir el documento por código, foto o número manual.](documento-campo-es.webp)

*Ejemplo de la app: Campo de identificación con tipo de documento, número y opciones para recibir el documento por código, foto o número manual.*

![Diálogo Configuración de cámara para elegir cámara, estabilización por ráfaga y restauración con IA.](configuracion-camara-es.webp)

*Ejemplo de la app: Diálogo Configuración de cámara para elegir cámara, estabilización por ráfaga y restauración con IA.*

![Lista de visitas activas con total de resultados, Página X de Y y salto directo a la página.](guarda-paginacion-es.webp)

*Ejemplo de la app: Lista de visitas activas con total de resultados, Página X de Y y salto directo a la página.*

## Portería: paquetes

- **Escanear código:** la tarjeta inicial tiene el selector **Guía del paquete** o **Código de entrega**. En **Guía del paquete**, la lectura deja visibles **Registrar paquete** y **Entregar paquete**; el botón **Continuar** solo aparece cuando hay que avanzar. Una guía de más de 40 caracteres se rechaza.
- **Registrar paquete:** añade la foto, asigna al residente buscando por nombre, apellido, usuario, torre, apartamento o destino (`Bloque 4`, `Bloque 4 1005`, `4-1005` o `4.1005` con la etiqueta configurada; `T4 1005` y `T4.1005` se siguen aceptando), con al menos dos caracteres. Sin guía también puedes registrar el paquete.
- **Aviso al residente:** al registrar un paquete de un residente con cuenta, el aviso se envía según los contactos de su cuenta y el canal activo. El guarda ve si la cuenta tiene correo (sin la dirección) y que el residente puede actualizarlo en **Mi perfil**. El QR firmado del residente solo se emite para los contactos de su cuenta, nunca para una dirección escrita por el guarda; el aviso incluye ese QR y, si el conjunto usa código de barras, el Code128 del código corto.
- **Destinatario no registrado:** marca «El destinatario NO está registrado», digita nombres y apellidos, celular obligatorio (móvil con WhatsApp), correo electrónico opcional (se guarda cifrado y se puede corregir durante la hora de edición), torre y apartamento, y toma la foto. No se pide documento al registrar. Si indicas correo, el destinatario recibe por SMTP el aviso con el QR firmado y, si el conjunto usa `barras`, además el Code128 del código corto, junto con sus datos y las instrucciones. El paquete nace con QR de reclamo, Code128 cuando el conjunto usa `barras`, y código corto. El QR de un no registrado sigue siendo una alternativa y su entrega exige documento.
- **Estado del aviso:** tras registrar un paquete, el guarda ve el estado o motivo del aviso: **programado**, **desactivado**, **sin configurar** o **sin contacto**. **Programado** significa encolado en segundo plano, no entrega confirmada. En la tarjeta del pase de un paquete de no registrado, el guarda ve el estado del correo y puede **Reenviar por correo** solo dentro de su hora de gracia y mientras esté `programado`; el envío va solo al correo guardado y no acepta otra dirección. **Compartir por WhatsApp** en esa tarjeta abre la hoja del sistema; no es un envío del servidor. Los mensajes de paquete de terceros no usan el contacto del guarda. El guarda ve la dirección del destinatario no registrado solo mientras el paquete sigue siendo editable en su hora de gracia; después ve que hay correo sin la dirección.
- **Entregar paquete:** escanea el QR o código de reclamo en **Código de entrega**, o busca el paquete por código corto, nombre, torre y apartamento, guía, celular o descripción. **Ver foto** muestra la imagen antes de entregar; pulsa **Marcar entregado**.
- **Entrega segura:** solo el QR firmado de un paquete de residente registrado se registra como `qr` y exoneraría al celador en una disputa. Las demás vías abren el diálogo **Entrega sin QR** y piden confirmación explícita; «No acepto» es la opción inicial.
- **Disputas abiertas:** aparecen las de cualquier fecha. Puedes cotejar de nuevo el documento de quien reclamó un paquete de no registrado con la evidencia guardada.
- **Pendientes y entregados:** las listas del día incluyen los paquetes en portería y los entregados. Las listas de pendientes, disputas abiertas y entregados del día paginan con total, «Página X de Y», salto directo y regreso a su sección. El índice «Secciones de esta página» aparece después de la tarjeta **Escanear código** y enlaza a **Pendientes por entregar**, **Disputas abiertas** y **Entregados hoy**. Se muestra en la misma barra blanca con botones verde suave que el índice del Historial de administración.

El flujo completo, los estados y los métodos de entrega están en [Paquetes](paquetes). La captura de documentos está en [Documentos de identidad](documentos-de-identidad).

![Pantalla /guarda/paquetes con la tarjeta Escanear código, el índice de secciones y la lista de paquetes pendientes en portería.](guarda-paquetes-es.webp)

*Ejemplo de la app: Pantalla /guarda/paquetes con la tarjeta Escanear código, el índice de secciones y la lista de paquetes pendientes en portería.*

![Formulario Registrar paquete con búsqueda del residente, foto, descripción y guía.](guarda-paquetes-registrar-es.webp)

*Ejemplo de la app: Formulario Registrar paquete con búsqueda del residente, foto, descripción y guía.*

![Registro de paquete con «El destinatario NO está registrado»: nombres, celular, correo opcional, torre, apartamento y foto.](guarda-paquetes-tercero-es.webp)

*Ejemplo de la app: Registro de paquete con «El destinatario NO está registrado»: nombres, celular, correo opcional, torre, apartamento y foto.*

![Resultado de buscar un paquete para entregar: foto, destinatario, destino y botón Marcar entregado.](guarda-paquetes-entrega-es.webp)

*Ejemplo de la app: Resultado de buscar un paquete para entregar: foto, destinatario, destino y botón Marcar entregado.*

![Diálogo Entrega sin QR que pide confirmación explícita cuando la entrega no usa el QR firmado del residente.](guarda-entrega-dialogo-es.webp)

*Ejemplo de la app: Diálogo Entrega sin QR que pide confirmación explícita cuando la entrega no usa el QR firmado del residente.*

![Lista de disputas abiertas en portería con la evidencia del paquete y la acción para resolver.](guarda-disputas-es.webp)

*Ejemplo de la app: Lista de disputas abiertas en portería con la evidencia del paquete y la acción para resolver.*

## Perfil y apoyo

- En **Mi perfil** (`/cuenta`) están tus datos, contactos, cambio de clave y verificación en dos pasos (opcional para guarda).
- El formato de los códigos del conjunto lo elige solo administración y aplica a todos los roles; el guarda ve siempre el formato efectivo y puede escanear cualquiera de los dos.
- Para reportar un error de la app usa [Soporte](soporte). Si la app falla, registra cada paquete recibido en la plantilla CSV de contingencia y entrégala a administración al volver el servicio. La plantilla y las instrucciones están en [`docs/contingencia-paquetes-csv.md`](https://github.com/mapacho314/VIE/blob/main/docs/contingencia-paquetes-csv.md) y el resumen del flujo en [Paquetes](paquetes#recepción-durante-una-caída-csv). No marques paquetes como entregados o devueltos en el CSV: anota la recepción y completa la entrega o cancelación en portería cuando vuelva la app.

![Pantalla Mi perfil con datos, contactos, formato de códigos del conjunto, 2FA y cambio de clave.](cuenta-es.webp)

*Ejemplo de la app: Pantalla Mi perfil con datos, contactos, formato de códigos del conjunto, 2FA y cambio de clave.*

## Configuración de torre y etiquetas

Los formularios y tablas de portería usan las etiquetas configuradas por administración para torre y apartamento. Si el conjunto no usa torre, el campo de torre no aparece en los formularios ni en los filtros; los registros históricos que conservan torre la siguen mostrando en tablas, pases y resultados. Al escribir un destino o buscar un residente, puedes usar la etiqueta configurada, la torre, el apartamento o sus términos clave (por ejemplo `Bloque 4`, `Bloque 4 1005`, `4-1005` o `1005`); la etiqueta sola o un fragmento de ella no lista a todos los residentes y los formatos heredados `T4 1005` y `T4.1005` se siguen aceptando. Ver [`docs/configuracion-conjunto.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto.md).

![Configuración del conjunto en /admin: uso de torre, etiquetas de torre y apartamento, zona horaria y canales.](admin-configuracion-es.webp)

*Ejemplo de la app: Configuración del conjunto en /admin: uso de torre, etiquetas de torre y apartamento, zona horaria y canales.*
