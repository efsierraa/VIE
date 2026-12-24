# Entrega de paquetes verificada por QR

[Español](entrega-qr.md) | [English](entrega-qr-en.md) | [Português](entrega-qr-pt.md) | [Français](entrega-qr-fr.md)

## La idea

El QR de reclamo de un paquete de **residente registrado** lleva el **uuid firmado con
HMAC** (`sign_package` en `app/security.py`): solo el servidor puede generarlo y nadie
puede alterarlo. Si la entrega se marca tras escanear ese reclamo firmado en portería,
queda la evidencia de que **el residente presentó su reclamo**. Ante una disputa "no lo
recibí", esa evidencia **exonera al celador**: la responsabilidad de custodiar y
presentar su QR es del residente.

El QR de un paquete **registrado manualmente** también lleva el uuid firmado y se puede
escanear, pero solo valida el paquete: la entrega se registra como `busqueda`, el documento
de identidad sigue siendo obligatorio y **no exonera** al celador.

El QR no prueba quién sostenía el teléfono; prueba que el reclamo firmado se usó en
portería — la misma lógica del pase de visita de un solo uso.

## Método de entrega registrado (`packages.metodo_entrega`)

| Método | Cuándo | Evidencia |
|---|---|---|
| `qr` | Se escaneó el reclamo firmado de un residente registrado | Verificación criptográfica server-side: `decode_package_token(token)` coincide con el uuid y la emisión cae dentro de la vida del paquete; exonera |
| `codigo` | Se digitó el código corto o se localizó el paquete por número de guía (residente) | El código/guía se ve en la tabla de pendientes: no prueba que el residente estuviera |
| `busqueda` | No registrado hallado por código, nombre, destino, guía, celular o descripción, o con su QR de reclamo | Se compensa con el **documento de identidad** de quien reclama; no exonera |
| `NULL` | Entregas anteriores al registro de métodos | Sin exoneración documentada |

Un token alterado o de otro paquete → **400 y no se entrega**. Un token válido de un
paquete con `tercero = true` se acepta, pero la entrega queda como `busqueda` y exige
el documento de identidad: el QR de un no registrado no es una entrega segura.

El QR incluye la marca de tiempo de emisión firmada. Al escanear se rechaza si esa
marca está más de 5 minutos en el futuro o más de 5 minutos antes de la creación del
paquete; un paquete entregado o cancelado se rechaza por su estado. No hay un
vencimiento por antigüedad: mientras el paquete esté en portería, su QR —y una
captura compartida— sigue sirviendo hasta la entrega. El modelo completo está en
[SECURITY.md](../SECURITY.md).

En portería, un reclamo válido cierra la cámara y deja el foco en **Marcar
entregado** (o en el campo del documento de identidad si el destinatario no está registrado). Un
token inválido o vencido muestra el error y también cierra el visor; solo un
fallo de red o del servidor (5xx) conserva la cámara abierta para reintentar.

Si la entrega no es el QR de un residente registrado (código corto, búsqueda de un
no registrado, su QR de reclamo o documento de identidad), **Marcar entregado** abre el diálogo
**Entrega sin QR**; para el QR de un no registrado el título es **Entrega con QR de
no registrado** y el texto avisa que es una alternativa. «No acepto» tiene el foco
inicial; Escape y el clic fuera también cancelan, sin enviar la entrega. Solo
**Acepto la entrega** registra el método alternativo. El QR de un residente registrado
conserva la confirmación simple.

## Regla de exoneración

Cuando una disputa se resuelve y el paquete tiene `metodo_entrega = "qr"` y
`tercero = false`:

- El **control de ediciones** registra "entrega verificada por QR (responsabilidad
  del residente)" — permanente y visible en el historial admin.
- El alerta de resolución lo menciona al celador.

Un paquete con `tercero = true` nunca exonera, aunque una fila antigua haya quedado
como `qr`; el arranque la corrige a `busqueda`.

## Cotejo del documento en una disputa

