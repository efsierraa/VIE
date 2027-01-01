# Centro de disputas de administración

[Español](centro-disputas-admin.md) | [English](centro-disputas-admin-en.md) | [Português](centro-disputas-admin-pt.md) | [Français](centro-disputas-admin-fr.md)

El **centro de disputas** es la pantalla de trabajo de la administración del conjunto para
los paquetes entregados que un residente marcó como «No lo recibí». Se entra desde el
panel **Disputas abiertas** de `/admin` o desde el enlace **Disputas** del menú flotante,
que muestra en todas las pantallas de administración con menú un contador accesible con
las disputas abiertas cuando hay al menos una.

Solo la cuenta con rol `admin` del conjunto puede abrir `/admin/disputas` y consultar el
detalle de un caso. Otra administración no ve los casos ajenos y recibe `404` si intenta
abrir su detalle o confirmar su lado. Guardas, residentes, piscina y plataforma no entran
al centro. La administración del conjunto no resuelve una disputa por ambas partes: la
resolución es un acuerdo de dos partes que se confirma desde portería o administración y
desde la app del residente.

```mermaid
stateDiagram-v2
  [*] --> Abierta: residente marca «No lo recibí»
  Abierta --> PorteriaPendiente: residente confirma en su app
  Abierta --> EsperandoResidente: portería confirma
  PorteriaPendiente --> Resuelta: portería confirma
  EsperandoResidente --> Resuelta: residente confirma en su app
  Resuelta --> [*]
```

## Panel de `/admin`

El panel **Disputas abiertas** aparece antes de los indicadores operativos. Muestra el
total de disputas abiertas, cuántas esperan confirmación de portería y cuántas esperan al
residente, un botón **Abrir centro de disputas** y los tres casos más antiguos por fecha
de entrega, con referencia, destino, destinatario, estado de las partes y antigüedad. Cada
fila abre el centro con ese caso seleccionado.

Cuando no hay disputas abiertas, el mismo panel muestra el estado positivo **Todo en
orden.**, la ayuda de que un reclamo del residente aparecerá allí y el botón **Ver
resueltas recientes**, que abre `/admin/disputas?estado=resuelta&dias=30`.

## Resumen y filtros

En `/admin/disputas` el resumen ofrece cuatro accesos: **Abiertas**, **Portería
pendiente**, **Esperando residente** y **Resueltas · N días**. Una disputa se considera
abierta mientras el paquete está en estado `disputa`; las resueltas son las que tienen
fecha de resolución (`resuelta_at`) y no se confunden con cualquier paquete confirmado. El
rango de resueltas se elige entre 7, 30 o 90 días.

Los filtros se aplican en el servidor y viven en la URL:

- **Buscar:** referencia corta, nombre del destinatario o del residente, número de guía o
  descripción del paquete.
- **Estado:** las cuatro pastillas del resumen. Los contadores de las pastillas usan el
  resto de filtros aplicados y no el estado, para que el número coincida con lo que
  mostrará cada vista.
- **Más filtros:** torre (cuyo rótulo y campo dependen de la configuración del conjunto),
  apartamento, fecha de entrega desde y hasta, y orden por antigüedad o entrega más
  reciente. Las fechas se interpretan en la zona horaria efectiva del conjunto. En
  resueltas el orden por defecto es la fecha de resolución, de la más reciente a la más
  antigua.
- **Limpiar filtros** vuelve al listado de abiertas sin búsqueda.

La paginación conserva todos los filtros en sus enlaces y muestra el total de casos ya visible, «Página X de Y», salto directo y ancla a la lista; un número de página fuera de rango se acota a la última válida.

## Tarjetas de caso

Cada tarjeta presenta la referencia del paquete (`short_code`, el nombre del destinatario
de un no registrado o **Sin código**), el destino con las etiquetas configuradas, el
destinatario, quién entregó, la guía si existe y la antigüedad. La antigüedad se calcula
desde la fecha de entrega (`delivered_at`) y se rotula **Entregado hace…**: el modelo no
guarda una fecha de apertura de la disputa. Si un paquete no tiene fecha de entrega
registrada, se muestra **Sin fecha de entrega** y no se le asigna urgencia baja. Un riel
lateral y una barra de 7 días son señales visuales de prioridad; el texto de la edad es la
fuente de verdad.

El estado de las dos partes se muestra por separado: portería y residente, cada una como
**Pendiente** o **Confirmó**, con su nota. Las tarjetas abiertas indican si falta portería,
falta el residente o faltan ambas partes. Las resueltas se muestran atenuadas, con la fecha
de resolución y sin acción de confirmación.

La evidencia visible en la tarjeta resume el método de entrega (QR, código o búsqueda) y
si exonera al celador, el documento de quien reclamó y su último cotejo si existe, la foto
del paquete y la foto del documento cuando están disponibles. Las imágenes no se cargan en
el listado; al abrir el detalle se muestra la miniatura real de la foto del paquete y tanto
la miniatura como el enlace **Ver foto** abren el visor. Si la foto falta, expiró o falla la
carga, la tarjeta muestra el icono de paquete con el estado vacío o de borrada en lugar de
una imagen rota.

