# Documentos de identidad en la portería: qué códigos existen y qué puede leer una app web

**Alcance:** cédula de ciudadanía colombiana (amarilla y digital), cédula de extranjería y
pasaporte; códigos legibles por máquina; capacidades de navegador y privacidad. Fecha de
consulta de fuentes: 2026-12-19. Este documento separa lo que una página web puede leer
sin acuerdos con la entidad emisora de lo que no.

## Resumen ejecutivo

| Documento | Código legible | ¿La web lo puede interpretar? | Qué hace VIE |
|---|---|---|---|
| Cédula de ciudadanía amarilla con hologramas | **PDF417** al reverso [18][20] | **Sí, según parsers abiertos**: campos binarios por posiciones de bytes; el layout es ingeniería inversa de una fuente, no oficial [18][20] | Lee número y nombres por PDF417 y los coteja; en la práctica el lector 2D/cámara debe validarse con documentos reales |
| Cédula de ciudadanía digital (policarbonato) | **QR cifrado** + **MRZ TD1** (inferida) al reverso [2][3][6][16][19] | **No** descifra el QR (sin llaves de la Registraduría); la MRZ se puede leer con OCR o digitando [16][19][51][52] | Guarda un HMAC del QR como evidencia («firma») y pide el número; si llega la MRZ como texto, la valida [16][19] |
| Cédula de extranjería | **Código bidimensional** al reverso + **MRZ** [8][9][16] | Igual que la cédula digital: el código bidimensional no se interpreta; la MRZ sí como texto [8][9][16] | Trata el código como evidencia y pide el número |
| Pasaporte (colombiano o extranjero) | **MRZ TD3** + chip **NFC** ICAO 9303 [12][14][15] | **No** se lee el chip desde el navegador web; la MRZ sí se puede validar si llega como texto [15][27][35][38][40] | Digita el número; documenta que el NFC requiere app nativa [11][12][14] |

Entre los **códigos bidimensionales con especificación pública conocida**, el PDF417 de
la cédula amarilla es el único que una página web podría leer y convertir en número y
nombres; el formato del código bidimensional de la cédula de extranjería no está
verificado públicamente [8][9], y la MRZ es texto legible aparte del código
bidimensional [16][19]. Verifik [20] documenta un endpoint del lado del servidor, no una
prueba de decodificación en navegador. El QR de la cédula digital es un dato cifrado con
información de seguridad y biometría que la Registraduría describe como «QR encriptado»
[2][3][6] y que la MOE describe como legible «solamente por dispositivos especiales»
[22]: se puede escanear como evidencia, no verificar.

## 1. Cédula de ciudadanía amarilla: PDF417

La Registraduría describe la cédula amarilla con hologramas (expedida desde mayo de 2000)
como un documento con «código de barras que contiene un algoritmo de seguridad, la
información biográfica del ciudadano y la información biométrica de la huella dactilar»
[1]. La fuente técnica abierta `Eitol/colombian-cedula-reader` identifica ese código como
**PDF417**, de 531 bytes en crudo (25 filas × 21 columnas de datos, nivel de corrección 5)
y publica los campos por posición [18]. **Advertencia:** esos valores y la tabla de
offsets son ingeniería inversa de una sola fuente técnica abierta, no una especificación
oficial de la Registraduría; la nomenclatura de municipio/departamento y los ejemplos
deben tomarse con cautela y validarse con documentos reales de distintas vigencias.

| Campo | Bytes | Ejemplo |
|---|---|---|
| Código AFIS | 2–10 | 30847811 |
| Tarjeta dactilar | 40–48 | 16434054 |
| Número de documento | 48–58 | 51907053 |
| Primer apellido | 58–80 | GONZALEZ |
| Segundo apellido | 81–104 | MARIN |
| Primer nombre | 104–127 | MARIA |
| Segundo nombre | 127–150 | GABRIELA |
| Género | 151–152 | F |
| Fecha de nacimiento | 152–160 | 1967-01-28 |
| Código de municipio / departamento | 160–165 | 15 / 001 |
| Tipo de sangre | 166–168 | O+ |

