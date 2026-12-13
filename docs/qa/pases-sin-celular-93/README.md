# Capturas: pases por WhatsApp sin celular (issue #93)

Comprobación a 390 × 844 y 610 × 844 (CSS) en Chrome headless, sobre una copia de
`vie_qa.db` con el conjunto Norte y las cuentas `res_norte` y `guarda_norte`. La visita
`27XF9X` y el paquete `SEAA9H` se crearon desde la interfaz sin celular
(`visitor_celular` y `tercero_celular` en `NULL`).

## Capturas

| Captura | Qué muestra |
|---|---|
| `residente-pase-sin-celular-390.png`, `-610.png` | `/residente`: pase recién generado sin celular. **Enviar por WhatsApp** visible junto a **Descargar QR**; a 390 px los botones se apilan en dos líneas y la fila no desborda. |
| `residente-verqr-sin-celular-390.png` | El mismo pase abierto con **Ver QR** en «Mis visitas», también sin celular y con el botón visible. |
| `guarda-paquete-sin-celular-390.png`, `-610.png` | `/guarda/paquetes`: paquete de un no registrado sin celular. El registro muestra el QR y **Enviar por WhatsApp**; a 390 px los botones se apilan. |
| `guarda-pase-sin-celular-390.png` | Tarjeta **QR de reclamo** abierta con **Ver QR**, sin celular, con el botón visible. |

## Medición

Cada fila de acciones se midió contra su propia caja (`scrollWidth` frente a
`clientWidth`); el botón siempre quedó visible y sin la clase `hidden`.

| Pantalla | Ancho | `documentElement.scrollWidth` | Fila: contenido / visible | Botón |
|---|---:|---:|---:|---|
| Pase de visita | 390 | 390 | 324 / 324 | 186 × 37 |
| Pase de visita | 610 | 610 | 544 / 544 | 186 × 37 |
| Ver QR de visita | 390 | 390 | 324 / 324 | 186 × 37 |
| Registro de paquete | 390 | 390 | 324 / 324 | 186 × 37 |
| Registro de paquete | 610 | 610 | 544 / 544 | 186 × 37 |
| QR de reclamo | 390 | 390 | 324 / 324 | 186 × 37 |

A 390 px la fila mide 87 px de alto porque los dos botones se apilan; a 610 px mide
40 px y quedan en una línea.

## Respaldo de compartir

Chrome headless no ofrece hoja de compartir, así que `navigator.canShare` se forzó a
`false` para recorrer el respaldo. En los tres botones probados (pase de visita,
registro de paquete y QR de reclamo) se descargó el PNG con la leyenda y se copió el
texto completo:

- Visita: `pase-vie-27XF9X.png`, texto con visitante, asunto, destino y código.
- Paquete: `paquete-vie-SEAA9H.png`, texto con destinatario, código y la instrucción de
  presentar el QR y la cédula.

El aviso de respaldo apareció en los tres casos. No se abrió `wa.me` ni se envió un
mensaje solo de texto.

## Verificación

- `node --check app/static/js/residente.js app/static/js/guarda_ingresos.js app/static/js/guarda_paquetes.js`.
- `pytest -q`: 303 pruebas, 2 avisos.
