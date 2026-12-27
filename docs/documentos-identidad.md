# Documentos de identidad en VIE

[Español](documentos-identidad.md) | [English](documentos-identidad-en.md) | [Português](documentos-identidad-pt.md) | [Français](documentos-identidad-fr.md)

Los campos que piden identificación —ingreso manual y edición de visitas en `/guarda`,
nueva visita en `/residente`, edición en `/admin/historial` y reclamo de un paquete de no
registrado en `/guarda/paquetes`— aceptan los tipos de documento del país del conjunto. En
Colombia las cédulas ofrecen como método recomendado **recibir el documento por su código**;
en México, Estados Unidos, Canadá y Brasil los tipos iniciales son manuales con foto de
soporte.

La investigación de soporte (formatos de documento, códigos legibles y límites del
navegador) está en
[`outputs/identificacion-documentos-co.md`](../outputs/identificacion-documentos-co.md).

El país del conjunto (`Conjunto.pais`, ver [`docs/paises.md`](paises.md)) decide qué tipos
de documento se ofrecen para registros nuevos y con qué reglas. La lista inicial habilita
Colombia (`CO`), México (`MX`), Estados Unidos (`US`), Canadá (`CA`) y Brasil (`BR`). Las
etiquetas de tipos históricos se resuelven por el registro global de códigos de
`app/paises.py`, no por la lista del país actual; al editar un registro sin cambiar su
documento se conserva el valor guardado sin revalidarlo.

Cuando el contenido identifica el tipo por sí mismo, ese tipo derivado tiene prioridad
sobre el selector: PDF417 corresponde a `CC` y MRZ TD3 a `PAS`. Para un QR opaco o una
MRZ TD1/TD2, el servidor valida el tipo elegido contra los tipos habilitados del perfil.
Un PDF417 o un pasaporte no habilitado en el país se rechaza con un mensaje específico.

## Tipos de documento

| Tipo | Código guardado | Número | Qué hace VIE |
|---|---|---|---|
| Cédula de ciudadanía (predeterminado) | `CC` | 3 a 10 dígitos | Recibe por PDF417 de la cédula amarilla o por el QR de la cédula digital; si no hay código legible, foto de soporte |
| Cédula de extranjería | `CE` | 3 a 15 letras o dígitos | Recibe por el QR de la cédula de extranjería (se guarda como evidencia) y pide el número; si no hay código, foto de soporte |
| Pasaporte | `PAS` | 4 a 20 letras o dígitos | El número se digita y se toma una foto de la página de datos como soporte; el chip NFC no se lee desde el navegador |

México (`MX`) ofrece `INE` (predeterminada, 10 a 20 letras o dígitos), `CURP` (18 caracteres)
y `PAS`; Estados Unidos (`US`) ofrece `DL` (predeterminada, 4 a 20 letras o dígitos), `ID`
(4 a 20 letras o dígitos) y `PAS`; Canadá (`CA`) ofrece `DL` (predeterminada, licencia de
conducir, 4 a 20 letras o dígitos), `PID` (identificación provincial, 4 a 20 letras o
dígitos, se guarda en mayúsculas) y `PAS`; Brasil (`BR`) ofrece `CPF` (predeterminada, 11
dígitos), `RG` (Registro Geral, 5 a 14 letras o dígitos, se guarda en mayúsculas), `CNH`
(Carteira Nacional de Habilitação, 11 dígitos) y `PAS`. Esos tipos no tienen lector de
código en la interfaz: piden número manual y foto de soporte. Los formatos provinciales
canadienses varían y pueden incluir guiones: la app pide omitir guiones y espacios y
rechaza el número si se escriben. En Canadá no se recogen el número de seguro social (SIN)
ni las tarjetas de salud provinciales.

Sin tipo explícito, la API toma el tipo por defecto del país (`CC` en Colombia, `INE` en
México, `DL` en Estados Unidos, `DL` en Canadá, `CPF` en Brasil). Los registros históricos
conservan su tipo y su etiqueta.

