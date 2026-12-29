**Idioma / Language:** [Español](documentos-de-identidad) | English | [Português](documentos-de-identidad-pt) | [Français](documentos-de-identidad-fr)

# Identity documents

**App examples:** every described feature includes real app screenshots in this language; the support assistant can return them in its answers.

Fields that request identification — manual entry and visit editing in `/guarda`, new visit in `/residente`, editing in `/admin/historial`, and claiming an unregistered package in `/guarda/paquetes` — accept the building country's document types. The initial list enables Colombia (`CO`), Mexico (`MX`), the United States (`US`), Canada (`CA`), and Brazil (`BR`).

| Type | Code | Number | How it is received |
|---|---|---|---|
| National ID card (default) | `CC` | 3 to 10 digits. | From the **PDF417** on the yellow ID card or the **QR** on the digital ID card; if there is no readable code, supporting photo. |
| Foreigner ID card | `CE` | 3 to 15 letters or digits. | From the **QR** on the foreigner ID card (stored as evidence), then type the number; if there is no code, supporting photo. |
| Passport | `PAS` | 4 to 20 letters or digits. | The number is typed and a **supporting photo** of the data page is taken. The NFC chip is not read from a web browser. |

Mexico (`MX`) uses these types, all with a manual number and supporting photo (no code reader in the interface):

| Type | Code | Number | How it is received |
|---|---|---|---|
| Voter ID (default) | `INE` | 10 to 20 letters or digits. | Manual number and photo of the card. |
| CURP | `CURP` | 18 characters in the official format. | Manual number and photo of the document. |
| Passport | `PAS` | 4 to 20 letters or digits. | Manual number and photo of the data page. |

The United States (`US`) uses these types, also with a manual number and supporting photo:

| Type | Code | Number | How it is received |
|---|---|---|---|
| Driver's license (default) | `DL` | 4 to 20 letters or digits. | Manual number and photo of the license or ID. |
| State ID | `ID` | 4 to 20 letters or digits. | Manual number and photo of the ID. |
| Passport | `PAS` | 4 to 20 letters or digits. | Manual number and photo of the data page. |

Brazil (`BR`) uses these types, also with a manual number and supporting photo:

| Type | Code | Number | How it is received |
|---|---|---|---|
| CPF (default) | `CPF` | 11 digits. | Manual number and photo of the document. |
| Registro Geral | `RG` | 5 to 14 letters or digits (stored in uppercase). | Manual number and photo of the document. |
| Carteira Nacional de Habilitação | `CNH` | 11 digits. | Manual number and photo of the CNH. |
| Passport | `PAS` | 4 to 20 letters or digits. | Manual number and photo of the data page. |

Canada (`CA`) uses these types, also with a manual number and supporting photo:

| Type | Code | Number | How it is received |
|---|---|---|---|
| Driver's license (default) | `DL` | 4 to 20 letters or digits. | Manual number and photo of the license. |
| Provincial ID | `PID` | 4 to 20 letters or digits (stored in uppercase; omit hyphens and spaces). | Manual number and photo of the provincial ID. |
| Passport | `PAS` | 4 to 20 letters or digits. | Manual number and photo of the data page. |

Provincial formats vary; Canada does not collect the social insurance number (SIN) or provincial health cards.

If no type is sent, the API uses the country's default type (`CC` in Colombia, `INE` in Mexico, `DL` in the United States, `DL` in Canada, `CPF` in Brazil); historical records keep their type and label. The country decides which types are offered for new records, mobile and WhatsApp rules, time zone, and texts; already stored records keep their type and label even if the country changes. In Mexico, the United States, Canada, and Brazil the current types are manual with a supporting photo: the interface does not show scanning for them. Details in [`docs/paises-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/paises-en.md).

![Identity document field with document type, number and options to receive it by code, photo or manually typed number.](documento-campo-en.webp)

*App example: Identity document field with document type, number and options to receive it by code, photo or manually typed number.*

## Reception flow

```mermaid
flowchart TD
  A[Identification field] --> B{Document type}
  B -->|National or foreigner ID card| C[Scan code with camera or 2D reader]
  B -->|Passport| D[Type number and take supporting photo]
  C --> E{What code is it?}
  E -->|PDF417 from yellow ID card| F[Reads number, first and last names; matches with label or form and fills empty names]
  E -->|QR from digital or foreigner ID card| G[Stores HMAC signature of the code; asks to type the number]
  E -->|MRZ area as text| H[Validates check digits and extracts number and names]
  E -->|No readable code| I[Take mandatory supporting photo]
  F --> J[Save]
  G --> J
  H --> J
  D --> J
  I --> J
```

![Identity document field with document type, number and options to receive it by code, photo or manually typed number.](documento-campo-en.webp)

*App example: Identity document field with document type, number and options to receive it by code, photo or manually typed number.*

![Identity document field with Passport selected: it asks for the manual number and a photo of the data page.](documento-pasaporte-en.webp)

*App example: Identity document field with Passport selected: it asks for the manual number and a photo of the data page.*

