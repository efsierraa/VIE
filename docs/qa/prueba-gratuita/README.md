# QA — Prueba gratuita de 30 días (#308)

Capturas, mediciones y auditoría UX/UI de la prueba gratuita de 30 días sobre una base SQLite aislada. La revisión se hizo en la rama `efsierraa/ux-verificacion`, partiendo de `efsierraa/prueba-gratuita-308` en `08e644e8`, y los cambios de interfaz quedaron en el commit `7380698552a10ac7cd37a43185fa39a374d584a6` (2026-12-22). No se usaron datos personales reales, secretos ni producción. La verificación de correo y los recordatorios por SMTP se añadieron después sobre el mismo flujo; su prueba local con un SMTP de captura cubrió alta sin tenant, enlace de un solo uso, login, tarjeta de prueba y bloqueo de exportación.

## Objetivo

Verificar en la interfaz real que la prueba gratuita se ofrece y se gestiona como describen [`docs/suscripciones.md`](../../suscripciones.md) y el issue #308:

- alta pública con verificación de correo antes de activar la prueba para el primer Conjunto;
- cupo de 25 cuentas y exportaciones bloqueadas durante la prueba;
- avisos en la app, verificación de correo y recordatorios por SMTP;
- corte en `fin_en` sin periodo de gracia;
- conversión a pago antes de la purga y baja al día 30;
- panel `/plataforma → Suscripciones` con interruptor y parámetros de prueba;
- textos coherentes en los cuatro catálogos (`es`, `en`, `pt`, `fr`) y sin desbordamiento horizontal.

## Entorno de QA

- Base SQLite aislada en `ignored/qa-308/qa.db` (ignorada por git y eliminada al terminar la QA), `VIE_FEEDBACK_DIR=ignored/qa-308/feedback`.
- Variables de la ejecución: `VIE_ENFORCE_ADMIN_2FA=0`, `VIE_COOKIE_SECURE=0`, `VIE_RATE_LIMIT=0`, `VIE_DEV=1`, `VIE_SECRET`, `VIE_PII_KEY`, `VIE_CREDENTIALS_KEY` y `VIE_PRUEBA_HMAC_KEY` inventadas solo para QA; `VIE_SOPORTE_EMAIL=soporte-qa@example.test`, `VIE_PRUEBA_HABILITADA=1`, `VIE_PRUEBA_DIAS=30`, `VIE_PRUEBA_LIMITE_USUARIOS=25`, `VIE_PRUEBA_DIAS_AVISO=5`. La variable real del correo de soporte es `VIE_SOPORTE_EMAIL`; no existe `VIE_SUSCRIPCION_EMAIL`.
- Servidor local: `uvicorn` en `http://127.0.0.1:8791` sobre la base de QA, sin tocar otros servicios.
- Navegador: Chrome/159.0.8154.113 headless controlado por Chrome DevTools Protocol, DPR 1, `prefers-reduced-motion: reduce`; viewports 1280 × 1000 y 390 × 1200.

### Semillas y estados

Los scripts se crearon en `ignored/qa-308/` (no versionados) y se ejecutaron después del arranque del servidor, porque el barrido de arranque purga las pruebas vencidas:

| Alta | Conjunto / código | Estado | Detalle |
|---|---|---|---|
| Superadministración `qa_jefe` (`plataforma`) | — | activa | acceso a `/plataforma → Suscripciones` |
| `admin_prueba` (`admin_prueba@example.test`) | Parque Central / `parqueqa` | prueba activa | 20 días restantes, cupo 25, 3 cuentas |
| `admin_aviso` (`admin_aviso@example.test`) | Los Robles / `roblesqa` | prueba por vencer | 5 días restantes y solicitud de pago manual pendiente |
| `admin_vencida` (`admin_vencida@example.test`) | Mirador Azul / `miradorqa` | prueba vencida sin purgar | `fin_en` hace 5 días |
| `admin_pagado` (`admin_pagado@example.test`) | Prado Verde / `pradoqa` | pago activo | suscripción manual activa para comparar estados |
| `admin_purga` (`admin_purga@example.test`) | Purga Norte / `purgaqa` | prueba vencida purgada | alta temporal para ejecutar la purga real y conservar su token |

La configuración global de suscripciones se creó con `prueba_habilitada=1`, `prueba_dias=30`, `prueba_limite_usuarios=25`, `prueba_dias_aviso=5`, precio 50.000 COP, límite pagado 10.000 y 5 días de gracia.

### Pasos reproducibles

