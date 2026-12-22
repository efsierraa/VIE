# QA visual: centro de disputas de administración (#281)

Comprobación en Chrome 159.0.8154.113 headless controlado por Chrome DevTools
Protocol, sobre un servidor uvicorn local (`http://127.0.0.1:8791`) con una base
SQLite aislada en `ignored/qa-281/vie.db` y el conjunto de prueba **qa281**.
No se usaron datos reales ni secretos de `.env`.

## Entorno y recorrido

- Variables de QA: `VIE_DATABASE_URL=sqlite:///./ignored/qa-281/vie.db`,
  `VIE_ENFORCE_ADMIN_2FA=0`, `VIE_COOKIE_SECURE=0`, `VIE_RATE_LIMIT=0`, `VIE_DEV=1`
  y un `VIE_SECRET`/`VIE_PII_KEY` propios de QA.
- Se sembraron datos con el estado real de los endpoints: cinco disputas abiertas
  (ambas partes pendientes con código y con QR; residente confirmó; portería
  confirmó; tercero con documento, foto y cotejo que no coincide), cinco resueltas
  recientes y registro de edición. El paquete del tercero se marcó en disputa en
  la base aislada con `PackageDocumentCheck` y `EditLog` porque la API de reclamo
  solo disputa paquetes de residentes con cuenta.
- Se inició sesión con la cuenta `admin_qa` del conjunto `qa281`.
- Anchuras medidas: 1280 × 1000 CSS (escritorio, DPR 1) y 390 × 1200 CSS (móvil
  emulado, DPR 1).
- Las interacciones se hicieron sobre la página real: clic en **Abrir caso**,
  focus inicial y de retorno, Escape, clic en **Confirmar lado portería**, apertura,
  cancelación y aceptación del diálogo, y confirmación con residente ya confirmado.

## Capturas

| Captura | Qué muestra |
|---|---|
| `admin-1280.png`, `admin-390.png` | `/admin`: panel **Disputas abiertas** antes de los indicadores, tres casos más antiguos, desglose portería/residente y acceso al centro. |
| `disputas-1280.png`, `disputas-390.png` | `/admin/disputas`: resumen de 4 KPI, búsqueda, pastillas de estado, «Más filtros», barra de resultados y tarjetas con dos partes y evidencia. |
| `detalle-1280.png`, `detalle-390.png` | Panel lateral (472 px) y hoja inferior: resolución a dos partes, datos de entrega, documento con cotejo, foto del paquete e historial; pie fijo con **Confirmar lado portería**. |
| `confirmar-1280.png` | Diálogo **¿Confirmar el lado de portería?** sobre el panel, con contexto del paquete y foco inicial en **Cancelar**. |
| `resuelta-1280.png` | Tras confirmar portería con el residente ya confirmado: el caso sale de la lista, se actualizan contadores y se anuncia la resolución. |
| `vacio-filtrado-1280.png`, `vacio-filtrado-390.png` | `/admin/disputas?q=no-existe-qa`: estado sin coincidencias con **Limpiar filtros**. |
| `resueltas-1280.png` | `/admin/disputas?estado=resuelta&dias=30`: casos resueltos y selector de rango de días. |

`medidas.json` incluye `metadata` (fecha, rama, commit, navegador y anchos), `medidas`
de cada vista con el campo de foco `{caso, elemento}` e `interacciones` para Escape,
confirmación, QR y movimiento reducido.

## Resultados medidos

| Comprobación | Resultado |
|---|---|
| Scroll horizontal | `scrollWidth == clientWidth` en todas las vistas medidas: 1265/1265 a 1280 px con barra vertical y 390/390 a 390 px; vacío y resueltas sin desborde. |
| Tarjetas de caso | 5 tarjetas abiertas y 5 resueltas en las vistas sembradas. |
| Botón **Abrir caso** | 44 px de alto en escritorio y móvil; 327,2 px de ancho en móvil (ancho disponible). |
| Panel de detalle | Escritorio: 472 × 1000 px, pegado a la derecha. Móvil: 390 × 1104 px, hoja inferior con `max-height: 92dvh`. |
| Foco inicial del panel | `#drawer-titulo` (cabecera del caso), tanto en escritorio como en móvil. |
| Escape | Cierra el panel y devuelve el foco al botón «Abrir caso» que lo abrió. |
| Diálogo de confirmación | Abre con foco en **Cancelar**; al cancelar vuelve el foco a **Confirmar lado portería**; el botón de confirmación queda deshabilitado con **Guardando…** mientras dura el POST. |
| Confirmación parcial | El panel sigue abierto, muestra el aviso «Tu lado quedó confirmado. Falta que el residente confirme.», oculta la acción de confirmar, muestra «Portería ya confirmó; falta el residente.» y actualiza contadores de portería (−1) y residente (+1). |
| Confirmación parcial por `?caso=` | El caso se abre fuera de la lista visible de resueltas; al confirmar portería se actualizan portería (2 → 1) y residente (2 → 3), mientras abiertas, resueltas, total e insignia global permanecen iguales. |
| Confirmación que resuelve | El panel se cierra, la tarjeta se retira con animación, el total pasa de 5 a 4 casos abiertos, **Abiertas** de 5 a 4, **Portería pendiente** de 4 a 3 y **Resueltas** de 5 a 6; el anuncio visible para lector de pantalla es «Disputa resuelta: el paquete quedó confirmado.» y el foco pasa al siguiente caso. |
| QR exonerante | El bloque de evidencia dice «Entrega con QR firmado del residente: exonera al celador.» y el diálogo repite la nota de exoneración. |
| Documento y cotejo | El detalle del caso de tercero muestra el documento, la foto del documento, el cotejo «NO coincide · código PDF417 · María Gómez» y las acciones de foto y cotejo. |
| `prefers-reduced-motion` | Con la preferencia emulada, el panel abierto tiene `animation-name: none` y `transition-duration: 0s`. |
| Errores de página | `Runtime.exceptionThrown` vacío durante todo el recorrido. |

La miniatura real de la foto del paquete en el drawer (issue #287) se verificó aparte
en móvil y escritorio, con el fallo de carga forzado, en
[`docs/qa/disputas-preview-287/`](../disputas-preview-287/README.md).

## Límites

- La sesión de QA usó `VIE_ENFORCE_ADMIN_2FA=0` sobre la base aislada; el flujo 2FA
  no se ejercita en estas capturas y sí está cubierto por las pruebas del repositorio.
- La interacción de cotejo de documento reutiliza `verificacion_documento.js`, que
  recarga la página al terminar una verificación exitosa; no se capturó una nueva
  verificación de documento para no alterar los datos de muestra.
- Las capturas se tomaron con la rama `efsierraa/disputas-admin-281` y el servidor
  local descrito; no se hizo merge.
