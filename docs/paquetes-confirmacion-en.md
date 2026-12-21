# Packages: receipt confirmation

[Español](paquetes-confirmacion.md) | English | [Português](paquetes-confirmacion-pt.md) | [Français](paquetes-confirmacion-fr.md)

Package state flow: `en_porteria` → `entregado` → `confirmado` (or `disputa`, resolved by both parties, or `cancelado` at the gate).

## Auto-confirmation rule (30 days)

- When the guard marks a package as **delivered**, the resident must **confirm receipt** in their app.
- If the resident neither confirms nor disputes within **30 days**, the package **confirms automatically**: `status = confirmado`, `confirmed_at` = time of auto-confirmation.
- Applies only to packages in `entregado` status: packages in `disputa`, `en_porteria`, and `cancelado` never auto-confirm.
- Constant: `DIAS_AUTOCONFIRMACION` in `app/models.py`.

## When it runs

On app startup (lifespan, together with the other automatic sweeps in `app/main.py`).

## Real-time reminder (resident)

- The `/residente` banner is **calculated when the page loads** with what is in the database today (`texto_recordatorio_paquetes` in `app/routers/api.py`): how many `entregado` packages the resident has pending confirmation and **how many days remain** for auto-confirmation (based on the oldest delivery).
- There are no schedules or notice table: if they sign in today, they see today's state.
- The resident can **close it with the ✕** in the upper-right corner, but closing is **momentary**: while there are packages pending confirmation, the banner returns on each page load (F5) and disappears only when no packages remain to confirm.

## Administration inspection

- **Admin dashboard**: "**delivered without confirmation**" card with a direct link to the history filter.
- **Admin history**: filter `Estado = entregado` (`/admin/historial?tipo=paquetes&estado=entregado`); each row shows "**hace N días sin confirmar (auto a 30)**".
- Excel export uses the same filters, so the "delivered without confirmation" report can be downloaded from the same filter.

## Delivery method and disputes

Not all deliveries carry the same weight in a dispute. If a registered resident's package was delivered after scanning their signed QR (`metodo_entrega = qr` and `tercero = false`), that evidence exonerates the guard. If it was delivered with the short code (`codigo`) or by locating an unregistered recipient by code, name, destination, tracking number, phone, or description and confirming with the identity document (`busqueda`), including the QR of a manually registered package, those are alternatives: they do not prove the resident presented their QR and do not exonerate the guard. Deliveries before method recording (`NULL`) are shown as **Sin método registrado** and also have no documented exoneration.

The complete QR rule and who can issue it are in [entrega-qr-en.md](entrega-qr-en.md).

Deliveries by QR keep simple confirmation. Any other route opens the **Delivery without QR** dialog before recording; if the guard cancels, the package remains at the gate and nothing is sent.

In a dispute over an unregistered package, evidence of who claimed it is the received document: code (PDF417/QR/MRZ) or an encrypted **supporting photo** (12 months, visible only to guard and administration) if there is no readable code; the typed number alone is not enough. Guard and administration can **re-check** a coded document against the saved signature; each attempt is recorded in `package_document_checks` and the result is shown in the record and Excel. The photo has no automatic code matching. Open disputes from any date are listed in `/guarda/paquetes` → **Disputas abiertas**. Details in [documentos-identidad-en.md](documentos-identidad-en.md#later-matching-and-disputes).

## Relation to other rules

- The **photo** of a delivered package is deleted 30 days after delivery (`DIAS_FOTO_ENTREGADA`); auto-confirmation neither speeds it up nor prevents it.
- A **dispute** stops the clock: it leaves `entregado` and returns to `confirmado` only when both parties (gate and resident) resolve it.
