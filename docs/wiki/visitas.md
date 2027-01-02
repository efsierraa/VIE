**Idioma / Language:** Español | [English](visitas-en) | [Português](visitas-pt) | [Français](visitas-fr)

# Visitas QR

**Ejemplos de la app:** cada funcionalidad descrita incluye capturas reales de la app en este idioma; el asistente de soporte puede devolverlas en sus respuestas.

Módulo de control de visitantes: el residente genera un pase de un solo uso, portería lo valida y la administración supervisa el historial. El rol del visitante solo clasifica la visita; no concede permisos ni cambia el flujo del pase.

## Flujo

```mermaid
sequenceDiagram
  participant R as Residente
  participant V as Visitante
  participant G as Guarda
  participant A as Administración
  R->>R: Crea la visita y elige vigencia
  R-->>V: Comparte pase por WhatsApp (navegador) o recibe el pase por correo SMTP
  V->>G: Llega a portería
  G->>G: Escanea con lector USB o cámara, o digita el código corto (Entrada)
  G->>G: Segundo escaneo en modo Salida (opcional)
  A->>A: Supervisa y filtra en /admin/historial
```

![Pase de visita listo con código QR o de barras, código corto, vigencia y acciones para compartir o reenviar.](residente-pase-es.webp)

*Ejemplo de la app: Pase de visita listo con código QR o de barras, código corto, vigencia y acciones para compartir o reenviar.*

## Estados

| Estado | Significado | Cómo llega | Qué se puede hacer |
|---|---|---|---|
| `pendiente` | Pase emitido, aún sin entrada. | Al crear la visita. | Entrar antes de `expires_at`; cancelar; reemitir o re-mostrar el pase; editar si es manual y tiene menos de 1 hora. |
| `vencida` (efectivo) | Pase emitido que venció sin que el visitante entrara. | Se deriva cuando `status` es `pendiente` y `expires_at <= ahora`; no se guarda en la base. | Solo consultar; no se puede usar el pase, cancelar, reenviar, corregir contacto ni editar. |
| `dentro` | El visitante ingresó. | Entrada registrada. | Marcar salida; re-mostrar o reemitir el pase; editar si es manual y tiene menos de 1 hora. |
| `finalizada` | La visita terminó. | Salida marcada o salida automática al vencer. | Solo consultar; queda congelada. |
| `cancelada` | La visita no se usó. | Cancelación de una visita `pendiente`. | Solo consultar; queda congelada. |

Una visita `dentro` cuyo pase vence pasa a `finalizada` automáticamente, con hora de salida igual a la expiración y la nota «salida automática». Los estados terminales (`finalizada` y `cancelada`) y las visitas `pendiente` vencidas (12 meses desde el vencimiento) se purgan a los 12 meses; las `pendiente` vigentes y `dentro` no se purgan. Una visita `pendiente` vencida muestra el estado efectivo `vencida` en el residente y en el historial, y la administración puede filtrar por `vencida`; el escaneo de portería responde «Pase expirado».

![Lista Mis visitas con una visita pendiente vigente y una visita vencida; la vencida no ofrece acciones.](residente-visitas-es.webp)

*Ejemplo de la app: Lista Mis visitas con una visita pendiente vigente y una visita vencida; la vencida no ofrece acciones.*

![Resultado de escanear un pase: la app confirma la entrada registrada del visitante y su destino.](guarda-visita-resultado-es.webp)

*Ejemplo de la app: Resultado de escanear un pase: la app confirma la entrada registrada del visitante y su destino.*

## Crear y compartir el pase

El residente crea la visita en `/residente` con estos requisitos:

