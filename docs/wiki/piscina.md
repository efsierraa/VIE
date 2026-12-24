**Idioma / Language:** Español | [English](piscina-en) | [Português](piscina-pt) | [Français](piscina-fr)

# Piscina

La cuenta con rol `piscina` (o la administración) registra quién está dentro del área de piscina. La regla central: **un adulto residente entra solo; los niños nunca entran ni salen solos**, siempre ligados a su acompañante.

**Piscina no aplica al pase de visita ni a los avisos por canal:** no genera pases, no pide correo o celular al visitante y no envía notificaciones por correo ni por WhatsApp. El registro se consulta en la pantalla y en el historial de administración, sin tarjeta de pase ni estado de aviso.

## Flujo

```mermaid
flowchart TD
  A[Persona llega a la piscina] --> B{¿Es residente, invitado o niño con adulto?}
  B -->|Adulto residente| C[Buscar residente activo con torre y apartamento]
  B -->|Invitado adulto| D[Elegir residente padrino y registrar nombres y apellidos]
  B -->|Niño| E[Registrar con su acompañante: nombres, apellidos y edad opcional]
  C --> F[Entrada registrada]
  D --> F
  E --> F
  F --> G[En la piscina ahora]
  G --> H[Salida: adulto o invitado sale con sus niños]
```

## Reglas de entrada

- **Adulto residente:** solo un residente activo con torre y apartamento. Se registra como entrada de adulto.
- **Niños:** siempre con un adulto. Se registran con nombres y apellidos; la edad es opcional y, si se digita, va entre 0 y 17 años. Se admiten hasta 10 niños por registro.
- **Invitados:** un invitado adulto queda ligado a un residente **padrino** y su destino es la residencia del padrino. Puede traer sus propios niños. El padrino esté dentro o no, el invitado no lo representa.
- **Una entrada por persona:** no se ingresa a quien ya está dentro: mismo adulto, mismo niño con su acompañante o mismo invitado con su nombre completo.
- **Nombres y apellidos obligatorios** para adulto, invitado y niños, con largo máximo.
- **Destino:** se guarda una foto de torre y apartamento al entrar; si el residente cambia de unidad, los registros viejos no se alteran.

## Salida

- El **niño no puede salir solo**: intentar una salida individual de un niño responde 400 con «usa su salida en grupo».
- La salida de un adulto o invitado **cierra su grupo**: su fila más sus niños abiertos, con la misma hora y el mismo guarda.
- Invitado y residente son independientes: cada uno sale con sus niños sin tocar la fila del otro.
- En la lista, cada adulto o invitado con niños muestra **Salir con N**; los niños no tienen botón de salida.

## Pantalla del rol

En `/piscina`:

- **En la piscina ahora:** lista con buscador y paginación.
- **Ingresos de hoy:** registros del día.
- **Registrar ingreso:** adulto residente, invitado o niño con acompañante. Los botones de registro consecutivos, como **＋ Agregar niño del invitado** y **Entrada invitado**, quedan separados entre sí y envuelven sin tocarse en móvil y escritorio.

El buscador de **En la piscina ahora** acepta:

- **Destino exacto:** torre y apartamento juntos (`T4 1005`, `4-1005`, `T4.1005`). Torre sola o apartamento solo no busca.
- **Nombre:** cada palabra con letras debe aparecer en el nombre del residente, del niño o del invitado; los números sueltos no buscan.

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

## Cuenta del rol

El rol `piscina` se crea desde **Administración → Cuentas** o por CSV. No habita una unidad, así que se crea **sin torre ni apartamento**; solo los residentes requieren esos campos. Si administrativamente también atiende portería, su cuenta de guarda es un rol aparte. Ver [Cuentas](cuentas).

## Torre y etiquetas configurables

La administración decide en `/admin` si el conjunto usa torre y cómo se llaman los campos. Con torre activa, un residente requiere torre y apartamento y la búsqueda de destino los combina (`T4 1005`, `4-1005`, `T4.1005` o la etiqueta configurada). Con torre desactivada, el residente solo requiere apartamento, el buscador acepta apartamento (`101`, `101-A`) o nombre, y el campo de torre desaparece de formularios y filtros. Los destinos históricos conservan su torre y se muestran con las etiquetas configuradas. Ver [`docs/configuracion-conjunto.md`](https://github.com/efsierraa/VIE/blob/main/docs/configuracion-conjunto.md).

Detalle técnico: [`docs/piscina.md`](https://github.com/efsierraa/VIE/blob/main/docs/piscina.md).
