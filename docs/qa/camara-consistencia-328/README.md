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
| `camara_dispositivo.js`: lectura, guardado y borrado de `vie_camara_id`; `restriccionesVideoCamara` con id, automática y sin preferencia; errores con almacenamiento bloqueado; guarda de doble carga | OK | `tests/test_camara_dispositivo_328.py::test_modulo_compartido_leer_guardar_restricciones_y_errores` |
| Reconocimiento de `OverconstrainedError` y `NotFoundError` por `name` y por texto, y rechazo de `NotAllowedError` | OK | `tests/test_camara_dispositivo_328.py::test_modulo_compartido_leer_guardar_restricciones_y_errores` |
| `foto_camara.js` en escritorio con `vie_camara_id`: pide `deviceId: {exact: "cam-b"}` y no muestra aviso | OK | `tests/test_camara_dispositivo_328.py::test_foto_camara_escritorio_usa_camara_guardada_y_respalda_con_aviso` |
| `foto_camara.js` en escritorio con `NotFoundError` u `OverconstrainedError`: reintenta una vez con `facingMode: "environment"`, muestra `js.porteria.camara_automatica_aviso` en `role="status"`/`aria-live="polite"`, habilita Capturar y conserva `vie_camara_id` | OK | `tests/test_camara_dispositivo_328.py::test_foto_camara_escritorio_usa_camara_guardada_y_respalda_con_aviso` |
| `foto_camara.js` con dos fallos de cámara no disponible: muestra `js.foto_camara.sin_camara` y no deja el aviso de respaldo visible | OK | `tests/test_camara_dispositivo_328.py::test_foto_camara_escritorio_usa_camara_guardada_y_respalda_con_aviso` |
| `foto_camara.js` con `NotAllowedError`: no reintenta, muestra `js.foto_camara.permiso_denegado`, deja Capturar deshabilitado y conserva `vie_camara_id` | OK | `tests/test_camara_dispositivo_328.py::test_foto_camara_escritorio_usa_camara_guardada_y_respalda_con_aviso` |
| `foto_camara.js` sin preferencia: pide `facingMode: "environment"` sin aviso de respaldo | OK | `tests/test_camara_dispositivo_328.py::test_foto_camara_escritorio_usa_camara_guardada_y_respalda_con_aviso` |
| `identificacion.js`: sin `localStorage.removeItem(CLAVE_CAMARA)`, delega a `window.CamaraDispositivo`, mantiene `deviceId: {exact: id}` y el aviso `js.id.camara_guardada_respaldo` | OK | `tests/test_camara_dispositivo_328.py::test_identificacion_conserva_preferencia_y_delega_al_modulo_compartido` |
| Orden de carga: `camara_dispositivo.js` en `base.html` antes de `zoom_camara.js`, `foto_camara.js` y `{% block scripts %}`; presente antes de `porteria.js`, `foto_camara.js`, `identificacion.js`, `guarda_paquetes.js` y `soporte.js` en sus páginas | OK | `tests/test_configuracion_camara.py::test_foto_camara_compartida_carga_antes_y_conserva_capture` |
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
**106 pruebas correctas** (`106 passed, 1 warning`, el aviso de deprecación de
`starlette.testclient`).

## Qué fue simulado

- En Node/VM se simularon `window`, `document` con `<dialog>` y `<video>`, `localStorage`,
  `navigator.mediaDevices.getUserMedia()` y los `MediaStream`/pistas. Las cámaras y los
  diálogos no son reales: los rechazos (`NotFoundError`, `OverconstrainedError`,
  `NotAllowedError`) y los streams son stubs deterministas.
- En `identificacion.js` la comprobación es estática porque el módulo construye y
  enlaza formularios completos del DOM al inicializar. La prueba verifica la ausencia de
  la eliminación de `vie_camara_id` y la delegación a `CamaraDispositivo`; no ejecuta el
  flujo de cámara de documentos en un navegador.

## Qué no se pudo probar y límites conocidos

- No se probó una webcam física ni un teléfono o tableta reales. Tampoco se ejecutó una
  pasada visual en navegador para capturas nuevas; la evidencia visual del diálogo de
  foto sigue siendo la de [`docs/qa/foto-camara-325/README.md`](../foto-camara-325/README.md).
- En móvil se conserva `input type="file" capture="environment"`. El selector nativo del
  sistema no admite `deviceId`, así que la cámara guardada en **Configuración de cámara**
  no se aplica en esa ruta; el comportamiento móvil no cambió.
- El diálogo **Configuración de cámara** existe solo en `/guarda` y `/guarda/paquetes`.
  En `/soporte` y `/admin/historial` se lee la misma preferencia del dispositivo y del
  navegador, pero no hay entrada visible para cambiarla en esas pantallas.
