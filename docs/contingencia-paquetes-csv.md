**Idioma / Language:** Español | [English](contingencia-paquetes-csv-en.md) | [Português](contingencia-paquetes-csv-pt.md) | [Français](contingencia-paquetes-csv-fr.md)

# Recepción de paquetes por CSV durante una caída

Este procedimiento permite que la portería siga registrando paquetes cuando la app VIE no
está disponible, y que administración cargue esos registros cuando vuelva el servicio.
Aplica a guardas y administración de un mismo conjunto; los datos de cada conjunto quedan
aislados y solo la cuenta `admin` del conjunto puede importar.

## Cuándo se usa

- **Durante la caída:** la app no responde o no se puede entrar. La portería anota cada
  paquete recibido en la plantilla CSV.
- **Al volver el servicio:** administración sube el archivo, revisa la vista previa fila
  por fila y confirma la importación. Los paquetes quedan en portería (`en_porteria`) para
  entregarlos con el flujo normal de VIE.

```mermaid
flowchart TD
  A["La app no está disponible"] --> B["Portería anota recepciones en la plantilla CSV"]
  B --> C["Vuelve el servicio"]
  C --> D["Administración sube el CSV en /admin/paquetes/csv"]
  D --> E["Vista previa: filas válidas, duplicadas y errores con motivo"]
  E -->|"Confirma la importación"| F["Paquetes válidos en en_porteria"]
  E -->|"Corrige el archivo"| D
  F --> G["Historial y entrega normal en portería"]
  F --> H["Control de ediciones: usuario, conteos y archivo"]
```

## Antes de una caída

1. Entra como administración a `/admin/paquetes/csv` y pulsa **Descargar plantilla CSV**.
   También está en el repositorio como
   [`docs/plantilla-paquetes-contingencia.csv`](plantilla-paquetes-contingencia.csv) y en
   `/static/ejemplo_paquetes_contingencia.csv`.
2. Imprime o comparte la plantilla con portería. Conviene tenerla disponible sin conexión:
   durante la caída no se puede descargar desde la app.
3. Si el conjunto no usa torre o usa etiquetas propias (por ejemplo **Bloque** y
   **Departamento**), indícalo a portería: en el CSV se usan los mismos valores y etiquetas
   que muestra la app.

La plantilla tiene exactamente este encabezado:

```csv
fecha_hora,destinatario,usuario,nombres,apellidos,torre,apartamento,descripcion,guia,recibido_por,estado,celular,marca_unica
```

## Durante la caída: qué anota portería

Una fila por paquete recibido. Archivo **UTF-8**, separado por **comas** (`,`), con la
primera fila de encabezado. Se ignoran las líneas vacías. Desde Excel: «Guardar como →
CSV UTF-8 (delimitado por comas)». Un archivo en `cp1252` o `ISO-8859-1` se rechaza como
no UTF-8.

| Columna | Obligatoria | Regla |
|---|---|---|
| `fecha_hora` | Sí | Fecha y hora de recepción en la zona horaria efectiva del conjunto (su override IANA o la zona del perfil del país; por defecto `America/Bogota`), formato `AAAA-MM-DD HH:MM`. Se aceptan segundos y marcas ISO 8601 con zona explícita (`AAAA-MM-DDTHH:MM:SS-05:00` o `Z`); una marca con `T` sin zona se rechaza. No puede ser futura (se toleran 5 minutos de margen). Se guarda como la fecha de creación del paquete en UTC. |
| `destinatario` | Sí | `residente` o `tercero`. |
| `usuario` | Según el caso | Para un residente: su usuario activo en el conjunto. Si se escribe, `torre` y `apartamento` deben coincidir con los del residente. |
| `nombres` | Según el caso | Obligatorio para un `tercero` y para un residente que se identifica sin `usuario`. Nombres de pila; máximo 80 caracteres. |
| `apellidos` | Según el caso | Obligatorio para un `tercero` y para un residente que se identifica sin `usuario`. Apellidos; máximo 80 caracteres. |
| `torre` | Si el conjunto usa torre | Valor de la torre o etiqueta configurada (por ejemplo `B`, `A1`, `PH`), máximo 10 caracteres; se guarda en mayúsculas. Si el conjunto no usa torre, puede ir vacía u omitirse y su valor se ignora. |
| `apartamento` | Sí | Valor del apartamento o etiqueta configurada (por ejemplo `502`, `A1`, `101-A`), máximo 10 caracteres. |
| `descripcion` | No | Descripción breve del paquete; máximo 200 caracteres. |
| `guia` | No | Número de guía de la etiqueta: letras, dígitos y guiones, máximo 40 caracteres; se guarda en mayúsculas. No puede repetirse mientras haya un paquete en portería con esa guía; una guía de un paquete ya entregado, cancelado o histórico puede reutilizarse en otra recepción. |
| `recibido_por` | Sí | Nombre de quien recibió el paquete en portería; máximo 120 caracteres. |
| `estado` | No | Vacío o `en_porteria`. Cualquier otro valor rechaza la fila (ver la sección de paquetes ya entregados o devueltos). |
| `celular` | No | Para un `tercero`: 7 a 15 dígitos; se valida con el perfil del país del conjunto (Colombia: los 10 dígitos que empiezan por 3 reciben 57; México: los 10 nacionales reciben 52; Estados Unidos y Canadá: los 10 nacionales reciben 1; Brasil: los 11 nacionales reciben 55). No se usa para enviar avisos. |
| `marca_unica` | No | Identificador de la fila, máximo 80 caracteres. Sirve para reconocer una fila ya importada; se compara sin distinguir mayúsculas, tildes ni espacios repetidos. Si falta, se usa un hash del contenido de la fila. |

