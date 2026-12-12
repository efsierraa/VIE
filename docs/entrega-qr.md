# Entrega de paquetes verificada por QR

## La idea

El QR de reclamo de un paquete lleva el **uuid firmado con HMAC** (`sign_package` en
`app/security.py`): solo el servidor puede generarlo y nadie puede alterarlo. Si la
entrega se marca tras escanear ese reclamo firmado en portería, queda la evidencia
de que **el reclamo se presentó** (lo presenta el residente, dueño del QR). Ante una
disputa "no lo recibí", esa evidencia **exonera al celador**: la responsabilidad de
custodiar y presentar su QR es del residente.

El QR no prueba quién sostenía el teléfono; prueba que el reclamo firmado se usó en
portería — la misma lógica del pase de visita de un solo uso.

## Método de entrega registrado (`packages.metodo_entrega`)

| Método | Cuándo | Evidencia |
|---|---|---|
| `qr` | Se escaneó el reclamo firmado (residente o no registrado) | Verificación criptográfica server-side: `verify_package_token(token) == uuid` al entregar |
| `codigo` | Se digitó el código corto o se localizó el paquete por número de guía (residente) | El código/guía se ve en la tabla de pendientes: no prueba que el residente estuviera |
| `busqueda` | No registrado hallado por nombre o por número de guía | Se compensa con la **cédula** de quien reclama |
| `NULL` | Entregas anteriores al registro de métodos | Sin exoneración documentada |

Un token alterado o de otro paquete → **400 y no se entrega**.

En portería, un reclamo válido cierra la cámara y deja el foco en **Marcar
entregado** (o en el campo de cédula si el destinatario no está registrado). Un
token inválido o vencido muestra el error y también cierra el visor; solo un
fallo de red o del servidor (5xx) conserva la cámara abierta para reintentar.

Si la entrega no es por QR (código corto, búsqueda de un no registrado o
cédula), **Marcar entregado** abre el diálogo **Entrega sin QR**. «No acepto»
tiene el foco inicial; Escape y el clic fuera también cancelan, sin enviar la
entrega. Solo **Acepto la entrega** registra el método alternativo. El QR
firmado conserva la confirmación simple.

## Regla de exoneración

Cuando una disputa se resuelve y el paquete tiene `metodo_entrega = "qr"`:

- El **control de ediciones** registra "entrega verificada por QR (responsabilidad
  del residente)" — permanente y visible en el historial admin.
- El alerta de resolución lo menciona al celador.

## Quién puede ver el QR de reclamo

- **Residente**: solo el de sus paquetes.
- **Guarda**: solo el de **no registrados** (lo necesita para reenviarles el reclamo
  por WhatsApp). El QR de un paquete de residente no lo puede generar quien lo
  entrega — si no, la evidencia no valdría nada.
- **Administración**: todos (soporte cuando el residente pierde el WhatsApp).
- Endpoint: `/api/packages/{uuid}/pass` (`paquete_pass` en `app/routers/api.py`).

## Dónde se ve el método

- Chip junto al estado en "Entregados hoy" (portería), historial admin y "Mis
  paquetes" del residente: **Entrega segura · QR** (verde),
  **Alternativa · código** y **Alternativa · búsqueda** (ámbar).
- Hoja **Paquetes** del exportador de Excel, columna "Método": `QR (segura)`,
  `código (alternativa)`, `búsqueda (alternativa)`.
- Log JSON al entregar y al resolver disputa.

## Entregas antiguas

Las entregas previas a esta funcionalidad tienen `metodo_entrega = NULL` y se
muestran con el chip gris **Sin método registrado**: no tienen exoneración
documentada. La regla de autoconfirmación (`docs/paquetes-confirmacion.md`)
sigue aplicando igual.