En una entrega a un no registrado, la evidencia de identidad es el documento recibido:
el número, el código con su firma HMAC (PDF417, QR o MRZ) o, si no hay código legible,
una **foto de soporte** cifrada (12 meses, visible solo para guarda y administración) con
su firma de integridad calculada por el servidor. El número digitado solo no basta en el
reclamo de un no registrado. Ante una disputa, portería o administración pueden volver a
escanear o pegar el documento de código de quien reclamó y la app lo analiza en el
servidor y lo compara con la firma guardada; el resultado queda en
`package_document_checks` (append-only) con quién, cuándo, formato y si coincidió. Como
el QR no trae el número en claro, al cotejarlo la interfaz pide escribir el número del
documento y el servidor lo compara con el registrado antes de declarar coincidencia; el
QR no vincula ese número al documento. La foto de soporte no tiene cotejo automático por
código: la revisa una persona de guarda o administración. El residente ve el resultado
sin el número ni la firma y no puede abrir la foto. El cotejo no valida la identidad ni
consulta a la Registraduría o Migración. Si el
documento se digitó a mano no hay firma que comparar; la interfaz lo explica y no ofrece
el botón. Detalle en [docs/documentos-identidad.md](documentos-identidad.md#cotejo-posterior-y-disputas).

## Quién puede ver el QR de reclamo

- **Residente**: solo el de sus paquetes.
- **Guarda**: solo el de **no registrados** (lo necesita para reenviarles el reclamo
  por WhatsApp). Ese QR no exonera: al escanearlo, la entrega queda como `busqueda`.
  El QR de un paquete de residente no lo puede generar quien lo entrega — si no, la
  evidencia no valdría nada.
- **Administración**: todos (soporte cuando el residente pierde el WhatsApp).
- Endpoint: `/api/packages/{uuid}/pass` (`paquete_pass` en `app/routers/api.py`).

## Envío del QR y URL pública

El aviso de un paquete `en_porteria` sale por correo SMTP y/o WhatsApp según los
contactos y los interruptores del conjunto. Enviarlo por esos canales no cambia la
evidencia: la entrega solo queda como `qr` cuando se escanea el reclamo firmado de un
residente registrado.

- **Residente registrado.** El aviso incluye siempre el **QR firmado**; si el conjunto usa
  `barras`, incluye además el Code128 del código corto. El QR firmado solo va a los
  contactos de su cuenta y el guarda no lo puede emitir ni redirigir a otro correo; el
  guarda ve si la cuenta tiene correo (sin la dirección) y el estado del aviso.
- **URL pública.** Si hay URL pública HTTPS configurada (guardada o
  `RAILWAY_PUBLIC_DOMAIN`), el aviso incluye el enlace firmado `/reclamo/<token>`, la
  imagen del QR `/reclamo/<token>/codigo.png` y, si el conjunto usa `barras`, la del
  Code128 `/reclamo/<token>/barras.png`. Usan el mismo token del QR, solo sirven mientras
  el paquete esté `en_porteria`, no muestran nombre, documento, correo, celular ni foto,
  y se sirven sin caché y sin indexar. Poseer el enlace equivale a poseer el QR.
- **No registrado.** Si el guarda indicó el correo opcional, el aviso sale por SMTP; con
  WhatsApp activo y celular guardado, también por WhatsApp. El aviso incluye siempre el
  QR firmado y, si el conjunto usa `barras`, además el Code128 del código corto; al
  reclamar se exige documento de identidad: ese QR es una alternativa y no exonera.
- **Reenvío manual.** La tarjeta del pase del paquete permite reenviar por correo solo al
  contacto guardado (el correo del no registrado o el de la cuenta del residente); no
  acepta una dirección libre en la solicitud. El reenvío no cambia la evidencia: la
  entrega sigue registrándose solo al escanear en portería y no convierte una entrega
  alternativa en `qr`.

## Dónde se ve el método

- Chip junto al estado en "Entregados hoy" (portería), historial admin y "Mis
  paquetes" del residente: **Entrega segura · QR** (verde),
  **Alternativa · código** y **Alternativa · búsqueda** (ámbar).
- Hoja **Paquetes** del exportador de Excel, columna "Método": `QR (segura)`,
  `código (alternativa)`, `búsqueda (alternativa)`.
- Log JSON al entregar y al resolver disputa; los cotejos de documento se ven en la ficha
  del paquete (último resultado, quién, fecha y número de veces), en el historial de
  administración y en las columnas «Verificada el», «Verificada por», «Formato
  verificado» y «N.º de verificaciones» del Excel.

## Entregas antiguas

Las entregas previas a esta funcionalidad tienen `metodo_entrega = NULL` y se
muestran con el chip gris **Sin método registrado**: no tienen exoneración
documentada. Además, al arrancar, las filas antiguas con `tercero = true` y
`metodo_entrega = "qr"` se convierten a `busqueda`; el `UPDATE` es idempotente. La
regla de autoconfirmación (`docs/paquetes-confirmacion.md`) sigue aplicando igual.
