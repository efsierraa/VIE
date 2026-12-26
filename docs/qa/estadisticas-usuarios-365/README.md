# QA visual — Estado actual de usuarios y suscripciones (#365)

- Fecha: 2026-12-26.
- Rama: `efsierraa/estadisticas-usuarios-365` (base `main` `a2ae3e51`).
- Entorno: Chrome headless (`--headless=new`) por CDP, SQLite aislado en
  `ignored/qa-365/vie-qa.db`, servidor local `http://127.0.0.1:8797`.
- Datos sintéticos: 273 páginas vistas en 138 buckets UTC (15 ciudades) y conjuntos con
  suscripciones/pruebas en todos los estados límite. No se usaron producción, secretos ni
  PII real.
- Variables del servidor: `VIE_ENFORCE_ADMIN_2FA=0`, `VIE_RATE_LIMIT=0`,
  `VIE_CLIENT_IP_HEADER=cf-connecting-ip`, `VIE_TRUSTED_PROXIES=127.0.0.1/32`,
  `VIE_GEOIP_DB` vacío; `EstadisticasWebConfig.mostrar_en_landing=False`.
- Medidas completas: [`medidas.json`](medidas.json).

## Capturas

| Archivo | Vista | Qué demuestra |
|---|---|---|
| `plataforma-estado-usuarios-escritorio-1280.png` | `/plataforma`, 1280×900 | Bloque «Estado actual (UTC)» sobre «Tráfico web», con corte UTC y cinco contadores; después se ven las seis tarjetas web |
| `plataforma-estado-usuarios-movil-390.png` | `/plataforma`, 390×844 | Contadores en dos columnas; `scrollWidth == clientWidth == 390` |
| `plataforma-estado-usuarios-movil-320.png` | `/plataforma`, 320×720 | Contadores y nota legibles sin desbordar a 320; `scrollWidth == clientWidth == 320` |
| `plataforma-error-escritorio-1280.png` | `/plataforma`, 1280×900 | Error de red: todos los contadores, corte y cifras web quedan en «—», sin datos obsoletos |

## Resultados

- **Estado actual (UTC):** corte visible «26 de dic de 2026, 02:10 p. m. (UTC)»; 4
  suscripciones activas (incluye una `cancelada_al_final`), 2 pruebas activas, 1 prueba por
  vencer, 1 en gracia y 7 cuentas habilitadas. La prueba vencida, la pendiente sin prueba y
  la cuenta inactiva no se contaron; el superadmin quedó excluido de cuentas.
- **Independencia de ventana:** el bloque de estado no cambia al alternar la ventana web; la
  ventana y el chip «Últimos 30 días · UTC» siguen gobernando solo «Tráfico web».
- **Móvil:** 11 tarjetas (5 de estado + 6 web) se acomodan en dos columnas; sin scroll
  horizontal de página (`documento_scroll_width == documento_client_width` en 1280, 390 y
  320).
- **Error de red:** al simular offline y cambiar a «Diario» se muestran «—» en todos los
  contadores/cifras, se oculta el corte y la consola queda vacía.
- **Consola:** `errores_consola: []` en las cuatro capturas.
- **Privacidad:** el HTML solo contiene conteos agregados; no hay nombres de
  organizaciones, conjuntos, usuarios ni correos. La landing no recibió cambios.
