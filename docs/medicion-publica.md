# Medición con Google Tag Manager en páginas públicas

El contenedor `GTM-M8SMKDRH` mide visitas y campañas de Google Ads en las páginas
públicas de `vie-app.co` sin exponer datos de residentes, visitantes, cuentas ni tokens.
La integración vive en `app/static/js/medicion.js`, `app/templates/_aviso_medicion.html`
y la CSP por ruta de `app/main.py`.

## Alcance y exclusiones

- Carga solo para visitantes sin sesión en `/`, `/suscribirse`, `/acerca` y `/condiciones`.
- No carga en la app autenticada, en `/login`, en `/suscripcion/estado/<token>` ni en
  `/suscribirse/verificar/<token>`.
- No lee campos de formulario, correos, nombres, usuarios, códigos de conjunto ni tokens.
- No usa conversiones mejoradas ni `unsafe-inline` ni `unsafe-eval`.
- Google recibe la IP, el user-agent, la URL pública y datos técnicos de la conexión;
  el mantenedor aceptó explícitamente esa condición (issue #381).

```mermaid
flowchart TD
  A[Anónimo en /, /suscribirse, /acerca o /condiciones] --> B[medicion.js con nonce]
  B --> C[Consent Mode v2 denegado por defecto]
  C --> D[gtm.js?GTM-M8SMKDRH en modo restringido]
  D --> E{¿Cookie vie_medicion?}
  E -->|Sin decisión| F[Aviso visible al pie]
  E -->|1| G[Consentimiento concedido]
  E -->|0| H[Consentimiento denegado]
  F -->|Aceptar medición| I[Cookie 1 y consent update granted]
  F -->|Solo lo necesario| J[Cookie 0, consent update denied y borrar cookies]
```

## Consentimiento

- `dataLayer` recibe `gtag('consent', 'default', ...)` con `ad_storage`,
  `ad_user_data`, `ad_personalization` y `analytics_storage` en `denied` antes de pedir
  `gtm.js`; el contenedor se carga igual para que Google Ads verifique la instalación.
- La cookie propia `vie_medicion` vale `1` (aceptado) o `0` (rechazado) durante 180 días,
  con `Path=/`, `SameSite=Lax` y `Secure` en HTTPS. En HTTPS se escribe como
  `__Host-vie_medicion`, que el navegador restringe a host-only y `Secure`, para que una
  cookie de un dominio padre no pueda suplantar la decisión; en HTTP local queda como
  `vie_medicion`.
- El aviso se abre desde el pie con «Preferencias de medición» y desde
  `/condiciones#medicion`. Al rechazar se actualiza el consentimiento y se borran las
  cookies de medición de Google visibles para JavaScript en el dominio actual y sus
  dominios padre; las HttpOnly y las cookies de dominios de terceros no son accesibles
  ni borrables desde el navegador. El borrado es best-effort y no toca cookies globales
  de Google como `CONSENT` o `SOCS`, que gestiona Consent Mode.
- Al rechazar se actualiza `consent` a `denied`; las etiquetas que GTM ya tenía en
  memoria dejan de guardar cookies y medir, y se recargan solo en la siguiente navegación.
  No se recarga la página automáticamente para no interrumpir al visitante.
- El estado se anuncia en `#medicion-estado` (`role="status"`, `aria-live="polite"`).

## CSP y carga del contenedor

- `app/main.py` marca la petición con `request.state.medicion = True` solo desde
  `_marcar_medicion_publica` y responde con una CSP que usa
  `script-src 'nonce-<aleatorio>' 'strict-dynamic'`.
- `medicion.js` se sirve con el nonce en `base.html` y lo copia al `<script>` de
  `googletagmanager.com`. El contenedor, la cookie y la duración viajan como
  `data-gtm-contenedor`, `data-medicion-cookie` y `data-medicion-duracion` en ese
  `<script>`, para no duplicar la configuración en el cliente. Las demás respuestas
  conservan la CSP original (`script-src 'self'`).
- La CSP de medición permite los dominios de red de Google Ads y Analytics en `img-src`,
  `connect-src` y `frame-src`, y mantiene `frame-ancestors 'none'`, `object-src 'none'`
  y `base-uri 'self'`.
- GTM propaga el nonce a las etiquetas que inyecta; no se usa `'unsafe-inline'`.

## Reglas para configurar el contenedor

- Configurar la etiqueta de Google Ads dentro de GTM, sin etiquetas HTML personalizadas.
- No crear variables de formulario, correo, usuario, conjunto, cédula ni conversiones
  mejoradas.
- La conversión de pago no está definida en este repositorio: requiere una señal sin
  tokens ni PII y va en un cambio aparte.
- El aviso y la sección `/condiciones#medicion` deben mantenerse si se agrega otra
  etiqueta o si cambia el contenedor.

## Verificación

- Las pruebas de `tests/test_medicion_publica.py` cubren rutas, nonce, CSP, ausencia en
  páginas autenticadas y con token, error de `/suscribirse` y traducción del aviso.
- `node --check app/static/js/medicion.js`.
- QA visual del aviso en escritorio y móvil, y de la sección en `/condiciones#medicion`.
