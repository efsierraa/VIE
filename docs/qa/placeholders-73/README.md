# Capturas: placeholders en móvil (issue #73)

Comprobación a 390 × 844 y 610 × 844 (CSS) en Chromium headless, sobre una copia de
`vie_qa.db` con el conjunto Norte y cuentas de QA para guarda, residente, administración,
piscina y plataforma.

Los campos de celular de `/guarda` y `/residente` explicaban el envío por WhatsApp dentro
del `placeholder`; a 390 px el texto se cortaba. Ahora el `placeholder` es solo el ejemplo y
la explicación queda en una línea de ayuda bajo el campo, con `aria-describedby`.

## Revisión a 390 px

Se midió cada `placeholder` visible contra el ancho de contenido de su campo, con la misma
fuente y tamaño. Un texto más ancho que el campo cuenta como cortado. Los campos ocultos se
midieron después de abrir su panel o su `<details>`.

| Pantalla | Campo | Antes | Corrección |
|---|---|---|---|
| `/guarda` | Celular (entrada manual) | `Ej: 300 123 4567 — activa el envío del pase por WhatsApp` se cortaba en «…del pas» | `Ej: 300 123 4567` y ayuda bajo el campo; desde #93, «Se guarda para contacto y recordatorios; no hace falta para enviar el pase.» |
| `/residente` | Celular del visitante | se cortaba en «…por Wh» | el mismo ejemplo y la misma ayuda |
| `/admin/cuentas` | Buscar | `Nombre, usuario, celular o destino` se cortaba en «Nombre, usuario, c» porque compartía fila con Rol y Estado | el formulario usa `filtros-historial`: a 640 px o menos los filtros se apilan y el texto cabe completo; el texto no cambia |
| `/piscina` | Nombres del invitado | `Ej: Carlos Andrés` se cortaba en «Ej: Carlos André» | `Ej: Carlos` |
| `/piscina` | Apellidos del invitado | `Ej: Rodríguez López` se cortaba en «Ej: Rodríguez Ló» | `Ej: Rodríguez` |
| `/piscina` | Apellidos del niño (fila que genera `piscina.js`) | `Ej: Pérez Gómez` se recortaba 2 px | `Ej: Pérez` |

Las capturas `despues-*` de esta carpeta son de #73 y conservan la ayuda anterior («Activa el
envío del pase por WhatsApp.»); el texto vigente es el de la tabla.

El resto de los `placeholder` de `app/templates/` cabe a 390 px y no cambió: inicio de sesión,
`/cuenta`, formulario de paquetes (incluido el bloque de no registrados), historial,
plataforma, creación de cuentas y los demás campos de `/guarda`, `/residente` y `/piscina`.

## Capturas

| Captura | Qué muestra |
|---|---|
| `antes-guarda-390.png`, `despues-guarda-390.png` | `/guarda` a 390 px: antes el celular se cortaba en «…del pas»; después el ejemplo cabe y la ayuda queda debajo. La entrada manual está abierta. |
| `antes-guarda-610.png`, `despues-guarda-610.png` | Lo mismo a 610 px, donde el texto anterior ya cabía. |
| `antes-residente-390.png`, `despues-residente-390.png` | `/residente` a 390 px: antes el celular se cortaba en «…por Wh»; después el ejemplo cabe y la ayuda queda debajo. |
| `antes-residente-610.png`, `despues-residente-610.png` | Lo mismo a 610 px. |

## Verificación

- `pytest -q`: 283 pruebas, 2 avisos.
- `node --check app/static/js/piscina.js`.
- Medición en Chromium headless a 390 px de todos los `placeholder` de las pantallas con
  formularios, incluidas las filas de niños que genera `piscina.js` y el bloque de paquetes
  para no registrados.
