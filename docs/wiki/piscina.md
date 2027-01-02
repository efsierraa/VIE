**Idioma / Language:** Español | [English](piscina-en) | [Português](piscina-pt) | [Français](piscina-fr)

# Piscina

**Ejemplos de la app:** cada funcionalidad descrita incluye capturas reales de la app en este idioma; el asistente de soporte puede devolverlas en sus respuestas.

La cuenta con rol `piscina` (o la administración) registra quién está dentro del área de piscina. La regla central: **un adulto residente entra solo; los niños nunca entran ni salen solos**, siempre ligados a su acompañante.

**Piscina no aplica al pase de visita ni a los avisos por canal:** no genera pases, no pide correo o celular al visitante y no envía notificaciones por correo ni por WhatsApp. El registro se consulta en la pantalla y en el historial de administración, sin tarjeta de pase ni estado de aviso.

## Flujo

```mermaid
flowchart TD
  A[Persona llega a la piscina] --> B[Buscar y seleccionar residente: acompañante o padrino]
  B --> C{Tipo de entrada}
  C -->|Entra solo| F[Registrar entrada]
  C -->|Con niños| E[Agregar niños: nombres, apellidos y edad opcional]
  C -->|Invitado| D[Registrar nombres y apellidos del invitado y, si aplica, sus niños]
  E --> F
  D --> F
  F --> G[En la piscina ahora: tarjeta del grupo]
  G --> H[Salir: confirmar el grupo completo, adulto o invitado con sus niños]
```

![Tarjeta Registrar ingreso de piscina con residente seleccionado y opciones Entra solo, Con niños o Invitado.](piscina-registrar-es.webp)

*Ejemplo de la app: Tarjeta Registrar ingreso de piscina con residente seleccionado y opciones Entra solo, Con niños o Invitado.*

## Reglas de entrada

- **Adulto residente:** solo un residente activo con torre y apartamento. Se registra como entrada de adulto.
- **Niños:** siempre con un adulto. Se registran con nombres y apellidos; la edad es opcional y, si se digita, va entre 0 y 17 años. Se admiten hasta 10 niños por registro.
- **Invitados:** un invitado adulto queda ligado a un residente **padrino** y su destino es la residencia del padrino. Puede traer sus propios niños. El padrino esté dentro o no, el invitado no lo representa.
- **Una entrada por persona:** no se ingresa a quien ya está dentro: mismo adulto, mismo niño con su acompañante o mismo invitado con su nombre completo.
- **Nombres y apellidos obligatorios** para adulto, invitado y niños, con largo máximo.
- **Destino:** se guarda una foto de torre y apartamento al entrar; si el residente cambia de unidad, los registros viejos no se alteran.

![Tarjeta Registrar ingreso de piscina con residente seleccionado y opciones Entra solo, Con niños o Invitado.](piscina-registrar-es.webp)

*Ejemplo de la app: Tarjeta Registrar ingreso de piscina con residente seleccionado y opciones Entra solo, Con niños o Invitado.*

## Salida

- El **niño no puede salir por su cuenta**: intentar una salida individual de un niño responde 400 con «usa su salida en grupo».
- La salida de un adulto o invitado **cierra su grupo**: su fila más sus niños abiertos, con la misma hora y el mismo guarda.
- Invitado y residente son independientes: cada uno sale con sus niños sin tocar la fila del otro.
- En la lista, cada grupo de adulto o invitado tiene un botón **Salir**, **Salir con 1 niño** o **Salir con N niños** según sus niños abiertos; los niños no tienen botón de salida.
- El botón abre un diálogo de confirmación que lista a todos los que salen (adulto o invitado y sus niños). **Cancelar** recibe el foco inicial; **Cancelar** o **Escape** cierran sin enviar y el foco vuelve al botón de origen. Si el grupo ya salió, la página avisa y actualiza la lista.
- Un niño abierto sin acompañante abierto aparece en su propia tarjeta de aviso («Sin acompañante abierto: no puede salir por su cuenta. Avisa a administración.») y no tiene botón de salida.
- La salida de un grupo se serializa: si dos peticiones intentan cerrarlo a la vez, una sola lo cierra y la otra recibe **404** («Registro no encontrado o ya fuera de la piscina») sin modificar la hora ni el guarda.
- Un ingreso de niños simultáneo con la salida del mismo residente se serializa con ella: o los niños entran antes y salen con el grupo, o la salida termina primero y el ingreso registra una fila nueva para el adulto. Ningún niño queda abierto ligado a una fila ya cerrada.

![Pantalla /piscina con los grupos actualmente en la piscina, búsqueda y el botón Salir con sus niños.](piscina-ahora-es.webp)

*Ejemplo de la app: Pantalla /piscina con los grupos actualmente en la piscina, búsqueda y el botón Salir con sus niños.*

![Diálogo de confirmación de salida de piscina que lista al adulto o invitado y sus niños.](piscina-salida-dialogo-es.webp)

*Ejemplo de la app: Diálogo de confirmación de salida de piscina que lista al adulto o invitado y sus niños.*

## Pantalla del rol

En `/piscina`:

- **En la piscina ahora:** una tarjeta por grupo (adulto residente o invitado con sus niños abiertos) con nombre y tipo, destino guardado, hora de entrada, vínculo del invitado con su padrino y botón de salida del grupo; un niño abierto sin acompañante abierto se muestra en una tarjeta de aviso sin botón de salida. Encima de la lista se muestra el resumen de grupos y personas dentro. La paginación es de 25 grupos por página y un grupo no se parte entre páginas.
- **Ingresos de hoy:** lista compacta sin scroll horizontal en móvil con persona y tipo, destino, entrada, salida o **Aún dentro**, duración cuando ya salió y quién registró la entrada. La paginación es de 50 registros por página.
- **Registrar ingreso:** una sola tarjeta guiada. Se busca y selecciona al residente en **Residente (acompañante o padrino)** (botón **Cambiar** para reemplazarlo), se elige el tipo visible **Entra solo**, **Con niños** o **Invitado** y solo se llenan los campos de ese tipo. En **Invitado**, el padrino se muestra como texto derivado del residente seleccionado («Invitado de …»); los niños se registran con nombres, apellidos y edad opcional (0 a 17), hasta 10, y se pueden agregar o quitar. El botón principal dice la acción (**Registrar entrada**, **Registrar con 1 niño**, **Registrar con N niños** o **Registrar invitado**). Los errores se muestran en la tarjeta y junto al campo, sin mover la vista ni el foco.

El buscador de **En la piscina ahora** trabaja por grupo: si cualquier integrante coincide, se muestra el grupo completo con su botón de salida, y buscar el nombre de un niño devuelve la tarjeta de su acompañante. Acepta:

- **Términos clave:** cada palabra debe coincidir en el nombre (adulto residente, niño, invitado o padrino), usuario, torre, apartamento o destino compuesto con la etiqueta configurada. Acepta la etiqueta con la torre (`Bloque 4`), la torre o el apartamento (`1005`, `101-A`) y los destinos `Bloque 4 1005`, `4-1005` o `4.1005`; se requieren al menos 2 caracteres. Los formatos heredados `T4 1005` y `T4.1005` se siguen aceptando. La etiqueta sola (`Bloque`) o un fragmento suyo no lista a todos los residentes; combínala con la torre o el apartamento. Si el conjunto no usa torre, busca por apartamento (`101`, `101-A`) o por nombre.
- **Nombre:** cada palabra con letras debe aparecer en el nombre del adulto residente, del niño, del invitado o del padrino.
- La paginación conserva el texto buscado y vuelve a la sección **En la piscina ahora** al cambiar de página.
- **Ingresos de hoy** muestra el total de resultados, «Página X de Y» y salto directo a la página; al cambiar de página vuelve a su sección.

![Pantalla /piscina con los grupos actualmente en la piscina, búsqueda y el botón Salir con sus niños.](piscina-ahora-es.webp)

*Ejemplo de la app: Pantalla /piscina con los grupos actualmente en la piscina, búsqueda y el botón Salir con sus niños.*

![Tarjeta Registrar ingreso de piscina con residente seleccionado y opciones Entra solo, Con niños o Invitado.](piscina-registrar-es.webp)

*Ejemplo de la app: Tarjeta Registrar ingreso de piscina con residente seleccionado y opciones Entra solo, Con niños o Invitado.*

## Supervisión de administración

En **Admin → Historial → Piscina** administración ve todas las filas con filtros de fecha, texto y torre/apto:

| Columna | Contenido |
|---|---|
| Persona | Residente, niño o invitado. |
| Tipo | Adulto, Niño o Invitado. |
| Vínculo | «con {acompañante}» o «invitado de {padrino}». |
| Destino | Torre y apartamento. |
| Entrada / Salida | Hora local del conjunto (su zona horaria efectiva). |
| Duración | Calculada cuando ya salió. |

La exportación a Excel agrega una hoja **Piscina** con las mismas columnas y «Registró» (quién registró la entrada). El dashboard de administración muestra el contador de personas actualmente en piscina.

![Sección Piscina del historial con persona, tipo, vínculo, destino, entrada, salida y duración.](admin-historial-piscina-es.webp)

*Ejemplo de la app: Sección Piscina del historial con persona, tipo, vínculo, destino, entrada, salida y duración.*

## Cuenta del rol

El rol `piscina` se crea desde **Administración → Cuentas** o por CSV. No habita una unidad, así que se crea **sin torre ni apartamento**; solo los residentes requieren esos campos. Si administrativamente también atiende portería, su cuenta de guarda es un rol aparte. Ver [Cuentas](cuentas).

![Pantalla /admin/cuentas con el alta de una cuenta y la importación de usuarios desde CSV.](admin-cuentas-es.webp)

*Ejemplo de la app: Pantalla /admin/cuentas con el alta de una cuenta y la importación de usuarios desde CSV.*

## Torre y etiquetas configurables

La administración decide en `/admin` si el conjunto usa torre y cómo se llaman los campos. Con torre activa, un residente requiere torre y apartamento y la búsqueda por términos clave acepta la etiqueta configurada, la torre, el apartamento y los destinos combinados (`Bloque 4`, `Bloque 4 1005`, `4-1005`, `4.1005` o la etiqueta configurada; `T4 1005` y `T4.1005` se siguen aceptando). Con torre desactivada, el residente solo requiere apartamento, el buscador acepta apartamento (`101`, `101-A`) o nombre, y el campo de torre desaparece de formularios y filtros. Los destinos históricos conservan su torre y se muestran con las etiquetas configuradas. Ver [`docs/configuracion-conjunto.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto.md).

Detalle técnico: [`docs/piscina.md`](https://github.com/mapacho314/VIE/blob/main/docs/piscina.md).

![Configuración del conjunto en /admin: uso de torre, etiquetas de torre y apartamento, zona horaria y canales.](admin-configuracion-es.webp)

*Ejemplo de la app: Configuración del conjunto en /admin: uso de torre, etiquetas de torre y apartamento, zona horaria y canales.*
