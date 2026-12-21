# Countries and local rules

[Español](paises.md) | English | [Português](paises-pt.md) | [Français](paises-fr.md)

VIE stores the country on the **building** (`Conjunto.pais`) as a two-letter ISO 3166-1
alpha-2 code. The country is not stored on the organization, account, visit, or package:
all territory-dependent rules are resolved with the building that owns the record or,
when platform superadministration acts, with the building being created or managed.

## Current scope

The initial list of enabled countries includes **Colombia (`CO`)**, **Mexico (`MX`)**,
the **United States (`US`)**, **Canada (`CA`)**, and **Brazil (`BR`)**, in that order in
the selector. A code outside the catalog is rejected with `400` by the API and does not
appear in selectors. There are no partial profiles or countries “in preparation”.

| Rule | Colombia (`CO`) | Mexico (`MX`) | United States (`US`) | Canada (`CA`) | Brazil (`BR`) |
|---|---|---|---|---|---|
| ISO code | `CO` | `MX` | `US` | `CA` | `BR` |
| Visible name | Colombia | Mexico | United States | Canada | Brazil |
| Mobile prefix | `57` | `52` | `1` | `1` | `55` |
| National mobile | 10 digits; must start with `3` for WhatsApp | 10 digits | 10 digits | 10 digits | 11 digits (area code + 9 mobile digits) |
| Stored contact | 7 to 15 digits; 10-digit national numbers receive `57` | 7 to 15 digits; 10-digit national numbers receive `52` | 7 to 15 digits; 10-digit national numbers receive `1` | 7 to 15 digits; 10-digit national numbers receive `1` | 10 to 15 digits; 11-digit national numbers receive `55` |
| WhatsApp | 10 to 15 digits; landlines with `57` not starting with `3`, ambiguous numbers, and 7–9 digit numbers are skipped; explicit international numbers of 11–15 digits are kept | 10 to 15 digits; 10-digit national numbers receive `52`; explicit international numbers of 11–15 digits are kept | 10 to 15 digits; 10-digit national numbers receive `1`; explicit international numbers of 11–15 digits are kept | 10 to 15 digits; 10-digit national numbers receive `1`; explicit international numbers of 11–15 digits are kept | 12 to 15 digits; 11-digit national numbers receive `55`; explicit international numbers of 12–15 digits are kept |
| Documents | `CC` (national ID card), `CE` (foreigner ID card), `PAS` | `INE` (voter ID), `CURP`, `PAS` | `DL` (driver's license), `ID` (state ID), `PAS` | `DL` (driver's license), `PID` (provincial ID), `PAS` | `CPF` (default), `RG` (Registro Geral), `CNH` (Carteira Nacional de Habilitação), `PAS` |
| Default type | `CC` | `INE` | `DL` | `DL` | `CPF` |
| Profile time zone | `America/Bogota` | `America/Mexico_City` | `America/New_York` | `America/Toronto` | `America/Sao_Paulo` |
| Mobile placeholder | `e.g. 300 123 4567` | `e.g. 55 1234 5678` | `e.g. 212 555 1234` | `e.g. 416 555 1234` | `e.g. 11 91234 5678` |

In Brazil, a number with prefix `55` only works for WhatsApp if the national part is
`area code + 9 + 8 digits` (mobile); landlines with `55` are discarded as in Colombia.

The United States and Canada share prefix `1`: VIE cannot distinguish the two countries
by their digits. A 10-digit national number receives `1` in either profile, and a contact
saved in a `US` building remains valid as a national number in `CA` and vice versa. No
extra NANP validation is applied only for Canada.

The new `INE`, `CURP`, `DL`, `PID`, `ID`, `CPF`, `RG`, and `CNH` types have no
country-specific code reader: the interface hides scanning, asks for the number manually,
and requests a supporting photo. `PID` is the Canadian provincial ID; provincial formats
vary and may include hyphens, so the app asks to omit hyphens and spaces and rejects the
number if they are written. Canada does not collect the social insurance number (SIN) or
provincial health cards. `PAS` also offers no reader in the interface; its NFC chip is not
read from a browser. `CC` and `CE` keep Colombia's PDF417/QR/MRZ readers. Document codes
are global and stable: a record saved with a type the current country no longer offers
keeps its label and historical validation.

**Profile time zone:** each profile uses one default IANA zone for the whole country.
Mexico is represented by `America/Mexico_City`, the United States by `America/New_York`,
Canada by `America/Toronto`, and Brazil by `America/Sao_Paulo`. The building can choose
another curated zone of its country (see below).

## Time zone per building