Valores de ejemplo y rangos según el repositorio abierto [18]. Los campos de texto van
rellenos con bytes `0x00` a la derecha y el número puede llevar ceros a la izquierda [18].
Verifik, proveedor de verificación, documenta un endpoint del lado del servidor para el
«código de barras PDF417 impreso en el reverso» con número, nombres, apellidos, género,
fecha de nacimiento y tipo de sangre [20]. La Registraduría no usa literalmente «PDF417»
en sus páginas oficiales consultadas: lo llama «código de barras» [1][5]. Como disenso no
verificado, un proveedor de lectores (RTscan, en el brief de investigación) afirma que
cierta información del PDF417 estaría cifrada y requeriría licencia de un SDK; no se pudo
confirmar y los parsers abiertos lo leen como texto plano [18][20].

**Lectura:** un lector láser 1D no lee PDF417; hace falta un lector 2D *imager* o la
cámara [18][23][24]. En modo teclado USB (HID) el lector escribe el contenido como
pulsaciones en el campo enfocado [50]; eso **no conserva el relleno de bytes `0x00`** que
necesitan los offsets absolutos, así que el modo HID no es adecuado para recuperar los
campos por posición (a lo sumo, se puede recuperar el número con un heuristico). Para
leer el PDF417 por cámara, la `BarcodeDetector` de Chrome incluye `pdf417` en su
especificación, pero la disponibilidad es parcial: Chrome Android 83+ (requiere Google
Play Services); en escritorio solo ChromeOS y macOS (parcial desde 88); Firefox no lo
implementa y Safari 17 solo con bandera [48][49]. Conviene consultar
`getSupportedFormats()` al arrancar y dejar un respaldo JS/WASM como `zxing-wasm`
(autoalojado si hace falta) [brief-web §3.4]. **Sin verificar:** ninguna fuente confirma
que `BarcodeDetector` o `zxing-wasm` entreguen el `rawValue` con todos los bytes de
control necesarios para los offsets de 531 bytes; hay que probarlo con capturas de
cédulas reales antes de confiar en el completado de nombres y apellidos desde cámara.

## 2. Cédula de ciudadanía digital: QR cifrado y MRZ

Desde diciembre de 2020 la Registraduría expide la **cédula digital** en dos versiones:
física en policarbonato y en la app del celular [1][5]. La versión física reemplaza el
código de barras por un **QR cifrado** «con datos biométricos y de seguridad» y agrega
una **zona de lectura mecánica (MRZ) con dígito verificador** [2][3][5][6][7][22]. La
Registraduría dice que la seguridad de la versión digital se certifica con firmas
electrónicas [3][6]; el análisis de la implementación (MOE) indica que el QR es legible
«solamente por dispositivos especiales» y que reemplaza al código de barras tradicional
[22]. La app 2.0 permite autenticar la firma digital en documentos públicos y privados
[4].

**Inferencia:** no hay evidencia de que el QR del policarbonato sea una firma verificable
por el navegador; las fuentes lo describen como un contenedor cifrado [2][3][6]. La firma
electrónica de la cédula digital se asocia a la versión digital/app y a procesos de
autenticación de la RNEC, no a una lectura QR genérica [3][4][6]. No se encontró especificación pública del algoritmo del QR ni API
pública de la RNEC para que terceros lo descifren (marcado como no verificado). La
MRZ del reverso se infiere TD1 (3 líneas × 30 caracteres), con el número de documento y
dígito verificador [16][19]; en la salida de ejemplo del parser abierto
(`Eitol/colombian_cedula_mrz_reader`), el NUIP de 10 dígitos (`1234567890`) se extrae de
los datos opcionales de la línea 2 y el campo de número de la línea 1 tiene 9 posiciones
[19]. Ese layout es del ejemplo del repositorio, no una especificación publicada por la
Registraduría. La MRZ se puede leer con OCR de cámara (Tesseract.js y librerías
web como `mrz-scanner-web` o `web-mrz-reader`) con preprocesamiento y validación de dígitos
[51][52][53].

