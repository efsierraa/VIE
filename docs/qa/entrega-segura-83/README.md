# Capturas: método de entrega y diálogos de confirmación (issue #83)

Comprobación a 390 × 844 y 610 × 844 (CSS) en Chrome headless, sobre una copia de
`vie_demo.db` con los conjuntos Norte, Sur y Centro. Se usaron `guarda_norte` y
`admin_norte` con `VIE_DATABASE_URL=sqlite:///./qa83.db`,
`VIE_SECRET=qa-wifi-secret-2026`, `VIE_ENFORCE_ADMIN_2FA=0`,
`VIE_COOKIE_SECURE=0` y `VIE_RATE_LIMIT=0`.

Para las capturas de las tablas, una copia tenía cuatro paquetes entregados hoy a
`res_norte`, uno por método: `qr`, `codigo`, `busqueda` (no registrado) y `NULL`,
con los códigos `QRA83A`, `COD83A`, `BUS83A` y `NUL83A`. Para el diálogo, otra
copia tenía cinco paquetes en portería: `CAN083`, `COD083` y `OUT083` de
`res_norte`, `BUS083` de un no registrado y `QRA083` con reclamo firmado.

| Captura | Qué muestra |
|---|---|
| `guarda-paquetes-entregados-390.png` | `/guarda/paquetes`, "Entregados hoy" a 390 px con la tabla desplazada a la derecha: los cuatro chips junto al estado `entregado`. |
| `guarda-paquetes-entregados-610.png` | La misma tabla a 610 px: paquete, destinatario, estado, método, hora y quién entregó. |
| `admin-historial-paquetes-390.png` | `/admin/historial?tipo=paquetes` a 390 px: la columna Estado cabe en el ancho visible con los cuatro chips, el texto de autoconfirmación y el paquete. |
| `admin-historial-paquetes-610.png` | La misma vista a 610 px. |
| `dialogo-sin-qr-390.png` | `/guarda/paquetes` a 390 px: diálogo nativo **Entrega sin QR** abierto tras buscar `CAN083`; el foco está en **No acepto**. |
| `dialogo-sin-qr-610.png` | El mismo diálogo a 610 px. |

## Aspecto de los chips

El chip del método no comparte el estilo de los chips de estado. El QR usa fondo
verde sólido y texto blanco; las alternativas usan fondo ámbar con borde
discontinuo; el NULL usa gris. Los estilos calculados en la vista del guarda
fueron:

| Chip | Fondo | Texto |
|---|---|---|
| `metodo-qr` | `rgb(46, 125, 50)` | `rgb(255, 255, 255)`, peso 600 |
| `metodo-alternativa` | `rgb(255, 248, 225)` | `rgb(141, 110, 0)` |
| `metodo-sin-registro` | `rgb(236, 239, 241)` | `rgb(84, 110, 122)` |
| `status-entregado` | `rgb(227, 242, 253)` | `rgb(21, 101, 192)` |

Los cuatro chips midieron entre 128 y 144 px de ancho y entre 21 y 23 px de alto;
el más ancho, **Alternativa · búsqueda**, cabe dentro de la columna Estado.

## Desbordes

En las capturas de las tablas `document.documentElement.scrollWidth` fue igual a
`window.innerWidth` (390 o 610): la página no se desplaza en horizontal. El
desplazamiento ocurre solo dentro de `.table-wrap`, como ya hacía la app:

| Vista | Ancho | `.table-wrap` visible | Contenido de la tabla |
|---|---:|---:|---:|
| Entregados hoy | 390 | 324 | 560 |
| Entregados hoy | 610 | 544 | 560 |
| Historial de paquetes | 390 | 324 | 796 |
| Historial de paquetes | 610 | 544 | 767 |

En las capturas a 390 px del historial la tabla queda en su posición inicial: la
columna Estado, con los cuatro chips, ya cabe a la vista.

## Diálogos de entrega sin QR

El diálogo es un `<dialog>` nativo abierto con `showModal()`: título **Entrega
sin QR**, el texto «Esta entrega no tiene evidencia verificable. Queda registrada
como alternativa y no exonera igual en una disputa. ¿Aceptas entregar sin QR?» y
los botones **No acepto** (secundario) y **Acepto la entrega** (primario). Mide
352 × 205 px a 390 px de ancho y 512 × 184 px a 610 px. En ambos anchos el foco
inicial es **No acepto**.

Para el QR de un paquete registrado manualmente el mismo diálogo cambia el título
a **Entrega con QR de no registrado** y el texto a «El QR de un paquete registrado
manualmente es una alternativa, no una entrega segura: no exonera al celador.
Coteja la cédula con la persona y confirma la entrega.». Mide 352 × 226 px a 390
px y 512 × 184 px a 610 px; el foco inicial sigue en **No acepto** y no se abre
ningún `confirm` nativo. Capturas: `dialogo-tercero-qr-390.png` y
`dialogo-tercero-qr-610.png`.

Comportamiento comprobado en Chromium:

| Caso | Resultado |
|---|---|
| Escape sobre `CAN083` | Cierra el diálogo y devuelve el foco a **Marcar entregado**; el paquete sigue `en_porteria`. |
| Clic en el fondo (5, 5) sobre `OUT083` | Cierra el diálogo; el paquete sigue `en_porteria`. |
| **Acepto la entrega** sobre `COD083` | Queda `entregado` con método `codigo`; no se abre ningún `confirm` nativo. |
| Tercero sin cédula (`BUS083`) | Un `alert` pide la cédula; no hay diálogo ni POST. |
| Tercero con cédula `123456789` | Se abre el diálogo; al aceptar queda `entregado` con método `busqueda`. |
| QR de un no registrado (`TER083`) + cédula | Se abre el diálogo **Entrega con QR de no registrado**, sin `confirm`; al aceptar queda `entregado` con método `busqueda` y cédula guardada. |
| QR firmado de residente (`QRA083`) | Se abre un único `confirm` nativo y ningún diálogo propio; queda `entregado` con método `qr`. |

## Verificación

- `pytest -q`: 292 pruebas, 2 avisos.
- `tests/test_sintaxis_js.py` ejecuta `node --check` sobre todos los archivos JS.
- Las capturas de las tablas usan los cuatro valores de `metodo_entrega` que
  produce la app.
- La prueba de migración crea una fila `tercero=1, metodo_entrega='qr'`, ejecuta
  `_ensure_schema()` dos veces y comprueba que queda en `busqueda`.
