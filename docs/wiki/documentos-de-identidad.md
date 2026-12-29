**Idioma / Language:** Español | [English](documentos-de-identidad-en) | [Português](documentos-de-identidad-pt) | [Français](documentos-de-identidad-fr)

# Documentos de identidad

**Ejemplos de la app:** cada funcionalidad descrita incluye capturas reales de la app en este idioma; el asistente de soporte puede devolverlas en sus respuestas.

Los campos que piden identificación —ingreso manual y edición de visitas en `/guarda`, nueva visita en `/residente`, edición en `/admin/historial` y reclamo de un paquete de no registrado en `/guarda/paquetes`— aceptan los tipos de documento del país del conjunto. La lista inicial habilita Colombia (`CO`), México (`MX`), Estados Unidos (`US`), Canadá (`CA`) y Brasil (`BR`).

| Tipo | Código | Número | Cómo se recibe |
|---|---|---|---|
| Cédula de ciudadanía (predeterminada) | `CC` | 3 a 10 dígitos. | Por el **PDF417** de la cédula amarilla o por el **QR** de la cédula digital; si no hay código legible, foto de soporte. |
| Cédula de extranjería | `CE` | 3 a 15 letras o dígitos. | Por el **QR** de la cédula de extranjería (se guarda como evidencia) y luego se escribe el número; si no hay código, foto de soporte. |
| Pasaporte | `PAS` | 4 a 20 letras o dígitos. | El número se digita y se toma una **foto de soporte** de la página de datos. El chip NFC no se lee desde un navegador web. |

México (`MX`) usa estos tipos, todos con número manual y foto de soporte (sin lector de código en la interfaz):

| Tipo | Código | Número | Cómo se recibe |
|---|---|---|---|
| Credencial para votar (predeterminada) | `INE` | 10 a 20 letras o dígitos. | Número manual y foto de la credencial. |
| CURP | `CURP` | 18 caracteres con el formato oficial. | Número manual y foto del documento. |
| Pasaporte | `PAS` | 4 a 20 letras o dígitos. | Número manual y foto de la página de datos. |

Estados Unidos (`US`) usa estos tipos, también con número manual y foto de soporte:

| Tipo | Código | Número | Cómo se recibe |
|---|---|---|---|
| Licencia de conducir (predeterminada) | `DL` | 4 a 20 letras o dígitos. | Número manual y foto de la licencia o ID. |
| Identificación estatal | `ID` | 4 a 20 letras o dígitos. | Número manual y foto de la identificación. |
| Pasaporte | `PAS` | 4 a 20 letras o dígitos. | Número manual y foto de la página de datos. |

Brasil (`BR`) usa estos tipos, también con número manual y foto de soporte:

| Tipo | Código | Número | Cómo se recibe |
|---|---|---|---|
| CPF (predeterminado) | `CPF` | 11 dígitos. | Número manual y foto del documento. |
| Registro Geral | `RG` | 5 a 14 letras o dígitos (se guarda en mayúsculas). | Número manual y foto del documento. |
| Carteira Nacional de Habilitação | `CNH` | 11 dígitos. | Número manual y foto de la CNH. |
| Pasaporte | `PAS` | 4 a 20 letras o dígitos. | Número manual y foto de la página de datos. |

Canadá (`CA`) usa estos tipos, también con número manual y foto de soporte:

| Tipo | Código | Número | Cómo se recibe |
|---|---|---|---|
| Licencia de conducir (predeterminada) | `DL` | 4 a 20 letras o dígitos. | Número manual y foto de la licencia. |
| Identificación provincial | `PID` | 4 a 20 letras o dígitos (se guarda en mayúsculas; omite guiones y espacios). | Número manual y foto de la identificación provincial. |
| Pasaporte | `PAS` | 4 a 20 letras o dígitos. | Número manual y foto de la página de datos. |

Los formatos provinciales varían; en Canadá no se recogen el número de seguro social (SIN) ni las tarjetas de salud provinciales.

