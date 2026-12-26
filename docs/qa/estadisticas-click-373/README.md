# QA visual — Bloques clicables de estadísticas web y de usuarios (#373)

- Fecha: 2026-12-26.
- Rama: `efsierraa/estadisticas-click-373` (base `main` `0eaba2b9`).
- Entorno: Chrome headless por CDP sobre SQLite aislado en `ignored/qa-373/vie-qa.db`,
  servidor local `http://127.0.0.1:8797`.
- Datos sintéticos: 1 organización, 10 conjuntos, 9 suscripciones en todos los estados,
  13 usuarios (11 habilitados, 2 inactivos) y 275 páginas vistas en 15 ciudades (273
  sintéticas más 2 vistas de `/login` durante la QA). No se usaron producción, secretos ni
  PII real. `EstadisticasWebConfig.mostrar_en_landing=False`.
- Variables del servidor: `VIE_ENFORCE_ADMIN_2FA=0`, `VIE_RATE_LIMIT=0`,
  `VIE_CLIENT_IP_HEADER=cf-connecting-ip`, `VIE_TRUSTED_PROXIES=127.0.0.1/32`,
  `VIE_GEOIP_DB` vacío.
- Medidas completas: [`medidas.json`](medidas.json).

## Capturas

| Archivo | Vista | Qué demuestra |
|---|---|---|
| `escritorio-1280-estado-web.png` | `/plataforma#estadisticas-web`, 1280×900 | Estado actual con 8 bloques clicables (fondo y borde verdes suaves), 4 estáticos en el mismo grupo y 3 de usuarios estáticos |
| `escritorio-1280-trafico-web.png` | `/plataforma#estadisticas-web`, 1280×900 | Tráfico web: páginas vistas, ciudades distintas y con ubicación clicables; promedio, pico y variación estáticos |
| `escritorio-1280-filtro-vencidas.png` | `/plataforma?suscripcion_estado=vencida#suscripciones-config`, 1280×900 | Filtro activo, total real, enlace **Quitar filtro** y una sola fila vencida |
| `escritorio-1280-filtro-prueba-por-vencer.png` | `/plataforma?suscripcion_estado=prueba_por_vencer#suscripciones-config`, 1280×900 | Etiqueta con los 5 días de aviso y fila con **Fin de prueba** |
| `escritorio-1280-destino-ciudades.png` | `/plataforma#estadisticas-web`, 1280×900 | Foco y desplazamiento al encabezado de ciudades al pulsar el bloque |
| `movil-390-estado-web.png` | `/plataforma#estadisticas-web`, 390×844 | Bloques en dos columnas, etiquetas legibles y sin desborde |
| `movil-390-filtro-vencidas.png` | filtro `vencida`, 390×844 | Tabla filtrada convertida en cartas, filtro activo y fila vencida |
| `movil-320-estado-web.png` | `/plataforma#estadisticas-web`, 320×720 | Bloques clicables a 320 px, sin desborde horizontal |
| `movil-320-filtro-prueba-por-vencer.png` | filtro `prueba_por_vencer`, 320×720 | Filtro, ayuda y fila con **Fin de prueba** a 320 px |

## Resultados

- **Bloques:** 18 tarjetas en total: 8 enlaces de estado, 3 enlaces de tráfico y 7 bloques
  estáticos (exentas, 3 de usuarios, promedio, pico y variación). Los enlaces miden 62–68 px
  de alto en escritorio y 62–77 px en móvil, por encima del mínimo de 44 px; fondo
  `rgb(240, 248, 241)` y borde `rgb(215, 234, 217)` frente a blanco y gris de los estáticos.
- **Filtro:** el clic en **Suscripciones vencidas** navega a
  `?suscripcion_estado=vencida#suscripciones-config`, abre el panel, enfoca
  `#suscripciones-filtro`, muestra «Filtro: Suscripciones vencidas · 1 suscripción coincide.»
  y la fila del conjunto vencido. **Pruebas por vencer** muestra la ventana de 5 días y la
  fecha de fin de prueba.
- **Teclado y mismo filtro:** Enter sobre **En gracia** navega al filtro y enfoca el
  encabezado. Tras cerrar el panel, volver a pulsar el mismo filtro lo reabre y enfoca
  `#suscripciones-filtro` sin cambiar la URL.
- **Tráfico:** **Páginas vistas** enfoca `#estadisticas-web-serie-titulo` y **Ciudades
  distintas** enfoca `#estadisticas-web-ciudades-titulo`, ambos visibles tras el desplazamiento.
- **Sin datos:** con la API respondiendo `hay_datos: false`, los 3 enlaces de tráfico quedan
  con `aria-disabled="true"`, fuera del orden de tabulación y con el clic cancelado; los 8
  de estado siguen disponibles.
- **Layout y consola:** `documento_scroll_width == documento_client_width` en 1280, 390 y
  320; 0 errores de consola y 0 estilos inline.