1. Crear las tablas con `_ensure_schema()` usando la URL SQLite de `ignored/qa-308/qa.db`.
2. Arrancar `uvicorn` en `127.0.0.1:8791` con las variables de QA.
3. Ejecutar el seed de `ignored/qa-308/seed.py` (superadmin, altas y estados de la tabla anterior).
4. Recorrer `/`, `/suscribirse`, `/suscripcion`, `/admin`, `/admin/historial`, `/plataforma`, `/condiciones`, `/suscripcion/estado/<token>` y `/login` con las sesiones reales de cada rol.
5. En cada vista, esperar fuentes e imágenes, aplicar el viewport y capturar la zona objetivo con `Page.captureScreenshot`; medir `scrollWidth`, `clientWidth`, `scrollHeight` y `body.scrollWidth`.
6. Tras las capturas, crear el alta `purgaqa`, ejecutar `purgar_pruebas_vencidas` y capturar `/suscripcion/estado/token-qa-prueba-purga-308-abcdef123456`.
7. Detener el servidor y eliminar la base, perfiles de Chrome y scripts de QA de `ignored/`.

## Capturas

Todas están en español, en escritorio 1280 × 1000 y móvil 390 × 1200; el sufijo indica viewport.

| Archivo | Vista y estado | Qué muestra |
|---|---|---|
| `landing-escritorio-1280.png`, `landing-movil-390.png` | `/` con prueba habilitada | Tarjeta de oferta con 30 días, cupo 25, borrado al día 30, primer Conjunto vs adicionales, sin promesa de correo y CTA con contraste corregido. |
| `suscribirse-escritorio-1280.png`, `suscribirse-movil-390.png` | `/suscribirse` con prueba | Aviso de prueba, cupo, borrado, creación del primer Conjunto y administración. |
| `suscribirse-organizacion-escritorio-1280.png`, `suscribirse-organizacion-movil-390.png` | `/suscribirse` con plan Organización | Selector de cantidad y aviso de que solo el primer Conjunto entra en la prueba. |
| `suscripcion-prueba-escritorio-1280.png`, `suscripcion-prueba-movil-390.png` | `/suscripcion` en prueba | Días restantes, fecha de fin, cupo 25, exportaciones bloqueadas, conversión y pago. |
| `suscripcion-prueba-organizacion-escritorio-1280.png`, `suscripcion-prueba-organizacion-movil-390.png` | `/suscripcion` en prueba, plan Organización | Aviso de adicionales pendientes añadido en la tarjeta del plan. |
| `suscripcion-aviso-escritorio-1280.png`, `suscripcion-aviso-movil-390.png` | `/suscripcion` a 5 días del fin | Tarjeta en rojo y aviso de vencimiento próximos. |
| `suscripcion-aviso-manual-escritorio-1280.png`, `suscripcion-aviso-manual-movil-390.png` | `/suscripcion` con solicitud manual pendiente | Aviso de que el pago manual debe aprobarse antes de `fin_en` y estado de la solicitud. |
| `admin-prueba-escritorio-1280.png`, `admin-prueba-movil-390.png` | `/admin` en prueba | Banda de días restantes con enlace a `/suscripcion`. |
| `admin-historial-prueba-escritorio-1280.png`, `admin-historial-prueba-movil-390.png` | `/admin/historial` en prueba | Aviso de exportación bloqueada en lugar del formulario de exportación. |
| `plataforma-suscripciones-escritorio-1280.png`, `plataforma-suscripciones-movil-390.png` | `/plataforma → Suscripciones` | Interruptor, días de prueba, cupo, días de aviso, ayuda de rangos, guardar y solicitud pendiente. |
| `plataforma-lista-escritorio-1280.png`, `plataforma-lista-movil-390.png` | `/plataforma → Suscripciones` | Listado con estados pagado, prueba vencida, prueba activa y solicitud manual pendiente. |
| `condiciones-escritorio-1280.png`, `condiciones-movil-390.png` | `/condiciones` | Duración, cupo, exportaciones, conversión, borrado al día 30 y retención de hashes. |
| `estado-publico-escritorio-1280.png`, `estado-publico-movil-390.png` | `/suscripcion/estado/<token>` en prueba, sin sesión | Estado, fin de prueba y días restantes; sin organización, conjunto, cuenta ni precio. |
| `login-escritorio-1280.png`, `login-movil-390.png` | `/login` | Ayuda de soporte y enlace de alta con la mención de prueba según la configuración. |
| `prueba-vencida-escritorio-1280.png`, `prueba-vencida-movil-390.png` | `/suscripcion` con prueba vencida | Tarjeta de prueba terminada, botón de pago, cupo de la prueba y aviso del siguiente barrido. |
| `estado-publico-vencida-escritorio-1280.png`, `estado-publico-vencida-movil-390.png` | `/suscripcion/estado/<token>` vencida, sin sesión | Estado `prueba_vencida`, sin acceso y sin datos personales. |
| `suscripcion-pagada-escritorio-1280.png`, `suscripcion-pagada-movil-390.png` | `/suscripcion` pagada | Comparación con suscripción activa y vigencia pagada. |
| `cuenta-purgada-escritorio-1280.png`, `cuenta-purgada-movil-390.png` | `/suscripcion/estado/<token>` tras la purga real | Página pública de enlace ya inexistente con el correo de soporte configurado. |