Si no se envía tipo, la API toma el tipo por defecto del país (`CC` en Colombia, `INE` en México, `DL` en Estados Unidos, `DL` en Canadá, `CPF` en Brasil); los registros históricos conservan su tipo y etiqueta. El país decide qué tipos se ofrecen para registros nuevos, las reglas de celular y WhatsApp, la zona horaria y los textos; los registros ya guardados conservan su tipo y su etiqueta aunque el país cambie. En México, Estados Unidos, Canadá y Brasil los tipos actuales son manuales con foto de soporte: la interfaz no muestra escaneo para ellos. Detalle en [`docs/paises.md`](https://github.com/mapacho314/VIE/blob/main/docs/paises.md).

![Campo de identificación con tipo de documento, número y opciones para recibir el documento por código, foto o número manual.](documento-campo-es.webp)

*Ejemplo de la app: Campo de identificación con tipo de documento, número y opciones para recibir el documento por código, foto o número manual.*

## Flujo de recepción

```mermaid
flowchart TD
  A[Campo de identificación] --> B{Tipo de documento}
  B -->|Cédula de ciudadanía o de extranjería| C[Escanear código con cámara o lector 2D]
  B -->|Pasaporte| D[Digitar número y tomar foto de soporte]
  C --> E{¿Qué código es?}
  E -->|PDF417 de cédula amarilla| F[Lee número, nombres y apellidos; coteja con etiqueta o formulario y completa nombres vacíos]
  E -->|QR de cédula digital o de extranjería| G[Guarda firma HMAC del código; pide escribir el número]
  E -->|Zona MRZ como texto| H[Valida dígitos de control y extrae número y nombres]
  E -->|Sin código legible| I[Tomar foto de soporte obligatoria]
  F --> J[Guardar]
  G --> J
  H --> J
  D --> J
  I --> J
```

![Campo de identificación con tipo de documento, número y opciones para recibir el documento por código, foto o número manual.](documento-campo-es.webp)

*Ejemplo de la app: Campo de identificación con tipo de documento, número y opciones para recibir el documento por código, foto o número manual.*

![Campo de identificación con Pasaporte seleccionado: pide número manual y foto de la página de datos.](documento-pasaporte-es.webp)

*Ejemplo de la app: Campo de identificación con Pasaporte seleccionado: pide número manual y foto de la página de datos.*

![Diálogo Configuración de cámara para elegir cámara, estabilización por ráfaga y restauración con IA.](configuracion-camara-es.webp)

*Ejemplo de la app: Diálogo Configuración de cámara para elegir cámara, estabilización por ráfaga y restauración con IA.*

## Qué hace VIE con cada tipo de código

- **PDF417 de la cédula amarilla:** la cámara o un lector 2D extrae número, nombres, apellidos y fecha de nacimiento. Si los campos de nombres están vacíos, los completa; si ya tienen nombres, los coteja y muestra «coinciden» o «NO coinciden». La lectura de un PDF417 real por cámara está pendiente de validar con documentos físicos. La **Estabilización por ráfaga** de **Configuración de cámara** también se aplica a esta cámara antes de leer PDF417, QR y códigos de barras.
- **QR de la cédula digital y de la cédula de extranjería:** VIE **no descifra** el QR ni lo valida contra la Registraduría o Migración Colombia. El servidor calcula un **HMAC-SHA-256** del contenido, lo guarda como firma o evidencia y no guarda el contenido crudo. Luego se escribe el número que aparece en el documento.
- **MRZ:** cuando llega como texto, VIE valida los dígitos de control y extrae número y nombres; la interfaz no hace OCR de la MRZ.
- **Pasaporte:** el chip NFC (ICAO 9303) no se puede leer desde un navegador web; por eso se digita el número y se toma una foto de la página de datos.

![Campo de identificación con tipo de documento, número y opciones para recibir el documento por código, foto o número manual.](documento-campo-es.webp)

*Ejemplo de la app: Campo de identificación con tipo de documento, número y opciones para recibir el documento por código, foto o número manual.*

![Campo de identificación con Pasaporte seleccionado: pide número manual y foto de la página de datos.](documento-pasaporte-es.webp)

*Ejemplo de la app: Campo de identificación con Pasaporte seleccionado: pide número manual y foto de la página de datos.*

## Foto de soporte

- Se elige con la cámara del escritorio en un diálogo con vista previa (`Capturar foto` entrega un JPEG del cuadro), con la cámara nativa del teléfono en móvil (`capture="environment"`) o con un archivo JPEG, PNG o WebP. En escritorio el diálogo pide la cámara elegida en **Configuración de cámara** (el diálogo está en `/guarda`, `/guarda/paquetes`, `/admin/historial` por el menú flotante y `/developer`; en `/soporte` es un botón en línea junto a los controles de foto, y esta pantalla no tiene menú flotante ni asistente; `/admin/soporte` no tiene configuración de cámara; la preferencia se comparte en este navegador) y, si no está disponible, usa la automática con aviso y conserva la preferencia; en móvil el selector nativo no admite `deviceId`. Se comprime en el navegador y el servidor la valida con Pillow, la re-codifica a JPEG y elimina EXIF/GPS.
- Es **obligatoria** cuando el documento no tiene código legible; es opcional cuando ya se escaneó un PDF417, QR o MRZ.
- Se guarda cifrada en la tabla aparte `document_evidence_photos` durante 12 meses y la ven solo guarda y administración; el residente no la ve.

![Campo de identificación con Pasaporte seleccionado: pide número manual y foto de la página de datos.](documento-pasaporte-es.webp)

*Ejemplo de la app: Campo de identificación con Pasaporte seleccionado: pide número manual y foto de la página de datos.*

![Formulario de ingreso manual en portería con datos del visitante, contacto, rol, destino e identificación.](guarda-ingreso-manual-es.webp)

*Ejemplo de la app: Formulario de ingreso manual en portería con datos del visitante, contacto, rol, destino e identificación.*

## Cuándo el número digitado no basta

- En la **portería** (ingreso manual) y en el **reclamo de paquete de no registrado**, el número digitado a mano no es evidencia suficiente: se exige un código legible o la foto de soporte. “Recibir con código” es la opción recomendada y predeterminada.
- En la **nueva visita del residente**, el número es opcional y se guarda como referencia manual (`id_metodo=manual`) sin pedir código ni foto, porque el residente normalmente no tiene el documento físico del visitante.
- Un documento digitado a mano no tiene firma y no se puede cotejar.

![Campo de identificación con tipo de documento, número y opciones para recibir el documento por código, foto o número manual.](documento-campo-es.webp)

*Ejemplo de la app: Campo de identificación con tipo de documento, número y opciones para recibir el documento por código, foto o número manual.*

![Campo de identificación con Pasaporte seleccionado: pide número manual y foto de la página de datos.](documento-pasaporte-es.webp)

*Ejemplo de la app: Campo de identificación con Pasaporte seleccionado: pide número manual y foto de la página de datos.*

## Cotejo posterior y disputas

En una disputa, portería o administración pueden **cotejar de nuevo** el documento de quien reclamó un paquete con la evidencia guardada:

- Se puede recibir el documento por cámara, lector USB 2D o texto pegado; el servidor analiza el contenido, compara la firma y registra cada intento en el historial append-only `package_document_checks` con quién, cuándo, formato y si coincidió.
- Como el QR no trae el número en claro, el cotejo pide escribir el número del documento y el servidor lo compara con el registrado antes de declarar coincidencia.
- La foto de soporte no tiene cotejo automático por código: la revisa una persona de guarda o administración.
- El residente ve el resultado de la disputa sin el número ni la firma y no puede abrir la foto.
- El cotejo no valida la identidad ni consulta a la Registraduría o Migración Colombia; solo compara la evidencia con la guardada.

Detalle técnico: [`docs/documentos-identidad.md`](https://github.com/mapacho314/VIE/blob/main/docs/documentos-identidad.md).

![Lista de disputas abiertas en portería con la evidencia del paquete y la acción para resolver.](guarda-disputas-es.webp)

*Ejemplo de la app: Lista de disputas abiertas en portería con la evidencia del paquete y la acción para resolver.*

![Detalle de una disputa con datos de entrega, evidencia del documento, foto, historial y confirmación de portería.](admin-disputa-caso-es.webp)

*Ejemplo de la app: Detalle de una disputa con datos de entrega, evidencia del documento, foto, historial y confirmación de portería.*