## 3. Cédula de extranjería

Migración Colombia expide la cédula de extranjería como tarjeta ID-1 conforme a ICAO
Doc 9303 [8]. Las resoluciones consultadas describen en el reverso un «código de barras
bidimensional» y un «código OCR (zona de lectura mecánica)» [8][9]. La contraseña de
cédula de extranjería que se expide mientras se produce la tarjeta sí incluye un QR que
enlaza a la base de datos para validación [10]. **No se encontró una especificación
pública del cifrado o contenido del código bidimensional físico**, y ninguna fuente
oficial lo denomina «QR»; se marca como no verificado [8][9]. La MRZ se infiere TD1 por
ser tarjeta ID-1 [16]. El número es numérico en los sistemas que aplican la Resolución
2388 de 2016 tras la Resolución 3016 de 2017 [26], de longitud variable; fuentes
secundarias difieren: 6–7 dígitos según Verifik [21] y 4–8 según Davipay [25].

## 4. Pasaporte: MRZ TD3 y chip NFC

El pasaporte colombiano es electrónico desde el 31 de agosto de 2015 para los pasaportes
ordinario, ejecutivo, diplomático y oficial; los pasaportes de emergencia y exentos
siguen siendo documentos de lectura mecánica sin chip [12]. El número se imprime en la
página de datos [11]. La MRZ es **TD3** (2 líneas × 44 caracteres), con
número de pasaporte de 9 posiciones y dígitos de control [15]. El pasaporte electrónico
lleva un chip conforme a ICAO Doc 9303: el documento usa ISO/IEC 14443-4 (ISO-DEP) y
comandos ISO/IEC 7816-4 (APDU) [13], con **BAC** o **PACE** como control de acceso [14].

### ¿Se puede leer el chip NFC desde el navegador?

**No en un navegador web móvil estándar (2026).**

- **Web NFC** (Chrome para Android 89+, contexto seguro, página de nivel superior
  visible, permiso `nfc`) solo intercambia mensajes **NDEF**; la especificación excluye
  explícitamente ISO-DEP, NFC-A/B, NFC-F y HCE [27][28][29] (disponibilidad y contexto
  seguro: [30]). Un chip de pasaporte no es
  NDEF: requiere APDUs ISO 7816-4 sobre ISO-DEP [13][14]. Los issues abiertos
  `w3c-cg/web-nfc#452`, `#101` y `#238` piden acceso de bajo nivel sin implementarse
  [31][32][33]. La propuesta `NFCIsoDepReader` existe solo como prototipo en Chromium
  Android detrás de una bandera [34].
- **WebUSB** bloquea la clase de interfaz USB **0x0B (Smart Card)** [35][36], que es
  la de un lector CCID; un lector CCID estándar no se puede reclamar desde una página
  [37].
- **WebHID** solo habla con dispositivos HID [38]; un lector CCID no es HID [36]. Tampoco
  está disponible en Chrome Android [39].
- **Web Smart Card API** (WICG) solo se envió en ChromeOS (Chrome 143) para Isolated Web
  Apps y requiere la extensión Smart Card Connector [40][41][42].
- Hay SDK de escritorio que hacen BAC/PACE desde una página (Idopte SCWS con middleware
  local) o extensiones que exponen APDU como WebCard [43][44][45], pero exigen
  instalación de software nativo o extensión y no son una solución web móvil sin
  instalación. No se encontró una librería JavaScript abierta lista para leer un eMRTD en
  un navegador móvil [46][47]; esta conclusión es una inferencia de la búsqueda, no una
  prueba de imposibilidad.
- Leer la MRZ por cámara con OCR genérico sí es viable en la web [51][52], y sirve
  para obtener el número impreso; el chip sigue siendo cosa de una app nativa o de un
  lector de escritorio con middleware [13][14].

## 5. Privacidad y minimización

