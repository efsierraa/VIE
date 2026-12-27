# Medición con Google Tag Manager en páginas públicas

El contenedor `GTM-M8SMKDRH` mide visitas, campañas y compras de Google Ads en las
páginas públicas de `vie-app.co` sin exponer datos de residentes, visitantes,
cuentas ni tokens. La integración vive en `app/static/js/medicion.js`,
`app/templates/_aviso_medicion.html`, la confirmación pública
`GET /suscripcion/confirmada` y la CSP por ruta de `app/main.py`.

## Alcance y exclusiones

- Carga solo para visitantes sin sesión en `/`, `/suscribirse`, `/acerca` y
  `/condiciones`.
- Carga en `GET /suscripcion/confirmada`, la confirmación pública de compra. Esa
  página no muestra Organización, Conjunto, usuario, correo ni precio: reutiliza la
  plantilla del estado con `user=None`, sin token y sin sondeo. Solo responde con
  la cookie firmada `vie_confirmacion` que emite el retorno del pago.
- No carga en la app autenticada, en `/login`, en `/suscripcion/estado/<token>`,
  en `/suscripcion/estado/<token>/pago` (el retorno de Mercado Pago redirige a la
  confirmación cuando corresponde, pero la página con token nunca mide) ni en
  `/suscribirse/verificar/<token>`.
- No lee campos de formulario, correos, nombres, usuarios, códigos de conjunto ni
  tokens de suscripción.
