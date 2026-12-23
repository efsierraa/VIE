# QA visual: pagos manuales y alineación del plan (issue #330)

Prueba local en Windows con uvicorn en `http://127.0.0.1:59389` y una base
SQLite aislada en `ignored/qa-pagos-manuales-330/qa.db` (ignorada por git). La
QA usó solo variables propias: `VIE_ENFORCE_ADMIN_2FA=0`, `VIE_RATE_LIMIT=0`,
`VIE_COOKIE_SECURE=0`, `VIE_SECRET=qa-pagos-manuales-330` y `VIE_DEV=1`.
No se usaron `.env`, bases ni credenciales reales.

Chrome 159 headless por CDP, DPR 1. Se probaron español e inglés en 1280, 1100 y
390 px. Los datos de prueba fueron una superadministración (`qa_pagos`), una
organización con un conjunto (`qa330`), una suscripción con precio histórico
distinto al global (47.000 COP frente a 50.000 COP), una solicitud pendiente,
una atendida, una descartada y un pago manual histórico `TRF-HIST-330`.

## Capturas

| Captura | Qué muestra |
|---|---|
| [`pagos-manuales-pendientes-1280.png`](pagos-manuales-pendientes-1280.png) | Tarjeta **Pagos manuales** con contador, tabla de 5 columnas, conjunto/código con organización y nota, precio histórico y acciones sin cortes. |
| [`pagos-manuales-pendientes-390.png`](pagos-manuales-pendientes-390.png) | La misma tarjeta a 390 px con `tabla-cartas`, acciones visibles y sin scroll horizontal. |
| [`pagos-manuales-pendientes-en-1280.png`](pagos-manuales-pendientes-en-1280.png) | Estado de pendientes en inglés. |
| [`dialogo-activar-1280.png`](dialogo-activar-1280.png) | Diálogo de activación con referencia, monto precargado y aviso de monto distinto. |
| [`dialogo-activar-390.png`](dialogo-activar-390.png) | El mismo diálogo a 390 px, con campos y botones apilados. |
| [`dialogo-descartar-1280.png`](dialogo-descartar-1280.png) | Confirmación de descarte con contexto y aclaración de que no toca acceso ni pagos. |
| [`configuracion-plan-1100.png`](configuracion-plan-1100.png) | Las filas de 4 y 3 campos de **Configuración del plan** con los inputs alineados. |
| [`suscripciones-1100.png`](suscripciones-1100.png) | Tabla **Suscripciones de conjuntos** a 1100 px: la columna Acciones y el enlace «Ver solicitud» quedan completos. |
| [`configuracion-plan-390.png`](configuracion-plan-390.png) | La fila de 4 campos apilada a una columna a 390 px. |
| [`configuracion-plan-en-1100.png`](configuracion-plan-en-1100.png) | La alineación del plan en inglés a 1100 px. |
| [`despues-activacion-1280.png`](despues-activacion-1280.png) | Aviso de éxito, estado vacío de pendientes e historial con el pago nuevo y el histórico. |

## Medidas

Los valores crudos están en [`medidas.json`](medidas.json).

- **Alineación del plan:** a 1100 px, la diferencia máxima de `top` dentro de
  la fila de 4 campos y de la fila de 3 campos es **0 px** en español y en
  inglés. A 390 px las filas se apilan a una columna (`disposicion: apilada`);
  los cuatro inputs de la primera fila miden 324 px de ancho y 44 px de alto.
- **Sin desbordamiento horizontal:** `scrollWidth == clientWidth` en 1280,
  1100 y 390 px, en español e inglés, tanto en la tarjeta como en el plan y los
  diálogos.
- **Objetivos táctiles:** a 390 px los botones de acción de la tabla miden
  44 px de alto, los inputs del plan miden 44 px y los campos y botones del
  diálogo miden 44 px. En 1280 px los enlaces de acción de la tabla conservan
  la densidad de escritorio; el botón de cierre del diálogo mide 44 px.
- **Foco y Escape:** al abrir **Activar un mes** el foco inicial queda en
  `#dialogo-activar-pago-manual-referencia`; Escape cierra el diálogo y devuelve
  el foco al botón `solicitud-activar` que lo abrió. Al abrir **Descartar** el
  foco inicial queda en `#dialogo-descartar-solicitud-cancelar`; Cancelar
  devuelve el foco al botón `solicitud-descartar`. Un clic en el fondo del
  diálogo no lo cierra.
- **Aviso de monto distinto:** visible en 1280 y 390 px al cambiar el monto
  precargado de 47.000 a 45.000 COP, sin bloquear el envío.
- **Validación de referencia larga:** en 1280 px, pegar 501 caracteres y enviar
  deja el diálogo abierto y muestra el error inline de referencia de más de 500
  caracteres; el input no trunca el valor.
- **Suscripciones a 1100 px:** el `table-wrap` mide 694 px de ancho y su
  `scrollWidth` también es 694 px (`desborde_wrap: false`). La última columna y
  el enlace «Ver solicitud» quedan dentro del contenedor; el `aria-label`
  conserva conjunto y código.
- **Activación real:** al enviar el diálogo con la referencia `TRF-QA-330` y
  monto 47.000 COP, la página recargó, mostró el aviso de nueva vigencia, dejó
  el estado vacío de pendientes e incorporó el pago al historial; el pago
  histórico `TRF-HIST-330` se conservó.

## Alcance

La duplicidad de peticiones, la referencia duplicada por API, la idempotencia
directa de `activar_manual` y la ausencia de `prompt`, `confirm` y `alert` en el
flujo de pagos manuales quedan cubiertas por `tests/test_suscripciones.py` y
`tests/test_plataforma_uso_ui.py`. No se versionan la base de QA, el perfil de
Chrome ni capturas temporales.