- Nombres y apellidos del visitante separados, asunto, rol del visitante y contacto: celular móvil con WhatsApp o **correo electrónico válido**. Cuando el residente elige **Domiciliario o mensajero**, la pantalla marca ambos campos como **Opcional** y ajusta sus ayudas; ambos pueden quedar vacíos para descargar la imagen y enviarla por el chat de la app de domicilios (como Rappi). En el resto de roles y en ingresos manuales presenciales de portería se exige al menos un celular móvil con WhatsApp o un correo.
- Rol del visitante: Visitante, Amigo o familiar, Domiciliario o mensajero, Trabajador o técnico, Servicio doméstico, Proveedor, Salud o cuidador, Paseador de mascotas u **Otro**. Con «Otro» el campo **Especifica el rol** es obligatorio, acepta hasta 60 caracteres y se guarda como detalle. **Corregir contacto** sigue la misma regla y muestra la ayuda y la marca **Opcional** según el rol guardado de la visita.
- Identificación opcional: tipo de documento y número. En la nueva visita del residente el número puede quedar como referencia manual (`manual`) sin pedir código ni foto. Ver [Documentos de identidad](documentos-de-identidad).
- Vigencia: 1, 2, 4, 8, 12 o 24 horas (si el residente elige **Domiciliario o mensajero** sin haber cambiado el selector, la pantalla sugiere `2` horas); visitas extendidas de 2, 7, 15 o 30 días para familia de visita o remodelaciones.
- Correo del visitante: opcional, se guarda **cifrado como PII** junto con su hash. Lo ve y lo corrige el residente dueño en sus visitas activas; el guarda o la administración según las reglas de edición de ingresos manuales.

El pase incluye un **código corto de 6 caracteres**, un QR o código de barras según el formato del conjunto y una imagen PNG con leyenda mínima sin PII (`Código`, `Destino` y `Vigente hasta` en la zona horaria del conjunto). Se puede ver o descargar mientras la visita esté `pendiente` (vigente) o `dentro`; una visita `pendiente` vencida se muestra como `vencida` y responde «Pase expirado».

**Descarga, compartir y correo son canales distintos.** El botón principal **Descargar imagen** descarga el PNG desde `GET /api/visits/{uuid}/pass/imagen` (sin caché y con límite de tasa); en iPhone abre la hoja nativa del archivo sin texto para elegir «Guardar imagen» directo en Fotos y adjuntarlo en apps de domicilios. **Compartir pase** abre la hoja de compartir del navegador con imagen y texto para cualquier app; **Copiar código** copia el código corto al portapapeles. El correo sí lo envía el servidor por SMTP: al crear la visita o el ingreso manual, si hay correo guardado y el canal de correo está activo, el pase se encola en segundo plano después de guardar la visita; un fallo de SMTP no bloquea ni revierte el registro. **Reenviar por correo** en la tarjeta repite el envío únicamente al correo guardado.

El correo del pase lleva texto plano y HTML con la imagen PNG inline del QR o código de barras, el nombre del visitante, el conjunto, el destino, el rol, el código corto, la vigencia en la zona horaria efectiva del conjunto y las instrucciones según la visita esté pendiente o ya haya ingresado. No incluye el documento ni la foto.

### Estado del correo

| Estado | Significado |
|---|---|
| `programado` | Encolado para enviar en segundo plano; no confirma entrega. |
| `desactivado` | El interruptor de correo del conjunto o el maestro de plataforma está apagado. |
| `sin_configurar` | El canal está encendido pero faltan credenciales SMTP. |
| `sin_contacto` | La visita no tiene correo guardado. |
| `limitado` | Al crear la visita se alcanzó el límite de envíos; no se encoló el correo. |

![Tarjeta del pase de visita en portería con código, estado del correo y acciones para compartir, reenviar o descargar.](guarda-pase-es.webp)

*Ejemplo de la app: Tarjeta del pase de visita en portería con código, estado del correo y acciones para compartir, reenviar o descargar.*

### Reenvío por correo y límites

- El residente dueño, el guarda y la administración del conjunto pueden reenviar el pase de una visita `pendiente` (vigente) o `dentro` desde la tarjeta del pase. El servidor envía **solo al correo guardado**; no acepta otra dirección en la solicitud.
- El guarda no ve la dirección de una visita creada por un residente: ve si hay correo y el estado del aviso, y puede reenviar al valor guardado. La ve en su ingreso manual editable dentro de la hora de gracia. Administración ve y reenvía al correo guardado, pero no cambia el correo de una visita creada por un residente: eso lo hace su dueño con **Corregir contacto**. En ingresos manuales rige la edición de guarda y administración.
- Una visita cancelada, vencida o ya terminada no se reenvía. Si el canal está desactivado o sin configurar, el reenvío responde un error claro.
- Los límites viven en memoria del proceso: 10 envíos cada 10 minutos por ruta e IP, 20 cada 10 minutos por cuenta, 120 cada 10 minutos por conjunto, máximo 3 envíos por hora por visita contando el automático y espera de 60 segundos entre envíos de la misma visita. Si el cupo se llena al crear, la visita se guarda y el aviso queda `limitado`; en un reenvío explícito responde `429` con `Retry-After`.
- No hay reintento automático si el proceso se reinicia y los cupos se reinician con él; el reenvío manual sigue disponible. Los cupos no se comparten entre instancias: para escalar a varias instancias hace falta un almacén compartido.

