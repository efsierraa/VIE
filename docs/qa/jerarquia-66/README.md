# Capturas: jerarquía de encabezados (issue #66)

Comprobación a 390 × 844 y 610 × 844 (CSS) en Chromium headless, sobre una copia de
`vie_qa.db` con el conjunto Norte y las cuentas de QA. Se recorrieron `/guarda` como
`guarda_norte`, `/piscina` como `piscina_norte`, `/residente` como `res_norte` y
`/guarda/paquetes` como `guarda_norte`. Las capturas son de página completa para que
se vean todas las secciones.

| Captura | Qué muestra |
|---|---|
| `antes-guarda-390.png`, `despues-guarda-390.png` | A 390 px, la página abre con «Ingresos» en `h1`; después abre con «Portería». «Visitas activas» sigue en `h2` e «Ingresos de hoy» baja de `h1` a `h2`. |
| `antes-guarda-610.png`, `despues-guarda-610.png` | Lo mismo a 610 px: un solo `h1` y las dos secciones en `h2`. |
| `antes-piscina-390.png`, `despues-piscina-390.png` | A 390 px, «Ingresos de hoy» pasa de `h1` a `h2`; «En la piscina ahora» y «Registrar ingreso» ya estaban en `h2` y no cambian. |
| `antes-piscina-610.png`, `despues-piscina-610.png` | Lo mismo a 610 px. |
| `antes-residente-390.png`, `despues-residente-390.png` | A 390 px, la página abría con «Paquetes en portería» y repetía `h1` en «Nueva visita», «Mis visitas» y «Mis paquetes»; ahora abre con «Mi residencia» y esas cuatro secciones son `h2`. |
| `antes-residente-610.png`, `despues-residente-610.png` | Lo mismo a 610 px. |
| `antes-paquetes-390.png`, `despues-paquetes-390.png` | A 390 px, «No registrado (entrega con cédula)» deja de competir con «Entregar paquete»: pasa de `h2` a `h3` y se lee como subsección de la entrega. |
| `antes-paquetes-610.png`, `despues-paquetes-610.png` | Lo mismo a 610 px. |

## Jerarquía comprobada en el DOM

Con las páginas cargadas en el navegador, en este orden:

- `/guarda`: `h1` Portería; `h2` Visitas activas, Ingresos de hoy, Editar ingreso
  manual y Pase de la visita.
- `/piscina`: `h1` Piscina; `h2` En la piscina ahora, Registrar ingreso e Ingresos de
  hoy.
- `/residente`: `h1` Mi residencia; `h2` Paquetes en portería, Nueva visita, Mis
  visitas y Mis paquetes; `h3` Pase listo para enviar.
- `/guarda/paquetes`: `h1` Paquetes; `h2` Pendientes por entregar, Registrar paquete,
  Entregar paquete, Entregados hoy, Editar paquete (no registrado) y QR de reclamo del
  paquete; `h3` No registrado (entrega con cédula).

Las tarjetas ocultas de edición y de pase no se ven en las capturas, pero sus
encabezados están en el DOM y se abren con el mismo tamaño de sección.

## Verificación

- `rg -c '<h1'`: 1 en `guarda.html`, `piscina.html`, `residente.html` y
  `guarda_paquetes.html`.
- `pytest -q`: 283 pruebas, 2 avisos.
- `node --check` no aplica: el cambio no toca JavaScript.
