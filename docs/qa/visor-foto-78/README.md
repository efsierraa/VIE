# QA visual — visor de foto del paquete (#78) y pie (#79)

Capturas a 390 px, Chromium real, sobre `qa.db` migrado a multi-conjunto.

## Visor (#78)

- La miniatura de 64×64 pasa a ser un botón con nombre accesible «Ampliar foto del paquete».
- Al tocarla se abre `dialog#visor-foto`; la imagen ocupa 366×489 px en una pantalla de 390 px, sin recortes.
- El foco entra en «Cerrar»; Escape cierra y el foco vuelve a la miniatura.
- El fondo del diálogo también cierra; tocar la imagen o el marco no lo cierra.

Archivos:

- `residente-390.png`: paquete con miniatura.
- `visor-390.png`: diálogo abierto.

## Pie (#79)

`hecho con amor en` ya no incluye el espacio ni la bandera dentro del ancla. El subrayado termina en la «n»; la bandera queda como imagen hermana.

Archivo: `pie-390.png`.

## Verificación

- `node --check app/static/js/residente.js`.
- `pytest -q`.
- Medición en navegador: miniatura 64×64, diálogo 366×489, foco devuelto a `Ampliar foto del paquete`.
