# QA visual — conversión de compra de Google Ads (#386)

Capturas tomadas en Chrome 159 headless con CDP sobre la app local
(`http://127.0.0.1:8792`), base SQLite temporal `ignored/qa-386/qa.db` y datos
sintéticos. Sin datos de producción y sin pagos reales de Mercado Pago.
`medidas.json` guarda las medidas de layout, el `dataLayer`, las peticiones de
Google, la CSP y los errores de consola.

## Comportamiento comprobado

- **Retorno de pago (escritorio 1280×900):** `/suscripcion/estado/<token>/pago`
  redirige a `/suscripcion/confirmada` (200) con la cookie HttpOnly
  `vie_confirmacion` (el valor no es visible en `document.cookie`; la página se
  sirve solo con esa cookie). La confirmación muestra «Pago aprobado» y el aviso
  de medición; el `<script>` de `medicion.js` lleva
  `data-compra-valor="50000"`, `data-compra-moneda="COP"` y
  `data-compra-transaccion="vie-suscripcion-1"`. Antes de aceptar no hay evento
  `vie_compra` en el `dataLayer` (sustituido en #397 por la orden directa
  `gtag('event', 'conversion', ...)`; ver `docs/medicion-publica.md`).
- **Aceptar en la confirmación:** guarda `vie_medicion=1`, actualiza el
  consentimiento a `granted`, oculta el aviso y publica una sola vez
  `{event: "vie_compra", value: 50000, currency: "COP", transaction_id:
  "vie-suscripcion-1"}`. Google crea `_gcl_au`.
- **Recarga:** la página sigue mostrando la confirmación y el `dataLayer`
  arranca con consentimiento concedido, pero `medicion.js` ya no tiene atributos
  `data-compra-*` y no hay evento `vie_compra`: la conversión no se repite.
- **Móvil 390×844:** el aviso de medición ocupa 374×338, los botones miden
  169×44 y 170×44 y no hay desborde horizontal. «Solo lo necesario» guarda
  `vie_medicion=0` y no publica `vie_compra`; al reabrir «Preferencias de
  medición» y aceptar, se publica una vez
  `{value: 50000, currency: "COP", transaction_id: "vie-suscripcion-2"}`.
- **Móvil 320×720 en francés (`fr-CA`):** el aviso mide 304×471, los botones
  276×44, sin desborde horizontal. El script lleva el valor de esa suscripción
  (`135000`) y no hay `vie_compra` antes de aceptar.
- **Página con token pendiente:** `/suscripcion/estado/<token>` no carga
  `medicion.js`, no hace peticiones a Google, conserva la CSP base
  (`script-src 'self'`) y el token permanece en la URL de esa página pública no
  medida.
- **Landing con medición aceptada:** carga GTM, guarda `vie_medicion=1` y crea
  `_gcl_au`, pero no publica `vie_compra` porque la landing no es una
  confirmación de compra.
- **Privacidad:** en la confirmación no aparecen el `checkout_token`, la
  Organización, el Conjunto, el usuario, los nombres ni el correo sintéticos en
  el HTML ni en la URL; `data_layer` solo recibe los tres campos de la compra.
- **Errores:** 0 errores de consola, excepciones o violaciones CSP en todos los
  escenarios; el contenedor `GTM-M8SMKDRH` carga con nonce y CSP de medición.

## Medidas

| Vista | Página | Desborde X | Aviso | Botones | `vie_compra` |
|---|---|---:|---|---|---|
| 1280×900 | `/suscripcion/confirmada` sin decisión | 0 | 920×208 en `top=676` | 159×39 y 160×39 | no (antes de aceptar) |
| 1280×900 | `/suscripcion/confirmada` aceptada | 0 | oculto | ocultos | sí, una vez, `50000 COP` |
| 1280×900 | recarga de la confirmación | 0 | oculto | ocultos | no |
| 390×844 | `/suscripcion/confirmada` sin decisión | 0 | 374×338 en `top=498` | 169×44 y 170×44 | no (antes de aceptar) |
| 390×844 | rechazada | 0 | oculto | ocultos | no |
| 390×844 | aceptada tras rechazo | 0 | oculto | ocultos | sí, una vez, `50000 COP` |
| 320×720 fr-CA | `/suscripcion/confirmada` sin decisión | 0 | 304×471 en `top=241` | 276×44 | no (antes de aceptar) |
| 1280×900 | `/suscripcion/estado/<token>` pendiente | 0 | no aplica | no aplica | no (sin `medicion.js`) |
| 1280×900 | `/` con aceptación | 0 | oculto | ocultos | no |

Las medidas completas están en `medidas.json`: `secreto_en_html` es una lista
(vacía si no apareció ningún secreto), `token_en_html` y `token_en_url` son
booleanos, `aviso_oculto` es booleano o `null` cuando la página no tiene aviso de
medición, `compra_valor` es el valor del atributo DOM como cadena (el `value` del
evento en `data_layer` es numérico) y `peticiones_total` cuenta todas las
peticiones de red de la página (incluidas las de Google listadas en
`peticiones_google`).

## Límites

- La QA se hizo sobre HTTP local; en producción HTTPS las cookies usan `Secure`
  y `__Host-vie_medicion`, comportamiento cubierto por las pruebas.
- No se abrió un pago real de Mercado Pago ni se probó el redirect del checkout
  real: el retorno se simuló navegando a `/suscripcion/estado/<token>/pago` con
  suscripciones activas y recientes sembradas en SQLite, como hace
  `tests/test_conversion_compra_386.py` para el resto de los estados.
- El contenedor `GTM-M8SMKDRH` todavía no tiene la etiqueta de conversión de
  Google Ads con la etiqueta `O6gYCLay1NUdEJTTrcFF` ni el disparador
  `vie_compra`. Por eso la QA verificó el evento en el `dataLayer` y la carga de
  GTM, no una petición de conversión a Google. En #397 `medicion.js` pasó a
  emitir la orden `gtag('event', 'conversion', ...)` directamente con la etiqueta
  de Google del contenedor; las capturas y medidas de esta carpeta corresponden a
  la implementación de #386.
- Solo Chrome headless en escritorio; no se probó en Safari, Firefox, Edge ni
  dispositivos móviles reales.