![Camera settings dialog to choose the camera, burst stabilization and AI restoration.](configuracion-camara-en.webp)

*App example: Camera settings dialog to choose the camera, burst stabilization and AI restoration.*

## What VIE does with each code type

- **PDF417 from the yellow ID card:** the camera or a 2D reader extracts number, first and last names, and date of birth. If the name fields are empty, it fills them; if they already have names, it checks them and shows "coinciden" or "NO coinciden". Reading a real PDF417 by camera is pending validation with physical documents. **Burst stabilization** in **Camera settings** also applies to this camera before reading PDF417, QR, and barcodes.
- **QR from the digital ID and foreigner ID card:** VIE **does not decrypt** the QR or validate it against the Registraduría or Migración Colombia. The server calculates an **HMAC-SHA-256** of the content, stores it as a signature or evidence, and does not store the raw content. Then the number shown on the document is typed.
- **MRZ:** when it arrives as text, VIE validates the check digits and extracts number and names; the interface does not OCR the MRZ.
- **Passport:** the NFC chip (ICAO 9303) cannot be read from a web browser; that is why the number is typed and a photo of the data page is taken.

![Identity document field with document type, number and options to receive it by code, photo or manually typed number.](documento-campo-en.webp)

*App example: Identity document field with document type, number and options to receive it by code, photo or manually typed number.*

![Identity document field with Passport selected: it asks for the manual number and a photo of the data page.](documento-pasaporte-en.webp)

*App example: Identity document field with Passport selected: it asks for the manual number and a photo of the data page.*

## Supporting photo

- Chosen with the desktop camera in a preview dialog (`Capture photo` delivers a JPEG of the frame), with the phone's native camera on mobile (`capture="environment"`), or with a JPEG, PNG, or WebP file. On desktop the dialog requests the camera chosen in **Camera settings** (the dialog exists in `/guarda`, `/guarda/paquetes`, `/admin/historial` via the floating menu, and `/developer`; on `/soporte` it is an inline button next to the photo controls, and this screen has no floating menu or assistant; `/admin/soporte` has no camera settings; the preference is shared in this browser) and, if it is not available, uses the automatic camera with a warning and keeps the preference; on mobile the native picker does not accept `deviceId`. It is compressed in the browser, the server validates it with Pillow, re-encodes it as JPEG, and removes EXIF/GPS.
- It is **mandatory** when the document has no readable code; it is optional when a PDF417, QR, or MRZ was already scanned.
- It is stored encrypted in the separate `document_evidence_photos` table for 12 months and is visible only to guard and administration; the resident cannot see it.

![Identity document field with Passport selected: it asks for the manual number and a photo of the data page.](documento-pasaporte-en.webp)

*App example: Identity document field with Passport selected: it asks for the manual number and a photo of the data page.*

![Manual entry form at the gate with visitor details, contact, role, destination and identity document.](guarda-ingreso-manual-en.webp)

*App example: Manual entry form at the gate with visitor details, contact, role, destination and identity document.*

## When the typed number is not enough

- At the **gate** (manual entry) and in **claiming an unregistered package**, a hand-typed number is not sufficient evidence: a readable code or the supporting photo is required. "Receive with code" is the recommended and default option.
- In a **resident's new visit**, the number is optional and stored as a manual reference (`id_metodo=manual`) without asking for a code or photo, because the resident normally does not have the visitor's physical document.
- A hand-typed document has no signature and cannot be matched.

![Identity document field with document type, number and options to receive it by code, photo or manually typed number.](documento-campo-en.webp)

*App example: Identity document field with document type, number and options to receive it by code, photo or manually typed number.*

![Identity document field with Passport selected: it asks for the manual number and a photo of the data page.](documento-pasaporte-en.webp)

*App example: Identity document field with Passport selected: it asks for the manual number and a photo of the data page.*

## Later matching and disputes

In a dispute, gate staff or administration can **re-check** the document of the person who claimed a package against the saved evidence:

- The document can be received by camera, USB 2D reader, or pasted text; the server analyzes the content, compares the signature, and records each attempt in the append-only `package_document_checks` history with who, when, format, and whether it matched.
- Because the QR does not carry the number in clear text, matching asks for the document number and the server compares it with the one recorded before declaring a match.
- The supporting photo has no automatic code matching: a guard or administration person reviews it.
- The resident sees the dispute outcome without the number or signature and cannot open the photo.
- Matching does not validate identity or query the Registraduría or Migración Colombia; it only compares evidence with what was stored.

Technical detail: [`docs/documentos-identidad-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/documentos-identidad-en.md).

![Open disputes list at the gate with the package evidence and the action to resolve.](guarda-disputas-en.webp)

*App example: Open disputes list at the gate with the package evidence and the action to resolve.*

![Dispute case detail with delivery data, document evidence, photo, history and gate confirmation.](admin-disputa-caso-en.webp)

*App example: Dispute case detail with delivery data, document evidence, photo, history and gate confirmation.*
