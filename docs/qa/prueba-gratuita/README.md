# QA — Prueba gratuita de 30 días (#308)

Estado: estructura y checklist listas; las capturas y mediciones las añade un
worker posterior. Todavía no hay capturas en este directorio.

## Objetivo

Verificar en la interfaz real, sobre una base aislada y sin producción, que la
prueba gratuita de 30 días se ofrece y se gestiona como describe
[`docs/suscripciones.md`](../../suscripciones.md): alta con prueba, cupo de 25
cuentas, exportaciones bloqueadas, avisos en la app, conversión a pago y baja al
día 30.

## Entorno de QA sugerido

- Base SQLite aislada bajo `ignored/qa-308/` con `VIE_ENFORCE_ADMIN_2FA=0`,
  `VIE_COOKIE_SECURE=0`, `VIE_RATE_LIMIT=0`, `VIE_DEV=1` y claves propias de QA.
- Semillas: un alta en prueba con 5 días restantes para capturar el aviso, una
  prueba vencida antes de la purga, un Conjunto pagado activo para comparar
  estados y la configuración `prueba_habilitada` encendida y apagada.
- Sesiones: superadministración para `/plataforma → Suscripciones`,
  administración del Conjunto en prueba para `/suscripcion` y `/admin`, y una
  sesión pública anónima para `/` y `/suscripcion/estado/<token>`.
- Viewports: 1280 × 1000 (escritorio) y 390 × 1200 (móvil), DPR 1.

## Capturas requeridas

| Archivo sugerido | Vista y estado | Qué debe mostrar |
|---|---|---|
| `landing-escritorio-1280.png`, `landing-movil-390.png` | `/` con prueba habilitada | Oferta de prueba gratuita de 30 días, cupo de 25 cuentas y qué pasa al día 30, sin promesa de correos. |
| `suscribirse-escritorio-1280.png`, `suscribirse-movil-390.png` | `/suscribirse` con prueba habilitada | Aviso de prueba y que el primer Conjunto se activa; adicionales del plan Organización pendientes. |
| `suscripcion-prueba-escritorio-1280.png`, `suscripcion-prueba-movil-390.png` | `/suscripcion` en prueba | Estado en prueba, días restantes, aviso de vencimiento, cupo 25, exportaciones bloqueadas y botones de pago. |
| `admin-prueba-escritorio-1280.png`, `admin-prueba-movil-390.png` | `/admin` en prueba | Tarjeta o bandera de prueba con aviso de vencimiento y enlace a `/suscripcion`. |
| `suscripcion-aviso-escritorio-1280.png`, `suscripcion-aviso-movil-390.png` | `/suscripcion` dentro de los días de aviso | Aviso visible de próximos días de fin; una solicitud manual pendiente indica que no detiene la baja. |
| `plataforma-suscripciones-escritorio-1280.png`, `plataforma-suscripciones-movil-390.png` | `/plataforma → Suscripciones` | Interruptor `prueba_habilitada`, duración, cupo, días de aviso y listado con estado de prueba. |
| `condiciones-escritorio-1280.png`, `condiciones-movil-390.png` | `/condiciones` | Duración, corte sin gracia, borrado al día 30, retención de hashes y excepción de respaldos/GitHub. |
| `estado-publico-escritorio-1280.png`, `estado-publico-movil-390.png` | `/suscripcion/estado/<token>` en prueba | Estado y vigencia visibles sin sesión y sin datos personales. |
| `prueba-vencida-escritorio-1280.png` | `/plataforma → Suscripciones` o `/suscripcion` | Estado prueba vencida o pendiente de purga y diferencia con la gracia de pago. |

## Checklist de aceptación

- [ ] Interruptor apagado: una alta pública nueva no activa prueba y muestra el
  flujo pendiente de pago existente.
- [ ] Interruptor encendido: el primer Conjunto y su administración quedan
  activos; los Conjuntos adicionales del plan Organización quedan pendientes e
  inactivos.
- [ ] El cupo de la prueba es de 25 cuentas totales y el aviso de límite es
  visible antes de alcanzarlo.
- [ ] Las exportaciones de datos del Conjunto están bloqueadas durante la prueba
  (botones deshabilitados o mensaje, según la pantalla).
- [ ] Los avisos de la prueba aparecen en `/suscripcion`, `/admin` y estado
  público; no se promete correo ni verificación de correo.
- [ ] El pago con Mercado Pago o la activación manual durante la prueba convierte
  el Conjunto y muestra la vigencia correcta; el mes pagado empieza en
  `max(hoy, fin_en)`.
- [ ] Un pago rechazado no abre gracia durante la prueba y una solicitud manual
  pendiente no oculta que la baja puede correr.
- [ ] Vencida la prueba, el acceso operativo queda bloqueado sin gracia y la
  administración conserva acceso a `/suscripcion` mientras el alta siga
  existiendo.
- [ ] Tras la purga, el alta desaparece de la app, los reportes y adjuntos
  locales no quedan accesibles y los Conjuntos pagados, en gracia, exentos o
  legados no se alteran.
- [ ] `/condiciones` y `/suscripcion` advierten del borrado y de la excepción de
  respaldos/GitHub.
- [ ] Paridad de textos en español, inglés, portugués y francés; sin
  desbordamiento horizontal a 1280 ni a 390 px; foco y `aria-live` presentes en
  los avisos.
- [ ] Capturas y mediciones se registran en `medidas.json` con fecha, rama,
  commit, navegador y viewports.

## Límites

- Las capturas se tomarán con un worker posterior sobre la rama integrada; este
  archivo solo define el alcance.
- La purga que borra el alta y los archivos de `VIE_FEEDBACK_DIR` se verifica con
  pruebas y base aislada; no se ejecuta sobre producción ni se usan secretos
  reales.
- Las excepciones de respaldos y adjuntos publicados en GitHub se documentan,
  pero su aprobación legal sigue pendiente del mantenedor.