## Cómo se recibe la cédula

```mermaid
flowchart TD
  A[Campo de identificación] --> B{Tipo de documento}
  B -->|Cédula de ciudadanía| C[Recibir con código de la cédula]
  B -->|Cédula de extranjería| C
  B -->|Pasaporte| H[Digitar número: el NFC no se lee en el navegador]
  C --> D[Escanear con la cámara o lector 2D]
  D --> E{¿Qué código es?}
  E -->|PDF417 de cédula amarilla| F[Lee número, nombres y apellidos; coteja con etiqueta o formulario; completa nombres vacíos]
  E -->|QR de cédula digital o de extranjería| G[Guarda HMAC del código como firma; pide el número]
  E -->|Zona MRZ como texto| I[Valida dígitos de control; completa número y nombres]
  F --> J[Formulario listo para guardar]
  G --> J
  I --> J
```

### PDF417 de la cédula amarilla

El reverso de la cédula amarilla con hologramas trae un PDF417. VIE lo intenta leer con
la cámara o con un lector USB 2D en modo teclado. La cámara de identificación usa el
mismo proceso que los lectores de QR y códigos de barras: cámara seleccionada en
**Configuración de cámara** (el diálogo está en `/guarda`, `/guarda/paquetes` y `/developer`; la
preferencia se comparte en este navegador), video a alta resolución (1920×1080 ideal), enfoque,
exposición y balance de blancos continuos cuando la pista los expone, y la píldora de
zoom compartida (`1×`–`10×` nativo si la cámara lo permite, o zoom digital por recorte
central). Para decodificar, usa `BarcodeDetector` con formatos `qr_code` y `pdf417`
cuando el navegador los soporta; si no, usa `jsQR` para el QR de alta densidad de la
cédula digital y el decodificador incluido (`html5-qrcode`/ZXing) para PDF417,
aplicando primero el recorte del zoom digital y reintentando cada cuadro. El QR de la
cédula digital es muy denso: la cámara debe acercarse hasta que ocupe el marco; si aun
así no lee, se toma la foto de soporte y se digita el número. Del código extrae número de documento, nombres, apellidos y
fecha de nacimiento; con los nombres:

- Si el formulario de nombres y apellidos está vacío, lo completa.
- Si ya tiene nombres (o es el reclamo de un paquete con nombres de la etiqueta), los
  coteja y muestra «coinciden» o «NO coinciden».

El layout de bytes y los offsets de campos provienen de un único repositorio abierto
(ingeniería inversa, no especificación oficial); la lectura por cámara o lector 2D debe
validarse con cédulas reales de distintas vigencias. El parser acepta el contenido con
bytes NUL (cámara o lector 2D), con NUL colapsados y sin NUL (lectores HID que descartan
los caracteres de control; en ese caso solo puede recuperar el número de documento). Un
lector HID de teclado no conserva el relleno necesario para reparar los campos por
posición. El detalle de campos y offsets está en [`app/documentos.py`](../app/documentos.py).

### QR de la cédula digital y de la cédula de extranjería

La cédula digital en policarbonato reemplaza el código de barras por un **QR cifrado**
con datos de seguridad y biometría, legible solo por dispositivos autorizados; la cédula
de extranjería también trae un código bidimensional. VIE **no descifra** ese QR ni lo
valida contra la Registraduría o Migración Colombia: no hay una API pública para hacerlo.

Lo que sí hace:

1. Captura el contenido del QR con la cámara y lo envía al servidor.
2. El servidor devuelve un **HMAC-SHA-256** del contenido (la «firma») y lo guarda como
   evidencia en el registro (`id_firma` en visitas, `firma_doc_tercero` en paquetes). No
   se guarda el contenido crudo.
3. Pide escribir el número que aparece en el documento. Ese número se guarda junto con el
   tipo (`CC` o `CE`), el método `qr` y la firma.

