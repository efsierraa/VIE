# QA visual — Estado ampliado de usuarios y suscripciones (#369)

- Fecha: 2026-12-26.
- Rama: `efsierraa/estadisticas-usuarios-amplia-369` (base `main` `0593e8ff`).
- Entorno: Chrome headless (`--headless=new`) por CDP, SQLite aislado en
  `ignored/qa-369/vie-qa.db`, servidor local `http://127.0.0.1:8798`.
- Datos sintéticos: 273 páginas vistas en 138 buckets UTC (15 ciudades), 14 conjuntos con
  suscripciones/pruebas en todos los estados y usuarios activos/inactivos. No se usaron
  producción, secretos ni PII real.
- Variables del servidor: `VIE_ENFORCE_ADMIN_2FA=0`, `VIE_RATE_LIMIT=0`,
  `VIE_CLIENT_IP_HEADER=cf-connecting-ip`, `VIE_TRUSTED_PROXIES=127.0.0.1/32`,
  `VIE_GEOIP_DB` vacío; `EstadisticasWebConfig.mostrar_en_landing=False`.
- Medidas completas: [`medidas.json`](medidas.json).

## Capturas

| Archivo | Vista | Qué demuestra |
|---|---|---|
| `plataforma-estado-usuarios-369-escritorio-1280.png` | `/plataforma`, 1280×900 | Estado ampliado: 9 tarjetas de suscripciones/pruebas y 3 de usuarios, con corte UTC y nota de definiciones |
| `plataforma-estado-usuarios-369-escritorio-1280-usuarios.png` | `/plataforma`, 1280×900 | Grupo Usuarios (registrados, habilitados, inactivos) y transición a Tráfico web |
| `plataforma-estado-usuarios-369-movil-390.png` | `/plataforma`, 390×844 | Inicio del bloque de suscripciones a 390, sin desborde |
| `plataforma-estado-usuarios-369-movil-390-usuarios.png` | `/plataforma`, 390×844 | Grupo Usuarios y nota de definiciones a 390 |
| `plataforma-estado-usuarios-369-movil-320.png` | `/plataforma`, 320×720 | Suscripciones/pruebas en dos columnas a 320 |
| `plataforma-estado-usuarios-369-movil-320-usuarios.png` | `/plataforma`, 320×720 | Usuarios registrados/habilitados/inactivos y Tráfico web a 320 |
| `plataforma-error-escritorio-1280.png` | `/plataforma`, 1280×900 | Error de red: todos los contadores (incluidos nuevos estados y usuarios), corte y cifras web quedan en «—» |

## Resultados

- **Suscripciones y pruebas:** 4 activas (incluye una `cancelada_al_final`), 1 en gracia,
  1 vencida, 1 cancelada, 2 pendientes (una con `cancelar_al_final=True`), 2 pruebas
  activas, 1 prueba por vencer, 1 prueba vencida y 1 exenta.
- **Usuarios:** 13 registrados, 11 habilitados, 2 inactivos. El superadmin no se cuenta;
  una cuenta inactiva dentro de un conjunto activo sí se descuenta de habilitados.
- **Móvil:** 18 tarjetas (12 de estado + 6 web) se acomodan en dos columnas a 390/320;
  `documento_scroll_width == documento_client_width` en 1280, 390 y 320.
- **Error de red:** todos los contadores y el corte se limpian a «—»; no quedan valores
  obsoletos ni datos de una ventana anterior.
- **Consola:** `errores_consola: []` en todas las capturas.
- **Privacidad:** solo conteos agregados; no hay nombres, correos, usuarios ni
  identificadores en el DOM. La landing no cambia.
