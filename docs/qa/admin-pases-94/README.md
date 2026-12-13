# Capturas: «Ver QR» desde el historial de administración (issue #94)

Comprobación a 390 × 844 y 610 × 844 (CSS) en Chromium headless, sobre una copia de
`vie_demo.db` con el conjunto Norte. Se usó `admin_norte` con
`VIE_DATABASE_URL=sqlite:///./qa94.db`, `VIE_SECRET=qa-admin-pases-94`,
`VIE_ENFORCE_ADMIN_2FA=0`, `VIE_COOKIE_SECURE=0` y `VIE_RATE_LIMIT=0`.

La copia tenía una visita `pendiente`, una `dentro`, una `finalizada`, un paquete de
residente `en_porteria`, uno de no registrado `en_porteria` y uno `entregado`, todos
bajo `/admin/historial?tipo=ambos&q=QA94`. «Ver QR» apareció solo en la visita
pendiente y dentro y en los paquetes en portería. En cada captura se pulsó el botón y
se esperó a que el QR decodificara y la vista quedara quieta.

| Captura | Qué muestra |
|---|---|
| `paquete-residente-390.png` | Tarjeta del QR de reclamo de un paquete de residente en portería: QR con leyenda, código `QA94R1` y los botones **Enviar por WhatsApp** y **Descargar QR** dentro de la vista. |
| `paquete-residente-610.png` | La misma tarjeta a 610 px. |
| `visita-pendiente-390.png` | Tarjeta del pase de una visita pendiente: QR, código `QA94P1`, nota de vigencia y ambos botones. |
| `visita-pendiente-610.png` | La misma tarjeta a 610 px. |
| `paquete-tercero-390.png` | Tarjeta de un paquete de no registrado: además del QR y el código `QA94T1`, el aviso ámbar de que la entrega se hace con cédula y ese QR no es una entrega segura. |
| `paquete-tercero-610.png` | La misma tarjeta a 610 px. |

## Medidas

La tarjeta de contenido mide 356 px de ancho interno a 390 px y 576 px a 610 px.
En ambas anchuras el `scrollWidth` del documento iguala al `clientWidth`, y la
tarjeta tampoco desborda. El botón de WhatsApp quedó visible sin recortes en las
seis capturas; en la de 390 px su borde inferior está en 651 px de los 844 px del
viewport. El botón no depende del celular: los registros de la prueba no tienen
celular y aparece igual.
