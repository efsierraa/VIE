[Español](configuracion-conjunto.md) | English | [Português](configuracion-conjunto-pt.md) | [Français](configuracion-conjunto-fr.md)

# Building tower and label configuration

Each building decides whether its residences use towers and what the tower and apartment
fields are called. The configuration is stored in the building's record and applies to
all screens in that building: residence, gate, pool, packages, accounts, history, passes,
and exports.

## Who changes it and where

The building administration (role `admin`) edits it in **Administration → Building
configuration** at `/admin`. Platform superadministration has no operational data and
cannot change these values; guards, pool staff, and residents cannot either.

The form has four controls:

- **The building uses towers**: turns the tower field on or off.
- **Label for tower**: visible field name (up to 40 characters, letters and spaces only).
- **Label for apartment**: visible field name (up to 40 characters, letters and spaces only).
- **Time zone**: the building's IANA zone; empty inherits the country zone (see below).

The two label fields stack at full width on mobile (up to 560 px) and, from 561 px,
share two equal-width columns with the controls aligned on the same visual line. On
screens up to 700 px the fields keep a 44 px height and focus shows the green outline
and border; the layout does not overflow horizontally. Captures and measurements are in
[`docs/qa/campos-configuracion-245/`](qa/campos-configuracion-245/README.md).

Saving calls `PATCH /api/admin/configuracion` with
`{"usa_torre": bool, "etiqueta_torre": str, "etiqueta_apartamento": str, "zona_horaria": str}`.
The response returns the saved values, `zona_horaria` and `zona_horaria_efectiva`, and the
edit appears in the building's edit log with the rest of the audited changes. If
`zona_horaria` is omitted from the JSON, the current value is kept; `""` or `null` clears
the override.

## Building time zone

The `#config-zona-horaria` selector (`name="zona_horaria"`) is full width below the tower
and apartment labels, outside the two-column grid. The empty **According to the country**
option shows the country profile's zone; the other options are the country's curated zones
with localized label and visible IANA ID. A historical zone outside the list appears
selected as a custom option. Below it, `#config-zona-efectiva` (`role="status"`) shows the
effective zone and its origin and updates when the selector changes. Controls are at least
44 px high with 16 px text and visible focus, and stack without horizontal overflow on
mobile.

The effective zone is used for all local-time-dependent dates and times; stored
timestamps remain in UTC, and expirations, QR codes, and tokens do not change. The support
assistant's daily limit remains global in UTC. Catalog and fallback details are in
[docs/paises-en.md](paises-en.md).

## Behavior when towers are disabled

```mermaid
flowchart TD
  A[Save configuration] --> B{usa_torre}
  B -->|true| C[Forms, tables, filters, and CSV show tower and apartment]
  B -->|false| D[The tower disappears from forms, filters, and validations]
  D --> E[A resident is saved with apartment only]
  D --> F[CSV keeps its structure: the torre column must exist; it may be empty and is ignored]
  D --> G[Existing records keep their tower]
  G --> H[History and exports keep showing the stored tower when present]
```

- With towers disabled, the tower field is not rendered in account, gate, package, or pool
  forms, nor in history filters; records that keep a tower still show it in tables, passes,
  and results.
- A resident requires the apartment field; when creating or editing accounts, tower is
  ignored if sent in the request.
- Historical records are not modified: users, visits, packages, and pool accesses keep
  their tower. Views, history, and exports show the tower when the record has one. If
  administration edits an existing record with towers disabled, the previous tower is kept.
- New visits, packages, and pool accesses derived from a resident with a historical tower
  keep that tower for traceability and show it when present. A legacy client sending tower
  when registering a visit or a third-party package also keeps it; the current form does not
  send it because the field is hidden.
- In storage, `tower` is `NULL` in users, packages, and pool accesses when there is no
  tower. `visits.tower` is `NOT NULL` by historical design, so a visit without a tower
  stores the empty string; `normalizar_destino_visita()` centralizes that conversion.
- CSV import keeps exactly its header
  `nombres,apellidos,usuario,clave,rol,torre,apartamento` (with optional `celular` and `email`
  columns). With towers disabled, the `torre` column must exist but may be empty (its value
  is ignored); apartment remains required for residents.

## Configurable labels

Labels replace the fixed texts «Torre» and «Apartamento» in titles, placeholders, help,
table headers, exports, visible error messages, pass legends, and JavaScript messages. The
backend exposes the effective configuration to templates and `app/static/app.js` through the
`data-usa-torre`, `data-etiqueta-torre`, `data-etiqueta-apartamento`,
`data-formato-compacto`, and `data-max-largo-etiqueta` attributes of `<body>`.

Labels allow only letters (including accents and ñ) and single spaces between words. The
form shows this with `pattern` and `PATCH /api/admin/configuracion` validates it on the
server; labels cannot inject markup into HTML, `data-*` attributes, or messages.

Manual visit capture and third-party package assignment keep an inherited tower even when
the building has towers disabled; the form hides the field, but the API keeps it for
migrations and integrations and views show it when present.

Renaming a field does not rewrite stored data: it only changes presentation. For example,
a record with `tower = "4"` and `apartment = "1005"` still shows as `T4 · 1005` with the
exact label «Torre»; if the tower is renamed to «Bloque», it shows as `Bloque 4 · 1005`.
With compound labels («Torre Central»), the format is `Torre Central 4 · 1005`.

Resident, pool, third-party package, account, history, and dispute searches use keyterms:
every word must match some field, including tower, apartment, and the destination composed
with the effective label. The configured label is accepted with the tower or apartment
(for example `Bloque 4`, `Bloque 4 1005`, `1005`, `101-A`, `4-1005`, or `4.1005`), requires
at least 2 characters, and does not list every resident when typed alone. The label or a
fragment of it used alone (for example `Blo` or `Tor`) does not list residents either; when
the fragment is combined with other terms (for example `Blo 4`), search still works and real
fields (name, username, tower, apartment) keep their match. Legacy formats `T4 1005` and
`T4.1005` are still accepted. Visible texts
(search help, placeholders, CSV, and documentation) use the configured label and do not
announce `T4` when the label is not «Torre». Labels can be any valid word, for example `A`,
`B`, `Torre`, or `Bloque`; there is no fixed list. Separate tower and apartment filters are
kept where they exist.

## Alphanumeric values

`tower` and `apartment` are strings (`String(10)` in `app/models.py`), not numbers. Forms,
API, search, and CSV accept values such as `B`, `A1`, `PH`, or `101-A`. There is no numeric
validation; the 10-character column limit is kept.

## Migration and default values

The migration lives in `app/main.py::_agregar_configuracion_ubicacion()` and runs from
`_ensure_schema()` on every startup. It idempotently adds to `conjuntos`:

| Column | Type | Default value |
|---|---|---|
| `usa_torre` | `BOOLEAN NOT NULL` | `TRUE` |
| `etiqueta_torre` | `VARCHAR(40) NOT NULL` | `Torre` |
| `etiqueta_apartamento` | `VARCHAR(40) NOT NULL` | `Apartamento` |

Existing buildings keep the previous behavior (towers enabled and labels «Torre» /
«Apartamento»); user, visit, package, and pool data is not touched. It works the same on
SQLite and PostgreSQL.
