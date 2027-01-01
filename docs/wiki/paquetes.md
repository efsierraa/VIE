**Idioma / Language:** Español | [English](paquetes-en) | [Português](paquetes-pt) | [Français](paquetes-fr)

# Paquetes

**Ejemplos de la app:** cada funcionalidad descrita incluye capturas reales de la app en este idioma; el asistente de soporte puede devolverlas en sus respuestas.

Módulo de recepción, aviso, entrega y confirmación de paquetes. El guarda registra el paquete con foto, el residente recibe un código de reclamo y confirma la entrega, y administración supervisa el historial y las disputas.

![Pantalla /guarda/paquetes con la tarjeta Escanear código y la lista de paquetes pendientes en portería.](guarda-paquetes-es.webp)

*Ejemplo de la app: Pantalla /guarda/paquetes con la tarjeta Escanear código y la lista de paquetes pendientes en portería.*

## Flujo

```mermaid
flowchart TD
  A[Llega un paquete] --> B[Guarda escanea la guía o registra sin guía]
  B --> C[Foto + residente registrado]
  B --> D[Destinatario NO registrado: nombre, celular, torre y apto, foto]
  C --> E[Paquete en_porteria con código de reclamo y código corto]
  D --> E
  E --> F[Aviso por correo o WhatsApp si hay contacto y canal]
  F --> G[Guarda entrega: QR, código o búsqueda con documento]
  G --> H[Paquete entregado]
  H --> I{Residente confirma o disputa}
  I -->|Confirma o pasan 30 días| J[confirmado]
  I -->|No lo recibí| K[disputa]
  K -->|Resuelta por portería y administración| J
```

![Pantalla /guarda/paquetes con la tarjeta Escanear código y la lista de paquetes pendientes en portería.](guarda-paquetes-es.webp)

*Ejemplo de la app: Pantalla /guarda/paquetes con la tarjeta Escanear código y la lista de paquetes pendientes en portería.*

## Estados

| Estado | Significado | Reglas |
|---|---|---|
| `en_porteria` | El paquete está en portería y aún no se entrega. | Se puede editar, asignar o cancelar. Cancelar un registro erróneo solo aplica desde `en_porteria` y borra la foto de inmediato. |
| `entregado` | El guarda marcó la entrega. | El residente debe confirmar o marcar «No lo recibí». Si no hace ninguna de las dos cosas en 30 días, se autoconfirma. La foto se borra 30 días después de la entrega. |
| `disputa` | El residente marcó «No lo recibí». | Detiene el reloj de autoconfirmación. Administración y portería revisan la evidencia y resuelven; al resolver vuelve a `confirmado`. |
| `confirmado` | El residente confirmó la recepción o la app autoconfirmó. | Estado final; se purga a los 12 meses. |
| `cancelado` | Registro erróneo cancelado en portería. | Se purga a los 12 meses. |

![Lista Mis paquetes con estados, método de entrega y botones para confirmar la recepción o marcar No lo recibí.](residente-paquetes-es.webp)

*Ejemplo de la app: Lista Mis paquetes con estados, método de entrega y botones para confirmar la recepción o marcar No lo recibí.*

## Recepción en portería

Las listas de pendientes, disputas abiertas y entregados del día se paginan en el servidor: muestran el total de resultados, «Página X de Y» y un salto directo, conservan los filtros y vuelven a la sección de la lista al cambiar de página.

En `/guarda/paquetes`, la tarjeta **Escanear código** permite leer la **Guía del paquete** con el lector USB o la cámara, o digitar el número de guía. La guía es opcional; si el código supera 40 caracteres, la tarjeta avisa y no escribe la guía recortada. Con **Estabilización por ráfaga** activa (opción activada por defecto en **Configuración de cámara**), cada intento de la cámara usa una ráfaga corta de cuadros alineados para leer códigos y QR. Tras leer la guía aparecen **Registrar paquete** y **Entregar paquete**; **Continuar** se oculta mientras esas acciones están visibles.