La interfaz evita prometer verificación de autenticidad: habla de «firma» o «evidencia»
del código escaneado y del cotejo de nombres, no de una verificación oficial.

### MRZ

La cédula digital y la cédula de extranjería traen una zona de lectura mecánica TD1 en el
reverso; el pasaporte trae una TD3. Cuando la MRZ llega como texto a
`POST /api/documentos/analizar` (por ejemplo, desde un OCR o pegada por la persona),
VIE valida los dígitos de control de número, nacimiento y vigencia, extrae nombre y
apellidos, y en la cédula colombiana toma el NUIP de 10 dígitos de los datos opcionales
de la línea 2. La interfaz actual no hace OCR de la MRZ: el lector de cámara apunta a QR
y PDF417.

### Pasaporte y NFC

El chip del pasaporte electrónico sigue ICAO Doc 9303: usa ISO-DEP y comandos ISO 7816
con BAC o PACE. **Un navegador web no puede leerlo**: Web NFC solo intercambia mensajes
NDEF; WebUSB bloquea la clase Smart Card (0x0B) de los lectores CCID; WebHID no aplica;
y la Web Smart Card API solo existe en ChromeOS para Isolated Web Apps. Por eso, al
elegir **Pasaporte**, VIE oculta el botón de escanear, explica que el chip NFC no se puede
leer desde el navegador y pide digitar el número tal como aparece en el documento.

## Foto de soporte del documento

Cuando el documento no tiene un código legible (pasaporte, cédula dañada o
documento sin código) o cuando el operador quiere un respaldo adicional, el
campo **Identificación** permite **Tomar foto del documento**:

- La foto se toma con la cámara del escritorio en un diálogo con vista previa
  (**Capturar foto** entrega un JPEG del cuadro) o con la cámara nativa del
  teléfono en móvil (`capture="environment"`); también se puede elegir un archivo
  JPEG/PNG/WEBP. En escritorio el diálogo pide la cámara guardada en **Configuración de
  cámara** (ese diálogo está en `/guarda`, `/guarda/paquetes` y `/developer`; la preferencia se
  comparte en este navegador); si no está disponible, usa la automática, lo avisa y
  conserva la preferencia. En móvil el selector nativo no admite `deviceId`. Se comprime
  en el navegador y el
  servidor la valida de
  nuevo con Pillow: límite de tamaño y píxeles, re-codificación a JPEG y
  eliminación de EXIF/GPS. No se guarda formato HEIC ni el original.
- **Obligatoria** cuando no hay código legible; **opcional** cuando ya se
  escaneó un PDF417, QR o MRZ. Sin código, el método queda como `foto` y el
  servidor calcula un HMAC-SHA-256 de integridad sobre el JPEG normalizado
  (`firma_foto_documento`). Con código, el método y la firma son los del código
  y la foto queda como respaldo.
- La imagen se guarda **cifrada** (Fernet con clave derivada de `VIE_SECRET`) en
  la tabla `document_evidence_photos`, separada de la foto del paquete y de su
  borrado a 30 días. Se asocia a una visita o paquete por `entity_type` y
  `entity_uuid`, y vence a los **12 meses** (`expires_at`), purgándose con el
  barrido de arranque, la retención manual o la purga del registro dueño.
- La foto solo la pueden ver **guarda o administración del mismo conjunto** en
  `GET /api/visits/{uuid}/documento-foto` y
  `GET /api/packages/{uuid}/documento-foto`, con `Cache-Control: private,
  no-store` y registro de la consulta en el log. No se incrusta en HTML/JSON ni
  se expone al residente; la lista muestra un enlace «Ver foto del documento».
- La foto es soporte de revisión humana: no se descifra ningún QR, no se hace
  reconocimiento biométrico ni se valida la autenticidad del documento. El
  cotejo posterior de código sigue siendo solo para métodos `pdf417`, `qr` y
  `mrz`; para `foto` el cotejo responde `verificable: false`.