## Detalle del caso

**Abrir caso** abre un panel lateral en escritorio o una hoja inferior en móvil. El detalle
se carga bajo demanda y muestra, en este orden:

1. **Resolución a dos partes:** el estado de portería y del residente y la regla de que
   ninguna de las dos partes puede resolver sola la disputa.
2. **Datos de la entrega:** destinatario (con la marca de no registrado), destino, guía,
   teléfono, descripción, fecha de entrega y quién entregó.
3. **Evidencia de entrega:** método de entrega y si exonera al celador; documento de quien
   reclamó con su método, última verificación, resultado del cotejo y acciones para ver la
   foto del documento o cotejarlo de nuevo cuando la firma lo permite; foto del paquete con
   su miniatura visible, el aviso de retención de 30 días después de la entrega y el enlace
   **Ver foto**. La miniatura y el enlace abren el visor de imágenes; la miniatura es un
   botón enfocable con teclado.
4. **Historial de cambios:** los registros de edición del paquete, del más reciente al más
   antiguo. Toda edición y confirmación de disputa queda en el control de ediciones.

El pie muestra un enlace al historial de paquetes del conjunto, sin filtro de estado, para
que el enlace sirva también cuando el caso ya está resuelto, y las acciones. La única
acción de resolución es **Confirmar lado portería**, visible solo cuando el paquete sigue
en `disputa` y portería no ha confirmado. Si portería ya confirmó y falta el residente, se
informa **Portería ya confirmó; falta el residente.** y no hay botón para resolver por el
residente.

Al confirmar se pide confirmación en un diálogo que advierte que la otra parte también
debe confirmar. La petición usa la API de resolución existente, que registra el acepto en
el control de ediciones. Si el residente ya había confirmado, el paquete queda confirmado
y la disputa resuelta; la tarjeta sale de las vistas abiertas, se actualizan los contadores
y el foco pasa al siguiente caso. Si el caso se abrió desde un enlace directo fuera de la
página visible, se actualiza la insignia global y los contadores de la vista cuando
corresponden. Si faltaba el cierre con ambas partes ya confirmadas, el siguiente intento
autorizado lo completa sin duplicar la aceptación. Si falta el residente, el panel informa
que el lado de portería quedó confirmado y la tarjeta sigue abierta en las vistas que
correspondan. Un error de red o del servidor se muestra dentro del panel sin cerrarlo.

## Estados de la interfaz

- **Sin disputas abiertas:** estado positivo con enlace a resueltas recientes.
- **Sin coincidencias:** explica que ningún caso coincide con los filtros y ofrece limpiar
  filtros o ver las abiertas.
- **Sin resueltas en el rango:** sugiere ampliar los días o ver las abiertas.
- **Carga del detalle:** esqueleto con anuncio para lector de pantalla; el diálogo se abre
  de inmediato.
- **Error al cargar:** mensaje con botón **Reintentar** y el botón de cerrar disponible.
- **Guardando:** el botón de confirmación se deshabilita y muestra **Guardando…** sin
  permitir envíos dobles.

El panel devuelve el foco al botón que lo abrió al cerrarse; si la tarjeta ya no existe,
enfoca el siguiente **Abrir caso** o la cabecera. Se cierra con el botón de cerrar, el
clic fuera del panel en escritorio o Escape. Con `prefers-reduced-motion` se desactivan
las animaciones y transiciones. En móvil las tarjetas, los filtros y el panel se apilan
sin scroll horizontal y los controles mantienen objetivos táctiles de al menos 44 px.

## Permisos, alcance y privacidad

- Todas las consultas se acotan al `conjunto_id` de la administración autenticada; un caso
  de otro conjunto responde `404`.
- El detalle por API (`GET /api/admin/disputas/{uuid}`) exige rol `admin`, devuelve solo
  casos en disputa o resueltos del conjunto y no incluye binarios de fotos; las fotos se
  sirven por los endpoints existentes, que verifican rol, conjunto y retención.
- El registro de la confirmación guarda el usuario y el lado que aceptó; nunca registra
  contenido de documentos ni datos personales en logs.
- La foto del paquete se borra a los 30 días de la entrega; la foto de soporte del
  documento se conserva cifrada 12 meses y solo la ven guarda y administración.

## Verificación y capturas

Las pruebas focalizadas del centro de disputas están en
`tests/test_disputas_admin_281.py` (rutas, API, permisos por rol y conjunto, filtros,
estados, render, sintaxis JS). Las capturas y mediciones de Chrome headless están en
[`docs/qa/disputas-admin-281/`](../qa/disputas-admin-281/README.md); las de la miniatura
de la foto en móvil, escritorio y fallo forzado de carga están en
[`docs/qa/disputas-preview-287/`](../qa/disputas-preview-287/README.md).