Each building stores an optional IANA time zone in `Conjunto.zona_horaria`
(`VARCHAR(64)`, `NULL` by default). A `NULL` value inherits the country profile's default
zone (`Conjunto.pais`): `America/Bogota` in Colombia, `America/Mexico_City` in Mexico,
`America/New_York` in the United States, `America/Toronto` in Canada, and
`America/Sao_Paulo` in Brazil. Building administration can choose another curated zone of
its country to operate in territories with several zones (for example `America/Cancun` or
`America/Monterrey` in Mexico, `America/Los_Angeles` in the United States,
`America/Vancouver`, `America/Edmonton`, `America/Halifax`, or `America/St_Johns` in
Canada, or `America/Manaus`, `America/Cuiaba`, `America/Rio_Branco`, and
`America/Noronha` in Brazil). Canada has fourteen curated zones: `America/Toronto`,
`America/Vancouver`, `America/Edmonton`, `America/Winnipeg`, `America/Regina`,
`America/Whitehorse`, `America/Yellowknife`, `America/Iqaluit`, `America/Moncton`,
`America/Halifax`, `America/St_Johns`, `America/Goose_Bay`, `America/Cambridge_Bay`, and
`America/Rankin_Inlet`; each has its `zona.lugar.<IANA>` label in all four catalogs.

The curated list lives in `ZONAS_POR_PAIS` (`app/paises.py`) for each enabled country.
On save, the zone must belong to the building country's catalog and exist in `zoneinfo`;
arbitrary strings are not accepted. On read, `zona_horaria_efectiva(conjunto)` uses the
stored zone if it is a valid IANA identifier, even if it is historical and no longer in
the curated list; if it is `NULL` or invalid, it falls back to the country profile zone
and finally to Colombia. `ZoneInfo` instances are cached by name. The effective origin is
"according to the country" when inherited or "custom" when there is a valid override.

Everything that depends on local time uses the building's effective zone: displayed dates
and times (`fmt_dt`/`fmt_date`), screen “today”, day limits for history, metrics and
exports, `fecha_hoy`, package reminders and their daily key, and the validation, preview,
and date formatting of the contingency CSV. Browser data (`data-perfil-pais`, `perfil_ui`,
and `perfil_json`) carries the building's effective zone. Stored timestamps remain in UTC,
and changing the zone does not modify existing instants; expirations, QR codes, and
security tokens are not reinterpreted in local time.

