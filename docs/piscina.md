# Piscina: entradas y salidas con acompañante

[Español](piscina.md) | [English](piscina-en.md) | [Português](piscina-pt.md) | [Français](piscina-fr.md)

Rol `piscina` (guarda de piscina). Registra quién está dentro del área. Una
regla sostiene el flujo: **un adulto residente entra solo; los niños nunca
entran ni salen solos**, siempre ligados a su acompañante.

## Reglas de negocio

- **Entra un adulto residente.** Solo residentes activos con residencia registrada:
  apartamento y, si el conjunto usa torre, torre (ver
  [configuracion-conjunto.md](configuracion-conjunto.md); `_residente_piscina`,
  `app/routers/api.py`). El invitado es una fila aparte
  ligada a un residente *padrino*.
- **Los niños entran con un adulto.** Cada niño se registra con **nombres y
  apellidos** (edad opcional, 0-17) y queda ligado a la fila del adulto con
  `acompanante_acceso_id`. Hasta 10 niños por registro (`MAX_NINOS_PISCINA`).
- **Invitados.** Un invitado adulto queda ligado a un residente **padrino**
  (`resident_id`). Puede traer sus propios niños y su destino es la residencia
  del padrino. El padrino esté dentro o no, el invitado no lo representa.
- **Una entrada por persona.** No se ingresa a quien ya está dentro: adulto,
  niño (mismo nombre con su acompañante) o invitado (mismo nombre completo).

## Salida

- El **niño no puede salir por su cuenta**: `POST /piscina/salida/{fila_id}` sobre una
  fila de niño responde **400** ("usa su salida en grupo").
- La salida de un adulto o invitado cierra su grupo: su fila más sus **niños
  abiertos** (`acompanante_acceso_id == fila.id`), con la misma hora y el mismo
  guarda.
- Invitado y residente son independientes: cada uno sale con sus niños sin tocar
  la fila del otro.
- La salida de un grupo se serializa: si dos peticiones intentan cerrar el mismo
  grupo a la vez, una sola lo cierra y la otra recibe **404** («Registro no
  encontrado o ya fuera de la piscina») sin cambiar la hora ni el guarda.
- Un ingreso de niños simultáneo con la salida del mismo residente se serializa
  con la salida: o los niños entran antes y se cierran con el grupo, o la salida
  termina primero y el ingreso registra una fila nueva para el adulto. Ningún
  niño queda abierto ligado a una fila ya cerrada.

En la página, el botón de salida de un grupo abre un diálogo de confirmación que lista a
todos los que salen (adulto o invitado y sus niños). **Cancelar** tiene el foco inicial;
**Cancelar** o **Escape** cierran el diálogo sin enviar y el foco vuelve al botón que lo
abrió. Si el grupo ya salió mientras el diálogo estaba abierto, la página muestra el
aviso y actualiza la lista.

## Validaciones

- Nombres y apellidos obligatorios (adulto, invitado y niños), con largo máximo.
  La edad del niño, si se digita, va entre 0 y 17.
- El acompañante o padrino debe ser un residente activo con residencia registrada
  (apartamento y, si el conjunto usa torre, torre).
- Los ingresos y salidas concurrentes del mismo residente se serializan con
  bloqueo de fila (`FOR UPDATE`; en la salida, sobre el residente y la fila
  cabecera): un doble toque no crea filas duplicadas ni cierra dos veces el
  mismo grupo. En SQLite, donde `FOR UPDATE` no bloquea, la transacción abre con
  `BEGIN IMMEDIATE`.

## Páginas y endpoints

| Ruta | Qué hace |
|---|---|
| `GET /piscina` | Página del rol: **"En la piscina ahora"** en tarjetas de grupo con buscador y paginación de 25 grupos, tarjeta guiada **Registrar ingreso** e **Ingresos de hoy** en lista compacta con paginación de 50 |
| `POST /piscina/ingreso` | Entrada de un adulto residente (`resident_id`) |
| `POST /piscina/ingreso-nino` | Entrada de uno o varios niños con su acompañante (`acompanante_id`, `ninos[]`). Si el adulto no estaba dentro, lo crea y lo vincula |
| `POST /piscina/ingreso-invitado` | Entrada de invitado (`nombres`, `apellidos`, `padrino_id`, `ninos[]` opcional) |
| `POST /piscina/salida/{fila_id}` | Salida individual (adulto/invitado) o del grupo con sus niños |
| `GET /api/residentes?q=` | Buscador de residentes para armar el flujo (nombre o destino con la etiqueta configurada, por ejemplo `Bloque 4 1005`); disponible para guarda, piscina y admin |

Todos los endpoints de escritura exigen rol `piscina` o `admin`. La página exige
el permiso `piscina` (`require_page` / `require_api` en `app/auth.py`).

## «En la piscina ahora»

La lista muestra una **tarjeta por grupo**: una por cada adulto residente o invitado y
otra por cada niño abierto que no tiene un acompañante abierto. Cada tarjeta muestra el
nombre y el tipo de la cabecera del grupo, el destino guardado al entrar, la hora de
entrada y, en un invitado, su vínculo con el padrino. Los niños abiertos del grupo
aparecen dentro de la tarjeta con su nombre y su edad (si se registró).

- **Salida del grupo:** el botón principal de la tarjeta dice **Salir**, **Salir con 1
  niño** o **Salir con N niños** según los niños abiertos del grupo. Los niños nunca
  tienen botón de salida.
