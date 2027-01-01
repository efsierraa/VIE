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
- Group exit is serialized: if two requests try to close the same group at the same time, only one closes it and the other receives **404** ("Registro no encontrado o ya fuera de la piscina") without changing the time or the guard.
- A children entry concurrent with the exit of the same resident is serialized with the exit: either the children enter first and close with the group, or the exit finishes first and the entry records a new row for the adult. No child is left open linked to a closed row.

On the page, a group's exit button opens a confirmation dialog that lists everyone
leaving (adult or guest and their children). **Cancel** has the initial focus; **Cancel**
or **Escape** closes the dialog without sending, and focus returns to the button that
opened it. If the group has already left while the dialog was open, the page shows a
notice and refreshes the list.

## Validations

- First and last names required (adult, guest, and children), with maximum length. The child's age, if typed, is between 0 and 17.
- The companion or sponsor must be an active resident with apartment and, if the building uses towers, tower.
- Concurrent entries and exits for the same resident are serialized with row locking (`FOR UPDATE`; on exit, the resident and the group's header row): a double tap does not create duplicate rows or close the same group twice. On SQLite, where `FOR UPDATE` does not block, the transaction opens with `BEGIN IMMEDIATE`.

## Pages and endpoints

| Route | What it does |
|---|---|
| `GET /piscina` | Role page: **"En la piscina ahora"** as group cards with search and pagination of 25 groups, the guided **Registrar ingreso** card, and **Ingresos de hoy** as a compact list with pagination of 50 |
| `POST /piscina/ingreso` | Entry of an adult resident (`resident_id`) |
| `POST /piscina/ingreso-nino` | Entry of one or more children with their companion (`acompanante_id`, `ninos[]`). If the adult was not inside, it creates and links them |
| `POST /piscina/ingreso-invitado` | Guest entry (`nombres`, `apellidos`, `padrino_id`, optional `ninos[]`) |
| `POST /piscina/salida/{fila_id}` | Individual exit (adult/guest) or group exit with children |
| `GET /api/residentes?q=` | Resident search to build the flow (name or destination with the configured label, for example `Bloque 4 1005`); available to guard, pool, and admin |

All write endpoints require the `piscina` or `admin` role. The page requires the `piscina` permission (`require_page` / `require_api` in `app/auth.py`).

## "En la piscina ahora" group cards

The list shows one **card per group**: one for each adult resident or guest, and one for
each open child with no open companion. Each card shows the group header's name and type,
the destination stored on entry, the entry time, and, for a guest, the relationship with
their sponsor. The group's open children appear inside the card with their name and age
(when recorded).

- **Group exit:** the card's main button says **Exit**, **Exit with 1 child**, or **Exit
  with N children** depending on the group's open children. Children never have an exit
  button.
- **Orphan group:** an open child with no open companion appears in its own warning card
  with the text "No open companion: cannot leave alone. Ask administration." and no exit
  button.
- **Summary:** above the list, the page shows the number of groups and people inside in
  the filtered result.
- **Pagination:** 25 groups per page, with the page and the filter carried in the links. A
  group is never split across pages.

A resident and their guests are independent groups: if the resident and a guest are both
inside, they appear on separate cards and each leaves with their own children.

## "En la piscina ahora" search

Search works by **group**: if any member of the group matches, the complete group (the
header and all its open children) is shown with its exit button. Searching for a child's
name returns their companion's card and allows leaving with them. An orphan child is also
found by name and shown in their warning card.

- **Keyterms:** every word must match the name (adult resident, child, guest, or sponsor),
  username, tower, apartment, or destination composed with the configured label. It
  accepts the label with the tower (`Bloque 4`), the tower or apartment (`1005`, `101-A`),
  and destinations such as `Bloque 4 1005`, `4-1005`, or `4.1005`; at least 2 characters are
  required. Legacy formats `T4 1005` and `T4.1005` are still accepted. The label alone or a
  fragment of it does not list every resident; if the building does not use towers, search
  by apartment (for example `101` or `101-A`) or by name.
- **Name:** every word with letters must appear in the adult resident's, child's, guest's,
  or sponsor's name.
- Pagination keeps the search text (`q`), numbers groups, shows the total, "Page X of Y," and a direct page jump, and returns to the section when changing pages.

## "Registrar ingreso" guided card

Registration happens on a single guided card:

1. **Resident:** find and select an active resident in the **Resident (companion or
   host)** field, which accepts a name or destination. The **Change** button clears the
   selection and returns to the search field. The main button stays disabled until a
   resident is selected.
2. **Entry type:** choose **Enters alone**, **With children**, or **Guest**. The card
   shows only the fields of the chosen type and keeps what was typed in hidden blocks
   when the type changes.
3. **Type fields:** **Enters alone** asks for no more data. **With children** adds rows
   for children with first names, last names, and optional age (a whole number from 0 to
   17), up to 10, with buttons to add and remove. **Guest** asks for the guest's first and
   last names, shows the sponsor derived from the selected resident as "guest of …" (with
   no separate field), and allows adding the guest's children under the same rules.
4. **Main button:** its text states the action: **Record entry**, **Record with 1 child**,
   **Record with N children**, or **Record guest**. It is disabled while sending.

Browser validations and API errors appear on the card and next to the corresponding
field, with `aria-invalid` and a `role="alert"` notice, without moving the view or focus
and without clearing what was typed. The page does not use `alert()`.

## "Ingresos de hoy" list

The list is compact and needs no horizontal scroll on mobile. Each record shows the
person and type, the destination, the entry time, the exit time or **Still inside**, the
duration once exited, and who recorded the entry as secondary data. Pagination is 50
records per page.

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
