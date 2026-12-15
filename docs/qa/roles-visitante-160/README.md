# QA UX/UI: roles del visitante (issue #160)

Verificación de la feature de roles predeterminados y campo editable **Otro** en
`/guarda`, `/residente` y `/admin/historial`, y del arreglo de alineación de los
filtros del historial.

## Entorno

- Rama `efsierraa/roles-visitante`, servidor local `http://127.0.0.1:8125` con una
  copia de `vie_qa.db` migrada por `_ensure_schema()`.
- Usuarios: `guarda_norte`, `res_norte`, `admin_norte`, conjunto `norte`, clave
  `clave123`.
- Chromium headless en 390×844, 610×844 y 1100×800.
- Tres workers independientes verificaron cada superficie sin editar producción:
  - `UXGuarda`: `/guarda`, entrada manual y edición.
  - `UXResidente`: `/residente`, nueva visita, pase y Mis visitas.
  - `UXAdmin`: `/admin/historial`, edición y etiquetas en la tabla.

## Resultado funcional

- El selector muestra las 9 opciones en orden, con «Visitante» por defecto.
- «Especifica el rol» está oculto, deshabilitado, sin `required` y fuera del orden
  de tabulación cuando no se elige Otro.
- Al elegir Otro, el campo aparece, se habilita, pasa a `required`, admite hasta 60
  caracteres y muestra la ayuda. Al volver a una categoría predeterminada se oculta,
  se limpia y se desactiva.
- El navegador bloquea el envío vacío y el patrón `.*\S.*` bloquea un detalle de solo
  espacios; el backend también valida vacío, largo y rol desconocido.
- Al crear o editar una visita con Otro, la etiqueta visible es
  «Otro: <detalle>»; al cambiar a una categoría predeterminada el detalle se borra.
- `/guarda`, `/residente` y `/admin/historial` muestran la etiqueta legible; el Excel
  de ingresos exporta el mismo texto y `visitor_role_label`.
- Sin errores de consola ni scroll horizontal de página en 390/610 px; controles
  táctiles de 44 px en móvil; contraste AA en etiquetas, ayuda, inputs y rol.

## Hallazgos de los workers y resolución

| Hallazgo | Prioridad | Estado |
|---|---|---|
| «Buscar» y «Estado» desalineados en los filtros de `/admin/historial` (reportado por el mantenedor) | P2 | **Corregido**: `.filtros-historial .row { align-items: flex-start; }`. Medido a 1100 px: etiquetas en `top=276.1` e inputs en `top=302.5`. Se revisó `/admin/cuentas`, que usa el mismo filtro, y quedó alineado (`tops=[820,820,820]`, controles en `847`). |
| Nombre accesible duplicado en «Especifica el rol» | P2 | **Corregido**: la ayuda salió del `<label>` y vive en un `<span>` referenciado solo por `aria-describedby`. En Chromium el nombre accesible queda «Especifica el rol» y la descripción aparece una vez. |
| Detalle de Otro solo con espacios pasaba la validación del navegador | P3 | **Corregido**: el input tiene `pattern=".*\S.*"`; `checkValidity()` devuelve `false` con `patternMismatch=true` antes de enviar. |
| La tabla no se actualiza hasta cerrar/recaer tras crear una visita | P2/P3 | Preexistente y fuera del alcance de roles: en `/guarda` cerrar el pase recarga; en `/residente` la tabla se actualiza al recargar. No se cambió para no perder el pase recién generado. |
| Tabla ancha con scroll horizontal y «Editar» fuera del primer pantallazo | P2/P3 | Preexistente del patrón `.table-wrap`; la página no desborda. |
| Tarjeta de edición sin mover/devolver foco y ✕ de 30 px | P2 | Preexistente del componente de tarjetas; no se modificó en esta PR. |
| Texto del rol en tablas a ~11 px | P3 | Legible con contraste 5,57:1; se mantiene el estilo `<small>` de las tablas. |

## Capturas

| Archivo | Vista |
|---|---|
| `guarda-otro-390.png` | `/guarda`, entrada manual con Otro visible a 390 px. |
| `guarda-tabla-otro-390.png` | `/guarda`, «Ingresos de hoy» con «Otro: …» y botón Editar. |
| `residente-otro-390.png` | `/residente`, nueva visita con Otro visible a 390 px. |
| `residente-mis-visitas-390.png` | `/residente`, «Mis visitas» con la etiqueta legible. |
| `admin-editar-otro-390.png` | `/admin/historial`, edición con Otro cargado a 390 px. |
| `admin-editar-otro-1100.png` | `/admin/historial`, edición a 1100 px. |
| `admin-filtros-1100.png` | `/admin/historial`, filtros «Estado» y «Buscar» alineados. |

## Pruebas

```powershell
.venv\Scripts\python -m pytest tests/test_roles_visitante.py tests/test_historial.py -q
node --check app/static/app.js
node --check app/static/js/guarda_ingresos.js
node --check app/static/js/residente.js
node --check app/static/js/admin_historial.js
node --check app/static/js/porteria.js
```
