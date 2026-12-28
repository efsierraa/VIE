# QA visual — Modern Web Guidance (#413)

Comprobación en Chrome 159 headless sobre una base SQLite aislada (`ignored/qa-mwg.db`) con
un conjunto de prueba, una cuenta de administración, una cuenta superadministradora y un
paquete con foto. El servidor local se levantó con `VIE_ENFORCE_ADMIN_2FA=0`,
`VIE_COOKIE_SECURE=0` y `VIE_RATE_LIMIT=0`; la base de producción no se tocó.

| Captura | Qué muestra |
|---|---|
| `plataforma-switches-1280.png` | `/plataforma` a 1280 × 900 con **Configuración del asistente** abierta y el interruptor con su aspecto de siempre. |
| `plataforma-switches-390.png` | La misma tarjeta a 390 × 844 sin desbordamiento horizontal. |
| `cuenta-claves-1280.png` | `/cuenta`, formulario **Cambiar mi clave**, con los tres campos de contraseña. |
| `visor-imagen-abierto-1280.png` | `/admin/historial?tipo=paquetes` con el visor de imagen abierto sobre la foto del paquete. |

Mediciones registradas en `medidas.json`:

- `/plataforma`: 5 interruptores, los 5 con atributo nativo `switch` y `role="switch"`;
  6 diálogos nativos y 0 con `aria-modal`.
- Sin desbordamiento horizontal a 1280 px ni 390 px (`scrollWidth - innerWidth <= 0`).
- `/cuenta`: `actual` usa `autocomplete="current-password"`; `nueva` y `repetir` usan
  `autocomplete="new-password"`.
- `#visor-imagen` tiene `closedby="any"`. Un clic dentro de la foto mantiene el diálogo
  abierto; un clic en el fondo lo cierra tanto con la propiedad nativa `closedBy` como en
  el fallback donde se eliminó `HTMLDialogElement.prototype.closedBy` antes de cargar la
  página. En el fallback, un clic sintético sobre el propio diálogo también lo cierra,
  como hacía el listener anterior.

La sustitución de la animación de salida de disputas (`max-height` por `block-size` con
`interpolate-size: allow-keywords`) no se grabó en video: no había una disputa abierta en la
base de QA. Se comprobó con `legacy-scan` y se conservó la regla existente de
`prefers-reduced-motion`.

## Reproducir

```txt
node --check app/static/app.js app/static/js/asistente_uso.js app/static/js/guarda_paquetes.js app/static/js/porteria.js
python -m pytest -q tests/test_plataforma_uso_ui.py tests/test_suscripciones.py tests/test_asistente_conjunto_282.py tests/test_asistente_soporte.py tests/test_whatsapp_toggle.py tests/test_idiomas.py tests/test_wiki.py tests/test_sintaxis_js.py
```

La PR registra el resultado de la suite completa y del pase de optimización de tests.