![Pase reemitido desde el historial de administración con código, enlace de WhatsApp, descarga y reenvío por correo.](admin-pase-es.webp)

*Ejemplo de la app: Pase reemitido desde el historial de administración con código, enlace de WhatsApp, descarga y reenvío por correo.*

### Formato del código

- El **código de barras** Code128 es el predeterminado. Lleva `CODIGO-TIMESTAMP` y es una alternativa válida para digitar o escanear.
- Solo la **administración del conjunto** puede elegir entre **código de barras** y **QR** en **Mi perfil** (`/cuenta`). El QR lleva un token firmado con HMAC. El formato se guarda en el conjunto y aplica a todos los pases que se crean, reemiten, comparten o descargan, sin importar el rol.
- Los visores de portería aceptan siempre ambos formatos sin importar la configuración actual: QR con la cámara y código de barras con lector USB o cámara.

![Pase de visita listo con código QR o de barras, código corto, vigencia y acciones para compartir o reenviar.](residente-pase-es.webp)

*Ejemplo de la app: Pase de visita listo con código QR o de barras, código corto, vigencia y acciones para compartir o reenviar.*

![Pantalla Mi perfil con datos, contactos, formato de códigos del conjunto, 2FA y cambio de clave.](cuenta-es.webp)

*Ejemplo de la app: Pantalla Mi perfil con datos, contactos, formato de códigos del conjunto, 2FA y cambio de clave.*

![Pantalla /residente con el formulario Nueva visita y el rol Domiciliario o mensajero seleccionado; Celular y Correo aparecen marcados como Opcional.](residente-es.webp)

*Ejemplo de la app: Pantalla /residente con el formulario Nueva visita y el rol Domiciliario o mensajero seleccionado; Celular y Correo aparecen marcados como Opcional.*

![Pase de visita listo con código QR o de barras, código corto, vigencia y acciones para compartir o reenviar.](residente-pase-es.webp)

*Ejemplo de la app: Pase de visita listo con código QR o de barras, código corto, vigencia y acciones para compartir o reenviar.*

## Registrar entrada y salida

En `/guarda` el guarda elige el modo **Entrada** o **Salida** y usa el lector USB (predeterminado), la cámara o el código corto digitado.

- **Pendiente + entrada:** pasa a `dentro` y guarda la hora y el guarda de entrada. Si el pase ya venció responde «Pase expirado». Si se intenta salida antes de entrar: «El visitante aún no ha ingresado».
- **Dentro + salida:** pasa a `finalizada`, guarda la hora y el guarda de salida y muestra la duración. Si se intenta una nueva entrada: «El visitante ya ingresó; usa el modo salida».
- **Finalizada o cancelada:** se rechaza el escaneo («Visita ya finalizada» o «Visita cancelada»).
- **Lector USB:** lee pases de visita y reclamos de paquete; reconoce código corto, código de barras con marca de tiempo y el token QR. Si la cámara está abierta, se detiene al recibir la lectura.
- **Cámara:** al leer un código válido se cierra y el resultado queda a la vista. Si el servidor rechaza el código (4xx), la cámara se cierra y el error queda a la vista; solo un fallo de red o del servidor (5xx) la deja abierta para reintentar.

Las visitas activas (`pendiente` y `dentro`) se consultan en `/guarda` con buscador y paginación. La lista muestra el total de resultados, «Página X de Y» y salto directo, y vuelve a su sección al cambiar de página.

![Pantalla /guarda para escanear pases de visita con lector USB o cámara, elegir Entrada o Salida y ver visitas activas.](guarda-visitas-es.webp)

*Ejemplo de la app: Pantalla /guarda para escanear pases de visita con lector USB o cámara, elegir Entrada o Salida y ver visitas activas.*

