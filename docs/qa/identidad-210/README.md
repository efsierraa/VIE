# QA UX/UI — Evidencia por código o foto de soporte (issue #210)

Revisión de la captura de foto del documento en los campos de identificación, la
evidencia obligatoria en portería y el acceso restringido a la foto de soporte.

- **Rama:** `efsierraa/feat-foto-evidencia-210`, apilada sobre la PR #209
  (`efsierraa/feat-verificacion-evidencia-documento`, commit base `e096917`).
- **App «después»:** `http://127.0.0.1:8151` con `VIE_ENFORCE_ADMIN_2FA=0`,
  `VIE_RATE_LIMIT=0`, `VIE_DEV=1`, base `ignored/qa-identidad-210/vie_despues.db`.
- **App «antes»:** `http://127.0.0.1:8152` desde un worktree en `e096917` con una copia
  de la base (`vie_antes.db`).
- **Navegador:** Chrome headless vía CDP; perfiles en `ignored/qa-identidad-210/`;
  390×844 táctil y 1100×900 escritorio.
- **Guion:** `ignored/qa-identidad-210/qa.py`; resultados en `resultados.json`.
- **Datos de prueba:** imagen JPEG sintética de pasaporte ficticio
  (`ignored/qa-identidad-210/documento.jpg`); no es un documento real.

## Antes y después

| Pantalla | Antes | Después |
|---|---|---|
| `/guarda` · entrada manual | `antes-guarda-manual-390.png`, `antes-guarda-manual-1100.png` | `despues-guarda-manual-390.png`, `despues-guarda-manual-1100.png` |
| `/guarda` · foto de soporte | — | `despues-guarda-foto-preview-390.png`, `despues-guarda-foto-preview-1100.png` |
| `/guarda` · pasaporte | — | `despues-guarda-pasaporte-390.png`, `despues-guarda-pasaporte-1100.png` |
| `/guarda/paquetes` · reclamo con foto | — | `despues-guarda-paquete-foto-390.png`, `despues-guarda-paquete-foto-1100.png` |
| `/admin/historial` · enlace a foto | — | `despues-admin-foto-390.png`, `despues-admin-foto-1100.png` |
| `/residente` · nueva visita con foto opcional | `antes-residente-form-390.png`, `antes-residente-form-1100.png` | `despues-residente-foto-390.png`, `despues-residente-foto-1100.png` |

Cambios visibles principales:

- El bloque **Identificación** añade **Tomar foto del documento** (o **Tomar foto del
  pasaporte**), con vista previa, botón **Quitar foto** y estado accesible. La foto se
  guarda cifrada 12 meses y solo la ven guarda y administración.
- En la entrada manual de invitado no registrado la evidencia es obligatoria: si no hay
  código legible se exige foto; con código PDF417/QR/MRZ la foto es opcional. El número
  digitado solo ya no permite enviar el formulario.
- Con **Pasaporte** se oculta el botón de escanear código y se muestra la foto como
  soporte; el número se escribe y se valida con la foto.
- En `/guarda/paquetes` el reclamo de no registrado exige código o foto; la tarjeta
  enfoca el campo de documento para que el lector 2D entregue la lectura al componente,
  y la confirmación distingue el caso «foto de soporte».
- Las tablas de guarda y administración muestran **Documento con foto** y el enlace
  **Ver foto del documento**; la página del residente no incluye ese enlace ni puede
  abrir el endpoint (403).

## Auditoría UI/UX y hallazgos aplicados

El auditor independiente revisó los cuatro roles y los flujos de identificación. Se
aplicaron en esta PR los hallazgos compatibles con las decisiones del mantenedor:

| Hallazgo del auditor | Cambio aplicado |
|---|---|
| La evidencia era opcional en los formularios y el servidor aceptaba visitas sin documento | La entrada manual y el reclamo de no registrado exigen código o foto; en el resto, si se aporta documento se exige evidencia; el servidor valida con un único helper. |
| No existía captura de foto y el patrón de foto de paquete no servía (data URI, 30 días, visible al residente) | Foto capturada dentro del componente compartido, validada/re-codificada sin EXIF por el servidor, cifrada en `document_evidence_photos`, retención de 12 meses, endpoint autenticado `no-store` solo guarda/admin y enlace diferido. |
| El reclamo de no registrado admitía `manual` sin firma ni foto | El endpoint y la interfaz exigen código o foto; el mensaje de WhatsApp dice «cédula o documento». |
| Al escanear, el número escrito se sobrescribía sin comparar | La interfaz avisa si el número escrito no coincidía con el código y deja explícito que usó el número del código. |
| Pasaporte sin ruta de captura | Botón de foto para pasaporte; en cotejo, la MRZ abre el panel de pegado por defecto cuando el método guardado es `mrz`. |
| La evidencia de visitas no se veía en las listas | Chip de método y enlace a la foto en las tablas de `/guarda` y `/admin/historial`; no se incrusta la imagen en el HTML. |
| Firma expuesta en `data-idfirma` y edición destructiva de evidencia | Se retiró `data-idfirma`; la edición conserva la foto/evidencia si el documento no cambia y exige captura nueva si cambia. |
| Doble contenedor de entrega y lector 2D sin foco en documento | El contenedor hermano se limpia antes de mostrar una tarjeta; al mostrar un paquete de no registrado se enfoca el campo de documento, de modo que el lector USB/2D llega al componente. |
| Privacidad y retención mezcladas con la foto de paquete | Tabla separada, cifrado Fernet con clave derivada de `VIE_SECRET`, vencimiento a 12 meses, barrido propio al arrancar y en la retención manual, y purga con el registro dueño. |
| Errores sin asociación accesible y fotos con botones pequeños | `aria-invalid` y `aria-describedby` con estado/cotejo/ayuda de foto, botones de 44 px, etiquetas en buscadores y estados de error visibles en el componente. |

## Resultados (`resultados.json`)

- **Antes:** sin botón de foto (`botonFoto: false`) y con rótulo «(opcional)» en la
  entrada manual; 0 desbordamiento a 390 px.
- **Después:**
  - Botón **Tomar foto del documento**, sin rótulo «(opcional)», altura 44 px; 0
    desbordamiento a 390 px.
  - Envío con solo número sin foto: estado «Falta evidencia: escanea el código del
    documento o toma una foto de soporte.» y sin registro.
  - Foto sintética: vista previa JPEG visible, entrada oculta con 23 503 caracteres,
    `Identificacion.evidenciaPresente` verdadero, estado «Foto de soporte lista…».
  - Pasaporte: botón de escaneo oculto, botón **Tomar foto del pasaporte**; envío
    correcto; la fila en `/guarda` muestra `Documento con foto` y enlace
    `/api/visits/…/documento-foto`; la imagen no está incrustada.
  - Paquete de no registrado: búsqueda por nombre, foco en el campo de documento
    (`foco_documento_tercero: true`), foto, confirmación con «foto de soporte» y
    entrega; en la tabla aparece el enlace a la foto.
  - Acceso a la foto: guarda 200; residente 403 en visita y paquete; la página del
    residente no contiene enlaces `/documento-foto`.
  - Administración: enlaces a fotos de visita y paquete, chip «Documento con foto»,
    0 desbordamiento a 390 px.
  - Errores de consola inesperados: 0. Solo se registraron los 403 intencionales de
    privacidad y el aviso de `navigator.vibrate` de Chrome headless.
- **Pruebas automatizadas:** `tests/test_documentos_identidad.py` (73 pruebas: método
  `foto`, cifrado, HMAC, endpoint protegido, pasaporte, retención de 12 meses, foto
  inválida, conservación al editar, código con foto opcional) y suite completa local
  en el cuerpo de la PR.

## Límites conocidos

- La foto de soporte es evidencia para revisión humana: no hay reconocimiento
  biométrico, no se descifra ningún QR y no se valida con Registraduría o Migración.
- El QA usó una imagen JPEG sintética; no se probó con un pasaporte o documento físico
  real ni con cámara de teléfono física.
- Cambiar `VIE_SECRET` impide descifrar fotos existentes (se conservan hasta su
  vencimiento o purga).
- En la nueva visita del residente la identificación sigue siendo opcional si no se
  aporta ningún dato; si se escribe número o se adjunta foto, se exige código o foto
  válidos. En portería, el registro manual de invitado y el reclamo de no registrado
  siempre exigen evidencia.
- Piscina no tiene campos de identificación y no se incluyó en esta entrega.
