# Visitor roles

[Español](roles-visitante.md) | English | [Português](roles-visitante-pt.md) | [Français](roles-visitante-fr.md)

## What it solves

A visit is recorded with a **visitor role** so gate, residents, and administration know who they are dealing with: a delivery person is not the same as a plumber, a family member, or a supplier. The form used to offer only "Visitante" and "Domiciliario"; now there is a list of common categories and the **Other** option with an editable detail for cases that do not fit.

The role **does not** grant permissions or change gate validation: it classifies the visit. As the sole operational exception when a resident creates a visit (`/residente`), choosing **Delivery or courier** (`domiciliario`) makes phone and email optional, marks both fields as **Optional** and changes their help so the resident can download the PNG image and send it in delivery app chats (such as Rappi), and preselects `2` hours if validity was not changed manually; **Edit contact** reflects the visit's saved role. Other roles and in-person manual gate entries still require contact details.

## Default categories

| Stored value | Visible label |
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

The field label is "Rol del visitante". Historical values `visitante` and `domiciliario` remain valid.

## "Other" editable field

When the selector is `otro`, the **Specify the role** field appears below the selector. It is required while visible, accepts up to **60 characters**, and is stored in `visits.visitor_role_otro`; `visits.visitor_role` still stores the canonical value `otro`.

```mermaid
flowchart TD
  F[Visit form] --> S{Chosen role}
  S -->|Default category| R[visitor_role = category]
  S -->|Other| C[Specify the role field visible and required]
  C -->|Empty or whitespace only| E[400: Escribe el rol]
  C -->|More than 60 characters| L[400: rol demasiado largo]
  C -->|Valid text| O[visitor_role = otro + normalized visitor_role_otro]
  R --> A[Visit is saved]
  O --> A
  A --> M[Readable label in tables, gate, and Excel]
```

When the selector changes to a default category, the field hides, clears, and becomes disabled so an old detail is not submitted. When editing a visit whose category is `otro`, the form shows the saved detail.

## Where it appears

The same Jinja macro (`app/templates/_rol_visitante.html`) and the same behavior in `app/static/app.js` are used in the four forms:

- `/residente`: **New visit**.
- `/guarda`: **Manual entry**.
- `/guarda`: **Edit manual entry** (Other field synchronized in `app/static/js/guarda_ingresos.js`).
- `/admin/historial`: **Edit manual entry** (synchronized in `app/static/js/admin_historial.js`).

The tables in `/guarda`, `/residente`, and `/admin/historial` show the readable role label; gate messages use `visitor_role_label` and the entries Excel exports the same label. `GET /api/visits/mine`, `/api/visits`, and scan responses include `visitor_role`, `visitor_role_otro`, and `visitor_role_label`.

## Validation and storage

- The closed list lives in `VISITOR_ROLES` and the labels in `VISITOR_ROLE_LABELS` (`app/models.py`). Templates receive `VISITOR_ROLE_OPTIONS` and `rol_visitante_label` from `app/routers/web.py`.
- Resident creation, manual entry, and guard/admin editing endpoints use `_rol_visitante()` in `app/routers/api.py`: validates the category, requires the detail when it is `otro`, collapses repeated spaces, and limits text to 60 characters.
- The new column is `visits.visitor_role_otro VARCHAR(60)`, nullable. On existing databases `_ensure_schema()` in `app/main.py` creates it on startup.
- On edit, the previous detail is cleared if the role is no longer `otro`; edit control records the change with the readable role label.

## Tests

```powershell
.venv\Scripts\python -m pytest tests/test_roles_visitante.py tests/test_sintaxis_js.py -q
bun check
```

`tests/test_roles_visitante.py` covers options in the forms, creating with each category, normalized "Other" detail, validation of empty/long/invalid role, edit clearing the detail when changing category, and the role column in Excel export.

UX/UI verification with three workers (guard, resident, and administration) and screenshots are in [`docs/qa/roles-visitante-160/`](qa/roles-visitante-160/).