El encabezado admite los nombres canónicos de la tabla anterior y también las etiquetas
configuradas del conjunto para torre y apartamento (por ejemplo `bloque` y
`departamento`) en lugar de `torre` y `apartamento`. Si una etiqueta configurada coincide
con una columna reservada (`usuario`, `estado`, `guia`, etc.), usa el nombre canónico
`torre` o `apartamento`: la etiqueta no reemplaza columnas reservadas. El orden de las
columnas es libre; la plantilla ya trae el orden completo. Los valores de torre y
apartamento son alfanuméricos y aceptan los formatos que ya usa la app (`A1`, `PH`,
`101-A`).

Ejemplo con las etiquetas por defecto:

```csv
fecha_hora,destinatario,usuario,nombres,apellidos,torre,apartamento,descripcion,guia,recibido_por,estado,celular,marca_unica
2026-01-15 10:30,residente,residente1,Residenta,Uno,1,101,Caja mediana,ABC-12345,Guarda Turno,en_porteria,,
2026-01-15 10:35,tercero,,Ana,Martínez,1,101,Sobre blanco,,Guarda Turno,,3001234567,C-002
```

### Cómo se identifica al residente

- **Con `usuario`:** se usa ese usuario activo del mismo conjunto. Si además se escriben
  `torre` y `apartamento`, deben coincidir con los del residente; si no coinciden, la fila
  es error.
- **Sin `usuario`:** se buscan coincidencias exactas entre residentes activos del conjunto
  por `nombres`, `apellidos`, `torre` (cuando el conjunto usa torre) y `apartamento`, sin
  distinguir mayúsculas ni tildes. Si no hay ningún residente o hay más de uno, la fila es
  error y se informa el motivo; hay que escribir el `usuario` para desambiguar.
- Un residente inactivo, de otro conjunto o con rol distinto de `residente` no cuenta.

### Terceros

Con `destinatario=tercero` se crea un paquete de no registrado (`tercero=True`) con los
datos disponibles: nombres, apellidos, destino, descripción, guía y celular opcional. El
paquete queda enlazado provisionalmente a la cuenta que importa hasta que administración
lo asigne a un residente, igual que un paquete de tercero registrado en portería. La torre
y el apartamento se guardan tal como vienen en la etiqueta, igual que en el registro
manual; no se validan contra el padrón de residentes.

### Paquetes ya entregados o devueltos durante la caída

El CSV es un registro de **recepciones**. Solo se importan filas con `estado` vacío o
`en_porteria`. Si una fila trae `entregado`, `devuelto`, `cancelado` o cualquier otro
estado, se rechaza con un motivo claro y no se crea el paquete: VIE no inventa una entrega
o cancelación sin la evidencia y el flujo normal de portería.

Si un paquete ya se entregó o devolvió durante la caída, anótalo como recepción en el CSV
(estado vacío o `en_porteria`) y, después de importarlo, completa la entrega o la
cancelación en portería como con cualquier paquete. La entrega registra el método y los
datos del documento cuando corresponde; la cancelación solo aplica desde `en_porteria`.

## Al volver el servicio: importación por administración

