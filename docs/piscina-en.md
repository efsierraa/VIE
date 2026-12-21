# Pool: entries and exits with companion

[Español](piscina.md) | English | [Português](piscina-pt.md) | [Français](piscina-fr.md)

Role `piscina` (pool guard). Records who is inside the area. One rule holds the flow together: **an adult resident enters alone; children never enter or leave alone**, always linked to their companion.

## Business rules

- **An adult resident enters.** Only active residents with apartment and, if the building uses towers, tower (`_residente_piscina`, `app/routers/api.py`; see [configuracion-conjunto-en.md](configuracion-conjunto-en.md)). A guest is a separate row linked to a *sponsor* resident.
- **Children enter with an adult.** Each child is recorded with **first and last names** (optional age, 0-17) and is linked to the adult's row with `acompanante_acceso_id`. Up to 10 children per record (`MAX_NINOS_PISCINA`).
- **Guests.** An adult guest is linked to a **sponsor** resident (`resident_id`). They can bring their own children and their destination is the sponsor's residence. Whether or not the sponsor is inside, the guest does not represent them.
- **One entry per person.** Someone already inside cannot enter again: adult, child (same name with their companion), or guest (same full name).

## Exit

- **A child cannot leave alone**: `POST /piscina/salida/{fila_id}` on a child row responds **400** ("usa su salida en grupo").
- An adult or guest exit closes their group: their row plus their **open children** (`acompanante_acceso_id == fila.id`), with the same time and the same guard.
- Guest and resident are independent: each leaves with their children without touching the other's row.

## Validations

- First and last names required (adult, guest, and children), with maximum length. The child's age, if typed, is between 0 and 17.
- The companion or sponsor must be an active resident with apartment and, if the building uses towers, tower.
- Concurrent entries for the same resident are serialized with `FOR UPDATE`: a double tap does not create duplicate rows.

## Pages and endpoints

| Route | What it does |
|---|---|
| `GET /piscina` | Role page: **"En la piscina ahora"** (with search and pagination) plus **Ingresos de hoy** |
| `POST /piscina/ingreso` | Entry of an adult resident (`resident_id`) |
| `POST /piscina/ingreso-nino` | Entry of one or more children with their companion (`acompanante_id`, `ninos[]`). If the adult was not inside, it creates and links them |
| `POST /piscina/ingreso-invitado` | Guest entry (`nombres`, `apellidos`, `padrino_id`, optional `ninos[]`) |
| `POST /piscina/salida/{fila_id}` | Individual exit (adult/guest) or group exit with children |
| `GET /api/residentes?q=` | Resident search to build the flow (name or destination `T4 1005`); available to guard, pool, and admin |

All write endpoints require the `piscina` or `admin` role. The page requires the `piscina` permission (`require_page` / `require_api` in `app/auth.py`).

## "En la piscina ahora" search

- **Exact destination** (with towers): tower and apartment together (`T4 1005`, `4-1005`, `T4.1005`). Tower alone or apartment alone does not search. If the building does not use towers, search by apartment (`101` or `101-A`) or by name. Labels come from the building configuration.
- **Name**: every word with letters must appear in the resident's, child's, or guest's name. Standalone numbers do not search.
- In the list, each adult/guest with children shows **"Salir con N"**; children do not show an exit button.

## Admin supervision

In **Admin → History → Pool** (`tipo=piscina`), administration sees all rows with **date**, **text**, and **tower/apt** filters:

| Column | Content |
|---|---|
| Person | Resident, child, or guest |
| Type | Adult / Child / Guest (chip) |
| Relationship | "con {acompañante}" or "invitado de {padrino}" |
| Destination | Tower and apartment (snapshot of destination on entry) |
| Entry / Exit | Local time of the building (its effective time zone) |
| Duration | Calculated when exited |

**Excel export** (`/admin/exportar?piscina=1`) adds a **Piscina** sheet with the same columns plus "Registró" (who recorded the entry). The admin dashboard shows the counter of people currently at the pool.

## Creating role accounts

The `piscina` role is created from **Administration → Accounts** or by importing CSV. It does not live in a unit, so it is created **without tower or apartment** (only residents require them; see `_crear_usuario`). The example CSV already includes a pool user (`app/static/ejemplo_usuarios.csv`) and the format is in the README.

## Relation to other rules

- The stored destination is a **snapshot** of tower/apartment on entry: if the resident changes unit, old records are not changed. Views show it with the building's configured labels; a historical tower remains visible when present.
- For the role's authorization scope and SOC 2 / Law 1581 mapping, see `auditoria_seguridad.md`.
- Tests: `tests/test_piscina.py`.