![Resultado de escanear un pase: la app confirma la entrada registrada del visitante y su destino.](guarda-visita-resultado-es.webp)

*Ejemplo de la app: Resultado de escanear un pase: la app confirma la entrada registrada del visitante y su destino.*

## Ingreso manual en portería

El guarda registra ingresos manuales desde `/guarda`:

- Nombres y apellidos, asunto, **al menos un contacto válido** (celular móvil con WhatsApp o correo electrónico), rol del visitante y torre y apartamento de destino. El correo es opcional si hay móvil con WhatsApp; el móvil es opcional si hay correo.
- Identificación con tipo de documento. Sin código legible del documento, la foto de soporte es obligatoria; el número digitado solo no basta. El cotejo con firma aplica a evidencias capturadas en portería o administración. La evidencia documental obligatoria del ingreso manual no cambia.
- Si hay correo y el canal está activo, al registrar la entrada se encola el envío del pase por correo en segundo plano; el guarda ve el estado del aviso.
- El guarda puede editar sus propios ingresos manuales mientras estén `pendiente` o `dentro` y dentro de la primera hora, incluido el correo del visitante; ve la dirección en esa tarjeta editable. Una visita manual con salida registrada o cancelada queda congelada y no se puede editar.
- En visitas históricas sin celular, el número sigue consultable y se conserva el contacto previo; al editar una visita activa se mantiene un celular legado que no cambie y se puede completar el contacto.

![Formulario de ingreso manual en portería con datos del visitante, contacto, rol, destino e identificación.](guarda-ingreso-manual-es.webp)

*Ejemplo de la app: Formulario de ingreso manual en portería con datos del visitante, contacto, rol, destino e identificación.*

![Campo de identificación con tipo de documento, número y opciones para recibir el documento por código, foto o número manual.](documento-campo-es.webp)

*Ejemplo de la app: Campo de identificación con tipo de documento, número y opciones para recibir el documento por código, foto o número manual.*

## Administración e historial

Las listas de **Ingresos** y **Control de ediciones** muestran el total de resultados, «Página X de Y» y salto directo; al cambiar de página conservan los filtros y vuelven a su sección.

En `/admin/historial` → **Ingresos**, administración filtra por fecha, estado, texto o torre y exporta a Excel. Puede:

- Reemitir o re-mostrar el pase de visitas `pendiente` o `dentro` y compartirlo por WhatsApp, descargarlo o reenviarlo por correo al contacto guardado desde una sola tarjeta.
- Editar ingresos manuales con las mismas reglas de identidad; el control de ediciones registra qué cambió, quién y cuándo, con «correo actualizado» o «correo eliminado» sin guardar la dirección.
- Ver y reenviar el correo de visitas activas; no cambiar el correo de una visita creada por un residente, que solo corrige su dueño.
- Consultar el rol legible del visitante en tablas y Excel.

Los formularios, pases, filtros y exportación de visitas usan las etiquetas configuradas para torre y apartamento. Si el conjunto no usa torre, los formularios ocultan el campo de torre y las visitas nuevas se registran solo con apartamento; las visitas históricas conservan y muestran su torre cuando existe. Ver [`docs/configuracion-conjunto.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto.md).

Detalles técnicos para desarrollo: [`docs/roles-visitante.md`](https://github.com/mapacho314/VIE/blob/main/docs/roles-visitante.md), [`docs/codigos-generados.md`](https://github.com/mapacho314/VIE/blob/main/docs/codigos-generados.md), [`docs/escaneo-barras.md`](https://github.com/mapacho314/VIE/blob/main/docs/escaneo-barras.md) y [`docs/integraciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/integraciones.md).

![Historial de administración con selector de Ingresos, Paquetes y Piscina con las tres secciones activas, filtros y exportación a Excel.](admin-historial-es.webp)

*Ejemplo de la app: Historial de administración con selector de Ingresos, Paquetes y Piscina con las tres secciones activas, filtros y exportación a Excel.*

![Pase reemitido desde el historial de administración con código, enlace de WhatsApp, descarga y reenvío por correo.](admin-pase-es.webp)

*Ejemplo de la app: Pase reemitido desde el historial de administración con código, enlace de WhatsApp, descarga y reenvío por correo.*
