# Dashboard de uso del asistente: interfaz web (#265)

Referencia de la parte de interfaz de la tarjeta **Uso y presupuesto del asistente** que se muestra en `/plataforma` para la superadministración. La guía funcional y la documentación de la API viven en la PR backend apilada de #265 (`docs/asistente-soporte.md` y `docs/wiki/asistente-de-soporte.md`).

## Archivos de esta parte

| Archivo | Responsabilidad |
| --- | --- |
| `app/templates/plataforma.html` | Tarjeta plegable `#asistente-uso`, filtros, paneles vacíos, `<details>` de configuración y exportación, y `<dialog>` de límites por usuario. |
| `app/static/js/asistente_uso.js` | Carga y pintado de datos, filtros, serie SVG, tabla de usuarios, diálogo, formulario de presupuesto, exportación y token. |
| `app/static/style.css` | Layout responsive, SVG, barras horizontales y diálogo. Sin estilos inline. |
| `app/i18n/{es,en,pt}.json` | Claves `plataforma.uso_*` en los tres idiomas. |
| `tests/test_plataforma_uso_ui.py` | Plantilla, CSP, IDs, paridad de claves, seguridad del JS y sintaxis. |

La tarjeta se coloca después de `#asistente-config` y antes de la lista de organizaciones. Arranca cerrada, se abre al pulsarla o con `#asistente-uso`, y no altera el resto de la página. La CSP se mantiene: los estilos están en `style.css`, el script es externo y se carga con `estatico()`, y el JS no usa `innerHTML` ni `style=`.

## Flujo de datos

```mermaid
flowchart TD
  A["Abrir /plataforma"] --> B{"¿#asistente-uso abierto?"}
  B -- "No" --> C["GET /api/plataforma/asistente/resumen<br/>pinta chips del summary cerrado"]
  B -- "Sí" --> D["GET resumen + GET usuarios<br/>mes actual por defecto"]
  E["Aplicar filtro de periodo"] --> D
  D --> F["Resumen, chips, serie SVG, top, roles"]
  D --> G["Tabla paginada de usuarios"]
  G --> H["Ajustar límites<br/>PATCH /usuarios/{username}"]
  F --> I["Presupuesto, precios y allowance<br/>PATCH /presupuesto"]
  F --> J["Exportación y token<br/>GET/POST/DELETE /export-token"]
  J --> K["Descargar CSV/JSON<br/>GET /exportar con sesión"]
```

Cada petición usa la sesión del superadministrador. El estado del periodo vive en la URL (`uso_periodo`, `uso_desde`, `uso_hasta`) y en atributos `data-*` de `#asistente-uso`; la página se actualiza con `history.replaceState` sin mover el foco del filtro. El token de exportación nunca se guarda en el DOM persistente: se crea desde `POST /export-token`, se pinta una vez dentro de `<code class="token">` y se borra al cerrar la tarjeta o la sección de exportación, al navegar o al recargar. El comando `curl` de ejemplo usa el literal `<tu-token>`.

## Contrato de API que consume la UI

Base: `/api/plataforma/asistente`.

- `GET /resumen?desde=YYYY-MM-DD&hasta=YYYY-MM-DD` → resumen del periodo, presupuesto, totales, serie diaria, desglose por rol y top de usuarios.
- `GET /usuarios?desde&hasta&buscar&rol&conjunto_id&pagina&por_pagina` → tabla paginada (20 por página).
- `PATCH /presupuesto` → configuración de presupuesto, precios por modelo y allowance dinámica.
- `PATCH /usuarios/<username>` → allowance manual, delay y penalización.
- `GET /export-token/estado`, `POST /export-token`, `DELETE /export-token` → metadatos del token o token en claro una sola vez.
- `GET /exportar?desde&hasta&formato=json|csv&username&rol&conjunto_id` → descarga con el blob del navegador; el token de solo lectura se usa desde agentes externos con `Authorization: Bearer`, nunca en la URL del panel.

### Supuestos y campos opcionales

La UI tolera campos adicionales que la API puede devolver y no depende de ellos:

- `GET /usuarios` recibe `rol` y `conjunto_id` como filtros opcionales aunque el contrato base solo menciona `buscar`, `pagina` y `por_pagina`. Las opciones de conjunto salen de las organizaciones que la propia página `/plataforma` ya renderiza.
- `resumen.presupuesto` puede incluir `precios`, `delay_umbral_solicitudes`, `delay_segundos`, `actualizado_at` y `actualizado_por`. Si no vienen, la UI conserva lo escrito en la fila de precios, deja esos campos sin enviar en el `PATCH` y oculta la línea «Última actualización».
- `totales.usuarios_activos` es opcional: si falta y la tabla de usuarios no tiene filtros, la estadística usa `total` de `/usuarios`.
- El día de la proyección sale de `presupuesto.dia_actual` o `periodo.dia_actual`; si tampoco hay, se usa el día del mes de `hasta` cuando el periodo empieza el día 1.
- El estado del token acepta `ultimo_uso_at` o `ultimo_uso`; si no llega, muestra «nunca».
- La unidad de allowance mostrada en el diálogo sigue a la del presupuesto activo: USD si está configurado el presupuesto en dólares; tokens en caso contrario. El valor que viaja en `allowance_diaria` es siempre un entero.

## Estados y accesibilidad

- **Cargando:** `aria-busy="true"` en la tarjeta y texto en `role="status"`; los paneles anteriores siguen visibles mientras llega la respuesta.
- **Vacío:** sin consumo en el periodo (`No hay consumo del asistente en este periodo.`), sin usuarios (`Todavía no hay usuarios con consumo en este periodo.`) y sin proyección (`Sin datos suficientes para proyectar.`).
- **Error:** `.alert.error` con `role="alert"`, `detail` del servidor o mensaje genérico, y botón **Reintentar**. Si una recarga falla, se conservan los últimos datos pintados.
- **Serie diaria:** SVG con `role="img"`, `<title>` y `<desc>`, un `<title>` por barra y tabla plegada `Ver datos diarios` como alternativa. Si el periodo supera 60 días, las barras se agrupan por semana y el subtítulo lo avisa; la tabla conserva el detalle diario.
- **Tabla de usuarios:** `tabla-cartas` para móvil, `scope="col"` en cabeceras, 20 filas por página y botón **Ajustar límites** por fila. En móvil los controles mantienen objetivos táctiles de 44 px e inputs de 16 px.
- **Diálogo de límites:** `<dialog>` nativo con foco inicial en la allowance y retorno al botón que lo abrió; vista previa de los mensajes que ve la persona limitada. `Guardar` pide confirmación solo al bajar la allowance o aplicar una penalización; `Quitar ajustes` no pide confirmación y devuelve al usuario a la allowance dinámica o global.
- **Presupuesto y exportación:** ambos viven en `<details>` plegados. Los errores `detail` del servidor se muestran en la línea de error de cada formulario. La descarga usa `fetch` con la sesión y descarga un blob con el nombre que indique `Content-Disposition`.

## Verificación

```sh
node --check app/static/js/asistente_uso.js
python -m pytest tests/test_plataforma_uso_ui.py tests/test_sintaxis_js.py tests/test_idiomas.py -q
python -m pytest tests/test_asistente_soporte.py -q -k "panel or ui_render"
```

La prueba de plantilla comprueba que todos los `id` referenciados por `asistente_uso.js` existen en `/plataforma`, que no hay `style=` ni scripts inline, que las claves `plataforma.uso_*` están completas en español, inglés y portugués con los mismos marcadores, y que el JS no usa `innerHTML`, almacenamiento del navegador ni cabeceras `Authorization`.