## Mediciones

`medidas.json` registra las 36 capturas con `archivo`, `ruta`, `viewport`, `scroll_width`, `client_width`, `scroll_height`, `body_scroll_width` y `overflow`, además de la metadata de fecha, rama, commit, servidor, navegador, protocolo y `paginas` (lista de rutas capturadas).

Resultado: **36 de 36 capturas sin desbordamiento horizontal del documento**. En todas, `scroll_width === client_width` y `body_scroll_width === client_width` a 1280 y a 390 px; `overflow` es `false`. Las tablas anchas de `/plataforma` y del historial de pagos quedan dentro de `.table-wrap` con desplazamiento interno; no ensanchan la página.

## Estados y verificaciones cubiertas

- Prueba activa normal, por vencer a 5 días, vencida sin purgar y purgada; suscripción pagada activa.
- Solicitud de pago manual pendiente en una prueba por vencer.
- Interruptor de prueba encendido y apagado en `/plataforma` con guardado real por `PATCH`: con la prueba apagada, `/` y `/suscribirse` dejan de ofrecerla y `/login` muestra «Crear cuenta»; al encenderla vuelven a mostrarla. La comprobación se hizo con Chrome/HTTP contra el servidor local, sin captura porque es un estado transitorio de configuración.
- Exportación bloqueada: aviso en `/admin/historial`, bloqueo HTML 403 en `/admin/exportar` y en la exportación del asistente (comprobado por `tests/test_prueba_gratuita.py`).
- Purga real en base de QA: `purgar_pruebas_vencidas` eliminó las dos pruebas vencidas (`pruebas=2`, `conjuntos=2`, `organizaciones=2`, `suscripciones=2`, `usuarios=2`, `elegibilidades_actualizadas=2`) y el token purgado respondió 404 con la página pública «No encontramos esta suscripción» y el correo `soporte-qa@example.test`.

## Hallazgos y correcciones

| Severidad | Hallazgo y evidencia | Corrección en la rama |
|---|---|---|
| Media | El CTA de las tarjetas finales de `/` heredaba el botón blanco del hero sobre fondo blanco: «Empezar prueba gratuita de 30 días» y «Suscribir mi conjunto» se veían como texto sin botón. | `app/static/style.css:4177` define fondo verde y texto blanco para `.landing-final .landing-cta`; se recapturó `landing-*.png`. |
| Media | `/plataforma` permitía `1..365` días y `0..365` días de aviso, mientras el backend valida `1..90` y que el aviso no supere la duración (`app/suscripciones.py:302-333`); el error decía `0..365`. | `app/templates/plataforma.html:598-607` ajusta `min`/`max`, añade ayuda y `aria-describedby`; `app/static/js/suscripcion_plataforma.js:165` valida aviso ≤ días; `app/i18n/es.json:291-293,371` alinea los mensajes en los cuatro idiomas. |
| Media | `/suscripcion/estado/<token>` en prueba y vencida mostraba la ceja «Pago en proceso», aunque no había pago en curso. | `app/templates/suscripcion_estado.html:37` usa `suscripcion.estado_pagina.eyebrow_prueba` («Prueba gratuita»); clave añadida en los cuatro catálogos (`es.json:205`). |
| Media | `/suscripcion` con prueba vencida mostraba «Usas 1 de 10.000 cuentas permitidas» porque `resumen.limite_efectivo` vuelve al límite pagado al vencer. | `app/templates/suscripcion.html:128-134` usa el cupo guardado en la prueba para ese estado y la clave `suscripcion.prueba_vencida_cuentas` (`es.json:154`). |
| Media | En `/plataforma`, los errores de validación del formulario usaban `avisarEnPagina`: aparecían con estilo verde de éxito y desplazaban la vista; los chips del resumen quedaban viejos tras guardar. | `app/static/js/suscripcion_plataforma.js:38,77,165,192` separa `avisarError` con `mostrarErrorEnPagina` (sin desplazar), valida en cliente y actualiza los chips `data-resumen`; `plataforma.html:565` agrega `novalidate`. Verificado en Chrome: error `alert error` + `role=status`, foco en el campo inválido, chips actualizados tras guardar. |
| Baja | La tarjeta del plan Organización en `/suscripcion` no advertía que los adicionales quedan pendientes durante la prueba. | `app/templates/suscripcion.html:145` reutiliza `suscribirse.plan_prueba_aviso` en prueba activa y vencida. |
| Baja | El texto de solicitud manual prometía «Te contactaremos», aunque el backend no envía aviso automático (`app/suscripciones.py`, flujo manual). | `app/i18n/es.json:160,180` y sus pares en inglés, portugués y francés describen la revisión y activación por superadministración. |
| Baja | `/login` decía siempre «Crear cuenta o empezar prueba» aunque la prueba estuviera deshabilitada. | `app/templates/login.html:19` y `app/routers/web.py:917-928,1003-1016` pasan `prueba_habilitada` y usan `login.ir_suscribirse_sin_prueba` cuando está apagada. |
| Baja | La página pública de suscripción no encontrada ignoraba el correo de soporte configurado y mostraba el valor por defecto. | `app/routers/web.py:1793-1806` pasa `email_soporte` de la configuración; verificado en `cuenta-purgada-*.png` con `soporte-qa@example.test`. |
| Baja | El botón «Ir a iniciar sesión» de la página pública era redundante. | `suscripcion.estado_pagina.ir_login` se actualizó a «Iniciar sesión» en los cuatro idiomas. |