1. **Registrar paquete:** añade la foto (en escritorio, **Tomar foto** abre la cámara en un diálogo con vista previa; en móvil usa la cámara nativa; también puedes elegir un archivo; se comprime en el navegador). En escritorio el diálogo pide la cámara elegida en **Configuración de cámara** y, si no está disponible, usa la automática, lo avisa y conserva la preferencia; en móvil el selector nativo no admite `deviceId`. Asigna al residente y envía el formulario. La búsqueda de residente usa al menos dos caracteres por términos clave sobre nombre, apellido, usuario, **torre**, **apartamento** o destino (`Bloque 4`, `Bloque 4 1005`, `4-1005`, `4.1005` o la etiqueta configurada; `T4 1005` y `T4.1005` se siguen aceptando); la etiqueta sola o un fragmento de ella no lista a todos los residentes. Sin guía puedes registrar el paquete igualmente.
2. **Destinatario no registrado:** marca «El destinatario NO está registrado» y completa nombres y apellidos, celular obligatorio (móvil con WhatsApp), correo electrónico opcional (se guarda cifrado y se puede corregir durante la hora de edición), torre y apartamento obligatorios, y foto. No se pide documento al registrar porque quien trae el paquete es la transportadora. Si indicas el correo, el destinatario recibe por SMTP el aviso con el QR firmado y, si el conjunto usa `barras`, además el Code128 del código corto, junto con sus datos y las instrucciones; el QR de un no registrado sigue siendo una alternativa y la entrega exige documento. El paquete nace con QR de reclamo, Code128 cuando el conjunto usa `barras`, y código corto. En la tarjeta del pase del paquete, el guarda ve el estado del correo y puede reenviar el aviso solo al correo guardado mientras siga `en_porteria`; el guarda ve la dirección solo mientras el paquete es editable en su hora de gracia.
3. **Celular:** es obligatorio para registrar y editar un paquete mientras siga en portería; debe ser un móvil con WhatsApp. Los paquetes históricos sin celular siguen reclamables y se pueden completar al editarlos.

![Formulario Registrar paquete con búsqueda del residente, foto, descripción y guía.](guarda-paquetes-registrar-es.webp)

*Ejemplo de la app: Formulario Registrar paquete con búsqueda del residente, foto, descripción y guía.*

![Registro de paquete con «El destinatario NO está registrado»: nombres, celular, correo opcional, torre, apartamento y foto.](guarda-paquetes-tercero-es.webp)

*Ejemplo de la app: Registro de paquete con «El destinatario NO está registrado»: nombres, celular, correo opcional, torre, apartamento y foto.*

![Pantalla /guarda/paquetes con la tarjeta Escanear código y la lista de paquetes pendientes en portería.](guarda-paquetes-es.webp)

*Ejemplo de la app: Pantalla /guarda/paquetes con la tarjeta Escanear código y la lista de paquetes pendientes en portería.*

![Pase de reclamo de un paquete reemitido desde el historial con código, compartir y descargar.](admin-pase-paquete-es.webp)

*Ejemplo de la app: Pase de reclamo de un paquete reemitido desde el historial con código, compartir y descargar.*

## Recepción durante una caída (CSV)

Si la app no está disponible, la portería registra cada paquete recibido en una plantilla CSV. Administración la importa cuando vuelve el servicio:

1. **Antes de la caída:** descarga la plantilla en `/admin/paquetes/csv` (**Descargar plantilla CSV**) o usa [`docs/plantilla-paquetes-contingencia.csv`](https://github.com/mapacho314/VIE/blob/main/docs/plantilla-paquetes-contingencia.csv). Imprímela o compártela con portería.
2. **Durante la caída:** una fila por paquete recibido, en UTF-8 separado por comas, con fecha y hora de recepción en la zona horaria efectiva del conjunto (`AAAA-MM-DD HH:MM`), destinatario (`residente` o `tercero`), usuario o nombres y apellidos, torre (si el conjunto la usa) y apartamento, descripción, guía opcional, `recibido_por` y `marca_unica` opcional.
3. **Al volver el servicio:** administración sube el CSV en `/admin/paquetes/csv`, revisa la vista previa fila por fila y confirma. Solo se crean las filas válidas; cada error se informa con su línea y motivo.

Reglas de la importación:

- Los residentes se identifican por `usuario` o por coincidencia exacta de nombres, apellidos y ubicación; si no existe o es ambigua, la fila es error. Los terceros se crean con `tercero=True` y los datos disponibles.
- Los paquetes importados quedan en `en_porteria`, aparecen en el historial y se entregan con el flujo normal.
- Volver a subir el mismo archivo no duplica paquetes: la fila se reconoce por `marca_unica` o por un hash de su contenido, y una guía de un paquete que sigue en portería también se reconoce como duplicada; una guía de un paquete entregado, cancelado o histórico puede reutilizarse.
- El CSV solo importa recepciones (`estado` vacío o `en_porteria`). Las filas con `entregado`, `devuelto` o `cancelado` se rechazan: la entrega o cancelación se completa en portería con el flujo normal.
- La fecha y hora de recepción no puede ser futura; se toleran 5 minutos de margen para relojes desfasados.
- Los paquetes importados **no envían avisos ni recordatorios** automáticos.
- El archivo admite hasta 1 MB y 1000 filas; uno mayor o vacío se rechaza completo. La importación queda en el control de ediciones con usuario, conteos y referencia del archivo.

Guía completa en [`docs/contingencia-paquetes-csv.md`](https://github.com/mapacho314/VIE/blob/main/docs/contingencia-paquetes-csv.md).

![Pantalla de importación de paquetes recibidos durante una caída con descarga de plantilla y carga de CSV.](admin-paquetes-csv-es.webp)

*Ejemplo de la app: Pantalla de importación de paquetes recibidos durante una caída con descarga de plantilla y carga de CSV.*

![Vista previa del CSV de paquetes con filas por crear, duplicadas y rechazadas antes de confirmar.](admin-paquetes-csv-vista-es.webp)

*Ejemplo de la app: Vista previa del CSV de paquetes con filas por crear, duplicadas y rechazadas antes de confirmar.*

## Avisos y recordatorios

- El texto del aviso, el HTML, las instrucciones y el resumen de WhatsApp se redactan en el idioma guardado en la cuenta del residente; si la cuenta no tiene preferencia, usan el idioma activo de la petición y, en barridos sin navegador o para terceros sin cuenta, español.
- Cuando un paquete queda `en_porteria`, la app envía un aviso inmediato; a un residente con cuenta también le envía recordatorios mientras siga pendiente, con una ventana de tres días entre avisos reales.
- Un **residente con cuenta** recibe el aviso si su cuenta tiene correo o celular móvil con WhatsApp y el canal está activo; el aviso incluye las instrucciones y siempre su QR firmado (y además el Code128 del código corto si el conjunto usa código de barras). El QR firmado del residente se envía solo a los contactos de su cuenta, nunca a una dirección indicada por el guarda.
- Un **destinatario no registrado** recibe el aviso en el correo opcional indicado al registrar si el canal de correo está activo y, si Twilio WhatsApp está activo, en el celular del paquete. Los mensajes de paquete de terceros no usan el contacto del guarda.
- Si correo y WhatsApp están encendidos y hay ambos contactos, se intentan los dos canales; WhatsApp es el principal y un fallo no bloquea al otro. Sin Twilio WhatsApp activo no hay envío automático por WhatsApp; el botón manual de WhatsApp sigue disponible como respaldo.
- Con Twilio activo se aplica la misma lógica de destinatario y contenido. En producción, la plantilla aprobada lleva la URL pública firmada de reclamo en la variable de resumen cuando hay URL pública configurada; en sandbox puede incluir la imagen.
- El aviso incluye total de paquetes, códigos cortos, guías y descripciones; nunca la foto. El guarda ve el estado o motivo del aviso: **programado**, **desactivado**, **sin configurar** o **sin contacto**. **Programado** significa encolado en segundo plano, no entrega confirmada.
- Si el canal está apagado por conjunto o maestro, no se envía ni se registra. Si está encendido pero faltan credenciales o plantilla, queda en modo **seco** en `notification_logs` sin abrir red. Un error de SMTP o Twilio queda aislado y no revierte el paquete.
- No se envía aviso por entrega, confirmación o disputa.
- Los intentos automáticos quedan en `notification_logs` con estado `enviado`, `error` o `seco` y una clave única por paquete, canal y fecha local del conjunto (su zona horaria efectiva) para evitar avisos repetidos el mismo día.
- **Reenviar por correo:** la tarjeta del pase del paquete (portería para no registrados, administración en el historial) muestra el estado del correo y permite reenviarlo mientras el paquete esté `en_porteria` y el estado sea `programado`. El servidor envía solo al contacto guardado —el correo del destinatario no registrado o el correo de la cuenta del residente— y no acepta una dirección libre en la solicitud. El residente dueño también puede reenviar a su correo de cuenta; el guarda no genera ni reenvía el QR de un paquete de residente y solo puede reenviar por correo un paquete de no registrado durante su hora de edición. El reenvío manual no crea un `notification_logs` nuevo y no tiene reintento automático. **Compartir por WhatsApp** en la tarjeta abre la hoja del sistema; no es un envío del servidor.
- Los reenvíos comparten límites en memoria del proceso: 10 envíos cada 10 minutos por ruta e IP, 20 cada 10 minutos por cuenta, 120 cada 10 minutos por conjunto, máximo 3 reenvíos por hora por paquete y espera de 60 segundos entre reenvíos del mismo paquete. Si se supera un límite, responde `429` con `Retry-After`. Los cupos no se comparten entre instancias y se reinician al reiniciar el proceso; escalar a varias instancias exige un almacén compartido.

![Página pública de reclamo con el código del paquete y las instrucciones para retirarlo sin iniciar sesión.](reclamo-paquete-es.webp)

*Ejemplo de la app: Página pública de reclamo con el código del paquete y las instrucciones para retirarlo sin iniciar sesión.*

## Entrega

En portería el residente muestra su QR o código de barras, o el guarda busca el paquete.

- **URL pública de reclamo:** `/reclamo/<token>` (y su imagen) muestra el código y las instrucciones sin iniciar sesión. Es equivalente al QR: solo sirve mientras el paquete esté en portería, no muestra nombre, documento, correo, celular ni foto, y no se indexa ni se cachea.
- En **Código de entrega**, el lector USB lee códigos de barras y la cámara lee QR y códigos de barras. **Ver foto** muestra la foto del paquete antes de entregar.
- **Buscar paquete:** por código corto (búsqueda principal), nombre del destinatario, torre y apartamento, número de guía, celular o descripción. Cada resultado muestra código, nombre, destino y demás datos.
- **Marcar entregado:** registra la entrega y el método. Si el paquete no aparece, ya fue entregado o el código no es válido, el visor se cierra y el error queda a la vista; solo un 5xx mantiene la cámara abierta para reintentar.
- **Entregar paquete desde la guía:** busca el paquete y deja el foco en **Marcar entregado** o en el documento si el destinatario no está registrado. Si la guía no existe o el paquete ya se entregó, muestra el error en la misma tarjeta y ofrece **Registrar este paquete** con la guía cargada.

### Métodos de entrega y responsabilidad

| Método | Cuándo | Efecto en una disputa |
|---|---|---|
| `qr` | Se escaneó el QR firmado de un paquete de **residente registrado**. | **Entrega segura**: exonera al celador y queda registro permanente en el control de ediciones. |
| `codigo` | Se digitó el código corto o se localizó el paquete por número de guía. | Alternativa: no prueba que el residente presentó su QR; no exonera. |
| `busqueda` | No registrado hallado por código, nombre, destino, guía, celular o descripción, o con su QR o código de barras de reclamo. | Alternativa: exige documento del destinatario; no exonera. |
| `NULL` | Entregas anteriores al registro del método. | Sin método registrado; sin exoneración documentada. |

- El QR firmado de un residente registrado **conserva la confirmación simple**. Cualquier otra vía abre el diálogo **Entrega sin QR** (o **Entrega con QR de no registrado**): **No acepto** recibe el foco inicial, Escape o clic fuera cancela sin enviar, y solo **Acepto la entrega** registra el método alternativo. El reenvío del pase o del aviso por correo o WhatsApp no cambia el método de entrega ni sustituye el escaneo en portería.
- Un token alterado o de otro paquete responde 400 y no entrega. Un paquete entregado o cancelado se rechaza por su estado. El QR lleva marca de tiempo de emisión firmada con margen de 5 minutos; no vence por antigüedad mientras el paquete siga en portería.
- El QR de un no registrado se acepta, pero la entrega queda como `busqueda` y exige documento.
- El código de barras de reclamo es una alternativa válida, pero no lleva la firma del residente y no exonera al celador.

![Diálogo Entrega sin QR que pide confirmación explícita cuando la entrega no usa el QR firmado del residente.](guarda-entrega-dialogo-es.webp)

*Ejemplo de la app: Diálogo Entrega sin QR que pide confirmación explícita cuando la entrega no usa el QR firmado del residente.*

![Resultado de buscar un paquete para entregar: foto, destinatario, destino y botón Marcar entregado.](guarda-paquetes-entrega-es.webp)

*Ejemplo de la app: Resultado de buscar un paquete para entregar: foto, destinatario, destino y botón Marcar entregado.*

![Diálogo Entrega sin QR que pide confirmación explícita cuando la entrega no usa el QR firmado del residente.](guarda-entrega-dialogo-es.webp)

*Ejemplo de la app: Diálogo Entrega sin QR que pide confirmación explícita cuando la entrega no usa el QR firmado del residente.*

## Destinatario no registrado y disputas

Al reclamar un paquete de no registrado, la persona presenta su QR y su documento de identidad. El guarda coteja el nombre con el documento, lo recibe por su código si el tipo tiene lector (PDF417 de la cédula colombiana o QR de la cédula digital o de extranjería como firma) o digita el número como alternativa; sin código legible la foto de soporte es obligatoria. La entrega se registra como `busqueda` y no exonera.

- **Asignación:** administración recibe la alerta de paquetes sin residente en el dashboard, registra al residente en **Nueva cuenta** y pulsa **Asignar a residente**. El paquete gana dueño y el residente lo ve en su app. También se puede asignar un paquete después de entregado.
- **Disputas abiertas:** las de cualquier fecha aparecen en **Disputas abiertas** de `/guarda/paquetes` y en el centro **Disputas** de administración (`/admin/disputas`), con el panel resumen en `/admin`. La resolución es de dos partes: portería (guarda o administración) y residente confirman por separado y solo se cierra cuando ambas aceptan; cada confirmación queda en el control de ediciones. Guarda y administración pueden **cotejar de nuevo** el documento con la evidencia guardada; cada intento queda en `package_document_checks` con quién, cuándo, formato y si coincidió. Guía en [`docs/centro-disputas-admin.md`](https://github.com/mapacho314/VIE/blob/main/docs/centro-disputas-admin.md).
- La foto de soporte del documento no tiene cotejo automático por código: la revisa una persona de guarda o administración. El residente ve el resultado de la disputa sin número ni firma del documento.

![Registro de paquete con «El destinatario NO está registrado»: nombres, celular, correo opcional, torre, apartamento y foto.](guarda-paquetes-tercero-es.webp)

*Ejemplo de la app: Registro de paquete con «El destinatario NO está registrado»: nombres, celular, correo opcional, torre, apartamento y foto.*

![Lista de disputas abiertas en portería con la evidencia del paquete y la acción para resolver.](guarda-disputas-es.webp)

*Ejemplo de la app: Lista de disputas abiertas en portería con la evidencia del paquete y la acción para resolver.*

![Centro de disputas /admin/disputas con filtros y tarjetas de casos abiertos y resueltos.](admin-disputas-es.webp)

*Ejemplo de la app: Centro de disputas /admin/disputas con filtros y tarjetas de casos abiertos y resueltos.*

![Detalle de una disputa con datos de entrega, evidencia del documento, foto, historial y confirmación de portería.](admin-disputa-caso-es.webp)

*Ejemplo de la app: Detalle de una disputa con datos de entrega, evidencia del documento, foto, historial y confirmación de portería.*

## Confirmación y retención

- En `/residente`, **Mis paquetes** permite confirmar la recepción o marcar **No lo recibí**. Mientras haya entregados sin confirmar, un recordatorio muestra los días restantes; la ✕ lo cierra solo en la carga actual.
- Administración ve los **entregados sin confirmar** en el dashboard y en `/admin/historial?tipo=paquetes&estado=entregado`, con «hace N días sin confirmar (auto a 30)», y exporta ese filtro a Excel.
- Las fotos de paquetes entregados se borran 30 días después de la entrega; las de paquetes pendientes se conservan hasta entregarse. Los registros `entregado`, `confirmado` o `cancelado` se purgan a los 12 meses.

Los formularios, búsquedas, pases y exportación usan las etiquetas configuradas para torre y apartamento. Si el conjunto no usa torre, los formularios de paquetes ocultan el campo de torre y el destino se captura solo con apartamento; los paquetes históricos conservan y muestran su torre cuando existe. Ver [`docs/configuracion-conjunto.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto.md).

Detalles técnicos: [`docs/paquetes-confirmacion.md`](https://github.com/mapacho314/VIE/blob/main/docs/paquetes-confirmacion.md), [`docs/entrega-qr.md`](https://github.com/mapacho314/VIE/blob/main/docs/entrega-qr.md), [`docs/documentos-identidad.md`](https://github.com/mapacho314/VIE/blob/main/docs/documentos-identidad.md) y [`docs/integraciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/integraciones.md).

![Lista Mis paquetes con estados, método de entrega y botones para confirmar la recepción o marcar No lo recibí.](residente-paquetes-es.webp)

*Ejemplo de la app: Lista Mis paquetes con estados, método de entrega y botones para confirmar la recepción o marcar No lo recibí.*
