# QA visual: formato QR/código de barras por conjunto (issue #248)

Comprobación en navegador real del cambio que mueve el formato de los códigos generados
de `users.formato_codigo` a `conjuntos.formato_codigo` y lo aplica a todos los roles del
conjunto. La captura del problema reportado fue `/residente` con el paquete `DBKTH7`
como código de barras mientras administración había elegido QR.

## Entorno y datos

- App local en `http://127.0.0.1:8138` con SQLite aislada
  `ignored/qa248/vie_qa_248.db`, `VIE_SECRET=qa-248-secret`,
  `VIE_ENFORCE_ADMIN_2FA=0`, `VIE_COOKIE_SECURE=0` y `VIE_RATE_LIMIT=0`.
- Navegador: Chrome `159.0.0.0` en Windows, controlado por Puppeteer/CDP. Viewports de
  `390 × 900`, `610 × 900` y `1100 × 900` CSS px, `deviceScaleFactor: 1`.
- Conjunto `qa248`: cuentas `admin_qa`, `guarda_qa` y `residente_qa`; visita activa
  `VIS248` (`dentro`), paquete de residente `DBKTH7` y paquete de no registrado `TRC248`,
  ambos `en_porteria`.
- **Antes** se capturó sobre `main` `a43cef6` con la columna vieja
  `users.formato_codigo = 'qr'` en `admin_qa`. **Después** se reinició la app con el
  código de la rama: la migración agregó `conjuntos.formato_codigo` y conservó `qr` para
  el conjunto. La base es la misma; no se editó a mano el formato entre fases.

## Capturas

Todas las capturas de las seis vistas existen a 390, 610 y 1100 px en `before/` y
`after/`:

| Vista | Antes | Después |
|---|---|---|
| `/cuenta` como administración | `before/cuenta-admin-{390,610,1100}.png` | `after/cuenta-admin-{390,610,1100}.png` |
| `/cuenta` como residente | `before/cuenta-residente-{390,610,1100}.png` | `after/cuenta-residente-{390,610,1100}.png` |
| `/residente`, paquete `DBKTH7` | `before/residente-paquete-{390,610,1100}.png` | `after/residente-paquete-{390,610,1100}.png` |
| `/guarda`, pase `VIS248` | `before/guarda-pase-{390,610,1100}.png` | `after/guarda-pase-{390,610,1100}.png` |
| `/guarda/paquetes`, pase `TRC248` | `before/paquetes-pase-{390,610,1100}.png` | `after/paquetes-pase-{390,610,1100}.png` |
| `/admin/historial`, paquete `TRC248` | `before/historial-paquete-{390,610,1100}.png` | `after/historial-paquete-{390,610,1100}.png` |
| Cambio real a barras desde la UI | — | `after/cuenta-admin-barras-390.png`, `after/residente-paquete-barras-390.png` |

El resumen versionado de las medidas principales está en [`resultados.json`](resultados.json)
(claves `antes`, `despues`, `responsivo` y `cambio_a_barras_interfaz`).

## Qué cambió en pantalla

| Vista / medida | Antes | Después |
|---|---|---|
| `/cuenta` administración: título y botón | «Formato de mis códigos» / «Guardar formato» | «Formato de los códigos del conjunto» / «Guardar formato del conjunto» |
| `/cuenta` administración: radios | `qr` marcado, `barras` sin marcar | `qr` marcado, `barras` sin marcar (la migración conservó la elección) |
| `/cuenta` residente: control | Sin radios ni botón de guardado | Sin radios ni botón de guardado |
| `/cuenta` residente: formato visible | Sin formato actual explícito | «Formato actual: QR» |
| `/residente` `DBKTH7`: imagen natural | `448 × 208` px, clase `pkg-qr formato-barras` (Code128) | `222 × 306` px, clase `pkg-qr` (QR) |
| `/residente` `DBKTH7`: imagen renderizada | `309 × 143,5` px a 390; `340 × 157,8` px a 610 y 1100 | `200 × 275,7` px en los tres anchos |
| `/guarda` `VIS248`: imagen natural | `448 × 208` px, clase `formato-barras` | `222 × 306` px, sin clase de barras |
| `/guarda` `VIS248`: imagen renderizada | `309 × 144,5` a 390; `340 × 158,9` a 610 y 1100 | `220 × 302,5` px en los tres anchos |
| `/guarda/paquetes` `TRC248`: imagen natural | `448 × 208` px, clase `formato-barras` | `222 × 306` px, sin clase de barras |
| `/guarda/paquetes` `TRC248`: imagen renderizada | `309 × 144,5` a 390; `340 × 158,9` a 610 y 1100 | `220 × 302,5` px en los tres anchos |
| `/admin/historial` `TRC248`: imagen natural | `222 × 306` px (QR, porque el formato se leía del admin) | `222 × 306` px (QR, ahora por el conjunto) |
| `/admin/historial` `TRC248`: imagen renderizada | `220 × 302,5` px | `220 × 302,5` px |

El historial de administración ya mostraba QR antes porque la lectura vieja era por
usuario; las pantallas de residente y guarda mostraban código de barras. Después de la
migración las tres vistas coinciden en QR.

## Interacción real con el selector

En `/cuenta` como `admin_qa`, a 390 px, se marcó el radio `barras` y se envió el
formulario. El aviso `role="status"` mostró «Formato del conjunto guardado: código de
barras.» y, tras recargar, el radio `barras` siguió marcado. Al abrir `/residente` con
`residente_qa`, la imagen de `DBKTH7` pasó a `pkg-qr formato-barras`, `448 × 208` px
naturales y `309 × 143,5` px renderizados. Luego se volvió a marcar `qr` desde la misma
pantalla y se verificó que el radio quedó restaurado.

## Responsive y objetivos táctiles

- `document.documentElement.scrollWidth` no superó el ancho disponible en ninguna de las
  36 capturas base: `desbordePagina` fue `false` en 390, 610 y 1100 px.
- En 390 y 610 px los botones de acción midieron `44` px de alto: Guardar contacto
  `158,8 × 44`, Guardar formato del conjunto `243,3 × 44`, Ver código `69,1 × 44`, Enviar
  por WhatsApp `186,4 × 44` y Descargar código `159 × 44`. En 1100 px conservan la altura
  natural de escritorio (33,2–40,2 px según el botón), porque la regla de 44 px de la app
  aplica hasta 700 px.
- El campo de formato usa `<fieldset>` con `<legend>`, `aria-describedby="formato-ayuda"` y
  un aviso `role="status"` con `aria-live="polite"`. Las pruebas comprueban que esos
  atributos están presentes y que los roles no administradores no reciben radios.

## Qué no se capturó

Las vistas no agregan listas ni estados vacíos nuevos. Se mantuvieron los estados
existentes de `/cuenta`, `/residente`, `/guarda`, `/guarda/paquetes` y
`/admin/historial`; las pruebas automáticas cubren el rechazo `403` para no
administradores, el `400` para un formato inválido y la persistencia del cambio.

## Verificación

- `python -m pytest -q`: `730 passed`, `3 warnings` (SQLite local).
- `node --check`: verde en `app/static/app.js`, `app/static/sw.js` y los 20 archivos de
  `app/static/js`.
- Capturas y métricas generadas con el script local no versionado
  `ignored/qa248/capture_qa.js`; el JSON versionado es
  [`resultados.json`](resultados.json).