- La clave de cifrado se deriva de `VIE_SECRET`: cambiar el secreto impide
  descifrar fotos existentes (se conservan hasta su vencimiento o purga).
- En `/guarda` la entrada manual de un invitado no registrado exige evidencia:
  código legible si existe o foto si no lo hay; no se cierra solo con el número
  digitado. En el reclamo de un paquete de no registrado ocurre lo mismo. En
  la nueva visita del residente la identificación es opcional y el número se
  guarda como referencia manual sin exigir código ni foto, porque normalmente
  solo dispone del número; al editar o cambiar el documento desde portería se
  aplican las reglas de evidencia de la edición.

## Evidencia guardada

| Campo en visitas | Campo en paquetes | Valores |
|---|---|---|
| `id_tipo` | `tipo_doc_tercero` | Código del registro global (`CC`, `CE`, `DL`, `PID`, `ID`, `INE`, `CURP`, `CPF`, `RG`, `CNH`, `PAS`) |
| `id_metodo` | `metodo_doc_tercero` | `manual` (legado), `pdf417`, `qr`, `mrz`, `foto` |
| `id_firma` | `firma_doc_tercero` | HMAC-SHA-256 (64 hex) del código escaneado o de la foto normalizada; vacío en registros manuales históricos |
| `document_evidence_photos` | `document_evidence_photos` | Foto cifrada, MIME, quién la tomó, fecha de captura y vencimiento a 12 meses |

Método y firma deben ser coherentes: un método de código exige la firma que devolvió
`/api/documentos/analizar`; un método `foto` exige la foto normalizada y su firma de
integridad calculada por el servidor; un número sin firma es `manual` (solo legado);
`pdf417` solo aplica a `CC` y `qr` no aplica a `PAS`. El servidor analiza el contenido recibido para calcular la firma: en PDF417 sobre `pdf417\n{número}`, en MRZ sobre `mrz\n{formato}\n{número}` y en QR sobre `qr\n{contenido}`; no se acepta una firma enviada por el cliente sin el contenido. La clave del HMAC se deriva de `VIE_SECRET`. El HMAC es determinista: el mismo código
produce la misma firma en lecturas repetidas y en dos despliegues que compartan el mismo
secreto; la firma no se puede invertir sin la clave, pero no promete resistencia a
correlación. Cambiar `VIE_SECRET` hace que las firmas nuevas difieran de las antiguas (el
valor guardado se conserva).

Al editar una visita, si el número y el tipo no cambian y la interfaz no envía un método
nuevo, se conserva la evidencia anterior. Cambiar el número o el tipo deja el documento
como `manual` sin firma.

## Privacidad

El QR cifrado de la cédula digital puede contener datos biométricos, que la Ley 1581 de
2012 clasifica como datos sensibles. VIE no guarda el contenido crudo del QR ni el
contenido del código escaneado: guarda un HMAC con la clave del servidor y solo los
campos necesarios para cotejar la entrega (tipo, número, nombres del visitante o
destinatario). La foto de soporte, cuando se captura, se guarda cifrada en una tabla
aparte, se restringe a guarda/administración y se purga a los 12 meses o con el
registro; nunca se expone en las respuestas del residente. El HMAC es
determinista (misma entrada y mismo secreto dan la misma firma), así que no se promete
que impida correlacionar lecturas; su ventaja es no almacenar biometría ni el contenido
crudo. El número y los nombres ya se guardaban antes de esta función en visitas y en la
entrega de paquetes de no registrados. En Canadá no se recogen el número de seguro social
(SIN) ni las tarjetas de salud provinciales.

## Cotejo posterior y disputas

