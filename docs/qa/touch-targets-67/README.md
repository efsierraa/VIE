# Objetivos táctiles en tablas (issue #67)

Medición a 390 × 844 (CSS) en Chromium headless sobre una copia de `vie_qa.db`, con
`VIE_DATABASE_URL=sqlite:///./vie_qa.db`, `VIE_SECRET=qa-wifi-secret-2026`,
`VIE_ENFORCE_ADMIN_2FA=0` y `VIE_COOKIE_SECURE=0`. Las cuentas usadas fueron
`res_norte`, `guarda_norte` y `admin_sur`.

Para que las cuatro pantallas tuvieran las acciones del issue, la copia de la base se
preparó con un paquete entregado y uno en disputa de `res_norte`, un paquete de tercero
recién registrado por `guarda_norte`, y una visita manual reciente de `guarda_norte`. En
Sur se usó un paquete en disputa y una visita manual de hoy.

La regla nueva vive en `app/static/style.css`, solo bajo `max-width: 600px`:

```css
td button.small,
td a.small {
  display: inline-flex;
  align-items: center;
  min-height: 44px;
  padding: 0.45rem 0.6rem;
  white-space: nowrap;
}
```

`white-space: nowrap` se agregó tras la inspección visual: con el relleno de 44 px, «Ver
QR» se partía en «Ver» / «QR» dentro de la columna angosta. Las tablas conservan su
desplazamiento horizontal interno (`.table-wrap`); la página no se desplaza.

## Medidas

Altura de `getBoundingClientRect().height`, en px, antes y después. Cuando la acción
aparece en más de una fila, se indican los valores observados.

| Pantalla | Acción | Antes | Después |
|---|---|---:|---:|
| `/residente` | Ver QR | 18,19 | 44 |
| `/residente` | Cancelar | 18,19 | 44 |
| `/residente` | Confirmar recepción | 33,19 | 44 |
| `/residente` | No lo recibí | 18,19 | 44 |
| `/residente` | Resolver disputa | 18,19 | 44 |
| `/guarda` | Ver QR | 18,19 y 33,19 | 44 |
| `/guarda` | Editar | 18,19 | 44 |
| `/admin/historial` | Editar | 18,19 | 44 |
| `/admin/historial` | Resolver disputa | 33,19 | 44 |
| `/admin/historial` | Ver imagen | 39,19 | 44 |
| `/guarda/paquetes` | Editar | 18,19 | 44 |
| `/guarda/paquetes` | Ver QR | 18,19 | 44 |

Las cuatro pantallas dieron `document.documentElement.scrollWidth = 390` con
`window.innerWidth = 390`: no hay desplazamiento horizontal de página antes ni después.

## Capturas

Cada captura fue tomada a 390 px de ancho, con el desplazamiento interno de las tablas
llevado al extremo derecho para que se vea la columna de acciones.

| Antes | Después | Qué muestra |
|---|---|---|
| `antes-residente-390.png` | `despues-residente-390.png` | `/residente`: Ver QR y Cancelar en Mis visitas; Confirmar recepción, No lo recibí y Resolver disputa en Mis paquetes. |
| `antes-guarda-390.png` | `despues-guarda-390.png` | `/guarda`: Ver QR en Visitas activas e Ingresos de hoy; Editar en Ingresos de hoy. |
| `antes-admin-historial-390.png` | `despues-admin-historial-390.png` | `/admin/historial` con tipo Ambos: Editar en Ingresos; Resolver disputa en Paquetes. |
| `antes-guarda-paquetes-390.png` | `despues-guarda-paquetes-390.png` | `/guarda/paquetes`: Editar y Ver QR en Pendientes por entregar. |

## Verificación

- `pytest -q`: 283 pruebas, 2 avisos.
