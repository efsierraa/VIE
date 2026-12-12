# Capturas: método de entrega en las tablas (issue #83)

Comprobación a 390 × 844 y 610 × 844 (CSS) en Chrome headless, sobre una copia de
`vie_demo.db` con los conjuntos Norte, Sur y Centro. Se usaron `guarda_norte` y
`admin_norte` con `VIE_DATABASE_URL=sqlite:///./qa83.db`,
`VIE_SECRET=qa-wifi-secret-2026`, `VIE_ENFORCE_ADMIN_2FA=0`,
`VIE_COOKIE_SECURE=0` y `VIE_RATE_LIMIT=0`.

La copia tenía cuatro paquetes entregados hoy a `res_norte`, uno por método: `qr`,
`codigo`, `busqueda` (no registrado) y `NULL`. Los códigos cortos usados fueron
`QRA83A`, `COD83A`, `BUS83A` y `NUL83A`.

| Captura | Qué muestra |
|---|---|
| `guarda-paquetes-entregados-390.png` | `/guarda/paquetes`, "Entregados hoy" a 390 px con la tabla desplazada a la derecha: los cuatro chips junto al estado `entregado`. |
| `guarda-paquetes-entregados-610.png` | La misma tabla a 610 px: paquete, destinatario, estado, método, hora y quién entregó. |
| `admin-historial-paquetes-390.png` | `/admin/historial?tipo=paquetes` a 390 px: la columna Estado cabe en el ancho visible con los cuatro chips, el texto de autoconfirmación y el paquete. |
| `admin-historial-paquetes-610.png` | La misma vista a 610 px. |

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

En las cuatro capturas `document.documentElement.scrollWidth` fue igual a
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

## Verificación

- `pytest -q`: 288 pruebas, 2 avisos.
- Las capturas se tomaron después del último cambio de plantillas, CSS y pruebas.
