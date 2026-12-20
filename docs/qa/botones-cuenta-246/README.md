# QA visual — Separar botones de Verificación en dos pasos (#246)

Comprobación real a 390 × 844, 610 × 844 y 1100 × 900 px en Chrome headless
controlado por CDP, antes y después del cambio.

## Entorno

- App local en `http://127.0.0.1:8766` con una base SQLite aislada
  `ignored/qa246/qa.db`; no se usaron datos reales ni archivos `.env`.
- Variables: `VIE_ENFORCE_ADMIN_2FA=0`, `VIE_COOKIE_SECURE=0`, `VIE_RATE_LIMIT=0`,
  canales de notificación vacíos.
- Cuentas de QA: `admin_norte` (rol `admin`, 2FA activo con 8 códigos de respaldo),
  `guarda_norte`, `residente_norte`, `piscina_norte` y `jefe` (plataforma). Se
  sembraron una visita activa, dos paquetes de ejemplo y una entrada de piscina.
  Con `VIE_ENFORCE_ADMIN_2FA=0` el login de administración de QA no pide TOTP,
  pero `/api/me/2fa/status` devuelve el 2FA activo y `/cuenta` muestra los dos
  botones del grupo, igual que en la captura del issue.
- El idioma activo se fijó con la cookie `vie_idioma` (`es` y `en`).
- Las capturas se tomaron con el bloque `#2fa-acciones` centrado en el viewport.
- El guion de QA y los resultados crudos de todas las vistas quedaron en
  `ignored/qa246/`; el resumen medido está en `resultado.json`.

## Medidas de `#2fa-acciones`

Separación entre el borde inferior de «Reconfigurar segundo factor» y el borde
superior de «Regenerar códigos de respaldo», según `getBoundingClientRect()`.
La altura es la del elemento visible en el mismo instante.

| Idioma | Ancho | Antes | Después | Alto de botones después |
|---|---:|---:|---:|---|
| `es` | 390 | 0 px | 9,59 px | 44 y 44 px |
| `es` | 610 | 0 px | 9,59 px | 44 y 44 px |
| `es` | 1100 | 0 px | 9,59 px | 37,19 y 39,19 px |
| `en` | 390 | 0 px | 9,59 px | 44 y 44 px |
| `en` | 610 | 0 px | 9,59 px | 44 y 44 px |
| `en` | 1100 | 0 px | 9,59 px | 37,19 y 39,19 px |

- Antes el contenedor era `div#2fa-acciones.form` con `display: block`: los dos
  botones quedaban uno debajo del otro con separación vertical 0.
- Después usa `div#2fa-acciones.row`: `display: flex`, `gap: 0.6rem`
  (9,6 px) y `flex-wrap: wrap`. La separación vertical medida es 9,59 px.
- En escritorio los botones conservan la altura compacta del patrón existente;
  en móvil y tableta (hasta 700 px) mantienen 44 px de objetivo táctil.
- No hay solapamiento en ningún ancho ni idioma. `document.documentElement.scrollWidth`
  fue igual a `window.innerWidth` en los seis casos.
- El encabezado, los textos y los `id` (`2fa-iniciar`, `2fa-regenerar`) no cambiaron;
  el atributo `hidden` del botón de regenerar sigue ocultándolo con el 2FA inactivo.

## Otros grupos revisados

Se midieron en las tres anchuras los grupos de botones consecutivos de `/login`,
`/login/2fa`, `/cuenta` (`es` y `en`), `/guarda`, `/guarda/paquetes`, `/residente`,
`/piscina`, `/admin`, `/admin/cuentas`, `/admin/historial?tipo=ambos`,
`/plataforma`, `/soporte` y `/acerca` (42 vistas).

| Pantalla / grupo | Antes | Después |
|---|---|---|
| `/piscina`: «＋ Agregar niño del invitado» + «Entrada invitado» a 390 | Tocándose en vertical (0 px). | Dentro de `.row`: 9,6 px vertical; a 610/1100 quedan en fila con 9,6 px horizontal, igual que la fila hermana de niños (`.row > button.small` neutraliza el margen derecho de la regla base). |
| `/admin/historial` a 1100: acciones de un paquete en `td` | «Ver código» y «Asignar a residente» tocándose en vertical (0 px). | Separación vertical de 8 px solo en celdas con dos o más acciones directas consecutivas; las de una sola acción no cambian de altura y a 390/610 se conservan los márgenes táctiles. |
| `/admin/cuentas` a 1100: `.acciones-cuenta-botones` | 2,4 px de separación vertical accidental por la línea de texto. | `gap` explícito de 4 px vertical y 8 px horizontal; en móvil se conserva la rejilla de dos columnas con `gap: 0.5rem`. |

La auditoría considera toque una separación menor de 2 px o cualquier
solapamiento; por eso `/admin/cuentas` (2,4 px antes) figura en la tabla de
`tablas` pero no entre las 8 vistas con problema. Tras el cambio, las 42 vistas
reportan 0 grupos de botones tocándose o solapándose, 0 botones sin objetivo
táctil cuando la regla móvil aplica, y `scrollWidth == innerWidth` en todas.
No se modificaron reglas de foco ni etiquetas accesibles.

En `/piscina` en inglés, a 390/610/1100 px, los botones miden 44/44/21,19 y
37,19 px de alto, al menos 117,89 px de ancho, `margin-right: 0px` y
`scrollWidth == innerWidth` en los tres anchos.

## Capturas

Cada imagen corresponde al bloque de Verificación en dos pasos de `/cuenta`, en
español e inglés.

| Idioma | Ancho | Antes | Después |
|---|---:|---|---|
| `es` | 390 | `antes-cuenta-es-390.png` | `despues-cuenta-es-390.png` |
| `es` | 610 | `antes-cuenta-es-610.png` | `despues-cuenta-es-610.png` |
| `es` | 1100 | `antes-cuenta-es-1100.png` | `despues-cuenta-es-1100.png` |
| `en` | 390 | `antes-cuenta-en-390.png` | `despues-cuenta-en-390.png` |
| `en` | 610 | `antes-cuenta-en-610.png` | `despues-cuenta-en-610.png` |
| `en` | 1100 | `antes-cuenta-en-1100.png` | `despues-cuenta-en-1100.png` |

## Verificación

- `python -m pytest -q`: 662 pruebas en verde, 2 avisos de dependencias.
- `node --check` sobre los JavaScript de `app/static/js/` y `app/static/app.js`:
  sin errores (no se modificó JavaScript en este cambio).
