# QA: leyenda de códigos con acentos (issue #310)

Comprobación visual de la tarjeta **Código de reclamo del paquete** en
`/guarda/paquetes` con la leyenda «Código: MAFH6E» correctamente acentuada, tras
empaquetar `DejaVuSans-Bold.ttf` y traducir la etiqueta de la leyenda.

## Entorno y datos

- App local en `http://127.0.0.1:8131` con SQLite aislada:
  `VIE_DATABASE_URL=sqlite:///./ignored/qa-310/vie_qa_310.db`.
- Variables de QA: `VIE_SECRET=qa-leyenda-310-secret`, `VIE_ENFORCE_ADMIN_2FA=0`,
  `VIE_COOKIE_SECURE=0`, `VIE_RATE_LIMIT=0`, `VIE_ENV=qa`; las credenciales de
  correo, WhatsApp, pagos y wiki se dejaron vacías en el proceso para no usar estado del
  host. No se leyó `.env` ni se tocó producción.
- Base creada con `app.main.preparar_esquema()` y datos cargados por ORM: conjunto
  `norte`, cuenta `guarda_norte` (rol `guarda`, clave de QA `clave123`), residente
  `res_norte` y paquete de tercero `qa-310-paquete-acentos` con código corto
  `MAFH6E`, torre `2`, apto `201`, estado `en_porteria`.
- Navegador: Chromium headless de omp, `deviceScaleFactor=1`, ventanas de 390×844 y
  1100×900 CSS px. Capturas con `page.screenshot` tras pulsar **Ver código** en la fila
  del paquete y desplazar la tarjeta `#pkg-pase-card` al inicio de la ventana.

## Capturas

- [`paquete-390.png`](paquete-390.png): 390×844 px; tarjeta completa, leyenda
  «Código: MAFH6E» y texto visible `Código: MAFH6E`. Ancho de página sin desborde
  (`scrollWidth=390`), imagen natural de 448×208 px y sin errores de consola.
- [`paquete-1100.png`](paquete-1100.png): 1100×900 px; la misma tarjeta en escritorio,
  `scrollWidth=1100`, sin errores de consola.

## Antes y después

[`leyenda-antes-despues.png`](leyenda-antes-despues.png) compara la leyenda del pase:

- **Antes**: el mismo generador forzado al respaldo `ImageFont.load_default(size=19)`
  (Aileron, sin glifos acentuados) produce «C□digo: MAFH6E».
- **Después**: el PNG recibido de `GET /api/packages/qa-310-paquete-acentos/pass` en la
  app real dibuja «Código: MAFH6E» con la fuente empaquetada.

En Windows local las fuentes del sistema (Arial) tapan el fallo original. Para reproducir
el caso sin fuentes del sistema, la prueba
`tests/test_codigos_generados.py::test_leyenda_usa_fuente_empaquetada_si_falla_la_del_sistema`
rechaza toda ruta no absoluta o inexistente en `ImageFont.truetype`, limpia la caché de
`_fuente_leyenda()` y comprueba que la fuente cargada es
`app/static/fonts/DejaVuSans-Bold.ttf`, que `ó`, `ñ`, `ã`, `ç` y el resto de letras
acentuadas no comparten la máscara de `\uffff`, y que `qr_pase_data_uri` y
`barcode_pase_data_uri` usan esa misma fuente.

## Iconos PWA regenerados

`scripts/make_icons.py` ahora elige primero la fuente empaquetada. Al regenerar, los PNG
versionados cambiaron respecto a la generación previa con Arial en Windows: 3435 píxeles
distintos en 192 px y 22716 en 512 px. El cambio es solo tipográfico («VIE» pasa a
DejaVu Sans Bold, la misma fuente de las leyendas), por lo que se conserva la nueva
generación para que el resultado no dependa del sistema operativo:

- [`icon-192-antes.png`](icon-192-antes.png) y [`icon-192-despues.png`](icon-192-despues.png)
- [`icon-512-antes.png`](icon-512-antes.png) y [`icon-512-despues.png`](icon-512-despues.png)