1. Entra a `/admin/paquetes/csv` desde la tarjeta **Paquetes recibidos durante una caída
   (CSV)** de `/admin` o desde el menú. El enlace de la plantilla también está en `/admin`.
2. Pulsa **Revisar CSV** y elige el archivo. La app valida el encabezado y cada fila, y
   muestra una **vista previa** sin crear paquetes: total, filas por crear, duplicadas y
   rechazadas, con el motivo por línea.
3. Corrige el archivo si hay errores y vuelve a revisarlo. Los duplicados no son errores:
   indican que esa fila ya se importó o que ya hay un paquete en portería con esa guía.
4. Pulsa **Confirmar importación**. Solo se crean las filas válidas; las filas con error o
   duplicadas no se importan y el resultado final muestra creados, duplicados y rechazados
   con el motivo de cada fila.
5. Verifica en `/admin/historial?tipo=paquetes&estado=en_porteria` que aparecen los
   paquetes nuevos. En portería se entregan normalmente con QR, código o búsqueda; tienen
   código corto y no tienen foto porque se registraron en papel. El flujo de entrega,
   confirmación, disputa y retención es el mismo que el de cualquier paquete.
6. Revisa el **Control de ediciones** en `/admin/historial`: la importación queda con quién
   la hizo, la fecha, cuántas filas se crearon, duplicaron o rechazaron y la referencia del
   archivo (nombre y hash). No se guarda el contenido de las filas en ese registro.

### Límites, errores y archivo vacío

- Tamaño máximo del archivo: **1 MB**; máximo **1000 filas** de datos (sin contar el
  encabezado). El archivo se lee con un tope y un archivo mayor se rechaza con un error
  controlado sin importar nada.
- Un archivo vacío, sin filas de datos, con encabezado inválido o que no sea UTF-8 se
  rechaza completo con un mensaje claro; no se crea ningún paquete.
- Cada fila inválida se informa con su número de línea y motivo; el resto de filas válidas
  sí se importa. No se importa ninguna fila en silencio.
- Los errores de la API responden `400` con el detalle traducido al idioma activo.

### Idempotencia: volver a subir el mismo archivo

Cada fila válida recibe una clave persistida en el paquete:

- Si la fila trae `marca_unica`, la clave es esa marca.
- Si no, es un hash determinista de la fecha, el destinatario, el destino, la descripción,
  la guía, quien recibió, el celular y los datos del destinatario.

Antes de crear se comprueba la clave y que no haya otro paquete en portería con la misma
guía. Volver a subir el mismo archivo no crea paquetes: todas las filas aparecen como
duplicadas. Una fila repetida dentro del mismo archivo también se marca como duplicada, y
una guía de un paquete que sigue en portería (por ejemplo, un paquete registrado en línea
antes de la caída) impide duplicar. Una guía de un paquete ya entregado, cancelado o
histórico puede reutilizarse en otra recepción; si la fila no tiene `marca_unica`, la clave
de la fila sigue evitando duplicar exactamente la misma recepción. Una fila que cambió su
contenido sin `marca_unica` ni guía se considera un paquete distinto; para corregir una
fila ya importada, edítala desde el historial o regístrala de nuevo solo si de verdad es
otro paquete.

### Sin notificaciones automáticas

Los paquetes importados de una contingencia no disparan avisos inmediatos ni recordatorios
periódicos al residente por WhatsApp ni por correo. El residente los ve en su app y la
portería los entrega con el flujo normal. Esta regla es deliberada para no saturar a los
residentes con avisos atrasados de paquetes que ya llegaron durante la caída.

## Referencia técnica

- Pantalla: `GET /admin/paquetes/csv` (solo rol `admin`). Plantilla:
  `GET /admin/paquetes/plantilla.csv` (solo rol `admin`).
- API: `POST /api/admin/paquetes/csv/preview` y `POST
  /api/admin/paquetes/csv/importar`, con `multipart/form-data` y campo `file`; ambas exigen
  sesión `admin` del conjunto.
- Implementación: [`app/paquetes_csv.py`](../app/paquetes_csv.py). Campos nuevos en
  `packages`: `recibido_por`, `clave_contingencia` (índice único por `conjunto_id`) e
  `importado_contingencia`; la migración es idempotente en SQLite y PostgreSQL.
- El aviso inmediato y el barrido de recordatorios excluyen
  `importado_contingencia=True`.
- Pruebas: [`tests/test_paquetes_csv_244.py`](../tests/test_paquetes_csv_244.py).