- **Grupo huérfano:** un niño abierto sin acompañante abierto aparece en su propia
  tarjeta de aviso con el texto «Sin acompañante abierto: no puede salir por su cuenta.
  Avisa a administración.» y sin botón de salida.
- **Resumen:** encima de la lista se muestra la cantidad de grupos y de personas dentro
  del resultado filtrado.
- **Paginación:** 25 grupos por página, con la página y el filtro en los enlaces. Un grupo
  no se parte entre páginas.

Un residente y sus invitados son grupos independientes: si el residente y un invitado
están dentro a la vez, aparecen en tarjetas separadas y cada uno sale con sus niños.

## Buscador de «En la piscina ahora»

La búsqueda trabaja por **grupo**: si cualquier integrante del grupo coincide, se muestra
el grupo completo (la cabecera y todos sus niños abiertos) con su botón de salida. Buscar
el nombre de un niño devuelve la tarjeta de su acompañante y permite salir con él. Un
niño huérfano también se encuentra por su nombre y se muestra en su tarjeta de aviso.

- **Términos clave:** cada palabra debe coincidir en el nombre (adulto residente, niño,
  invitado o padrino), usuario, torre, apartamento o destino compuesto con la etiqueta
  configurada. Acepta la etiqueta con la torre (`Bloque 4`), la torre o el apartamento
  (`1005`, `101-A`) y los destinos `Bloque 4 1005`, `4-1005` o `4.1005`; se requieren al
  menos 2 caracteres. Los formatos heredados `T4 1005` y `T4.1005` se siguen aceptando. La
  etiqueta sola o un fragmento de ella no lista a todos los residentes; si el conjunto no
  usa torre, se busca por apartamento (por ejemplo `101` o `101-A`) o por nombre.
- **Nombre:** cada palabra con letras debe aparecer en el nombre del adulto residente,
  del niño, del invitado o del padrino.
- La paginación conserva el texto buscado (`q`), numera grupos, muestra el total, «Página X de Y» y salto directo, y vuelve a la sección al cambiar de página.

## «Registrar ingreso»

El registro se hace en una sola tarjeta guiada:

1. **Residente:** se busca y se selecciona un residente activo en el campo **Residente
   (acompañante o padrino)**, que acepta nombre o destino. El botón **Cambiar** limpia la
   selección y vuelve al buscador. El botón principal está deshabilitado hasta que hay un
   residente seleccionado.
2. **Tipo de entrada:** se elige **Entra solo**, **Con niños** o **Invitado**. La tarjeta
   muestra solo los campos del tipo elegido y conserva lo escrito en los bloques ocultos
   al cambiar de tipo.
3. **Campos del tipo:** **Entra solo** no pide más datos. **Con niños** agrega filas de
   niños con nombres, apellidos y edad opcional (entero de 0 a 17), hasta 10, con botón
   para agregar y quitar. **Invitado** pide nombres y apellidos del invitado, muestra el
   padrino derivado del residente seleccionado como «Invitado de …» (sin campo aparte) y
   permite agregar niños del invitado con las mismas reglas.
4. **Botón principal:** su texto indica la acción: **Registrar entrada**, **Registrar con
   1 niño**, **Registrar con N niños** o **Registrar invitado**. Se deshabilita mientras se
   envía.

Las validaciones del navegador y los errores de la API se muestran en la tarjeta y junto
al campo correspondiente, con `aria-invalid` y aviso `role="alert"`, sin mover la vista ni
el foco y sin borrar lo escrito. La página no usa `alert()`.

## «Ingresos de hoy»

La lista es compacta y no necesita scroll horizontal en móvil. Cada registro muestra la
persona con su tipo, el destino, la hora de entrada, la salida o **Aún dentro**, la
duración cuando ya salió y quién registró la entrada como dato secundario. La paginación
es de 50 registros por página.

## Supervisión admin

En **Admin → Historial → Piscina** (`tipo=piscina`) administración ve todas las
filas con filtros de **fecha**, **texto** y **torre/apto**:

| Columna | Contenido |
|---|---|
| Persona | Residente, niño o invitado |
| Tipo | Adulto / Niño / Invitado (chip) |
| Vínculo | "con {acompañante}" o "invitado de {padrino}" |
| Destino | Torre y apartamento guardados al entrar; se muestran con las etiquetas configuradas del conjunto |
| Entrada / Salida | Hora local del conjunto (su zona horaria efectiva) |
| Duración | Calculada cuando ya salió |

La **exportación a Excel** (`/admin/exportar?piscina=1`) agrega una hoja
**Piscina** con las mismas columnas más "Registró" (quién registró la entrada).
El dashboard admin muestra el contador de personas actualmente en piscina.

## Creación de cuentas del rol

El rol `piscina` se crea desde **Administración → Cuentas** o importando CSV.
No habita una unidad, así que se crea **sin apartamento** (ni torre si el conjunto la
usa; solo los residentes los requieren; ver `_crear_usuario`). El CSV de ejemplo ya incluye un
usuario piscina (`app/static/ejemplo_usuarios.csv`) y el formato está en el README.

## Relación con otras reglas

- El destino que se guarda es una **foto** de torre/apartamento al entrar: si el
  residente cambia de unidad, los registros viejos no se alteran.
- Para el alcance de autorización del rol y el mapeo SOC 2 / Ley 1581, ver
  `auditoria_seguridad.md`.
- Pruebas: `tests/test_piscina.py`.
