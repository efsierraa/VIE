# Librerías QR autoalojadas

Estos archivos se sirven desde el mismo origen para que la CSP no necesite
`https://cdn.jsdelivr.net` en `script-src`. Son copias exactas de las versiones
fijadas en jsDelivr; los avisos de licencia viven en los archivos
`LICENSE-*.txt` de este directorio.

| Archivo | Paquete | Versión | Licencia | Origen | SRI SHA-384 |
|---|---|---|---|---|---|
| `html5-qrcode.min.js` | `html5-qrcode` | 2.3.8 | Apache-2.0 | `https://cdn.jsdelivr.net/npm/html5-qrcode@2.3.8/html5-qrcode.min.js` | `sha384-c9d8RFSL+u3exBOJ4Yp3HUJXS4znl9f+z66d1y54ig+ea249SpqR+w1wyvXz/lk+` |
| `jsQR.js` | `jsqr` | 1.4.0 | Apache-2.0 | `https://cdn.jsdelivr.net/npm/jsqr@1.4.0/dist/jsQR.js` | `sha384-b5Ya4Bq3qCyz39m2ISh+4DxjAIljdeFwK/BsXLuj9gugaNwAcj/ia15fxNZL9Nlx` |

`app/templates/_recursos_qr.html` expone las URLs versionadas con `estatico()` en
las etiquetas `<meta name="vie-html5-qrcode">` y `<meta name="vie-jsqr">`; solo lo
incluyen las plantillas que cargan los escáneres. `app/static/js/recursos_estaticos.js`
resuelve esas URLs del mismo origen y `identificacion.js` y `porteria.js` cargan las
librerías de forma diferida cuando abren la cámara.