La Ley 1581 de 2012 considera los datos biométricos como datos sensibles y limita su
tratamiento [17]. Un QR de cédula digital contiene datos de seguridad y biometría
[2][3][6]; una app de portería no debería guardar el contenido crudo del QR. Guardar un
hash HMAC con la clave del servidor conserva una evidencia de que el código se escaneó
sin almacenar biometría y sin poder invertir el contenido sin la clave (decisión de
diseño de #204). El HMAC es determinista: dos lecturas del mismo QR producen la misma
firma, y dos instalaciones que compartan el mismo `VIE_SECRET` también; no se promete
resistencia a correlación entre instalaciones ni entre lecturas. Los números de documento
y los nombres son necesarios para cotejar la entrega; se guardan solo en los registros que
ya los guardaban (visitas y entrega de paquetes de no registrados).

## 6. Decisiones de producto para #204

1. **Tres tipos de documento** en todos los campos de identificación: cédula de
   ciudadanía (predeterminado), cédula de extranjería y pasaporte.
2. **Método recomendado por defecto para cédulas: recibir por el código del documento**.
   El PDF417 de la cédula amarilla llena número y nombres y se coteja con la etiqueta o
   el formulario [18][20]. El código bidimensional (QR en la cédula digital; código
   bidimensional en la cédula de extranjería) se guarda como firma (HMAC) y luego se
   escribe el número.
3. **Pasaporte:** el número se digita. La interfaz dice explícitamente que el chip NFC
   no se puede leer desde el navegador [27][35][38][40]. Si en el futuro hay una app
   nativa o la propuesta/API `NFCIsoDepReader` se estandariza [34], el componente ya
   distingue el tipo y la evidencia.
4. **Alternativa manual** («Digitar número») siempre disponible; un número digitado sin
   firma queda como método `manual`.
5. **El tipo de documento y el método** se guardan como evidencia en visitas y paquetes.
6. **Límites éticos y técnicos:** no se descifra el QR ni se consulta a Registraduría o
   Migración; no se promete verificación de autenticidad, solo cotejo de nombres y
   evidencia del código escaneado.

## 7. Preguntas abiertas

- ¿Registraduría o Migración ofrecen verificación del QR cifrado a entidades privadas
  (porterías) mediante convenio? No se encontró API pública en las fuentes revisadas
  (no verificado).
- ¿La MRZ de la cédula digital se puede leer con OCR fiable en cámara de celular en las
  condiciones de portería? Requiere prueba con documentos reales y modelo OCR-B [51][52].
- ¿Qué formato exacto tiene el código bidimensional de la cédula de extranjería vigente?
  Las resoluciones oficiales no lo detallan [8][9].
- ¿La autenticación del chip del pasaporte será accesible desde la web por la propuesta
  `NFCIsoDepReader`? Al 2026-12-19 es un prototipo detrás de bandera [34].

## Fuentes

1. Registraduría Nacional del Estado Civil — Cédula de ciudadanía. https://www.registraduria.gov.co/-Cedula-de-Ciudadania-.html
2. Registraduría Nacional del Estado Civil — Seguridad. https://registraduria.gov.co/Seguridad-7486.html
3. Registraduría Nacional del Estado Civil — Conoce algunos elementos de seguridad de la cédula digital. https://wapp.registraduria.gov.co/identificacion/cedula-digital/seguridad.html
4. Registraduría Nacional del Estado Civil — Cédula digital 2.0: nueva actualización contiene la autenticación de la firma de los colombianos (2023-11-25). https://registraduria.gov.co/Cedula-digital-2-0-nueva-actualizacion-contiene-la-autenticacion-de-la-firma-de.html
5. Registraduría Nacional del Estado Civil — Circular Única de Registro Civil e Identificación, versión 8 (2023-03-23). https://cancilleria.gov.co/sites/default/files/Normograma/docs/pdf/circular_registraduria_0001_2023.pdf
6. Registraduría Nacional del Estado Civil — Folleto Cédula Digital v1. https://lafloridanarino.micolombiadigital.gov.co/sites/lafloridanarino/content/files/000235/11705_folleto-cedula-digital-v1.pdf
7. Registraduría Nacional del Estado Civil — Circular Externa 011 de 2021 (presentación de la cédula digital), copia en dominio universitario. https://administrativos.ut.edu.co/images/VICEADMINISTRATIVA/Circulares_VA/Circular_Externa_RNEC_011-2021_PRESENTACION_CEDULA_DIGITAL.PDF
8. Unidad Administrativa Especial Migración Colombia — Resolución 1395 de 2025 (Cancillería, normograma). https://cancilleria.gov.co/normograma/compilacion/docs/resolucion_uaemc_1395_2025.htm
9. Unidad Administrativa Especial Migración Colombia — Resolución 2570 de 2019 (Cancillería, normograma). https://cancilleria.gov.co/normograma/compilacion/docs/resolucion_uaemc_2570_2019.htm
10. Unidad Administrativa Especial Migración Colombia — Resolución 4222 de 2024 (Cancillería, normograma). https://cancilleria.gov.co/normograma/compilacion/docs/resolucion_uaemc_4222_2024.htm
11. Cancillería — ¿Cuál es el número de mi pasaporte? https://cancilleria.gov.co/node/7348
12. Cancillería — Colombia ya comenzó a expedir los pasaportes electrónicos. https://cancilleria.gov.co/sala-de-prensa/noticias/colombia-ya-comenzo-expedir-los-pasaportes-electronicos
13. OACI — Doc 9303, Parte 10: Logical Data Structure (LDS), 8.ª ed., 2021. https://www.icao.int/sites/default/files/publications/DocSeries/9303_p10_cons_en.pdf
14. OACI — Doc 9303, Parte 11: Security Mechanisms for MRTDs, 8.ª ed., 2021. https://www.icao.int/sites/default/files/publications/DocSeries/9303_p11_cons_en.pdf
15. OACI — Doc 9303, Parte 4: Specifications for Machine Readable Passports (MRPs) and other TD3 Size MRTDs, 8.ª ed., 2021. https://www.icao.int/sites/default/files/publications/DocSeries/9303_p4_cons_en.pdf
16. OACI — Doc 9303, Parte 5: Specifications for TD1 Size Machine Readable Official Travel Documents (MROTDs), 8.ª ed., 2021. https://www.icao.int/sites/default/files/publications/DocSeries/9303_p5_cons_en.pdf
17. Congreso de la República — Ley Estatutaria 1581 de 2012 (texto completo en PDF, JEP). https://www.jep.gov.co/Normograma/NORMOGRAMA%20DE%20PROCESOS/Leyes/25.%20LEY%20ESTATUTARIA%201581%20DE%202012.pdf
18. Eitol — colombian-cedula-reader (GitHub). https://github.com/Eitol/colombian-cedula-reader
19. Eitol — colombian_cedula_mrz_reader (GitHub). https://github.com/Eitol/colombian_cedula_mrz_reader
20. Verifik — Colombia, Código de barras de cédula (PDF417). https://docs.verifik.co/verifik-es/validacion-identidad/colombia/cedula-codigo-barras/
21. Verifik — Colombia, Guía de documentos de identidad. https://docs.verifik.co/verifik-es/validacion-identidad/colombia/guia-documentos-identidad-colombia/
22. Misión de Observación Electoral (MOE) — La implementación de la cédula digital en Colombia (2023). https://moe.org.co/wp-content/uploads/2023/05/09052023_La-implementacioI_n-de-la-ceI_dula-digital-en-Colombia.pdf
23. BarcodeFAQ — PDF417 2D Barcode Information & Tutorial. https://www.barcodefaq.com/2d/pdf417/
24. BarcodeFactory — What is the difference between 1D and 2D scanners. https://www.barcodefactory.com/solutions/barcode-scanners/1d-vs-2d-scanners
25. Davipay — Tablas de datos. https://docs.davipay.com/docs/checkout-tablas-de-datos
26. Ministerio de Salud y Protección Social — Resolución 2388 de 2016 (texto compilado en Colpensiones). https://normativa.colpensiones.gov.co/colpens/docs/resolucion_minsaludps_2388_2016.htm
27. W3C Community Group — Web NFC. https://w3c.github.io/web-nfc/
28. MDN — Web NFC API. https://developer.mozilla.org/en-US/docs/Web/API/Web_NFC_API
29. Chrome for Developers — Interact with NFC devices on Chrome for Android. https://developer.chrome.com/docs/capabilities/nfc
30. MDN browser-compat-data — api/NDEFReader.json. https://raw.githubusercontent.com/mdn/browser-compat-data/main/api/NDEFReader.json
31. w3c-cg/web-nfc — Issue #452, "Can I use Web-NFC to issue 'commands' to NFC tags?". https://github.com/w3c-cg/web-nfc/issues/452
32. w3c-cg/web-nfc — Issue #101, "Support ISODep". https://github.com/w3c-cg/web-nfc/issues/101
33. w3c-cg/web-nfc — Issue #238, "Allow lower level I/O". https://github.com/w3c-cg/web-nfc/issues/238
34. Johan Sellström — web-nfc-iso-dep (NFCIsoDepReader proposal). https://github.com/johan-sellstrom/web-nfc-iso-dep
35. WHATWG — WebUSB API, Protected interface classes. https://usb.spec.whatwg.org/#has-a-protected-interface-class
36. USB-IF — Smart Card CCID Specification, Rev. 1.10. https://usb.org/sites/default/files/DWG_Smart-Card_CCID_Rev110.pdf
37. jbirkholz/webusbAuth — WebUSB CCID IFD handler POC. https://github.com/jbirkholz/webusbAuth
38. MDN — WebHID API. https://developer.mozilla.org/en-US/docs/Web/API/WebHID_API
39. MDN browser-compat-data — api/HID.json. https://raw.githubusercontent.com/mdn/browser-compat-data/main/api/HID.json
40. WICG — Web Smart Card API (Unofficial Proposal Draft, 2026-11-18). https://wicg.github.io/web-smart-card/
41. WICG/web-smart-card — HOWTO.md. https://github.com/WICG/web-smart-card/blob/main/HOWTO.md
42. GoogleChromeLabs/web-smartcard-demo — README. https://github.com/GoogleChromeLabs/web-smartcard-demo
43. Idopte — SCWS API, Architecture. https://idopte.fr/scwsapi/javascript/1_intro/architecture.html
44. Idopte — ICAO SCWS JavaScript API, Supported security mechanisms. https://idopte.com/icao_doc/1_intro/supported_mechanisms.html
45. cardid/webcard — Smart Card Browser Extension. https://github.com/cardid/webcard
46. li0ard/tsemrtd — README. https://github.com/li0ard/tsemrtd
47. wellknown.id docs — @wellknown-id/emrtd. https://docs.wellknown.id/api/emrtd
48. MDN — Barcode Detection API. https://developer.mozilla.org/en-US/docs/Web/API/Barcode_Detection_API
49. MDN browser-compat-data — api/BarcodeDetector.json. https://raw.githubusercontent.com/mdn/browser-compat-data/main/api/BarcodeDetector.json
50. Zebra Technologies — DS2208 Digital Scanner Product Reference Guide (PDF). https://www.zebra.com/content/dam/support-dam/en/documentation/unrestricted/guide/product/ds2208-prg-en.pdf
51. jsebastian696/mrz-scanner-web — README. https://github.com/jsebastian696/mrz-scanner-web
52. eringen/web-mrz-reader — README. https://github.com/eringen/web-mrz-reader
53. eringen/web-mrz-reader — mrz.md. https://github.com/eringen/web-mrz-reader/blob/main/mrz.md

## Removed Unsupported Claims

- **«OIDC/convenios»**: no aparece en los archivos de investigación. Se eliminó la mención a integraciones OIDC/convenios y se dejó la afirmación respaldada de que la firma electrónica se asocia a la app y a procesos de autenticación de la RNEC.
- **Cita de la MOE «solamente por dispositivos autorizados»**: la fuente y los archivos de investigación dicen «dispositivos especiales». Se corrigió la cita textual.
- **«típicamente de 6 a 8 dígitos» para la cédula de extranjería**: no coincide con las fuentes secundarias citadas (Verifik: 6–7; Davipay: 4–8). Se reemplazó por las cifras exactas de cada fuente.
- **«NUL colapsados»**: las fuentes describen truncamiento/omisión de bytes nulos o caracteres de control, no «colapsado». Se corrigió a «truncados».
- **«Android IsoDep / iOS CoreNFC»**: detalle no citado en el borrador; se dejó la conclusión respaldada de que el chip requiere app nativa o lector de escritorio con middleware.
- **«NUIP de 10 dígitos viaja en los datos opcionales de la línea 2»** como regla general: se reformuló como lo que muestra el ejemplo del repositorio abierto, no como especificación oficial.

## Notas de verificación

La verificación de URLs se hizo el 2026-12-19 con `curl` y, para páginas que bloquean
clientes automatizados, con `fetch_content`. Las páginas de Registraduría `[1]`–`[4]`
respondieron 403 a clientes automatizados y se leyeron por extractos indexados y espejos
oficiales; la Circular Externa 011 de 2021 `[7]` falló en su dominio universitario y se
mantuvo como referencia secundaria. Detalle completo en las notas heredadas de abajo.

## Verification notes (heredadas)

Fecha de verificación de URLs: 2026-12-19. Se comprobó cada URL de la lista final con `curl` y, para las que bloquean clientes automatizados, con `fetch_content`.

**URLs que respondieron 403 a clientes automatizados (no se consideran muertas):**
- https://www.registraduria.gov.co/-Cedula-de-Ciudadania-.html (403)
- https://registraduria.gov.co/Seguridad-7486.html (403)
- https://wapp.registraduria.gov.co/identificacion/cedula-digital/seguridad.html (403)
- https://registraduria.gov.co/Cedula-digital-2-0-nueva-actualizacion-contiene-la-autenticacion-de-la-firma-de.html (403)
- https://www.registraduria.gov.co/Ahora-la-cedula-es-de-10-digitos.html (403; no quedó citada en la lista final)
- https://wapp.registraduria.gov.co/identificacion/cedula-digital/conoce-mas.html (403; no quedó citada en la lista final)
- https://www.registraduria.gov.co/-Cedula-de-ciudadania-digital-1337-.html (403; no quedó citada en la lista final)

Los archivos de investigación documentan que estas páginas de la Registraduría se leyeron mediante extractos indexados y espejos oficiales (folleto en `micolombiadigital.gov.co`, circular en `cancilleria.gov.co`). Los enlaces se mantienen.

**URLs corregidas o con comportamiento transitorio:**
- **Resolución 4222 de 2024**: la URL del borrador con `www.cancilleria.gov.co` devolvió 403; se cambió a la URL sin `www` (https://cancilleria.gov.co/normograma/compilacion/docs/resolucion_uaemc_4222_2024.htm), que devolvió 200 y contiene el texto del QR de la contraseña.
- **ICAO Doc 9303 (Partes 4, 5, 10 y 11)**: `curl` recibió 403, pero `fetch_content` descargó los PDF y su contenido se verificó. Enlaces vivos.
- **BarcodeFAQ — PDF417**: `curl` recibió 520 en una comprobación; `fetch_content` recuperó el contenido correctamente (200). Enlace vivo.
- **WICG/web-smart-card HOWTO.md**: un primer `curl` recibió 429 (rate limit de GitHub); un reintento devolvió 200. Enlace vivo.

**Resultado:** no se detectaron enlaces 404 ni redirecciones a contenido no relacionado entre las fuentes citadas. Todos los números `[1]`–`[53]` del cuerpo aparecen en la sección Fuentes y todas las entradas de Fuentes se citan al menos una vez en el cuerpo.
