# QA: paginación de listas largas y regreso a la sección

Comprobación funcional y visual de la paginación de las listas largas de VIE (issue
[#488](https://github.com/mapacho314/VIE/issues/488)): total de resultados, «Página X de
Y», salto directo, filtros conservados y ancla a la sección de la lista al cambiar de
página. La implementación está en [`app/templates/_paginador.html`](../../../app/templates/_paginador.html),
[`app/routers/web.py`](../../../app/routers/web.py), [`app/static/style.css`](../../../app/static/style.css)
y los paginadores locales de [`app/static/js/suscripciones_csv.js`](../../../app/static/js/suscripciones_csv.js),
[`app/static/js/asistente_uso.js`](../../../app/static/js/asistente_uso.js) y
[`app/static/js/admin_soporte.js`](../../../app/static/js/admin_soporte.js).

Fecha: 2027-01-01.

## Entorno y método

- App local en `http://127.0.0.1:8765` con `tests/e2e/fixture_server.py` (SQLite aislada)
  para las capturas de fixture y la prueba E2E.
- App local en `http://127.0.0.1:8766` con `ignored/qa_server_488.py` sobre
  `ignored/bench-vie-488.db` (SQLite sintética, sin datos reales ni secretos) para medir
  latencias y capturar listas masivas.
- Navegador Chromium controlado por CDP, ventanas de `1280 × 900` (escritorio) y
  `390 × 844` (móvil), `deviceScaleFactor: 1`.
- Semilla sintética (`ignored/bench_listas_488.py`): 10.000 visitas, 10.000 paquetes,
  3.000 accesos a piscina abiertos y 2.000 cerrados, 2.000 ediciones, 2.004 cuentas y
  2.000+ registros de historial. El fixture E2E agrega 105 visitas y 60 ediciones para
  `e2e_paginacion`.
- Recorrido de fixture: abrir `/admin/historial?tipo=ingresos`, pulsar **Siguiente**,
  comprobar que la URL conserva el filtro y termina en `#historial-ingresos-titulo` y que
  el título de la lista queda visible; repetir en **Control de ediciones** y usar el salto
  directo de página.

## Resultados funcionales

| Comprobación | Resultado |
|---|---|
| Total, «Página X de Y», Anterior/Siguiente y salto directo | Presentes en las listas server-side (Historial, Cuentas, Disputas, guarda, paquetes, residente, piscina, asistente, developer, suscripción, plataforma) y en los paginadores locales (CSV, enlaces de organización, usuarios del asistente, reportes de soporte). |
| Filtros y ancla al cambiar de página | La URL conserva los filtros y agrega el ancla de la sección (`#historial-ingresos-titulo`, `#historial-paquetes-titulo`, `#historial-piscina-titulo`, `#historial-ediciones-titulo`, `#cuentas`, `#disputas-lista`, etc.); el ancla deja el título visible con `scroll-margin-top: 1rem`. |
| Página fuera de rango | El servidor acota la página a la última válida; en los paginadores locales el salto se limita a `1..páginas`. |
| Totales sin duplicar | Cuentas, Disputas, Piscina (abiertos) y Reportes de soporte conservan su contador propio; el paginador no repite el total. |
| Conteo sin PII extra | El total se calcula con `COUNT` sobre la misma consulta filtrada y acotada al conjunto, sin `ORDER BY` ni columnas adicionales. |
| Móvil | Sin `overflow` horizontal; controles y salto con alto de toque de 44 px en las capturas medidas (`#admin-cuentas`, historial y guarda). |
| Consola / excepciones | Sin errores de JavaScript en los recorridos de fixture y benchmark. |

## Latencias

Mediana de 5 solicitudes autenticadas sobre la SQLite sintética; el presupuesto de la
propuesta era ≤ 50 ms añadidos y se cumple en todas las rutas. Los JSON de medición son
temporales (`ignored/bench-488-antes.json` e `ignored/bench-488-despues.json`) y no se
versionan.

| Ruta | Antes (ms) | Después (ms) | Diferencia (ms) |
|---|---:|---:|---:|
| `/admin/historial?tipo=ambos` | 38.4 | 39.7 | +1.3 |
| `/admin/historial?tipo=ingresos` | 30.8 | 30.8 | 0.0 |
| `/admin/historial?tipo=paquetes` | 34.9 | 34.8 | −0.1 |
| `/admin/historial?tipo=piscina` | 29.5 | 30.5 | +1.0 |
| `/admin/cuentas` | 55.0 | 54.9 | −0.1 |
| `/admin/disputas` | 16.2 | 17.0 | +0.8 |
| `/guarda` | 20.8 | 23.1 | +2.3 |
| `/guarda/paquetes` | 28.3 | 30.8 | +2.5 |
| `/residente` | 12.4 | 25.3 | +12.9 |
| `/piscina` | 38.6 | 37.9 | −0.7 |

## Capturas

Todas son imágenes reales del viewport capturadas por CDP.

| Archivo | Pantalla / estado |
|---|---|
| `desktop-admin-historial-ingresos.webp` | `/admin/historial?tipo=ingresos`, escritorio: paginador con total, página y salto. |
| `desktop-admin-historial-ambos.webp` | `/admin/historial?tipo=ambos`, escritorio: ambos listados con sus anclas. |
| `desktop-admin-ediciones-pagina-2.webp` | Control de ediciones en la página 2, escritorio: filtros y ancla conservados. |
| `desktop-admin-cuentas.webp` | `/admin/cuentas`, escritorio: contador propio y paginador sin total duplicado. |
| `desktop-admin-disputas.webp` | `/admin/disputas`, escritorio: lista paginada con ancla. |
| `desktop-admin-soporte.webp` | `/admin/soporte` con 45 reportes sintéticos: página 1 de 3 y salto directo (el salto a la página 3 muestra 5 reportes y «Página 3 de 3»). |
| `desktop-developer-capturas.webp` | `/developer`, escritorio: 35 capturas sintéticas, 30 filas en la página 1 de 2 y total «35 resultados». |
| `desktop-guarda-activas.webp` | `/guarda`, escritorio: visitas activas paginadas y ancla. |
| `desktop-guarda-paquetes.webp` | `/guarda/paquetes`, escritorio: pendientes, disputas y entregados hoy. |
| `desktop-piscina-hoy.webp` | `/piscina`, escritorio: lista de hoy paginada con ancla propia. |
| `desktop-residente-visitas.webp` | `/residente`, escritorio: visitas y paquetes con paginadores separados. |
| `mobile-admin-cuentas.webp` | `/admin/cuentas`, móvil: controles y salto apilados sin desbordar. |
| `mobile-admin-historial-ingresos.webp` | `/admin/historial?tipo=ingresos`, móvil. |
| `mobile-guarda-activas.webp` | `/guarda`, móvil. |

## Automatización ejecutada

- `uv run --frozen python -m pytest -q tests/test_paginacion.py tests/test_historial.py tests/test_wiki.py tests/test_idiomas.py tests/test_escala_ux_ui.py tests/test_plataforma_escala.py tests/test_asistente_conjunto_282.py tests/test_soporte.py tests/test_modo_developer.py`
- `E2E_TELEMETRY_DISABLED=1 PYTHON=.venv/Scripts/python.exe bun run test:e2e`: 13 passed (incluye `admin pagina el historial, vuelve a la sección y usa el salto de página`; `web` 12 tests en `vie.e2e.ts` y 1 en `developer.e2e.ts`).
- `bun run fmt:check`, `bun run lint`, `bun run check`, `bun test`: sin errores; 19 pruebas JS passing.
- Suite completa `uv run --frozen python -m pytest -q --durations=20 --durations-min=0.5` en SQLite: 1641 passed, 1 failed en 101.54 s. El único fallo es el preexistente `tests/test_estaticos.py::test_librerias_qr_locales_se_sirven_con_la_version_fijada` por CRLF de `jsQR.js` en Windows; la línea base en `main` aislado dio 1640 passed, 1 failed en 128.38 s (mismo fallo). Cuello de botella: `test_restauracion_barras.py` ~9.2 s y `test_wiki.py` git 2–3 s por prueba; no se aplicó optimización adicional para no debilitar la cobertura.

## Límites

- No hay PostgreSQL local en este equipo; CI cubre SQLite y PostgreSQL.
- La QA visual se hizo con Chromium headless; no se probó un dispositivo móvil físico.
- Las capturas de fixture usan SQLite aislada; las de benchmark usan una base sintética
  desechable, nunca producción ni datos reales.
- El fallo local preexistente `tests/test_estaticos.py::test_librerias_qr_locales_se_sirven_con_la_version_fijada`
  en Windows por CRLF de `jsQR.js` no está relacionado con este cambio y no se toca.
- La consulta a `modern-web-guidance` con `bunx modern-web-guidance@latest search` no
  pudo descargar el paquete en este entorno (tiempo agotado); se revisó la guía
  versionada en `.agents/skills/modern-web-guidance/guides/` y se mantuvieron los
  patrones del repo (SSR, sin framework ni dependencias nuevas, Baseline Widely
  available).
