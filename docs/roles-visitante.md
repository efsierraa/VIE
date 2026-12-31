# Roles del visitante

[Español](roles-visitante.md) | [English](roles-visitante-en.md) | [Português](roles-visitante-pt.md) | [Français](roles-visitante-fr.md)

## Qué resuelve

Una visita se registra con un **rol del visitante** para que portería, residentes y
administración sepan con quién tratan: un domiciliario no es lo mismo que un plomero, un
familiar o un proveedor. Antes el formulario solo ofrecía «Visitante» y «Domiciliario»;
ahora hay una lista de categorías frecuentes y la opción **Otro** con un detalle
editable para los casos que no encajan.

El rol **no** concede permisos ni cambia la validación del pase en portería: clasifica la
visita. Como única excepción operativa en el alta de residente (`/residente`), elegir
**Domiciliario o mensajero** (`domiciliario`) hace opcionales el celular y el correo, marca
ambos campos como **Opcional** y cambia sus ayudas para descargar la imagen PNG y enviarla
por el chat de apps de domicilios (como Rappi), y sugiere una vigencia de `2` horas si no
se cambió manualmente; **Corregir contacto** refleja el rol guardado de la visita. Los
demás roles y los ingresos manuales presenciales en portería conservan el contacto
obligatorio.

## Categorías predeterminadas

| Valor guardado | Etiqueta visible |
|---|---|
| `visitante` | Visitante |
| `familiar` | Amigo o familiar |
| `domiciliario` | Domiciliario o mensajero |
| `trabajador` | Trabajador o técnico |
| `servicio` | Servicio doméstico |
| `proveedor` | Proveedor |
| `salud` | Salud o cuidador |
| `mascotas` | Paseador de mascotas |
| `otro` | Otro |

La etiqueta del campo es «Rol del visitante». Los valores históricos `visitante` y
`domiciliario` siguen siendo válidos.

## Campo editable de «Otro»

Cuando el selector vale `otro`, aparece el campo **Especifica el rol** debajo del
selector. Es obligatorio mientras está visible, acepta hasta **60 caracteres** y se
guarda en `visits.visitor_role_otro`; `visits.visitor_role` sigue guardando el valor
canónico `otro`.

```mermaid
flowchart TD
  F[Formulario de visita] --> S{Rol elegido}
  S -->|Categoría predeterminada| R[visitor_role = categoría]
  S -->|Otro| C[Campo Especifica el rol visible y requerido]
  C -->|Vacío o solo espacios| E[400: Escribe el rol]
  C -->|Más de 60 caracteres| L[400: rol demasiado largo]
  C -->|Texto válido| O[visitor_role = otro + visitor_role_otro normalizado]
  R --> A[Se guarda la visita]
  O --> A
  A --> M[Etiqueta legible en tablas, portería y Excel]
```

Al cambiar el selector a una categoría predeterminada, el campo se oculta, se limpia y
se desactiva para no enviar un detalle viejo. Al editar una visita cuya categoría es
`otro`, el formulario muestra el detalle guardado.

## Dónde aparece

El mismo macro de Jinja (`app/templates/_rol_visitante.html`) y el mismo comportamiento
de `app/static/app.js` se usan en los cuatro formularios:

- `/residente`: **Nueva visita**.
- `/guarda`: **Entrada manual**.
- `/guarda`: **Editar ingreso manual** (campo `Otro` sincronizado en
  `app/static/js/guarda_ingresos.js`).
- `/admin/historial`: **Editar ingreso manual** (sincronizado en
  `app/static/js/admin_historial.js`).

Las tablas de `/guarda`, `/residente` y `/admin/historial` muestran la etiqueta legible
del rol; los mensajes de portería usan `visitor_role_label` y el Excel de ingresos
exporta la misma etiqueta. `GET /api/visits/mine`, `/api/visits` y las respuestas de
escaneo incluyen `visitor_role`, `visitor_role_otro` y `visitor_role_label`.

## Validación y almacenamiento

- La lista cerrada vive en `VISITOR_ROLES` y las etiquetas en `VISITOR_ROLE_LABELS`
  (`app/models.py`). Las plantillas reciben `VISITOR_ROLE_OPTIONS` y
  `rol_visitante_label` desde `app/routers/web.py`.
- Los endpoints de creación del residente, entrada manual y edición del guarda/admin
  usan `_rol_visitante()` en `app/routers/api.py`: valida la categoría, exige el detalle
  cuando es `otro`, colapsa espacios repetidos y limita el texto a 60 caracteres.
- La columna nueva es `visits.visitor_role_otro VARCHAR(60)`, nullable. En bases
  existentes la crea `_ensure_schema()` en `app/main.py` al arrancar.
- Al editar, el detalle anterior se limpia si el rol deja de ser `otro`; el control de
  ediciones registra el cambio con la etiqueta legible del rol.

## Pruebas

```powershell
.venv\Scripts\python -m pytest tests/test_roles_visitante.py tests/test_sintaxis_js.py -q
bun check
```

Las pruebas de `tests/test_roles_visitante.py` cubren las opciones en los formularios,
la creación con cada categoría, el detalle normalizado de «Otro», la validación de
vacío/largo/rol inválido, la edición que limpia el detalle al cambiar de categoría y la
columna de rol en la exportación a Excel.

La verificación UX/UI con tres workers (guarda, residente y administración) y las
capturas están en [`docs/qa/roles-visitante-160/`](qa/roles-visitante-160/).
