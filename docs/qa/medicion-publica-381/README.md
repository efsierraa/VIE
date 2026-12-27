# QA visual — medición pública con Google Tag Manager (#381)

Capturas tomadas en Chromium headless (Chrome 159) sobre la app real con una base
SQLite temporal `ignored/qa-381/qa.db`, servidor local en `http://127.0.0.1:8792` y
datos de ejemplo. Sin datos de producción. `medidas.json` guarda las mediciones,
las cookies y las peticiones observadas por CDP.

## Comportamiento comprobado

- **Sin decisión en `/`:** el aviso está visible; `document.cookie` está vacío; el
  `dataLayer` recibe `consent` con `ad_storage`, `ad_user_data`,
  `ad_personalization` y `analytics_storage` en `denied` antes de cargar
  `gtm.js?id=GTM-M8SMKDRH`. La etiqueta de Google Ads del contenedor hace su
  petición sin cookies (`gcs=G100`); no se crean `_ga`, `_gcl_au` ni cookies
  propias.
- **Aceptar:** guarda `vie_medicion=1` (en HTTPS `__Host-vie_medicion`), envía
  `consent update` con los cuatro valores en `granted`, oculta el aviso y anuncia
  «Medición aceptada.». Google crea entonces `_gcl_au` en el dominio actual.
- **Rechazar tras aceptar:** guarda `vie_medicion=0`, envía `consent update` en
  `denied`, oculta el aviso y borra `_gcl_au` del dominio actual. Al recargar
  persiste `vie_medicion=0`, el aviso sigue oculto y el `dataLayer` arranca en
  `denied`.
- **Reabrir preferencias:** el botón del pie vuelve a mostrar el aviso y enfoca
  «Aceptar medición»; `Escape` cierra el aviso y devuelve el foco al botón del pie.
- **Cookies de Google:** al rechazar tras aceptar se borran `_gcl_au`, `_ga` y las
  demás cookies de primer nivel visibles para JavaScript en el dominio actual y sus
  dominios padre, además de actualizar el consentimiento a `denied`. Las HttpOnly y las
  cookies de terceros no son accesibles desde `document.cookie`; no se tocan `CONSENT`
  ni `SOCS` de Google.
- **Sin medición:** `/login` y `/suscripcion/estado/token-inexistente` no tienen
  `medicion.js`, no muestran aviso y conservan la CSP con `script-src 'self'`.
  El 404 de la página con token inexistente es el esperado.
- **Condiciones:** `/condiciones#medicion` muestra la sección «Medición de visitas
  y cookies» en escritorio y móvil.
- **Errores:** 0 errores de consola, excepciones o violaciones CSP en las páginas
  con medición.
- **Red:** `gtm.js?id=GTM-M8SMKDRH` termina cargado y la etiqueta `AW-18659109268`
  envía `page_view`; no hay peticiones de Google en `/login` ni en la página con
  token.
- **Configuración:** el `<script>` de `medicion.js` lleva
  `data-gtm-contenedor="GTM-M8SMKDRH"`, `data-medicion-cookie="vie_medicion"` y
  `data-medicion-duracion="15552000"`; el JS no repite esos valores.

## Medidas

| Vista | Página | Avance | Medida del aviso | Botones | Desborde X |
|---|---|---|---|---|---:|
| 1280×900 | `/` | 0 | 920×168, `left=173`, `bottom=884` | 159×39, 160×39 | 0 |
| 1280×900 | `/suscribirse` | 0 | 920×168, `left=173`, `bottom=884` | 159×39, 160×39 | 0 |
| 1280×900 | `/condiciones#medicion` | 0 | 920×168, `left=173`, `bottom=884` | 159×39, 160×39 | 0 |
| 390×844 | `/` | 0 | 374×258, `left=8`, `bottom=836` | 169×44, 170×44 | 0 |
| 390×844 | `/condiciones#medicion` | 0 | 374×258, `left=8`, `bottom=836` | 169×44, 170×44 | 0 |
| 320×720 | `/` es | 0 | 304×350, `left=8`, `bottom=712` | 276×44, 276×44 | 0 |
| 320×720 | `/` en | 0 | 304×330, `left=8`, `bottom=712` | 276×44, 276×44 | 0 |
| 320×720 | `/` pt | 0 | 304×350, `left=8`, `bottom=712` | 276×44, 276×44 | 0 |
| 320×720 | `/` fr | 0 | 304×370, `left=8`, `bottom=712` | 276×44, 276×44 | 0 |

Las medidas están en `medidas.json` (`medidas.movil_320_*` y `escenarios`). En
escritorio `inner_width` incluye los 15 px del scrollbar vertical (1280) y
`scroll_width`/`client_width` miden el área de layout (1265); el desborde se calcula
como `scroll_width - client_width = 0` en todos los escenarios. `errores.condiciones_medicion`
corresponde al escenario `condiciones_medicion`, y `errores.movil_320_fr` a la medida del
mismo nombre.

## Capturas

| Captura | Medida | Qué muestra |
|---|---:|---|
| [landing-escritorio-1280-aviso.png](landing-escritorio-1280-aviso.png) | 1280×900 | Landing con el aviso visible, sin decisión. |
| [landing-escritorio-1280-aceptada.png](landing-escritorio-1280-aceptada.png) | 1280×900 | Landing después de aceptar: aviso oculto. |
| [landing-escritorio-1280-preferencias.png](landing-escritorio-1280-preferencias.png) | 1280×900 | Aviso reabierto desde «Preferencias de medición». |
| [landing-movil-390-aviso.png](landing-movil-390-aviso.png) | 390×844 | Aviso en móvil a 390 px. |
| [landing-movil-320-fr-aviso.png](landing-movil-320-fr-aviso.png) | 320×720 | Aviso en francés a 320 px, el texto más largo. |
| [suscribirse-escritorio-1280-aviso.png](suscribirse-escritorio-1280-aviso.png) | 1280×900 | Página de venta con el aviso sobre el formulario. |
| [condiciones-escritorio-1280-medicion.png](condiciones-escritorio-1280-medicion.png) | 1280×900 | Sección `/condiciones#medicion` en escritorio. |
| [condiciones-movil-390-medicion.png](condiciones-movil-390-medicion.png) | 390×844 | Sección `/condiciones#medicion` en móvil. |

`red` registra las peticiones de Google en el aterrizaje inicial de `/` y en las páginas
sin medición (`/login` y `/suscripcion/estado/...`); en los demás escenarios se midió el
estado de consentimiento, cookies y errores, no la lista completa de red. `errores` está
vacío en las páginas con medición; la única entrada es el 404 esperado de la navegación a
`/suscripcion/estado/token-inexistente`, con `url` y `status` en `medidas.json`.

## Límites de esta QA

- Chromium headless en Windows, sin dispositivos móviles reales ni Safari/Firefox.
- El navegador cargó el contenedor real `GTM-M8SMKDRH`; las etiquetas y respuestas
  de Google pueden cambiar del lado del contenedor.
- La exclusión de la app autenticada se cubrió con pruebas de pytest sobre
  `/acerca` y `/condiciones` con sesión de administración, no con captura de
  navegador.
