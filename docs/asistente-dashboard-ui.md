# Dashboard de uso del asistente: interfaz web (#265)

Referencia de la parte de interfaz de la tarjeta **Uso y presupuesto del asistente** que se muestra en `/plataforma` para la superadministración. Esta rama se apila sobre la PR backend de #265 (`efsierraa/presupuesto-asistente-265-api`); la guía funcional y de API vive en `docs/asistente-soporte.md` y en la wiki.

## Archivos de esta parte

| Archivo | Responsabilidad |
| --- | --- |
| `app/templates/plataforma.html` | Tarjeta plegable `#asistente-uso`, filtros, paneles vacíos, `<details>` de configuración y exportación, y `<dialog>` de límites por usuario. |
| `app/static/js/asistente_uso.js` | Carga y pintado de datos, filtros, serie SVG, tabla de usuarios, diálogo, formulario de presupuesto, exportación y token. |
| `app/static/style.css` | Layout responsive, SVG, barras horizontales y diálogo. Sin estilos inline. |
| `app/i18n/{es,en,pt,fr}.json` | Claves `plataforma.uso_*` en los cuatro idiomas; la vista previa del diálogo reutiliza los mensajes `asistente.demora`, `asistente.allowance_agotada` y `asistente.penalizado` del backend. |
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

Cada petición usa la sesión del superadministrador. El estado del periodo vive en la URL (`uso_periodo`, `uso_desde`, `uso_hasta`) y en atributos `data-*` de `#asistente-uso`; la página se actualiza con `history.replaceState` sin mover el foco del filtro ni crear entradas de historial. El token de exportación nunca se guarda en el DOM persistente: se crea desde `POST /export-token`, se pinta una vez dentro de `<code class="token">` y se borra con el botón **Ocultar token**, al cerrar la tarjeta o la sección de exportación, al navegar o al recargar. El comando `curl` de ejemplo usa el literal `<tu-token>` y reproduce los filtros de formato, usuario, rol y conjunto de la exportación.

## Contrato de API que consume la UI

Base: `/api/plataforma/asistente`.

- `GET /resumen?desde=YYYY-MM-DD&hasta=YYYY-MM-DD` → resumen del periodo, presupuesto (incluye `precios`, `margen_dinamico_pct`, `delay_umbral_solicitudes`, `delay_segundos` y `presupuesto_duro`), totales, serie diaria, desglose por rol y top de usuarios.
- `GET /usuarios?desde&hasta&buscar&pagina&por_pagina` → tabla paginada (20 por página). `buscar` filtra sin tildes ni mayúsculas por usuario, nombre, rol y conjunto; por eso la tabla usa un único campo de búsqueda con esas opciones en el texto de ayuda.
- `PATCH /presupuesto` → configuración de presupuesto, precios por modelo y allowance dinámica.
- `PATCH /usuarios/<username>` → allowance diaria, delay y penalización.
- `GET /export-token/estado`, `POST /export-token`, `DELETE /export-token` → metadatos del token o token en claro una sola vez.
- `GET /exportar?desde&hasta&formato=json|csv&username&rol&conjunto_id` → descarga con el blob del navegador; el token de solo lectura se usa desde agentes externos con `Authorization: Bearer`, nunca en la URL del panel.

### Decisiones de integración

- **Allowance diaria:** `allowance_diaria` es un entero de solicitudes por día UTC (`0` bloquea; vacío usa la allowance dinámica o global). El diálogo lo muestra con esa unidad y la vista previa usa los mismos mensajes que el backend envía al usuario limitado.
- **Proyección:** el backend proyecta el mes UTC en curso según el día actual; la UI muestra el valor que devuelve la API sin afirmar un día base que la respuesta no expone.
- **Usuarios:** el total de la estadística «Usuarios» sale de `/usuarios` sin filtros; la búsqueda de la tabla no reduce la estadística.
- **Presupuesto:** los valores numéricos se envían como números JSON y solo viajan los campos que cambiaron respecto a los valores cargados; vaciar un campo numérico antes lleno envía `0`, y `precios: []` borra todos los precios. Quitar un presupuesto mensual configurado pide confirmación. El formulario conserva cambios pendientes ante recargas de resumen mientras la tarjeta sigue abierta y los descarta al cerrarla o tras guardar.
- **Resumen:** las estadísticas de gasto del periodo, tokens y solicitudes salen de `/resumen.totales`; el presupuesto restante, la proyección y la barra/chips de presupuesto usan el bloque mensual de la API e indican «(mes)» en sus etiquetas. Si están configurados a la vez topes en USD y en tokens, la barra y los chips muestran el que tiene mayor porcentaje consumido; el backend aplica ambos topes.
- **Auditoría:** la API no expone `actualizado_at`/`actualizado_por` del presupuesto; la UI no muestra una línea de última actualización para no presentar datos que no llegan.
- **Exportación:** la UI valida el `Content-Type` (`text/csv` o `application/json`) antes de descargar el blob y usa el nombre de `Content-Disposition` si viene.