Cuando el residente disputa la entrega de un paquete de no registrado, portería o
administración pueden **cotejar de nuevo** el documento con la evidencia guardada al
entregar. El cotejo usa el mismo análisis del servidor: se envía el contenido escaneado
(por cámara, lector 2D o pegado, hasta 4096 caracteres) y el servidor calcula la firma
canónica y la compara en tiempo constante con `firma_doc_tercero`; también exige que el
formato re-analizado sea el mismo método registrado en la entrega (`pdf417`, `qr` o
`mrz`) y, si el documento trae número, que coincida con `cedula_tercero`. En PDF417 y
MRZ el número sale del código; en QR el código no trae el número en claro, así que la
interfaz pide escribirlo y el servidor lo normaliza y lo compara con `cedula_tercero`
antes de declarar coincidencia (`requiere_numero` mientras falte). Para registros
creados con la firma anterior del contenido crudo (PR #206), el cotejo acepta además esa
firma legada solo si el texto presentado coincide exactamente; las firmas nuevas son
canónicas. No se descifra ningún QR ni se consulta a la Registraduría o Migración.

```mermaid
sequenceDiagram
  actor G as Guarda o admin
  participant UI as Diálogo Cotejar documento
  participant API as POST /api/packages/{uuid}/verificar-documento
  participant DB as package_document_checks
  G->>UI: Escanea o pega el documento presentado
  UI->>API: tipo, contenido
  API->>API: analiza en el servidor y calcula firma canónica
  API->>DB: agrega fila (verificador, formato, coincide, fecha)
  API-->>UI: coincide / NO coincide, número y nombre presentados
  UI-->>G: resultado; al cerrar recarga la fila
```

- **Quién puede cotejar:** guarda y administración del conjunto. El residente recibe
  `403` en el endpoint; en las pantallas ve el resultado del cotejo, sin el número ni la
  firma del documento.
- **Historial append-only:** cada intento agrega una fila en `package_document_checks`
  (`conjunto_id`, `package_id`, `package_uuid`, `verifier_id`, `formato`, `coincide`,
  `created_at`). No se sobrescribe el anterior; la ficha del paquete muestra el último
  cotejo y el total de veces, y cada cotejo también se agrega al control de ediciones.
  El Excel agrega las columnas «Verificada el», «Verificada por», «Formato verificado»
  y «N.º de verificaciones».
- **Manual:** un documento digitado a mano no tiene firma de código; el endpoint responde
  `verificable: false` sin agregar fila y la interfaz no muestra el botón de cotejo.
- **Portería:** `/guarda/paquetes` separa **Disputas abiertas** (cualquier fecha) de
  **Entregados hoy**; las disputas abiertas no se duplican en la lista de hoy. Cada fila
  de disputa muestra la evidencia, el último cotejo, **Cotejar documento** y **Resolver
  disputa**.
- **Móvil:** las tablas de paquetes de guarda, administración y residente pasan a
  tarjetas por debajo de 700 px; las acciones quedan visibles y los botones táctiles
  tienen al menos 44 px de alto. En escritorio, la columna de acciones de administración
  queda fija al borde derecho.
- **Diálogo:** identifica el paquete y el destinatario, abre con el foco en el campo
  **Número leído del documento** y acepta cámara, pegado o la ráfaga de un lector USB 2D
  en modo teclado. Ese campo es de solo lectura salvo tras leer el QR, donde se habilita
  para escribir el número que aparece en el documento y cotejarlo; está marcado para el
  lector USB dentro de `dialog[open]`. El capturador de portería
  o el de administración entrega la lectura aunque el diálogo esté abierto. En los
  formularios normales el lector USB sigue consumiendo solo PDF417/MRZ fuertes para no
  confundir teclas con un código.
- **Privacidad en la respuesta:** `POST /api/packages/{uuid}/confirmar`, `/disputar` y
  `/resolver` devuelven el paquete con `para_residente=True` cuando quien llama es
  residente; no incluyen `cedula_tercero` ni `firma_doc_tercero`.
- **Límites:** el cotejo confirma que el código presentado corresponde a la evidencia
  guardada, no la identidad de quien lo presenta. El sistema supone que quien opera la
  base o el servidor no altera el historial.

## Dónde aparece

| Pantalla | Campo | Comportamiento |
|---|---|---|
| `/guarda` · entrada manual | `id_number`, `id_tipo`, `id_metodo`, `id_firma` | Por código o digitado; completa nombres vacíos |
| `/guarda` · editar ingreso manual | igual | Precarga tipo y número; conserva evidencia si no cambia el documento |
| `/guarda/paquetes` · reclamo de no registrado | `cedula`, `tipo_documento`, `metodo_documento`, `firma_documento` | Coteja los nombres del PDF417 con los de la etiqueta |
| `/residente` · nueva visita | `id_number`, `id_tipo`, `id_metodo`, `id_firma` | Solo número: el residente suele no tener el documento físico; se guarda como `manual` sin exigir código ni foto |
| `/admin/historial` · editar ingreso manual | igual | Igual que la edición del guarda |

Un lector USB 2D en modo teclado puede enviar el PDF417 o la MRZ como ráfaga: si el foco
está en el campo **Número** de una identificación, `identificacion.js` consume la lectura
antes que el lector de pases. Solo consume códigos que se identifican sin ambigüedad como
documento (`PubDSK_` o `<<` en la MRZ); un token opaco de pase o paquete, o el QR cifrado
de una cédula, no se auto-consumen y siguen su flujo normal (el QR de cédula se lee con
la cámara). La excepción es el diálogo **Cotejar documento**, donde el foco está en un
campo de solo lectura dedicado: allí se acepta cualquier lectura no vacía, incluido el QR
de una cédula digital, porque el único propósito del campo es recibir el documento a
comparar.

## Pruebas

- `tests/test_documentos_identidad.py`: parser PDF417 (fijo, colapsado, sin NUL), MRZ
  TD1/TD3, normalización de tipos y métodos, API y persistencia en visitas y paquetes.
- `ignored/autoresearch-identificacion/bench.py` (local): banco de 16 casos usado en el
  ciclo de autoresearch; resultado 16/16 tras dos mejoras (ventana de MRZ con ruido y
  número de PDF417 sin NUL).
- QA de navegador y capturas antes/después:
  [`docs/qa/identificacion-documentos-204/README.md`](qa/identificacion-documentos-204/README.md),
  [`docs/qa/verificacion-documento-208/README.md`](qa/verificacion-documento-208/README.md)
  y, para la cámara con zoom y PDF417, [`docs/qa/escaner-cedula/README.md`](qa/escaner-cedula/README.md).
  La lectura de PDF417 se probó con payloads construidos según el layout documentado y un
  PDF417 sintético en video Y4M, no con una cédula física. La fidelidad de bytes del
  `rawValue` de `BarcodeDetector` sobre un PDF417 real queda como prueba pendiente.
- Bitácora del intento: [`docs/experimentos-restauracion.md`](experimentos-restauracion.md).

## Referencias

- Registraduría Nacional del Estado Civil — Cédula de ciudadanía:
  <https://www.registraduria.gov.co/-Cedula-de-Ciudadania-.html>
- Registraduría — Seguridad de la cédula digital:
  <https://wapp.registraduria.gov.co/identificacion/cedula-digital/seguridad.html>
- Migración Colombia — Resolución 1395 de 2025 (cédula de extranjería, ICAO 9303):
  <https://cancilleria.gov.co/normograma/compilacion/docs/resolucion_uaemc_1395_2025.htm>
- ICAO Doc 9303, Partes 4, 5, 10 y 11:
  <https://www.icao.int/publications/doc-series/doc-9303>
- W3C Web NFC: <https://w3c.github.io/web-nfc/> · MDN:
  <https://developer.mozilla.org/en-US/docs/Web/API/Web_NFC_API>
- `Eitol/colombian-cedula-reader` (PDF417) y `Eitol/colombian_cedula_mrz_reader`
  (MRZ TD1): <https://github.com/Eitol/colombian-cedula-reader>,
  <https://github.com/Eitol/colombian_cedula_mrz_reader>
- Propuesta `NFCIsoDepReader`: <https://github.com/johan-sellstrom/web-nfc-iso-dep>
