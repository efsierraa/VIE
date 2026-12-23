# QA: preferencia de cámara compartida (issue #328)

Verificación automatizada de la preferencia `vie_camara_id` en el módulo compartido
`app/static/js/camara_dispositivo.js`, en el diálogo de foto de escritorio
(`app/static/js/foto_camara.js`) y en el respaldo de la cámara de documentos
(`app/static/js/identificacion.js`). La implementación se documenta en
[docs/configuracion-camara.md](../../configuracion-camara.md).

No hay capturas nuevas ni una pasada de navegador en esta carpeta: la evidencia es la
salida de las pruebas automatizadas y de las comprobaciones de sintaxis.

## Qué se verificó automáticamente

| Área | Resultado | Prueba |
|---|---|---|
| `camara_dispositivo.js`: lectura, guardado y borrado de `vie_camara_id`; `0` se guarda como `"0"` y `null`/`undefined`/`""` borran; `restriccionesVideoCamara` con id leído para `null`/`undefined`, automática, preferencia y conservación de `facingMode` del llamador; errores con almacenamiento bloqueado; guarda de doble carga | OK | `tests/test_camara_dispositivo_328.py::test_modulo_compartido_leer_guardar_restricciones_y_errores` |
| Reconocimiento de `OverconstrainedError` y `NotFoundError` por `name` primero y por texto solo si no hay nombre; `NotAllowedError` con mensaje que menciona `NotFoundError`/`OverconstrainedError` se rechaza, igual que `NotReadableError` y `SecurityError` | OK | `tests/test_camara_dispositivo_328.py::test_modulo_compartido_leer_guardar_restricciones_y_errores` |
| `foto_camara.js` en escritorio con `vie_camara_id`: pide `deviceId: {exact: "cam-b"}` y no muestra aviso; muestra `js.foto_camara.estado_lista` en `.foto-camara-estado`; aviso `role="status"`/`aria-live="polite"` y error `role="alert"` | OK | `tests/test_camara_dispositivo_328.py::test_foto_camara_escritorio_usa_camara_guardada_y_respalda_con_aviso` |
| `foto_camara.js` en escritorio con `NotFoundError` u `OverconstrainedError`: reintenta una vez con `facingMode: {ideal: "environment"}`, muestra `js.foto_camara.camara_automatica_aviso` en `role="status"`/`aria-live="polite"` con `.foto-camara-estado` oculto y sin texto, habilita Capturar y conserva `vie_camara_id` | OK | `tests/test_camara_dispositivo_328.py::test_foto_camara_escritorio_usa_camara_guardada_y_respalda_con_aviso` |
| `foto_camara.js` con estado previo visible y respaldo posterior: `mostrarAviso()` llama a `ocultarEstado()`, deja el aviso visible y el estado oculto y vacío | OK | `tests/test_camara_dispositivo_328.py::test_foto_camara_escritorio_usa_camara_guardada_y_respalda_con_aviso` |
| `foto_camara.js` con error previo visible y respaldo posterior: `mostrarAviso()` llama a `limpiarError()`, deja el aviso de respaldo visible y el error oculto con texto vacío | OK | `tests/test_camara_dispositivo_328.py::test_foto_camara_escritorio_usa_camara_guardada_y_respalda_con_aviso` |
| `foto_camara.js` con dos fallos de cámara no disponible: muestra `js.foto_camara.sin_camara` en `role="alert"` y no deja el aviso de respaldo visible | OK | `tests/test_camara_dispositivo_328.py::test_foto_camara_escritorio_usa_camara_guardada_y_respalda_con_aviso` |
| `foto_camara.js` con `NotAllowedError` cuyo mensaje menciona `NotFoundError`: no reintenta y muestra `js.foto_camara.permiso_denegado`; deja Capturar deshabilitado y conserva `vie_camara_id` | OK | `tests/test_camara_dispositivo_328.py::test_foto_camara_escritorio_usa_camara_guardada_y_respalda_con_aviso` |
| `foto_camara.js` con `NotReadableError` o `SecurityError`: no reintenta, muestra `js.foto_camara.camara_ocupada` o `js.foto_camara.sin_api`, deja Capturar deshabilitado y conserva `vie_camara_id` | OK | `tests/test_camara_dispositivo_328.py::test_foto_camara_escritorio_usa_camara_guardada_y_respalda_con_aviso` |
| `foto_camara.js` sin `navigator.mediaDevices` o sin `getUserMedia`: no llama a la API, muestra `js.foto_camara.sin_api`, no deja aviso de respaldo y conserva `vie_camara_id` | OK | `tests/test_camara_dispositivo_328.py::test_foto_camara_escritorio_usa_camara_guardada_y_respalda_con_aviso` |
| `foto_camara.js` con `id=""` y `NotFoundError`: pide `facingMode: {ideal: "environment"}` una sola vez, no reintenta y muestra `js.foto_camara.sin_camara` | OK | `tests/test_camara_dispositivo_328.py::test_foto_camara_escritorio_usa_camara_guardada_y_respalda_con_aviso` |
| `foto_camara.js` sin preferencia: pide `facingMode: {ideal: "environment"}` sin aviso de respaldo | OK | `tests/test_camara_dispositivo_328.py::test_foto_camara_escritorio_usa_camara_guardada_y_respalda_con_aviso` |
| `foto_camara.js` sin `window.CamaraDispositivo`: lee `vie_camara_id` del almacenamiento, pide la cámara con `deviceId: {exact: "cam-b"}`, muestra el video, habilita Capturar y conserva la preferencia sin quedar en «Solicitando permiso» | OK | `tests/test_camara_dispositivo_328.py::test_foto_camara_escritorio_usa_camara_guardada_y_respalda_con_aviso` |
| `foto_camara.js` sin `window.CamaraDispositivo` con `NotFoundError`: pide `deviceId: {exact: "cam-b"}`, reintenta con `facingMode: {ideal: "environment"}`, muestra `js.foto_camara.camara_automatica_aviso` en `role="status"`/`aria-live="polite"`, habilita Capturar y conserva `vie_camara_id` | OK | `tests/test_camara_dispositivo_328.py::test_foto_camara_escritorio_usa_camara_guardada_y_respalda_con_aviso` |
| `foto_camara.js` sin `window.CamaraDispositivo` con `NotAllowedError` cuyo mensaje menciona `NotFoundError`: no reintenta, muestra `js.foto_camara.permiso_denegado` y conserva `vie_camara_id` | OK | `tests/test_camara_dispositivo_328.py::test_foto_camara_escritorio_usa_camara_guardada_y_respalda_con_aviso` |
| `foto_camara.js` con diálogo cerrado antes de rechazar el primer `getUserMedia`: no lanza el reintento automático, no muestra error ni aviso y deja el diálogo cerrado | OK | `tests/test_camara_dispositivo_328.py::test_foto_camara_escritorio_usa_camara_guardada_y_respalda_con_aviso` |
| `identificacion.js` en Node/VM: con `vie_camara_id` y `NotFoundError` reintenta con `facingMode: {ideal: "environment"}`, marca `respaldo: true` y conserva la clave; con `NotAllowedError` cuyo mensaje menciona `NotFoundError` no reintenta y propaga el error; con `NotReadableError` no reintenta y propaga el error; sin preferencia y `NotFoundError` no reintenta; sin módulo compartido lee `vie_camara_id`, pide `deviceId: {exact: id}`, reconoce `NotFoundError` y reintenta con `facingMode: {ideal: "environment"}`, y con `NotAllowedError` no reintenta | OK | `tests/test_camara_dispositivo_328.py::test_identificacion_respaldo_js_vm_conserva_preferencia` |
| `identificacion.js`: ningún `localStorage.removeItem` borra `vie_camara_id` (variable o literal), `camaraGuardada`, `restriccionesVideoCamara` y `esErrorCamaraNoDisponible` delegan en `window.CamaraDispositivo` cuando existe y usan el fallback mínimo local si falta, `abrirStreamDocumento` los usa y se conserva `js.id.camara_guardada_respaldo` | OK | `tests/test_camara_dispositivo_328.py::test_identificacion_conserva_preferencia_y_delega_al_modulo_compartido` |
| `porteria.js` sin `window.CamaraDispositivo`: `leerCamaraGuardada()` lee `vie_camara_id`, `guardarCamaraSeleccionada()` guarda `0` como `"0"` y borra con `null`/`undefined`/`""`, `restriccionesVideoCamara()` convierte un id numérico `123` en `deviceId: {exact: "123"}`, trata `0` como ausente igual que el módulo y conserva el `facingMode` del llamador, y `esErrorCamaraNoDisponible()` reconoce `NotFoundError`/`OverconstrainedError` por nombre primero o por texto sin nombre y rechaza `NotAllowedError` aunque su mensaje mencione `NotFoundError` | OK | `tests/test_camara_dispositivo_328.py::test_porteria_guardas_sin_modulo_y_normaliza_device_id` |
| `porteria.js` con módulo: `guardarCamaraSeleccionada(123)` delega `"123"`, `0` delega `"0"` y `null`/`undefined`/`""` delegan `""`; el comportamiento normal de lectura, restricciones automáticas y detección de error se conserva | OK | `tests/test_camara_dispositivo_328.py::test_porteria_guardas_sin_modulo_y_normaliza_device_id` |
| Orden de carga: `camara_dispositivo.js` en `base.html` antes de `zoom_camara.js`, `foto_camara.js` y `{% block scripts %}`; presente antes de `porteria.js`, `foto_camara.js`, `identificacion.js`, `verificacion_documento.js`, `guarda_paquetes.js` y `soporte.js` en sus páginas, incluidos `/admin/historial` y `/admin/disputas` | OK | `tests/test_configuracion_camara.py::test_foto_camara_compartida_carga_antes_y_conserva_capture` |
| El harness Node espera por condición (sondeo cada 5 ms, máximo 1 s) a que el diálogo muestre aviso, error o Capturar habilitado | OK | `tests/test_camara_dispositivo_328.py` (función `esperarResultadoFoto`) |
| Rama móvil existente de `foto_camara.js` (`input click()` síncrono antes de detener el escáner, `capture="environment"`) | OK | `tests/test_configuracion_camara.py`, `tests/test_foto_camara_325.py` |
| Paridad de textos en español, inglés, portugués y francés; wiki y enlaces | OK | `tests/test_idiomas.py`, `tests/test_wiki.py` |
| Sintaxis de todos los JavaScript del proyecto | OK | `tests/test_sintaxis_js.py` |

