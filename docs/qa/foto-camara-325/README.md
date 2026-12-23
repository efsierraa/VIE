# QA: foto por cámara en escritorio (issue #325)

Verificación funcional, de accesibilidad, de orden de eventos y visual de la captura de
foto en las cuatro superficies: foto de paquete en `/guarda/paquetes`, foto de soporte del
documento en `/guarda` y `/admin/historial`, y foto de soporte en `/soporte`. La
implementación está documentada en
[docs/configuracion-camara.md](../../configuracion-camara.md) y
[docs/documentos-identidad.md](../../documentos-identidad.md).

Los resultados crudos de la última pasada están en [`resultados.json`](resultados.json):
**97 comprobaciones, 97 correctas**.

## Entorno

- Base del repositorio: `7ccf1aae` más los cambios de la rama de implementación de #325.
- Fecha (UTC): 2026-12-23.
- Navegador: Google Chrome 159.0.8154.113 en headless (`--headless=new`) por CDP.
- Escritorio: viewport 1280 × 800, `(pointer: coarse)` falso y `(pointer: fine)` verdadero.
- Móvil: viewport 390 × 844, `mobile: true` y emulación táctil; se confirmó en la página
  que `matchMedia("(pointer: coarse)").matches` es verdadero y `(pointer: fine)` falso.
- App en `http://127.0.0.1:8141` con una SQLite aislada de QA
  (`ignored/qa-foto-camara-325/qa.db`), `VIE_SECRET=qa-foto-camara-325`,
  `VIE_ENFORCE_ADMIN_2FA=0`, `VIE_COOKIE_SECURE=0`, `VIE_RATE_LIMIT=0` y sin SMTP,
  WhatsApp ni proveedor de IA. No se usó la base ni el `.env` de producción.
- Usuarios de QA: `guarda_parque` y `admin_parque` (conjunto `parque`); se creó una visita
  manual con foto para abrir la edición en `/admin/historial`.

## Qué se verificó

| Área | Resultado | Evidencia |
|---|---|---|
| Escritorio `/guarda/paquetes`: diálogo abierto con `<video>` vivo, título propio, ayuda visible, estado `Solicitando permiso…` → `Cámara lista`, foco inicial en Cancelar y paso a Capturar foto | OK | [`escritorio-paquetes-dialogo.png`](escritorio-paquetes-dialogo.png) |
| Captura de escritorio: `File` JPEG del cuadro, diálogo cerrado, `srcObject` limpio, pistas `ended`, foco devuelto al disparador y vista previa actualizada | OK | [`escritorio-paquetes-captura.png`](escritorio-paquetes-captura.png) |
| Cierres con Cancelar, ✕, Escape y clic en el fondo: cierran, detienen pistas, devuelven foco y conservan la foto previa | OK | [`resultados.json`](resultados.json) |
| Captura fallida simulada (`toBlob` devuelve `null`): error traducible, diálogo abierto para reintentar y vista previa previa intacta; el reintento captura bien | OK | [`escritorio-paquetes-captura-fallida.png`](escritorio-paquetes-captura-fallida.png) |
| Permiso denegado (`NotAllowedError`): mensaje en `role="alert"`, sin reintento automático, foco sin saltos y «Elegir archivo» disponible | OK | [`escritorio-paquetes-permiso-denegado.png`](escritorio-paquetes-permiso-denegado.png) |
| Sin cámara (`NotFoundError`) y cámara ocupada (`NotReadableError`): mensajes distintos y respaldo de archivo | OK | [`escritorio-paquetes-sin-camara.png`](escritorio-paquetes-sin-camara.png), [`escritorio-paquetes-camara-ocupada.png`](escritorio-paquetes-camara-ocupada.png) |
| Sin API (`mediaDevices` ausente) y `SecurityError`: mensaje de HTTPS/conexión segura, sin reintento | OK | [`escritorio-paquetes-sin-api.png`](escritorio-paquetes-sin-api.png), [`escritorio-paquetes-error-seguridad.png`](escritorio-paquetes-error-seguridad.png) |
| Cierre mientras el permiso está pendiente: al resolver `getUserMedia` el stream se detiene y no queda video ni pista viva | OK | [`resultados.json`](resultados.json) |
| `pagehide`: cierra el diálogo, detiene pistas y limpia `srcObject` | OK | [`resultados.json`](resultados.json) |
| Respaldo «Elegir archivo» en paquetes: un clic dispara el input, conserva `accept="image/*"`, cierra el diálogo y aplica la compresión/vista previa existente | OK | [`escritorio-paquetes-respaldo-archivo.png`](escritorio-paquetes-respaldo-archivo.png) |
| Escáner de guía activo en `/guarda/paquetes`: en escritorio el `stop` del escáner ocurre antes de `showModal()` | OK | [`resultados.json`](resultados.json) |
| `/guarda` documento: diálogo con título «Tomar foto del documento», captura JPEG, pistas detenidas y foco final en la miniatura (`identificacion.js`); escáner de código se detiene antes del diálogo; respaldo de archivo con `accept` JPEG/PNG/WEBP | OK | [`escritorio-guarda-documento-dialogo.png`](escritorio-guarda-documento-dialogo.png), [`escritorio-guarda-documento-captura.png`](escritorio-guarda-documento-captura.png), [`escritorio-guarda-documento-permiso-denegado.png`](escritorio-guarda-documento-permiso-denegado.png) |
| `/admin/historial` documento: diálogo, captura JPEG con vista previa y permiso denegado en la edición de visita | OK | [`escritorio-admin-historial-documento-dialogo.png`](escritorio-admin-historial-documento-dialogo.png), [`escritorio-admin-historial-documento-captura.png`](escritorio-admin-historial-documento-captura.png), [`escritorio-admin-historial-permiso-denegado.png`](escritorio-admin-historial-permiso-denegado.png) |
| `/soporte`: diálogo con título de soporte, captura agregada a la lista con miniatura `blob:`, nombre `foto-<marca>.jpg`, foco devuelto al botón; respaldo de archivo y un solo clic por selección; permiso denegado | OK | [`escritorio-soporte-dialogo.png`](escritorio-soporte-dialogo.png), [`escritorio-soporte-captura.png`](escritorio-soporte-captura.png), [`escritorio-soporte-permiso-denegado.png`](escritorio-soporte-permiso-denegado.png) |
| Móvil `(pointer: coarse)`: sin diálogo ni `getUserMedia`; un `input.click()` síncrono con `capture="environment"`; en soporte no hay doble disparo; el escáner activo se detiene después del clic del input | OK | [`movil-paquetes-antes.png`](movil-paquetes-antes.png), [`movil-paquetes-despues.png`](movil-paquetes-despues.png), [`movil-guarda-documento-despues.png`](movil-guarda-documento-despues.png), [`movil-admin-historial-documento-despues.png`](movil-admin-historial-documento-despues.png), [`movil-soporte-antes.png`](movil-soporte-antes.png), [`movil-soporte-despues.png`](movil-soporte-despues.png) |
| `pointer: none` y ausencia de `matchMedia`: usan la ruta nativa móvil; no abren diálogo ni llaman a `getUserMedia` | OK | [`resultados.json`](resultados.json) |
| Consola limpia de errores no esperados durante el recorrido | OK | [`resultados.json`](resultados.json) |

