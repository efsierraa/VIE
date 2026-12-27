# QA visual — «Visitas de página» en español (#401)

- Fecha: 2026-12-27.
- Rama: `efsierraa/visitas-de-pagina-401` (base `main` `e35086d9`).
- Entorno: Chrome headless por CDP sobre SQLite aislado en `ignored/qa-401/vie-qa.db`,
  servidor local `http://127.0.0.1:8797`.
- Datos sintéticos: 1.145 visitas en 10 días UTC (Bogotá, Medellín, Ciudad de México,
  Quito y filas sin ciudad), creadas por un script local descartado tras la QA; superadmin
  `jefe` en la base aislada; `EstadisticasWebConfig.mostrar_en_landing=True`. No se usaron
  producción, secretos ni PII real.
- Variables del servidor: `VIE_ENFORCE_ADMIN_2FA=0`, `VIE_RATE_LIMIT=0`, `VIE_GEOIP_DB`
  vacío, SMTP y WhatsApp vacíos.
- Medidas completas: [`medidas.json`](medidas.json).

## Capturas

| Archivo | Vista | Qué demuestra |
|---|---|---|
| `escritorio-1280-trafico-web.png` | `/plataforma#estadisticas-web`, 1280×900 | Aviso sin geolocalización, tarjeta **VISITAS DE PÁGINA** en mayúsculas por CSS y subtítulo «Visitas de página por día (UTC)» |
| `escritorio-1280-ciudades.png` | `/plataforma#estadisticas-web`, 1280×900 | Cabecera **Visitas de página** en la tabla de ciudades |
| `escritorio-1280-portada.png` | `/plataforma#estadisticas-web`, 1280×900 | Interruptor «Mostrar visitas de página en la landing», ayuda, estado y nota de privacidad |
| `escritorio-1280-landing.png` | `/`, 1280×900 anónima | Bloque público con periodo, etiqueta **Visitas de página** y total |
| `movil-390-trafico-web.png` | `/plataforma#estadisticas-web`, 390×844 | Tarjeta, aviso sin geolocalización y evolución a 390 px sin desborde |
| `movil-390-portada.png` | `/plataforma#estadisticas-web`, 390×844 | Interruptor de landing y nota de privacidad a 390 px |
| `movil-390-landing.png` | `/`, 390×844 anónima | Bloque público a 390 px |

## Resultados

- **Texto en catálogo y DOM:** la tarjeta muestra `VISITAS DE PÁGINA` (el `<span>` contiene
  `Visitas de página`), la serie «Visitas de página por día (UTC)» y la descripción «Total:
  1.145 visitas de página. Máximo: 120 el 19 de dic de 2026.».
- **Aviso sin geolocalización:** «Este servidor no tiene una fuente de ciudad configurada;
  las visitas de página se agrupan como «Sin ciudad».»
- **Tabla de ciudades:** cabecera `Visitas de página` y leyenda «Visitas de página por
  ciudad en el periodo seleccionado».
- **Landing:** periodo «Visitas de página en los últimos 30 días (UTC)», etiqueta
  `Visitas de página`, cifra `1.145` y nota sin cambios. El interruptor está encendido y
  el estado dice «Actualmente: visitas de página visibles en la landing.»
- **Landing anónima:** se capturó tras borrar cookies porque `/` con sesión de plataforma
  redirige a `/plataforma`; el aviso de medición se rechazó con «Solo lo necesario» para
  dejar visible el bloque.
- **Sin rastro del rótulo anterior:** `document.body.innerText` no contiene «páginas
  vistas» en ninguna de las 6 mediciones (plataforma en 1280, 390, 320 y landing en 1280,
  390, 320).
- **Layout y consola:** `scrollWidth == clientWidth` en 1280 (1265), 390 y 320; 0 errores
  de consola.