Comandos ejecutados en la rama de implementación:

```
node --check app/static/js/camara_dispositivo.js
node --check app/static/js/foto_camara.js
node --check app/static/js/identificacion.js
node --check app/static/js/porteria.js
python -m pytest tests/test_configuracion_camara.py tests/test_foto_camara_325.py tests/test_camara_dispositivo_328.py tests/test_idiomas.py tests/test_wiki.py tests/test_sintaxis_js.py -q
```

Resultado: los cuatro `node --check` terminaron sin errores y `pytest` terminó con
**108 pruebas correctas** (`108 passed, 1 warning`, el aviso de deprecación de
`starlette.testclient`).

## Qué fue simulado

- En Node/VM se simularon `window`, `document` con `<dialog>` y `<video>`, `localStorage`,
  `navigator.mediaDevices.getUserMedia()` y los `MediaStream`/pistas. Las cámaras y los
  diálogos no son reales: los rechazos (`NotFoundError`, `OverconstrainedError`,
  `NotAllowedError`, `NotReadableError`, `SecurityError`), la ausencia de API y los
  streams son stubs deterministas.
- En `identificacion.js` la prueba VM carga el módulo real y el módulo compartido sin
  `document` (y otro escenario sin el módulo), inyecta en memoria un export de prueba de
  `abrirStreamDocumento`, `camaraGuardada` y `esErrorCamaraNoDisponible`, y simula
  `getUserMedia`; no inicializa formularios ni abre una cámara real. La prueba estática
  complementa el escaneo de cualquier `localStorage.removeItem` que reciba la clave de
  cámara y la delegación dentro de los cuerpos de las funciones, sin fijar el formato del
  objeto `deviceId`.
- En `porteria.js` la prueba VM ejecuta el script con un `document` mínimo que no devuelve
  nodos, sin `CamaraDispositivo`, con un módulo parcial para observar la normalización de
  `deviceId` y con el módulo real; no inicializa el menú ni el diálogo de configuración.

## Qué no se pudo probar y límites conocidos

- No se probó una webcam física ni un teléfono o tableta reales. Tampoco se ejecutó una
  pasada visual en navegador para capturas nuevas; la evidencia visual del diálogo de
  foto sigue siendo la de [`docs/qa/foto-camara-325/README.md`](../foto-camara-325/README.md).
- En el diálogo de foto en móvil se conserva `input type="file" capture="environment"`.
  El selector nativo del sistema no admite `deviceId`, así que la cámara guardada en
  **Configuración de cámara** no se aplica en esa ruta; los visores y la cámara de
  documentos sí usan `getUserMedia` con la preferencia también en móvil.
- El diálogo **Configuración de cámara** existe solo en `/guarda` y `/guarda/paquetes`.
  La preferencia se comparte en el mismo navegador con la cámara de documentos y el
  diálogo de foto de `/guarda`, `/guarda/paquetes`, `/soporte` y `/admin/historial`,
  donde no hay entrada visible para cambiarla.
