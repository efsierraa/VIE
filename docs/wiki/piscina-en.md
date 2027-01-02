**Idioma / Language:** [Español](piscina) | English | [Português](piscina-pt) | [Français](piscina-fr)

# Pool

**App examples:** every described feature includes real app screenshots in this language; the support assistant can return them in its answers.

The account with the `piscina` role (or administration) records who is inside the pool area. The central rule: **an adult resident enters alone; children never enter or leave alone**, always linked to their companion.

**Pool does not use visit passes or channel notices:** it generates no passes, asks the visitor for no email or phone, and sends no email or WhatsApp notifications. Records are viewed on the screen and in administration history, with no pass card or notice status.

## Flow

```mermaid
flowchart TD
  A[Person arrives at the pool] --> B[Find and select resident: companion or host]
  B --> C{Entry type}
  C -->|Enters alone| F[Record entry]
  C -->|With children| E[Add children: first and last names and optional age]
  C -->|Guest| D[Record guest's first and last names and, if any, their children]
  E --> F
  D --> F
  F --> G[In the pool now: group card]
  G --> H[Exit: confirm the whole group, adult or guest with their children]
```

![Pool Register entry card with selected resident and options Enter alone, With children or Guest.](piscina-registrar-en.webp)

*App example: Pool Register entry card with selected resident and options Enter alone, With children or Guest.*

## Entry rules

- **Adult resident:** only an active resident with tower and apartment. Recorded as an adult entry.
- **Children:** always with an adult. Recorded with first and last names; age is optional and, if typed, must be between 0 and 17 years old. Up to 10 children are allowed per record.
- **Guests:** an adult guest is linked to a **sponsor** resident and their destination is the sponsor's residence. They can bring their own children. Whether or not the sponsor is inside, the guest does not represent the sponsor.
- **One entry per person:** someone already inside cannot enter again: the same adult, the same child with their companion, or the same guest with their full name.
- **First and last names required** for adults, guests, and children, with a maximum length.
- **Destination:** a snapshot of tower and apartment is stored on entry; if the resident changes unit, old records are not changed.

![Pool Register entry card with selected resident and options Enter alone, With children or Guest.](piscina-registrar-en.webp)

*App example: Pool Register entry card with selected resident and options Enter alone, With children or Guest.*

## Exit

- **A child cannot leave alone**: attempting an individual exit for a child responds 400 with "usa su salida en grupo".
- An adult or guest exit **closes their group**: their row plus their open children, with the same time and the same guard.
- Guest and resident are independent: each leaves with their children without touching the other's row.
- In the list, each adult or guest group has an **Exit**, **Exit with 1 child**, or **Exit with N children** button depending on its open children; children have no exit button.
- The button opens a confirmation dialog that lists everyone leaving (adult or guest and their children). **Cancel** has the initial focus; **Cancel** or **Escape** closes without sending and focus returns to the button that opened it. If the group has already left, the page shows a notice and refreshes the list.
- An open child with no open companion appears in their own warning card ("No open companion: cannot leave alone. Ask administration.") and has no exit button.
- Group exit is serialized: if two requests try to close the same group at the same time, only one closes it and the other receives **404** ("Registro no encontrado o ya fuera de la piscina") without changing the time or the guard.
- A children entry concurrent with the exit of the same resident is serialized with the exit: either the children enter first and leave with the group, or the exit finishes first and the entry records a new row for the adult. No child is left open linked to a closed row.

![Pool screen /piscina with the groups currently in the pool, search and the Exit button with their children.](piscina-ahora-en.webp)

*App example: Pool screen /piscina with the groups currently in the pool, search and the Exit button with their children.*

![Pool exit confirmation dialog listing the adult or guest and their children.](piscina-salida-dialogo-en.webp)

*App example: Pool exit confirmation dialog listing the adult or guest and their children.*

## Role screen

In `/piscina`:

