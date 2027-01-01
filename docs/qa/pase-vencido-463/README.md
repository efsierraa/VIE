# QA visual: pase de visita vencido en estado efectivo `vencida` (#463)

Comprobación en Chromium headless sobre el servidor de fixture de E2E
(`tests/e2e/fixture_server.py`, puerto local 8765) con SQLite aislada y los datos
sintéticos `e2e_residente` / `e2e_admin` del conjunto `e2e`. No se usaron datos
reales ni secretos de `.env`.

## Entorno y recorrido

- Visitas sembradas para las capturas: una `pendiente` vigente (**Visita Vigente E2E**,
  vence en 4 h) y una `pendiente` vencida (**Visita Vencida E2E**, venció hace 1 h).
  El fixture final de E2E conserva solo la vencida para no agregar otro botón
  «Ver código» a la prueba existente de domiciliario.
- Sesión de residente en `/residente`, ancho 1280 × 900 CSS en escritorio y
  390 × 844 CSS en móvil, con los cuatro idiomas del selector (ES, EN, PT, FR).
- Sesión de administración en `/admin/historial?tipo=ingresos&estado=vencida`,
  escritorio y móvil.
- Capturas de la tabla de **Mis visitas** por idioma actualizadas en
  `docs/wiki/residente-visitas-{es,en,pt,fr}.webp` desde las capturas reales de este
  recorrido.

## Capturas

| Captura | Qué muestra |
|---|---|
| `residente-1280.png` | `/residente` completo en escritorio: **Mis visitas** con la vigente con acciones y la vencida como `vencida` sin acciones. |
| `residente-390.png` | `/residente` completo en móvil: tarjetas; la vencida termina en `VENCE` y no muestra `ACCIONES`. |
| `admin-historial-vencida-1280.png` | `/admin/historial` filtrado por `vencida`, con la opción `vencida` en el selector y la fila sin «Ver código» ni «Editar». |
| `admin-historial-vencida-390.png` | La misma vista en móvil; la tabla conserva su desplazamiento horizontal accesible. |

## Comprobaciones y resultados

| Comprobación | Resultado |
|---|---|
| Residente escritorio | La fila `vencida` muestra chip con tono propio y texto `vencida`; la celda de acciones queda vacía y sin botones `Ver código`, `Descargar imagen` ni `Cancelar`. |
| Residente móvil | La etiqueta huérfana `ACCIONES` quedó corregida: la tarjeta vencida no muestra esa etiqueta ni acciones; la vigente conserva `Ver código`, `Descargar imagen` y `Cancelar`. |
| Idiomas | Capturas y cadenas en es (`vencida`), en (`expired`), pt (`vencida`) y fr (`expirée`); los chips no se cortan en la tabla de escritorio. |
| Administración | El filtro `vencida` devuelve la visita vencida y `pendiente` la excluye; la fila no ofrece acciones de pase. |
| Contraste del chip | `#6d4c41` sobre `#f3e5d8` = 6,16:1 (AA para texto normal), revisado en la inspección UI/UX y ajustado tras OpenCodeReview para distinguir `vencida` de `pendiente` y `finalizada`. |
| Revisión UI/UX | Sin bloqueantes tras corregir la etiqueta `ACCIONES` móvil y alinear la wiki (el guarda responde «Pase expirado» al escanear; el chip `vencida` se muestra en residente e historial). |
| E2E | `tests/e2e/vie.e2e.ts` cubre la visita vencida residente y conserva los flujos vigentes; suite E2E completa en verde (7/7). |

## Límites

- La tabla de administración en móvil conserva el patrón global de desplazamiento
  horizontal con contenedor accesible; no se cambió el layout de esa pantalla.
- El fixture usa invitados y cuentas sintéticas; no se ejercitó la base de producción.
