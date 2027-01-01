# Administration dispute center

[Español](centro-disputas-admin.md) | English | [Português](centro-disputas-admin-pt.md) | [Français](centro-disputas-admin-fr.md)

The **dispute center** is the building administration's work screen for delivered packages
a resident marked as "I did not receive it". Open it from the **Open disputes** panel on
`/admin` or from the **Disputes** link in the floating menu, which shows an accessible
counter with open disputes on every administration screen that renders the menu when there
is at least one.

Only an account with the building `admin` role can open `/admin/disputas` and read a case
detail. Administration of another building does not see foreign cases and receives `404`
when opening their detail or confirming their side. Guards, residents, pool staff, and
platform do not enter the center. Building administration does not resolve a dispute for
both parties: the resolution is a two-party agreement confirmed from the gate or
administration and from the resident's app.

```mermaid
stateDiagram-v2
  [*] --> Open: resident marks "I did not receive it"
  Open --> GatePending: resident confirms in their app
  Open --> WaitingResident: gate confirms
  GatePending --> Resolved: gate confirms
  WaitingResident --> Resolved: resident confirms in their app
  Resolved --> [*]
```

## `/admin` panel

The **Open disputes** panel appears before the operational metrics. It shows the total open
disputes, how many await gate confirmation and how many await the resident, an **Open
dispute center** button, and the three oldest cases by delivery date with reference,
destination, recipient, both parties' status, and age. Each row opens the center with that
case selected.

When there are no open disputes, the same panel shows the positive state **All clear.**,
help explaining that a resident report will appear there, and the **View recently
resolved** button, which opens `/admin/disputas?estado=resuelta&dias=30`.

## Summary and filters

On `/admin/disputas` the summary offers four links: **Open**, **Gate pending**, **Waiting
on resident**, and **Resolved · N days**. A dispute is open while the package is in
`disputa` status; resolved disputes are those with a resolution date (`resuelta_at`) and
are not confused with any confirmed package. The resolved range is chosen from 7, 30, or
90 days.

Filters run on the server and live in the URL:

- **Search:** short reference, recipient or resident name, tracking number, or package
  description.
- **Status:** the four summary pills. Pill counters use the rest of the applied filters
  rather than the status, so each number matches what its view will show.
- **More filters:** tower (its label and field depend on building configuration),
  apartment, delivered from and until dates, and sort by age or most recent delivery. Dates
  are interpreted in the building's effective time zone. For resolved disputes the default
  order is resolution date, newest first.
- **Clear filters** returns to the open list without a search.

Pagination keeps every filter in its links and shows the total cases already visible on the screen, "Page X of Y," a direct page jump, and an anchor to the list; an out-of-range page number is clamped to the last valid page.

## Case cards

Each card shows the package reference (`short_code`, the unregistered recipient's name, or
**No code**), destination with configured labels, recipient, who delivered it, the tracking
number when present, and age. Age is calculated from the delivery date (`delivered_at`)
and labeled **Delivered…**: the model does not store when the dispute was opened. If a
package has no recorded delivery date, it shows **No delivery date** and is not assigned
low urgency. A side rail and a 7-day bar are visual priority cues; the age text is the
source of truth.

The two parties' status is shown separately: gate and resident, each **Pending** or
**Confirmed**, with its note. Open cards state whether the gate, the resident, or both
parties are pending. Resolved cards are dimmed, show the resolution date, and have no
confirmation action.

Evidence visible on the card summarizes the delivery method (QR, code, or search) and
whether it clears the guard, the claimant's document and its latest check if any, the
package photo, and the document photo when available. Images are not loaded in the list;
opening the detail shows the real package photo thumbnail, and both the thumbnail and the
**View photo** link open the viewer. If the photo is missing, expired, or fails to load,
the card shows the package icon with the empty or deleted state instead of a broken image.

## Case detail

**Open case** opens a side panel on desktop or a bottom sheet on mobile. Detail loads on
demand and shows, in this order:

1. **Two-party resolution:** gate and resident status and the rule that neither party can
   resolve the dispute alone.
2. **Delivery details:** recipient (with the unregistered marker), destination, tracking
   number, phone, description, delivery date, and who delivered it.
3. **Delivery evidence:** delivery method and whether it clears the guard; claimant's
   document with its method, latest check, check result, and actions to view the document
   photo or check it again when the signature allows it; package photo with its visible
   thumbnail, the 30-day post-delivery retention notice, and the **View photo** link. The
   thumbnail and the link open the image viewer; the thumbnail is a keyboard-focusable
   button.
4. **Change history:** the package's edit records, newest first. Every edit and dispute
   confirmation is recorded in edit control.

The footer shows a link to the building's package history without a status filter, so the
link also works for a resolved case, and the actions. The only resolution action is
**Confirm gate side**, visible only while the package is still in `disputa` and the gate
has not confirmed. If the gate already confirmed and the resident is pending, it states
**The gate already confirmed; the resident is still pending.** and offers no button to
resolve on the resident's behalf.

Confirming asks for confirmation in a dialog warning that the other party must also
confirm. The request uses the existing resolution API, which records the acceptance in
edit control. If the resident had already confirmed, the package becomes confirmed and
the dispute resolved; the card leaves open views, counters update, and focus moves to the
next case. If the case was opened from a direct link outside the visible page, the global
badge and the view counters update when they apply. If closure was missing while both
parties had already confirmed, the next authorized attempt completes it without recording
a duplicate acceptance. If the resident is still pending, the panel states that the gate
side is confirmed and the card stays open in the views where it belongs. A network or
server error is shown inside the panel without closing it.

## Interface states

- **No open disputes:** positive state with a link to recently resolved disputes.
- **No matches:** explains that no case matches the filters and offers clearing filters or
  viewing open disputes.
- **No resolved disputes in range:** suggests widening the range or viewing open disputes.
- **Detail loading:** skeleton with a screen-reader announcement; the dialog opens
  immediately.
- **Loading error:** message with a **Retry** button and the close button still available.
- **Saving:** the confirmation button is disabled and shows **Saving…**, preventing double
  submits.

Closing the panel returns focus to the button that opened it; if the card no longer
exists, focus moves to the next **Open case** button or the page heading. It closes with
the close button, clicking outside the panel on desktop, or Escape. With
`prefers-reduced-motion`, animations and transitions are disabled. On mobile, cards,
filters, and the panel stack with no horizontal scroll, and controls keep 44 px touch
targets.

## Permissions, scope, and privacy

- Every query is scoped to the authenticated administration's `conjunto_id`; a case from
  another building responds `404`.
- The API detail (`GET /api/admin/disputas/{uuid}`) requires the `admin` role, returns only
  disputed or resolved cases from the building, and includes no photo binaries; photos are
  served by existing endpoints that verify role, building, and retention.
- The confirmation record stores the user and the accepting side; it never logs document
  content or personal data.
- The package photo is deleted 30 days after delivery; the document's supporting photo is
  kept encrypted for 12 months and seen only by guards and administration.

## Verification and captures

Focused dispute center tests are in `tests/test_disputas_admin_281.py` (routes, API, role
and building permissions, filters, states, rendering, JS syntax). Headless Chrome captures
and measurements are in [`docs/qa/disputas-admin-281/`](../qa/disputas-admin-281/README.md);
those for the photo thumbnail on mobile, desktop, and forced load failure are in
[`docs/qa/disputas-preview-287/`](../qa/disputas-preview-287/README.md).