## Qué fue simulado

- **Cámara**: `navigator.mediaDevices.getUserMedia()` se sustituyó en el navegador por un
  stub que devuelve un `MediaStream` real de `canvas.captureStream(10)` con un cuadro
  dibujado («QA CAMARA 325»). Las pistas son reales y su `stop()` se envolvió para registrar
  el estado `ended`. En los casos de error el stub rechaza con `NotAllowedError`,
  `NotFoundError`, `NotReadableError` o `SecurityError`; el caso sin API elimina
  `navigator.mediaDevices`. En el caso de permiso pendiente la promesa se resuelve a mano
  para comprobar el foco y el cierre antes de resolver.
- **Orden de eventos**: el script de QA registra `input.click()`, `showModal()`,
  `dialog.close()` y `track.stop()` en un arreglo en la página para comparar su orden.
- **Cámara nativa móvil**: no hay cámara física ni selector nativo visible en headless. Se
  verificó que el clic dispara exactamente un `input.click()` sobre el input con
  `capture="environment"` (evento `Page.fileChooserOpened` interceptado por CDP) y que no
  aparece `<dialog>` ni se llama a `getUserMedia`. Las capturas móviles muestran la página
  antes y después del clic, sin diálogo; el selector nativo del sistema no se renderiza en
  Chrome headless.
- **Respaldo de archivo**: se usó `DOM.setFileInputFiles` con un JPEG real de 320 × 240 para
  disparar el `change` del input oculto y comprobar el procesamiento y la compresión
  existentes de cada flujo.
- **`pointer: none` y sin `matchMedia`**: se forzaron en el script inyectado antes de cargar
  `foto_camara.js`; `(pointer: coarse)` se obtuvo con emulación táctil real de Chrome.

## Límites

- No se probó una webcam física ni un teléfono o tableta reales: la cámara es simulada y
  la emulación coarse/fine se hizo en Chrome de escritorio. Queda pendiente la pasada en
  dispositivo real si el mantenedor la quiere antes del merge.
- Una tableta híbrida con ratón que reporte `(pointer: fine)` abre el diálogo de escritorio
  y no la cámara nativa; es el criterio acordado (`coarse`, `none` o sin `matchMedia` usan
  la ruta nativa) y no se cambió la detección durante la QA.
- En coarse con el escáner QR encendido, el orden aprobado es `input.click()` primero y
  detener el escáner después. La emulación el orden cumple; el posible conflicto de cámara
  del sistema en un móvil real no se pudo observar aquí.
- El selector nativo de archivos/cámara no aparece en las capturas headless; su apertura se
  comprobó con el evento `Page.fileChooserOpened` y el registro de `input.click()`.

## Reproducción

Los scripts de QA viven en `ignored/qa-foto-camara-325/` (ignorados por git): `seed.py`
crea la base aislada y `capture.py` lanza Chrome por CDP, simula la cámara, ejecuta las
comprobaciones y escribe [`resultados.json`](resultados.json) y las capturas de esta
carpeta. El servidor se inició con `uvicorn app.main:app` en el puerto `8141` apuntando a
`ignored/qa-foto-camara-325/qa.db`. Los scripts no apuntan a producción ni leen secretos
del host.