**Support assistant daily limit (#212):** the support assistant request limit remains
global for the whole platform and resets at midnight UTC; it does not reset or get cut per
building time zone (explicit decision of #258).

## Migration and existing records

`_ensure_schema()` adds the `pais VARCHAR(2) NOT NULL DEFAULT 'CO'` column in SQLite and
PostgreSQL idempotently, before any ORM read. The `ALTER` and the normalization of null
rows happen once, inside the same transaction; if the column already exists, startup does
not open a write transaction. Existing buildings stay on `CO`, and their visits, packages,
accounts, documents, signatures, photos, and history are neither rewritten nor revalidated.

The default comes from `PAIS_DEFECTO` in `app/paises.py`; the `Conjunto` model and the
migration use the same constant. Importing the module validates that every code in
`PAISES_HABILITADOS` has a profile in `PERFILES`, that the default country is enabled, and
that its document types exist in `REGISTRO_DOCUMENTOS`. A historical or disabled code on
an existing building does not break rendering: `perfil_seguro` and `perfil_json`
explicitly fall back to Colombia. `zona_horaria_de` returns a `ZoneInfo` instance cached
by zone name; template date filters resolve the profile from `perfil`, `user`, or the
context's `conjunto` before falling back to the documented default.

When editing a historical record:

- If the mobile number or document does not change, the stored value is kept without
  revalidation, even if it does not meet the current rule.
- If the field changes, it is validated with the building's current country.
- Document type labels come from the global registry (`REGISTRO_DOCUMENTOS`), not from
  the current country's list: a record with a type the country no longer offers is still
  shown with its name and label.
- Changing a building's country does not block the operation because of active visits or
  packages and does not modify already stored data.

## Permissions

Only platform superadministration creates buildings and changes `pais` from `/plataforma`.
Building administration sees the country read-only in `/admin/cuentas`; any attempt by
administration, gate, resident, or pool staff to change the country returns `403`.

## Interface

### UI/UX consultation recommendation and final decision

The three UI/UX consultations for #226 agreed on the same design, and the coordinator
adopted it as the final decision:

- **Level:** a single `pais` field on the building. The organization may have buildings
  in different countries; the country is not duplicated on accounts, visits, or packages.
- **Editing:** only superadministration changes it in `/plataforma`, with a
  `<select name="pais" required>` selector in “New building” and in building editing.
  Options come from the server catalog and show country and calling code (`Colombia
  (+57)`, `Mexico (+52)`, `United States (+1)`, `Canada (+1)`, `Brazil (+55)`). Creation
  preselects `CO`; the interface always sends the explicit country. The country selector
  does not show flags; Canada's flag (`bandera-ca.svg`) belongs to the French language
  selector.
- **Change:** changing the country of an existing building asks for explicit confirmation
  and warns that already stored data is not modified. The change is recorded in the edit
  log, and the page reloads focusing the building.
- **Reading:** the building card shows the country as a chip, and the platform search
  finds it. `/admin/cuentas` shows `Country: Colombia` in the building context line and
  uses the profile's placeholder and help, with no selector. `/cuenta` shows
  `Country: Colombia` in “My details” when the account has a building; superadministration
  without a building does not show a country.
- **Operational forms:** `/guarda`, `/guarda/paquetes`, `/residente`, `/piscina`, and
  `/login` do not have a country field. They only adapt placeholders, document labels,
  help, and texts from the profile. `/admin` does not change.
- **JavaScript:** the country profile arrives through `data-perfil-pais` and feeds the type
  selector, help, labels, and scanning behavior. A type without a reader does not offer
  scanning and keeps manual number and photo. If the page lacks the attribute or the
  profile lacks `tipos`, the client uses an explicit fallback: it derives manual options
  from `etiquetas_tipo` or shows a single generic type; never an empty selector.
  Historical types missing from the profile are shown in manual mode, with no code methods
  or scanning.
- **Templates:** delivery macros and the check dialog receive the `perfil` explicitly
  resolved by the template that uses them; they do not resolve `user` on their own.
  `/admin/cuentas` evaluates each account's channel with its own building profile, and the
  query loads `User.conjunto` with `joinedload`.
- **Mobile and desktop:** new forms reuse the existing classes (`form inline
  form-conjunto`): at 390 px they stack full width with 44 px touch targets, and at
  610/1100 px rows wrap without horizontal scroll.

### Render verification

The tests in `tests/test_paises.py` check the selector, chip, and search in `/plataforma`;
the read-only country in `/admin/cuentas` and `/cuenta`; the absence of a selector on
operational pages and `/login`; that operational pages serve the profile to JavaScript;
that an invalid historical country does not break rendering; and the client fallback
without a profile or with empty `tipos`. Visual verification of `/plataforma` in headless
Chrome at 390, 610, and 1100 px, with a superadministration session and the four
languages, is in [`docs/qa/canada-277/README.md`](qa/canada-277/README.md): it confirms
the selector's five options, Canada's localized label, and no horizontal overflow.

## Adding a new country

1. **Document types:** if the country needs types that do not exist, add their
   `TipoDocumento` in `REGISTRO_DOCUMENTOS` in `app/paises.py` with name, short label,
   number regular expression, error message, accepted code methods, readers, keyboard
   mode, hints, and help. Do not remove historical types from the registry.
2. **Profile:** create its `PerfilPais` in `PERFILES` with prefix (one to three digits),
   mobile lengths, `movil_nacional_empieza` (empty if the country does not separate a
   mobile prefix), `ambiguo_nacional` (true only if a national number starting with the
   calling code must be kept as ambiguous), time zone, placeholder, and help texts in
   all four language catalogs (Spanish, English, Portuguese, and French).
3. **Catalog:** add the code to `PAISES_HABILITADOS` in the order it should appear in the
   selector.
4. **Reader:** if the country needs a code format VIE does not read yet, add the method in
   `app/documentos.py` and `app/static/js/identificacion.js`. The profile states which
   types have a reader; those without one keep manual number and photo.
5. **Tests:** add cases for mobile normalization, documents, labels, time zone, and
   selector rendering. Keep `python -m pytest -q` and `node --check` green.
6. **Documentation:** update this file, `docs/documentos-identidad.md`,
   `docs/whatsapp-twilio.md`, `README.md`, and `/acerca`, in all four languages.

Do not add a country to the catalog without a profile, validations, tests, and
documentation: the app does not show incomplete countries.

## Tests

- `tests/test_paises.py`: initial CO/MX/US/CA/BR catalog, profiles and JS configuration for
  all five countries, national and international mobile numbers (including `+1` shared by
  the United States and Canada), documents and global labels (including `PID`), migration
  of an existing database, historical compatibility, API permissions, creation/editing with audit,
  rendering of `/plataforma`, `/admin/cuentas`, `/cuenta`, and operational pages, safe
  fallback for an invalid historical country, mobile validation when editing accounts,
  JS fallback without a profile, and time zone. It includes Canada's rendering in `/guarda`,
  `/admin`, `/admin/cuentas`, and `/cuenta`.
- `tests/test_zona_horaria.py`: Canada's default and curated zones, validation, translated
  options, and country change.
- `tests/test_paquetes_csv_244.py`: the CSV import validates the mobile number with the
  owner building's profile (Colombia regression and Canada case).
- `tests/test_idiomas.py`: parity of the four catalogs and new keys for Canada, `PID`, and
  zones.
- `tests/test_sintaxis_js.py`: `node --check` for every JS file.
- `tests/test_paises.py::test_identificacion_js_tiene_fallback_explicito_sin_perfil`:
  runs `identificacion.js` in Node with a minimal DOM and checks the options and default
  type when the profile or `tipos` is missing.
