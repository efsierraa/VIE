# Capturas: formulario de soporte y panel de reportes (issue #137)

Comprobación a 390 × 844 y 610 × 1000 (CSS) en Chromium headless por CDP, DPR 1,25,
sobre `feat/soporte-ui` apilada en `feat/soporte-api` (la punta de esa rama al
momento de la captura). La app corrió en
`http://127.0.0.1:8765` con SQLite (`qa_137.db`), `VIE_SECRET=qa-soporte-137`,
`VIE_ENFORCE_ADMIN_2FA=0`, `VIE_COOKIE_SECURE=0`, `VIE_RATE_LIMIT=0` y
`VIE_FEEDBACK_DIR` en un directorio temporal. Sin `VIE_GITHUB_TOKEN`: los reportes
quedan en estado `pendiente` y el panel muestra el motivo.

Usuarios del conjunto Norte (código `norte`, clave `clave123`): `res_norte`
(residente 7-701) y `admin_norte` (administración). El reporte de las capturas se
envió por el formulario real; no se insertó a mano en la base.

Las capturas de página completa se tomaron con la página en scroll 0. Las de la
tarjeta de video recortan el artículo con `selector`.

## Capturas

| Ruta y estado | 390 | 610 |
|---|---|---|
| `/soporte` vacío | `despues-soporte-390-vacio.png` | `despues-soporte-610-vacio.png` |
| `/soporte` con adjunto y consentimiento | `despues-soporte-390-adjunto.png` | `despues-soporte-610-adjunto.png` |
| `/soporte` después de enviar, sin token de GitHub | `despues-soporte-390-enviado.png` | — |
| `/soporte` con grabación de pantalla adjunta | `despues-soporte-390-video.png` | — |
| `/admin/soporte` con un reporte pendiente | `despues-admin-soporte-390-pendiente.png` | `despues-admin-soporte-610-pendiente.png` |
| `/admin/soporte`, tarjeta con video | `despues-admin-soporte-390-video.png` | `despues-admin-soporte-610-video.png` |

Las capturas de administración muestran el primer reporte enviado en la base de
prueba. Después se enviaron otros dos reportes para comprobar la compresión y el
video; esos reportes no aparecen en las capturas de la página completa.

## Medidas

En 390 y 610, `document.documentElement.scrollWidth` coincide con el viewport en
`/soporte`, `/admin/soporte`, `/cuenta` y `/acerca`: no hay desbordamiento
horizontal.

| Control | 390 | 610 |
|---|---|---|
| `textarea[name=description]` | 112 px de alto (7 rem) | 112 px |
| Botón «Enviar reporte» | 44 px de alto | 44 px |
| «Tomar foto» y «Grabar pantalla» | 324 × 44 px cada uno, en dos filas | 267 × 44 px cada uno, en una fila |
| «Quitar» de un adjunto | 306 × 44 px | ancho de su contenido, 44 px de alto |
| Miniatura de imagen en el formulario | 96 × 96 px | 72 × 72 px |
| Miniatura de imagen en administración | 174 × 174 px | 174 × 90 px |
| «Reintentar» | 44 px de alto | 44 px de alto |
| `input[type=file]` de archivos | 43,6 px de alto | 43,6 px de alto |

La etiqueta del input de cámara mide 1 × 1 px y queda recortada: el botón visible
es su etiqueta, de 44 px. El input sigue siendo enfocable con teclado.

## Comprobaciones funcionales

- Enviar el formulario vacío deja tres mensajes concretos, uno por línea, en
  `#soporte-error` (título, descripción y consentimiento), mantiene el foco en el
  botón de envío y no usa `alert`.
- Una imagen de 14,4 MB se redujo a `grande.jpg` de 1.040.604 bytes
  (`image/jpeg`) antes de subirla; la base guardó ese nombre, tipo y tamaño. Una
  imagen de 2.279 bytes se envió sin tocar, con su nombre y `image/png` originales.
- Sin token de GitHub, el envío responde `estado=pendiente` y la página muestra
  «Reporte guardado. Administración lo enviará a GitHub.», lleva el foco a
  `#soporte-enviado`, limpia el formulario y los adjuntos y restaura el botón.
- `/admin/soporte` carga el reporte real con chips de estado y tipo, autor,
  conjunto, fecha en hora de Bogotá, pantalla, versión, descripción con
  `pre-wrap` y adjuntos. La imagen se pidió a
  `/api/feedback/<uuid>/adjunto/<uuid>` y cargó con 192 × 192 px.
- «Reintentar» contra el API real, sin token, responde 200 y deja el chip en
  `Pendiente`, actualiza el texto del último fallo y conserva el botón.
- El visor compartido abre la miniatura de administración.
- Un video webm de 541 KB adjunto por el formulario se reprodujo en
  administración con `readyState=4`, 960 px de ancho y 5,059 s.
- La grabación de pantalla se probó con un `MediaStream` de canvas: al cancelar
  no deja adjunto; al detener agrega `pantalla-<fecha>.webm` (38,2 KB) a la lista.
  Un `getDisplayMedia` rechazado muestra «No se grabó: el navegador no dio permiso
  para compartir la pantalla.» sin romper el formulario.

## Limitaciones

- **La vista previa local de video no reproduce por CSP.** `app/main.py` no tiene
  `media-src`, así que `default-src 'self'` rechaza la URL `blob:` del archivo
  local (Chrome: «Media load rejected by URL safety check»). El `<video controls>`
  queda en la lista, pero muestra un aviso «Vista previa no disponible. Descargar
  video»; el archivo se envía igual. Para reproducirlo hace falta
  `media-src 'self' blob:` en la CSP de `app/main.py`, que no está en los archivos
  de este PR. Los videos servidos por `/api/feedback/...` son del mismo origen y
  sí reproducen, como muestra la tarjeta de video.
- La grabación se probó con un stream de canvas porque Chromium headless no tiene
  selector de pantalla. La detección real de `getDisplayMedia` y `MediaRecorder`
  sí muestra el botón; la ruta de permiso concedido con una pantalla real no se
  ejecutó en este entorno.
- No había `VIE_GITHUB_TOKEN`: no se observó un issue real ni el estado `enviado`.
  Las capturas muestran el estado `pendiente` real. La creación del issue y el
  enlace «Ver issue» quedan para la integración con credenciales.
