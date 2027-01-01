# QA visual — Venta, autoservicio Plan Organización y UX/UI `org_admin` (#475)

Inspección visual ejecutada contra el servidor aislado `tests/e2e/fixture_server.py` (SQLite temporal en `ignored/`, sin leer `.env` ni producción) en Chrome headless con dos viewports: escritorio (`1440×900`) y móvil (`375×812`).

## Resumen de verificación

- **Desbordamiento horizontal:** `0` en las 10 capturas (`scrollWidth === clientWidth` en `1440 px` y `375 px`).
- **Objetivos táctiles (`>= 44×44 px`):**
  - Botón accesible `Copiar` en `/cuenta` y `/suscripcion`: `70.9 × 44 px` (escritorio y móvil).
  - Botón `Operar este conjunto` en `/suscripcion`: `157.8 × 44 px` (escritorio y móvil).
  - Campos de entrada `#codigo-organizacion` y `input[name="conjunto"]` en móvil: `44 px` de alto.
- **Hallazgos visuales corregidos durante esta QA:**
  1. Especificidad CSS de `button.small` en `app/static/style.css`: los botones `Copiar` y `Operar este conjunto` heredaban subrayado y relleno compacto; se ajustaron con `button.small.copiar-boton, button.small.org-operar-btn` (sin subrayado, relleno `0.45rem 0.9rem`, borde verde) y se estiló `.copiar-inline code` sin quiebre de línea (`white-space: nowrap`) para que `org-organizacion-e2e-1` no se parta entre líneas.
  2. Cambio de Plan Conjunto a Plan Organización en `/suscribirse`: `app/static/js/suscripcion_plan.js` dejaba el valor visible del campo `Cantidad de conjuntos` en `1` aunque el mínimo del plan es `2`; ahora sube automáticamente a `2` al activar Plan Organización.

## Capturas

| Superficie | Escritorio (`1440×900`) | Móvil (`375×812`) | Qué se verificó |
| --- | --- | --- | --- |
| `/` (bloque Plan Organización) | ![Landing Plan Organización escritorio](01-landing-organizacion-desktop.png) | ![Landing Plan Organización móvil](01-landing-organizacion-mobile.png) | Copy comercial actualizado: una sola cuenta, un solo 2FA y selector rápido; contraste y legibilidad. |
| `/suscribirse` (Plan Organización) | ![Suscribirse Plan Organización escritorio](02-suscribirse-organizacion-desktop.png) | ![Suscribirse Plan Organización móvil](02-suscribirse-organizacion-mobile.png) | Sugerencia automática `org-administradora-norte`, `Cantidad de conjuntos` ajustada a `2`, sin desbordamiento. |
| `/login` (ayuda `org-...`) | ![Login ayuda org escritorio](03-login-org-hint-desktop.png) | ![Login ayuda org móvil](03-login-org-hint-mobile.png) | Pista explícita para administradores multi-conjunto (`org-...`) debajo del campo de código. |
| `/cuenta` (`org_admin`) | ![Cuenta org_admin escritorio](04-cuenta-org-admin-desktop.png) | ![Cuenta org_admin móvil](04-cuenta-org-admin-mobile.png) | Código `org-organizacion-e2e-1` en una línea y botón accesible `Copiar` (`70.9 × 44 px`). |
| `/suscripcion` (`org_admin`) | ![Suscripción org_admin escritorio](05-suscripcion-org-admin-desktop.png) | ![Suscripción org_admin móvil](05-suscripcion-org-admin-mobile.png) | Listado de conjuntos con botón `Operar este conjunto` (`157.8 × 44 px`), sin solapamientos ni desbordamiento. |