- **At the pool now:** one card per group (adult resident or guest with their open children) with name and type, stored destination, entry time, the guest's link to their sponsor, and the group's exit button; an open child with no open companion appears in a warning card with no exit button. Above the list, a summary shows the number of groups and people inside. Pagination is 25 groups per page and a group is never split across pages.
- **Today's entries:** compact list with no horizontal scroll on mobile, showing person and type, destination, entry, exit or **Still inside**, duration once exited, and who recorded the entry. Pagination is 50 records per page.
- **Record entry:** a single guided card. Find and select the resident in **Resident (companion or host)** (the **Change** button replaces it), choose the visible type **Enters alone**, **With children**, or **Guest**, and fill only that type's fields. For **Guest**, the sponsor appears as text derived from the selected resident ("guest of …"); children are recorded with first and last names and optional age (0 to 17), up to 10, and can be added or removed. The main button states the action (**Record entry**, **Record with 1 child**, **Record with N children**, or **Record guest**). Errors appear on the card and next to the field, without moving the view or focus.

The **At the pool now** search works by group: if any member matches, the complete group is shown with its exit button, and searching for a child's name returns their companion's card. It accepts:

- **Keyterms:** every word must match the name (adult resident, child, guest, or sponsor), username, tower, apartment, or destination composed with the configured label. It accepts the label with the tower (`Bloque 4`), the tower or apartment (`1005`, `101-A`), and destinations such as `Bloque 4 1005`, `4-1005`, or `4.1005`; at least 2 characters are required. Legacy formats `T4 1005` and `T4.1005` are still accepted. The label alone (`Bloque`) or a fragment of it does not list every resident; combine it with the tower or apartment. If the building does not use towers, search by apartment (`101`, `101-A`) or by name.
- **Name:** every word with letters must appear in the adult resident's, child's, guest's, or sponsor's name.
- Pagination keeps the search text and returns to the **At the pool now** section when changing pages.
- **Today's entries** shows the total results, "Page X of Y," and a direct page jump; changing pages returns to its section.

![Pool screen /piscina with the groups currently in the pool, search and the Exit button with their children.](piscina-ahora-en.webp)

*App example: Pool screen /piscina with the groups currently in the pool, search and the Exit button with their children.*

![Pool Register entry card with selected resident and options Enter alone, With children or Guest.](piscina-registrar-en.webp)

*App example: Pool Register entry card with selected resident and options Enter alone, With children or Guest.*

## Administration supervision

In **Admin → History → Pool**, administration sees all rows with date, text, and tower/apt filters:

| Column | Content |
|---|---|
| Person | Resident, child, or guest. |
| Type | Adult, Child, or Guest. |
| Relationship | "con {acompañante}" or "invitado de {padrino}". |
| Destination | Tower and apartment. |
| Entry / Exit | Local time of the building (its effective time zone). |
| Duration | Calculated once exited. |

Export to Excel adds a **Piscina** sheet with the same columns and "Registró" (who recorded the entry). The administration dashboard shows the counter of people currently at the pool.

![Pool section of the history with person, type, link, destination, entry, exit and duration.](admin-historial-piscina-en.webp)

*App example: Pool section of the history with person, type, link, destination, entry, exit and duration.*

## Role account

The `piscina` role is created from **Administration → Accounts** or by CSV. It does not live in a unit, so it is created **without tower or apartment**; only residents require those fields. If the person also covers the gate, their guard account is a separate role. See [Accounts](cuentas-en).

![Accounts screen /admin/cuentas with new account form and CSV user import.](admin-cuentas-en.webp)

*App example: Accounts screen /admin/cuentas with new account form and CSV user import.*

## Configurable tower and labels

Administration decides in `/admin` whether the building uses towers and what the fields are called. With towers enabled, a resident requires tower and apartment and keyterm search accepts the configured label, the tower, the apartment, and combined destinations (`Bloque 4`, `Bloque 4 1005`, `4-1005`, `4.1005`, or the configured label; legacy `T4 1005` and `T4.1005` are still accepted). With towers disabled, a resident requires apartment only, search accepts apartment (`101`, `101-A`) or name, and the tower field disappears from forms and filters. Historical destinations keep their tower and show it with the configured labels. See [`docs/configuracion-conjunto-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto-en.md).

Technical detail: [`docs/piscina-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/piscina-en.md).

![Community settings in /admin: tower use, tower and apartment labels, time zone and channels.](admin-configuracion-en.webp)

*App example: Community settings in /admin: tower use, tower and apartment labels, time zone and channels.*
