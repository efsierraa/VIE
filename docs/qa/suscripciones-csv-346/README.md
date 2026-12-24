# QA visual de suscripciones CSV y aviso de ventas (#346)

Prueba local en Windows con servidor uvicorn en `http://127.0.0.1:8796`, base
SQLite aislada en `ignored/qa-346/qa.db` (ignorada por git) y Chrome 159
headless. Variables de la prueba: `VIE_ENFORCE_ADMIN_2FA=0`,
`VIE_RATE_LIMIT=0`, `VIE_COOKIE_SECURE=0`, `VIE_DEV=1` y
`VIE_SECRET=qa-346-secret-local`. No se usaron credenciales de Mercado Pago ni
de producción.

## Qué se probó

- Panel `/plataforma → Suscripciones por CSV` con superadministración
  `qa_jefe`: selección de la **Organización QA 346**, plantilla descargable y
  formulario con el checkbox de exentos desactivado por defecto.
- **Vista previa** de un CSV con 12 conjuntos nuevos para esa Organización,
  1 código de un conjunto existente con suscripción (duplicado) y 1 conjunto
  exento. La vista previa mostró `Total: 14 · por crear: 12 · duplicados: 1 ·
  exentos: 1 · errores: 0` y habilitó **Confirmar importación**.
- **Importación real**: creó 12 conjuntos con suscripción pendiente, omitió el
  exento sin modificar su acceso y reportó el duplicado sin tocarlo. El
  resultado mostró `creados: 12 · convertidos: 0 · duplicados: 1 · omitidos: 1
  · errores: 0` y 13 enlaces de cobro.
- **Reimportación del mismo CSV**: `creados: 0 · duplicados: 13 · omitidos: 1 ·
  errores: 0`; no creó filas nuevas ni rotó tokens (comprobado además por la
  prueba automatizada).
- **Enlaces de cobro**: el diálogo de la Organización listó los 14 conjuntos
  (13 con enlace pendiente y el exento como **Sin enlace**). El botón **Copiar
  enlace**, el enlace de descarga del CSV y la tabla quedaron visibles sin
  desbordar la ventana. Un enlace generado respondió `200` en
  `/suscripcion/estado/<token>`, mostró **Pendiente de pago** y no expuso el
  nombre del conjunto sin sesión.
- **Aviso de ventas**: `/suscribirse`, la portada, `/condiciones` y la gestión
  `/suscripcion` de `qa346admin` (Organización con 10 de 10 conjuntos) mostraron
  el tope vigente y el enlace `mailto:mariana.vazquez@vie-app.co`. En
  `/suscripcion` el aviso aparece junto al mensaje de límite alcanzado.
- En todas las capturas y anchos probados no hubo desbordamiento horizontal del
  documento (`scroll_width === client_width`); las tablas anchas quedan dentro
  de `.table-wrap` o se convierten en tarjetas en móvil.

## Capturas

| Captura | Archivo |
|---|---|
| Formulario CSV móvil | [plataforma-formulario-movil-390.png](plataforma-formulario-movil-390.png) |
| Vista previa escritorio | [plataforma-preview-escritorio-1100.png](plataforma-preview-escritorio-1100.png) |
| Vista previa móvil (reimportación) | [plataforma-preview-movil-390.png](plataforma-preview-movil-390.png) |
| Resultado escritorio | [plataforma-resultado-escritorio-1100.png](plataforma-resultado-escritorio-1100.png) |
| Resultado móvil | [plataforma-resultado-movil-390.png](plataforma-resultado-movil-390.png) |
| Diálogo de enlaces escritorio | [dialogo-enlaces-escritorio-1100.png](dialogo-enlaces-escritorio-1100.png) |
| Diálogo de enlaces móvil | [dialogo-enlaces-movil-390.png](dialogo-enlaces-movil-390.png) |
| Aviso en `/suscribirse` escritorio | [suscribirse-avisos-escritorio-1100.png](suscribirse-avisos-escritorio-1100.png) |
| Aviso en `/suscribirse` móvil | [suscribirse-avisos-movil-390.png](suscribirse-avisos-movil-390.png) |
| Aviso en `/suscripcion` escritorio | [suscripcion-avisos-escritorio-1100.png](suscripcion-avisos-escritorio-1100.png) |
| Aviso en `/suscripcion` móvil | [suscripcion-avisos-movil-390.png](suscripcion-avisos-movil-390.png) |
| Aviso en `/condiciones` escritorio | [condiciones-aviso-escritorio-1100.png](condiciones-aviso-escritorio-1100.png) |
| Aviso en portada escritorio | [landing-avisos-escritorio-1100.png](landing-avisos-escritorio-1100.png) |
| Aviso en portada móvil | [landing-avisos-movil-390.png](landing-avisos-movil-390.png) |

Las medidas por captura están en [`medidas.json`](medidas.json).

## Hallazgos y corrección

La primera pasada visual mostró que los enlaces largos ensanchaban las tablas
del resultado y del diálogo, dejando la columna **Acción** fuera de la vista en
escritorio. Se corrigió con `word-break`/`overflow-wrap` en los enlaces, tabla
de resultado sin ancho mínimo forzado y un diálogo más ancho con desplazamiento
interno; se volvió a capturar y medir. Las capturas versionadas corresponden al
estado corregido.

## Fuera de esta prueba visual

- Pago real con Mercado Pago: no se configuraron credenciales; los flujos de
  preapproval, webhook, activación manual e idempotencia están cubiertos por
  `tests/test_suscripciones_csv_346.py` y las pruebas existentes de
  suscripciones.
- Idiomas distintos de español: la paridad de catálogos la cubre
  `tests/test_idiomas.py`; las capturas se tomaron en español.
- Conversión explícita de un exento desde la interfaz: cubierta por la prueba
  automatizada; en la QA visual se dejó el checkbox desactivado para verificar
  que el exento se omite.
