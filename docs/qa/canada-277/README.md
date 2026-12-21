# QA visual: Canadá en el selector de `/plataforma` (#277)

Comprobación en Chrome 159.0.8154.113 headless controlado por Chrome DevTools Protocol
sobre un servidor uvicorn local (`http://127.0.0.1:8777`) con SQLite aislada en
`ignored/qa-277/qa.db` y la organización de prueba **QA Canadá**. No se usaron datos reales
ni secretos de `.env`.

## Entorno y recorrido

- Variables de QA: `VIE_ENFORCE_ADMIN_2FA=0`, `VIE_COOKIE_SECURE=0`, `VIE_RATE_LIMIT=0` y
  un `VIE_SECRET` de QA. La cuenta `qa_jefe` es superadministradora de plataforma y se
  creó con `seed_platform.py` sobre la base aislada.
- Se inició sesión con el código `plataforma` y se abrió `/plataforma`.
- Se fijó la cookie `vie_idioma` en `es`, `en`, `pt` y `fr`, y se midió a 390 × 844,
  610 × 844 y 1100 × 900 px (390 y 610 con emulación móvil).
- Para la captura se seleccionó Canadá (`CA`) en el selector visible y se desplazó el
  formulario al área visible; no se envió el formulario. Las 12 mediciones se hicieron
  sobre la página renderizada.
- El guion local y los datos crudos quedaron en `ignored/qa-277/` (ignorado por git).
- Las capturas corresponden al commit de código `f1d78267f7`.

## Resultados

| Idioma | Opciones del selector | Etiqueta de Canadá |
|---|---|---|
| `es` | Colombia (+57), México (+52), Estados Unidos (+1), Canadá (+1), Brasil (+55) | Canadá (+1) |
| `en` | Colombia (+57), Mexico (+52), United States (+1), Canada (+1), Brazil (+55) | Canada (+1) |
| `pt` | Colômbia (+57), México (+52), Estados Unidos (+1), Canadá (+1), Brasil (+55) | Canadá (+1) |
| `fr` | Colombie (+57), Mexique (+52), États-Unis (+1), Canada (+1), Brésil (+55) | Canada (+1) |

El selector tiene 5 opciones en los cuatro idiomas y conserva el orden `CO, MX, US, CA,
BR`. No hubo desbordamiento horizontal en ninguno de los 12 casos:

| Ancho | Viewport | `clientWidth` / `scrollWidth` | Desborde horizontal | Formulario «Nuevo conjunto» | Selector |
|---|---:|---|---:|---|---|
| 390 px | 390 × 844 | 390 / 390 | 0 px | 324 × 332 px | 324 × 44 px, fuente 16 px |
| 610 px | 610 × 844 | 610 / 610 | 0 px | 544 × 136 px | 393,2–395,9 × 44 px, fuente 16 px |
| 1100 px | 1100 × 900 | 1085 / 1085 | 0 px | 694 × 103,8 px | 167,5 × 38,6 px, fuente 16 px |

En 1100 px la ventana mide 1100 px y `clientWidth` es 1085 px por la barra vertical de
15 px; `scrollWidth` coincide con `clientWidth`. Ningún elemento tiene su borde derecho
fuera del viewport en ningún caso (`overflowingElements` vacío en `medidas.json`). En
móvil el formulario se apila a ancho completo y en escritorio queda en una sola fila de
694 px centrada.

## Capturas

- [`plataforma-es-390.png`](plataforma-es-390.png): móvil 390 × 844, español, Canadá seleccionado.
- [`plataforma-es-610.png`](plataforma-es-610.png): 610 × 844, español, Canadá seleccionado.
- [`plataforma-es-1100.png`](plataforma-es-1100.png): escritorio 1100 × 900, español, Canadá seleccionado.
- [`plataforma-en-390.png`](plataforma-en-390.png): móvil 390 × 844, inglés, `Canada (+1)` seleccionado.
- [`plataforma-en-610.png`](plataforma-en-610.png): 610 × 844, inglés, `Canada (+1)` seleccionado.
- [`plataforma-en-1100.png`](plataforma-en-1100.png): escritorio 1100 × 900, inglés, `Canada (+1)` seleccionado.

## Límites

- Las capturas cubren `/plataforma` con una organización de prueba y el formulario de alta
  de conjunto; no crean ni editan conjuntos.
- Las 12 mediciones incluyen también `pt` y `fr`, aunque solo hay capturas en `es` y `en`.
- La verificación usa `VIE_ENFORCE_ADMIN_2FA=0` en la base de QA aislada; el flujo 2FA se
  cubre con las pruebas automáticas.