## Chequeos ejecutados

- `node --check app/static/js/suscripcion_plataforma.js` → `js_ok`.
- `python -m pytest tests/test_idiomas.py -q` → **67 passed**.
- `python -m pytest tests/test_prueba_gratuita.py -q` → **22 passed**.
- `python -m pytest tests/test_suscripciones.py -q` → **35 passed**.
- Comprobación CDP del formulario de `/plataforma`: días 120 y aviso mayor que duración muestran error accesible y foco; apagar el interruptor actualiza el chip a «Prueba deshabilitada» y oculta la prueba en `/` y `/suscribirse`; encenderlo la restaura.
- Purga real aislada y captura de la página pública del token purgado.

## Límites y pendientes fuera de esta rama

- **No se capturó el flujo de pago real de Mercado Pago ni la activación manual en `/plataforma`**: no hay credenciales de Mercado Pago en la QA y no se tocó producción. La conversión, el pago rechazado sin gracia y la activación manual están cubiertos por `tests/test_prueba_gratuita.py`; las capturas muestran el estado pagado de comparación y la solicitud manual sembrada.
- **`/condiciones` no menciona las excepciones de respaldos y adjuntos de GitHub**: `docs/suscripciones.md:137-141` describe esas excepciones y `docs/suscripciones.md:157` dice que `/condiciones` advierte que una solicitud manual pendiente no detiene la baja; el texto visible actual (`app/i18n/es.json:330` y equivalentes) omite las excepciones y no explicita la solicitud pendiente. No se editó porque el alcance legal está pendiente de decisión del mantenedor (`docs/suscripciones.md:139-141`); requiere actualizar los cuatro catálogos y la documentación en una tarea de producto.
- **Límite efectivo en backend al vencer**: `app/suscripciones.py:500-502` devuelve `limite_efectivo = reg.limite_usuarios` (10.000) para `prueba_vencida` en lugar del cupo de la prueba. La interfaz lo corrige para la tarjeta de `/suscripcion`, pero otros consumidores del resumen verían el límite pagado. Propuesta: usar `prueba.limite_usuarios` cuando `prueba_sin_cerrar` sea verdadera (incluye `prueba` y `prueba_vencida`) y actualizar la aserción de `test_expiracion_exacta_en_fin_en_y_gestion_de_pago`.
- **Exportación del asistente en prueba**: el backend responde HTML 403 con el aviso (`app/routers/api.py:5932,5577`), pero `app/static/js/admin_asistente.js:506` intenta leer JSON y muestra el error genérico; la pantalla tampoco avisa antes de intentar exportar. Propuesta: pasar `prueba_aviso` a la vista y deshabilitar o advertir en la tarjeta de exportación, o mostrar el texto del HTML de error. No se cambió porque `/admin/asistente` no forma parte de las pantallas de esta QA.
- **Tabla de `/plataforma`**: las columnas de acciones quedan dentro de `.table-wrap` con desplazamiento horizontal interno; no desbordan el documento, pero en 1280 el encabezado «Acciones» se recorta visualmente. Es comportamiento previo de la tabla y se puede revisar en una mejora aparte.
- **Días de la tarjeta de prueba**: `suscripcion.html` usa `config.prueba_dias` para el título y la explicación de borrado; si la configuración cambia durante una prueba ya iniciada, el texto usaría la duración nueva y no la del alta. No se modificó el contrato de datos.
- **Banda de prueba en otras pantallas de admin**: la banda de `base.html` se pasa en `/admin` y `/admin/historial`; no se añadió a todas las subpantallas de administración.
- **Respaldo y limpieza**: los archivos de `ignored/qa-308/` (seed, capturas CDP, base SQLite y perfiles de Chrome) no se versionan y se eliminaron al terminar.
