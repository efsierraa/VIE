# QA visual — Estadísticas web y landing opcional (#363)

- Fecha: 2026-12-26
- Rama: `efsierraa/estadisticas-web-363` (base `origin/main` `caae0058`)
- Entorno: Windows 11, Chrome headless (`--headless=new`) controlado por CDP, SQLite local
  aislado en `ignored/qa-363/vie-qa.db`, servidor local en `http://127.0.0.1:8796`.
- Datos: 138 buckets sintéticos, 365 visitas, 15 ciudades + visitas sin ciudad. No se usó
  producción, secretos ni PII real.
- Variables del servidor de QA: `VIE_ENFORCE_ADMIN_2FA=0`, `VIE_RATE_LIMIT=0`,
  `VIE_CLIENT_IP_HEADER=cf-connecting-ip`, `VIE_TRUSTED_PROXIES=127.0.0.1/32` (simula
  frontera confiable para `geo_disponible`); `VIE_GEOIP_DB` vacío.
- Medidas completas: [`medidas.json`](medidas.json).

## Capturas

| Archivo | Vista | Qué demuestra |
|---|---|---|
| `landing-apagada-escritorio-1280.png` | `/` anónima, 1280×900 | El interruptor nace apagado y la sección pública no se renderiza |
| `landing-actividad-escritorio-1280.png` | `/` anónima, 1280×900 | Bloque público activo: 273 páginas vistas, 15 ciudades distintas, sin nombres de ciudades |
| `landing-actividad-fr-escritorio-1280.png` | `/` en francés, 1280×900 | Copy largo en francés sin desbordes |
| `landing-actividad-movil-390.png` | `/` anónima, 390×844 | Bloque público legible en móvil; `scrollWidth == clientWidth == 390` |
| `landing-actividad-movil-320.png` | `/` anónima, 320×720 | Bloque público sin desborde horizontal a 320 |
| `landing-actividad-fr-movil-320.png` | `/` en francés, 320×720 | Copy francés sin desborde a 320 |
| `plataforma-cerrada-escritorio-1280.png` | `/plataforma`, 1280×900 | Tarjeta plegada junto a «Uso y presupuesto del asistente», con chip estático «Últimos 30 días · UTC» |
| `plataforma-abierta-escritorio-1280-top.png` | `/plataforma`, 1280×900 | Selector de ventana, rango UTC, cifras, gráfica y primer estado cargado |
| `plataforma-abierta-escritorio-1280.png` | `/plataforma`, 1280×900 | Continuación de la tarjeta: ciudades, «Otras ciudades» y «Sin ciudad» |
| `plataforma-diario-escritorio-1280.png` | `/plataforma?web_ventana=diario`, 1280×900 | Cambio a ventana diaria y URL actualizada sin recargar |
| `plataforma-error-escritorio-1280.png` | `/plataforma`, 1280×900 | Error de red simulado con texto, total «—» y botón «Reintentar» |
| `plataforma-abierta-movil-390-top.png` | `/plataforma`, 390×844 | Cabecera de la tarjeta, selector y cifras en móvil |
| `plataforma-abierta-movil-390.png` | `/plataforma`, 390×844 | Tabla convertida en tarjetas con etiquetas y sin scroll horizontal |
| `plataforma-abierta-movil-320-top.png` | `/plataforma`, 320×720 | Cabecera de la tarjeta a 320 |
| `plataforma-abierta-movil-320.png` | `/plataforma`, 320×720 | Tabla en tarjetas a 320 sin desborde |

## Resultados

- **Interruptor:** apagado por defecto (`landing_apagada.tiene_seccion == false`); al
  activarlo desde `/plataforma`, la landing anónima muestra el bloque con 273 páginas vistas
  y 15 ciudades distintas. No aparecen nombres de ciudades en el HTML público.
- **Privacidad y copy:** el texto público aclara que no se guarda IP ni datos personales y
  que no se publican nombres de ciudades; en francés también cabe a 320 px.
- **Panel:** la tarjeta cerrada ocupa el resumen con chip estático; al abrirse carga los
  agregados (273 páginas vistas, 15 ciudades, 12 filas de ciudades = top 10 + «Otras
  ciudades» + «Sin ciudad»), 6 tarjetas de métricas (páginas vistas, ciudades distintas,
  promedio 9,1 por día, pico 11 el 26 de dic, «Nuevo» frente al periodo anterior y 99,3 %
  con ubicación), 30 barras en la serie mensual y 10 etiquetas de eje sin solape. Cambiar
  a «Diario» actualiza la URL a `?web_ventana=diario` y el subtítulo a «Páginas vistas por
  hora (UTC)».
- **Móvil:** a 390 y 320 px las seis tarjetas se acomodan en dos columnas y la tabla usa el
  patrón `tabla-cartas` con etiquetas (`Ciudad`, `País`, `Páginas vistas`, `% del total`),
  no hay scroll horizontal de página (`documento_scroll_width == documento_client_width`)
  ni de la tabla (`tabla_scroll.scroll_width == tabla_scroll.client_width`).
- **Error de red:** con la red simulada offline, la tarjeta muestra «No se pudieron cargar
  las estadísticas. Intenta de nuevo.» y el botón «Reintentar»; al volver la red, la ventana
  vuelve a cargar sin recargar la página.
- **Consola:** 0 excepciones JavaScript registradas durante el recorrido
  (`medidas.json → errores_consola: []`).
- **Accesibilidad observada:** encabezados jerárquicos, etiqueta visible del selector,
  `role="status"`/`aria-live` para estado, `role="alert"` para error, SVG con `title`/`desc`
  y tabla equivalente de la serie; sin `style=` ni scripts/eventos inline (verificado en
  `tests/test_estadisticas_web.py`).

## Límites de la QA

- No se ejecutó lector de pantalla real ni medición automática de contraste WCAG.
- La ciudad se simuló con filas agregadas sintéticas y `geo_disponible` habilitado por
  cabeceras de borde confiables; no se probó un archivo MMDB real en esta captura.
- Solo se capturaron español y francés; la paridad de claves de los cuatro catálogos la
  valida `tests/test_idiomas.py` y las pruebas del panel.
- No se midió carga concurrente sobre el servidor local; el rendimiento de escritura y
  retención está cubierto por pruebas unitarias y de integración.
