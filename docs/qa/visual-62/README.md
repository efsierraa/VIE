# Capturas: códigos dentro de textos (issue #62)

Comprobación a 390 × 844 y 610 × 844 (CSS) en Chromium headless, sobre una copia de
`vie_qa.db` con el conjunto Norte y las cuentas de QA. La invitación se generó desde
`/plataforma` con `jefe`; al crearla, `admin_norte` quedó pendiente y perdió el segundo
factor, así que las pantallas de administración se revisaron con `admin_sur`.

| Captura | Qué muestra |
|---|---|
| `antes-invitacion-390.png`, `despues-invitacion-390.png` | `/invitacion/{token}` a 390 px: antes el paréntesis abría una línea, el código iba en otra y `).` quedaba suelto; después, «Cuenta admin_norte · conjunto Conjunto Norte, código norte.» se lee en dos líneas, sin paréntesis. |
| `antes-invitacion-610.png`, `despues-invitacion-610.png` | Lo mismo a 610 px. |
| `antes-admin-cuentas-csv-390.png`, `despues-admin-cuentas-csv-390.png` | A 390 px, la cabecera CSV sigue en bloque y ahora se parte por comas; `celular` y el resto del párrafo vuelven a fluir. |
| `antes-admin-cuentas-csv-610.png`, `despues-admin-cuentas-csv-610.png` | A 610 px la cabecera cabe en una línea; el texto que explica las columnas ya no se rompe en varias líneas. |
| `antes-plataforma-390.png`, `despues-plataforma-390.png` | «Código de acceso: norte» queda en una sola frase; antes el código caía en su propia línea. |
| `antes-plataforma-610.png`, `despues-plataforma-610.png` | Lo mismo a 610 px. |
| `antes-admin-historial-tabla-390.png`, `despues-admin-historial-tabla-390.png` | La tabla de paquetes a 390 px conserva el desplazamiento horizontal; el texto de ayuda queda fuera de la zona que se desplaza y la ruta `docs/paquetes-confirmacion.md` fluye dentro de la frase. |
| `despues-admin-historial-tabla-610.png` | La misma tabla a 610 px. |

También se revisaron sin captura, a 390 y 610 px: `login`, `login_2fa`,
`login_2fa_setup`, `login_2fa_respaldo`, `cuenta`, `guarda`, `guarda_paquetes`,
`piscina`, `residente` y `acerca`. El flujo de 2FA se recorrió con
`VIE_ENFORCE_ADMIN_2FA=1`: el secreto TOTP se mantiene en bloque y los códigos de
respaldo caben en la tarjeta. La búsqueda de residente en `/piscina` usa el mismo
formulario que el resto de la app; antes el campo quedaba dentro de la etiqueta.

En `/cuenta`, «Regenerar códigos de respaldo» ya no aparece con el segundo factor
inactivo: faltaba una regla `[hidden]` que venciera al `display` de los botones.

## Verificación

- `node --check` de todos los archivos de `app/static/js/` y `app/static/app.js`.
- `pytest -q`: 283 pruebas, 2 avisos.
