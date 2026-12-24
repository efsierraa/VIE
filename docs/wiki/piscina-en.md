**Idioma / Language:** [Español](piscina) | English | [Português](piscina-pt) | [Français](piscina-fr)

# Pool

The account with the `piscina` role (or administration) records who is inside the pool area. The central rule: **an adult resident enters alone; children never enter or leave alone**, always linked to their companion.

**Pool does not use visit passes or channel notices:** it generates no passes, asks the visitor for no email or phone, and sends no email or WhatsApp notifications. Records are viewed on the screen and in administration history, with no pass card or notice status.

## Flow

```mermaid
flowchart TD
  A[Person arrives at the pool] --> B{Resident, guest, or child with adult?}
  B -->|Adult resident| C[Find active resident with tower and apartment]
  B -->|Adult guest| D[Choose sponsor resident and record first and last names]
  B -->|Child| E[Record with companion: first and last names and optional age]
  C --> F[Entry recorded]
  D --> F
  E --> F
  F --> G[At the pool now]
  G --> H[Exit: adult or guest leaves with their children]
```

## Entry rules

- **Adult resident:** only an active resident with tower and apartment. Recorded as an adult entry.
- **Children:** always with an adult. Recorded with first and last names; age is optional and, if typed, must be between 0 and 17 years old. Up to 10 children are allowed per record.
- **Guests:** an adult guest is linked to a **sponsor** resident and their destination is the sponsor's residence. They can bring their own children. Whether or not the sponsor is inside, the guest does not represent the sponsor.
- **One entry per person:** someone already inside cannot enter again: the same adult, the same child with their companion, or the same guest with their full name.
- **First and last names required** for adults, guests, and children, with a maximum length.
- **Destination:** a snapshot of tower and apartment is stored on entry; if the resident changes unit, old records are not changed.

## Exit

- **A child cannot leave alone**: attempting an individual exit for a child responds 400 with "usa su salida en grupo".
- An adult or guest exit **closes their group**: their row plus their open children, with the same time and the same guard.
- Guest and resident are independent: each leaves with their children without touching the other's row.
- In the list, each adult or guest with children shows **Leave with N**; children have no exit button.

## Role screen

In `/piscina`:

- **At the pool now:** list with search and pagination.
- **Today's entries:** records for the day.
- **Record entry:** adult resident, guest, or child with companion. Consecutive entry buttons, such as **＋ Add guest's child** and **Guest entry**, are separated and wrap without touching on mobile and desktop.

The **At the pool now** search accepts:

- **Exact destination:** tower and apartment together (`T4 1005`, `4-1005`, `T4.1005`). Tower alone or apartment alone does not search.
- **Name:** every word with letters must appear in the resident's, child's, or guest's name; standalone numbers do not search.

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

## Role account

The `piscina` role is created from **Administration → Accounts** or by CSV. It does not live in a unit, so it is created **without tower or apartment**; only residents require those fields. If the person also covers the gate, their guard account is a separate role. See [Accounts](cuentas-en).

## Configurable tower and labels

Administration decides in `/admin` whether the building uses towers and what the fields are called. With towers enabled, a resident requires tower and apartment and destination search combines them (`T4 1005`, `4-1005`, `T4.1005`, or the configured label). With towers disabled, a resident requires apartment only, search accepts apartment (`101`, `101-A`) or name, and the tower field disappears from forms and filters. Historical destinations keep their tower and show it with the configured labels. See [`docs/configuracion-conjunto-en.md`](https://github.com/efsierraa/VIE/blob/main/docs/configuracion-conjunto-en.md).

Technical detail: [`docs/piscina-en.md`](https://github.com/efsierraa/VIE/blob/main/docs/piscina-en.md).