## Estados y accesibilidad

- **Cargando:** `aria-busy="true"` en la tarjeta y texto en `role="status"`; los paneles anteriores siguen visibles mientras llega la respuesta. Las respuestas obsoletas se descartan por versión para que una recarga lenta no pise otra más reciente.
- **Vacío:** sin consumo en el periodo (`No hay consumo del asistente en este periodo.`), sin usuarios (`Todavía no hay usuarios con consumo en este periodo.`) y sin proyección (`Sin datos suficientes para proyectar.`).
- **Error:** `.alert.error` con `role="alert"`, `detail` del servidor (solo si es texto) o mensaje genérico (con texto propio si falla solo la tabla de usuarios), y botón **Reintentar**. Si una recarga falla, se conservan los últimos datos pintados.
- **Serie diaria:** SVG con `role="img"`, `<title>` y `<desc>`, un `<title>` por barra y tabla plegada `Ver datos diarios` como alternativa. Si el periodo supera 60 días, las barras se agrupan por semana, el subtítulo lo avisa y la tabla muestra los mismos puntos agrupados para evitar cientos de filas. El eje X usa márgenes laterales de 29 unidades sobre un `viewBox` de 320 y elige los rótulos de fecha con una separación mínima de 58 unidades, siempre con el primero y el último del periodo; los rótulos van centrados bajo cada barra. La fuente del eje mide 7,5 px en escritorio y 11 px en pantallas de hasta 700 px.
- **Tabla de usuarios:** `tabla-cartas` para móvil, `scope="col"` en cabeceras, 20 filas por página y botón **Ajustar límites** por fila. En móvil los controles mantienen objetivos táctiles de 44 px e inputs de 16 px.
- **Diálogo de límites:** `<dialog>` nativo con foco inicial en la allowance, `aria-describedby` con la identidad del usuario y retorno al botón que lo abrió o a la fila actualizada. `Guardar` pide confirmación solo al bajar la allowance o aplicar una penalización; `Quitar ajustes` no pide confirmación y devuelve al usuario a la allowance dinámica o global.
- **Presupuesto y exportación:** ambos viven en `<details>` plegados. Los errores `detail` del servidor se muestran en la línea de error de cada formulario. La descarga usa `fetch` con la sesión y descarga un blob con el nombre que indique `Content-Disposition`.

## Verificación

```sh
node --check app/static/js/asistente_uso.js
python -m pytest tests/test_plataforma_uso_ui.py tests/test_asistente_conjunto_282.py tests/test_asistente_presupuesto_265.py tests/test_grafica_serie_admin.py tests/test_idiomas.py tests/test_sintaxis_js.py tests/test_estaticos.py -q
```

La prueba de plantilla comprueba que todos los `id` referenciados por `asistente_uso.js` existen en `/plataforma`, que no hay `style=` ni scripts inline, que las claves `plataforma.uso_*` están completas en español, inglés, portugués y francés con los mismos marcadores, y que el JS no usa `innerHTML`, almacenamiento del navegador ni cabeceras `Authorization`. Las pruebas de eje comprueban que los índices son únicos y crecientes, que empiezan en el primer día y terminan en el último, que respetan la separación mínima y que las etiquetas caben dentro del trazado, tanto en la tarjeta de `/plataforma` como en la gráfica de `/admin/asistente`.