- No usa conversiones mejoradas ni `unsafe-inline` ni `unsafe-eval`.
- Google recibe la IP, el user-agent, la URL pública y datos técnicos de la
  conexión; el mantenedor aceptó explícitamente esa condición (issue #381). En la
  confirmación de compra, y solo con la medición aceptada, también recibe la orden
  `gtag('event', 'conversion', ...)` de Google Ads con el valor
  pagado, la moneda y el número interno de la suscripción (issues #386 y #397).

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
  K[Mercado Pago vuelve a /suscripcion/estado/&lt;token&gt;/pago] --> L{Pago vigente reciente y sin conversión}
  L -->|Sí| M[303 + cookie vie_confirmacion]
  M --> N[/suscripcion/confirmada sin token ni PII]
  N --> O[Primera vista marca conversion_google_en y expone data-compra-*]
  O --> P{¿Medición aceptada?}
  P -->|Sí| Q[gtag event conversion]
  P -->|No| R[Aviso de medición; al aceptar emite conversion]
  Q --> S[Etiqueta de Google del contenedor hacia Google Ads]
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
- La conversión de compra solo se emite con la medición aceptada (`vie_medicion=1`). Si
  la persona acepta estando en la confirmación de compra, `medicion.js` aplica el
  consentimiento y emite la orden `conversion` en ese momento. Si rechaza, no se emite.

## Conversión de compra

### Retorno de pago y confirmación

- `suscripciones.iniciar_pago_mercadopago` arma el `back_url` de Mercado Pago como
  `/suscripcion/estado/<checkout_token>/pago`. Esa ruta es la única que puede
  redirigir a la confirmación de compra; una activación manual no pasa por Mercado
  Pago y no se reporta como conversión de Google Ads.
- En esa ruta, antes de decidir, se sincronizan los cobros pendientes de Mercado Pago
  (`_sincronizar_cobro_pendiente`). Si el estado efectivo es de pago vigente
  (`activa` o `cancelada_al_final`), `periodo_inicio` está dentro de los últimos 30 días
  y `suscripciones.conversion_google_en` es nula, la respuesta es un `303` a
  `/suscripcion/confirmada` con la cookie firmada `vie_confirmacion`.
- Las visitas normales a `/suscripcion/estado/<token>` (incluso con `?manual=1`) siguen
  mostrando el estado público igual que antes y no redirigen.
- `vie_confirmacion` es una cookie HttpOnly, `SameSite=Lax`, `Path=/suscripcion`, con
  `Secure` cuando `VIE_COOKIE_SECURE=1`, válida por una hora y firmada con
  `VIE_SECRET` (`auth.create_confirmacion_compra`). Solo contiene el id interno de la
  suscripción; no es el `checkout_token` ni una credencial de acceso.
- `/suscripcion/confirmada` exige esa cookie. Sin cookie, con firma inválida, con una
  suscripción inexistente, si la suscripción ya no está vigente o si el pago tiene más
  de 30 días, redirige a `/suscribirse` sin exponer el `checkout_token`. En ningún caso
  mide en esos redirects.
- En la primera vista válida se marca `conversion_google_en` con un `UPDATE` condicional
  (`WHERE conversion_google_en IS NULL` y la misma ventana de 30 días y estado de pago
  vigente en el filtro), se refresca la suscripción y se agregan los datos de conversión
  a la plantilla. Las recargas muestran la confirmación sin repetir el evento. La página
  pasa `user=None` a la plantilla aunque el navegador tenga sesión: no muestra datos de
  cuenta y no emite `data-estado-url`.

### Datos y evento

| Atributo en `medicion.js` | Clave en `dataLayer` | Valor |
|---|---|---|
| `data-compra-valor` | `value` | `monto_cop` del primer pago registrado, o `suscripcion.precio_cop` si no hay pago; número entero en COP |
| `data-compra-moneda` | `currency` | `suscripcion.moneda` (`COP`) |
| `data-compra-transaccion` | `transaction_id` | `vie-suscripcion-<id>`; identificador interno no secreto para deduplicar |
| `data-compra-destino` | `send_to` | `AW-18659109268/O6gYCLay1NUdEJTTrcFF`; destino de la etiqueta de conversión «Purchase» |

El destino es un valor público por diseño: Google Ads lo incluye en el snippet de
evento y no es una credencial. Aparece en el HTML de la confirmación y en el
JavaScript; no se envía ningún dato de cuenta junto con él.

- `medicion.js` valida `valor` (`> 0` y sin más de dos decimales), `moneda` (tres letras
  mayúsculas), `transaccion` (1 a 64 caracteres `A-Z a-z 0-9 _ . : -`) y `destino`
  (`AW-<dígitos>/<etiqueta>`). Si algo no cuadra, avisa en consola y no emite la
  conversión.
- La orden que se emite es
  `gtag("event", "conversion", {send_to: "AW-18659109268/O6gYCLay1NUdEJTTrcFF", value: <número>, currency: "COP", transaction_id: "vie-suscripcion-<id>"})`.
  Solo se emite una vez por carga de página y solo con consentimiento aceptado.
- No se envían correos, nombres, usuarios, códigos de conjunto, `checkout_token` ni
  campos de formulario.

### Reglas de valor y límites

- El valor es el `monto_cop` del primer pago registrado de la suscripción
  (`PagoSuscripcion`, el primero por id). Si no hay fila de pago (datos de prueba o
  legado), usa `suscripcion.precio_cop`, que es el precio pactado al crear la
  suscripción. Con Mercado Pago el pago debe coincidir con `precio_cop`; en una
  activación manual con importe distinto se reporta el importe registrado.
- Solo cuenta la primera compra de cada suscripción. Renovaciones, cambios de plan y
  cobros recurrentes no generan una conversión nueva.
- El evento se dispara solo al volver de Mercado Pago por
  `/suscripcion/estado/<token>/pago` y llegar a la confirmación. Si el comprador nunca
  vuelve al sitio después de pagar, la compra queda confirmada en VIE pero no se
  reporta. Una activación manual no se reporta como conversión de Google Ads.
- La página de confirmación se marca al servirse una vez. Si la persona no aceptó la
  medición en esa vista y rechaza el aviso, no se publica el evento y una vista posterior
  no lo reintenta. Ampliar la cobertura a compradores que no vuelven exige conversiones
  offline por Google Ads API, fuera de este cambio.
- La atribución a Google Ads depende de las cookies del Google tag que el contenedor
  crea en las páginas públicas cuando la medición está aceptada.

## CSP y carga del contenedor

- `app/main.py` marca la petición con `request.state.medicion = True` solo desde
  `_marcar_medicion_publica` y responde con una CSP que usa
  `script-src 'nonce-<aleatorio>' 'strict-dynamic'`. La confirmación llama al helper con
  `user=None` después de validar la cookie y el estado.
- `medicion.js` se sirve con el nonce en `base.html` y lo copia al `<script>` de
  `googletagmanager.com`. El contenedor, la cookie, la duración y, en la confirmación,
  `data-compra-valor`, `data-compra-moneda` y `data-compra-transaccion` viajan como
  `data-*` en ese `<script>`, para no duplicar la configuración en el cliente. Las demás
  respuestas conservan la CSP original (`script-src 'self'`).
- La CSP de medición permite los dominios de red de Google Ads y Analytics en `img-src`,
  `connect-src` y `frame-src`, y mantiene `frame-ancestors 'none'`, `object-src 'none'`
  y `base-uri 'self'`.
- GTM propaga el nonce a las etiquetas que inyecta; no se usa `'unsafe-inline'`.

## Configuración del contenedor GTM

La etiqueta de Google con destino `AW-18659109268` ya está en el contenedor
`GTM-M8SMKDRH`. En la confirmación, `medicion.js` envía la orden
`gtag("event", "conversion", ...)` con el snippet de evento de Google Ads; no hace falta
crear en la interfaz de GTM una etiqueta de conversión ni un disparador de evento
personalizado. El repositorio no incluye scripts inline.

1. Mantener la etiqueta de Google con destino `AW-18659109268` en el contenedor.
2. No agregar una etiqueta de conversión en GTM para `O6gYCLay1NUdEJTTrcFF`: duplicaría
   el conteo de la orden que ya emite `medicion.js`.
3. Mantener el contenedor sin etiquetas HTML personalizadas, sin variables de formulario,
   correo, usuario, conjunto ni cédula, y **sin conversiones mejoradas** ni recopilación
   automática de datos proporcionados por el usuario.

## Verificación

- `tests/test_conversion_compra_386.py` cubre el retorno de pago, la cookie firmada,
  la ventana de 30 días, la deduplicación, el rechazo de cookie o suscripción no vigente,
  la ausencia de token y PII, el admin con sesión, el valor, la moneda y el destino, y el
  comportamiento de `medicion.js` con y sin consentimiento usando Node.
- `tests/test_medicion_publica.py` cubre rutas, nonce, CSP y ausencia en páginas
  autenticadas y con token.
- `node --check app/static/js/medicion.js`.
- QA visual en `docs/qa/conversion-compra-386/` con escritorio y móvil.
