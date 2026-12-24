# QA visual — visor único de imágenes (#89)

Comprobación a 390 × 844 y 610 × 844 (CSS) en Chrome 159 headless, sobre una copia
`qa89.db` de `vie_demo.db` con el conjunto Norte y las cuentas `res_norte`,
`guarda_norte` y `admin_norte`. Se usaron `VIE_ENFORCE_ADMIN_2FA=0`,
`VIE_COOKIE_SECURE=0` y `VIE_RATE_LIMIT=0`.

La copia tenía cuatro paquetes con foto: `VIS89A` y `VIS89B` en portería para
`res_norte`, `ENT89A` entregado hoy por `guarda_norte` y `TER89A` en portería para
un no registrado.

| Captura | Qué muestra |
|---|---|
| `residente-miniatura-390.png`, `residente-miniatura-610.png` | `/residente`: las miniaturas de 64 × 64 de `VIS89A` y `VIS89B`. |
| `residente-visor-390.png`, `residente-visor-610.png` | El visor abierto desde una miniatura, con la foto `VIS89B` y el foco en ✕. |
| `guarda-paquetes-lista-390.png`, `guarda-paquetes-lista-610.png` | `/guarda/paquetes`: la lista de pendientes con «Ver imagen». |
| `guarda-paquetes-reclamo-390.png`, `guarda-paquetes-reclamo-610.png` | El resultado de buscar `VIS89A` por código, con la foto ampliable antes de «Marcar entregado». |
| `guarda-paquetes-reclamo-visor-390.png`, `guarda-paquetes-reclamo-visor-610.png` | El visor abierto desde la foto del reclamo. |
| `guarda-paquetes-preview-390.png`, `guarda-paquetes-preview-610.png` | La vista previa de la foto elegida, ya como botón ampliable, antes de registrar. |
| `guarda-paquetes-preview-visor-390.png`, `guarda-paquetes-preview-visor-610.png` | El visor abierto desde la vista previa. |
| `admin-historial-paquetes-390.png`, `admin-historial-paquetes-610.png` | `/admin/historial?tipo=paquetes`: la tabla con «Ver imagen». |
| `admin-historial-visor-390.png`, `admin-historial-visor-610.png` | El visor abierto desde `TER89A` en el historial. |

## Comprobaciones

Un script sobre el protocolo de DevTools ejecutó 66 aserciones sin fallas:

- El visor abre desde la miniatura, desde «Ver imagen» (`href`), desde la foto del
  reclamo y desde la vista previa (`src` del `<img>`); en los dos casos la imagen
  mostrada es la misma que lee el disparador.
- Escape, la ✕ y un clic en el fondo cierran el `<dialog>`; el foco vuelve a la
  miniatura, a la foto o al enlace que lo abrió.
- La vista previa solo tiene `data-ampliar-imagen` y `data-imagen-alt`: el data URI
  no se copia a un atributo.
- El número de pestañas de Chromium no cambió al abrir ninguna foto; estas vistas
  no tienen `target="_blank"`.
- Una foto que responde 404 cierra el visor y avisa «No se pudo cargar la imagen.
  Puede que ya no esté disponible.» en lugar de dejar el modal vacío.
- `document.documentElement.scrollWidth` fue igual a `window.innerWidth` en todas
  las vistas.
- La imagen del visor midió 367 × 275 px a 390 px y 573 × 430 px a 610 px, sin
  recortes.

## Verificación

- `node --check` sobre `app.js`, `residente.js`, `porteria.js` y `guarda_paquetes.js`.
- `pytest -q`: 292 pruebas en verde.

## Extensión de zoom del visor (#346)

La PR #346 agrega al mismo visor un botón «＋»/«−» y modo zoom natural para las imágenes del asistente de soporte. Los disparadores existentes sin `data-imagen-zoom` siguen abriendo en modo ajuste, sin scroll y sin alternar zoom al hacer clic en la imagen; el botón «＋» está disponible en el visor compartido. La verificación de #346 midió en Chromium headless que en modo ajuste la imagen queda dentro del lienzo (`scrollWidth == clientWidth` a 1100 px) y que en el asistente el visor abre a tamaño natural con controles fijos fuera del área desplazable y foco de retorno al cerrar. Ver [`docs/qa/asistente-soporte/README.md`](../asistente-soporte/README.md#imágenes-de-la-app-del-asistente-346) y las capturas `asistente-imagen-*` de esa carpeta. No se repitió el guion de 66 aserciones de #89 con fotos reales de paquetes; la regresión se cubrió por lectura del flujo sin `data-imagen-zoom` y medición del modo ajuste.
