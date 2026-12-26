# Estadísticas web y de usuarios, y versión pública en la landing (#363, #365)

VIE registra páginas públicas vistas para que la superadministración de plataforma consulte
el tráfico del sitio por ciudad y ventana temporal, junto con una foto agregada del estado
de usuarios, suscripciones y pruebas. La landing puede mostrar una versión mínima
**opcional y apagada por defecto**, activada desde el panel.

## Qué se cuenta

Solo son visitas las respuestas `GET` con estado `200` y `Content-Type: text/html` de la
lista blanca pública:

| Cuenta | No cuenta |
|---|---|
| `/`, `/login`, `/acerca`, `/suscribirse`, `/condiciones` | `/plataforma`, `/admin*`, `/guarda*`, `/residente`, `/piscina`, `/cuenta`, `/soporte` |
| Peticiones sin cookie de sesión (`vie_session`) | Peticiones con sesión iniciada |
| Navegadores con `User-Agent` no vacío que no coincide con bots conocidos | Redirecciones (303/307), errores (4xx/5xx), `HEAD`/`POST`, `/api*`, `/static*`, `/i18n*`, `/health` |
| Peticiones normales | Prefetch o prerender (`Sec-Purpose`/`Purpose`/`X-Moz`) y rutas con token (p. ej. `/invitacion/{token}`, `/reclamo/{token}`, `/suscripcion/estado/{token}`) |

Los filtros de bots y prefetch son aproximados: el total es un indicador de tráfico, no una
métrica auditable ni de facturación. No se guarda `User-Agent`.

## Arquitectura

```mermaid
flowchart LR
  N[Navegador] -->|GET HTML pública sin sesión| M[Middleware registrar_visitas_web]
  M -->|respuesta ya enviada| B[Búfer acotado 2048]
  B -->|cada 5 s o consulta de API| V[(visitas_web_hora)]
  S[Superadmin /plataforma] -->|GET /api/plataforma/estadisticas-web| R[resumen por ventana UTC]
  R --> V
  S -->|PATCH config| C[(estadisticas_web_config id=1)]
  L[Landing /] -->|si mostrar_en_landing| P[resumen_publico cache 60 s]
  P --> V
```

## Modelo y retención

- `visitas_web_hora`: clave compuesta `(hora_utc, pais, ciudad)` y contador `visitas`. El
  bucket es la hora UTC exacta. No tiene IP, usuario, ruta, query string, token ni
  identificador de sesión.
- `estadisticas_web_config`: fila única `id=1` con `mostrar_en_landing` (booleano, por
  defecto `False`), `actualizado_por` (PII cifrada por `PiiText`) y `actualizado_at`.
- Las cadenas vacías son el centinela no nulo de país/ciudad desconocidos para que el
  `INSERT ... ON CONFLICT DO UPDATE` agrupe igual en SQLite y PostgreSQL.
- Retención: **13 meses** (`MESES_RETENCION` en `app/estadisticas_web.py`), con purga
  diaria y al arrancar, aislada para no abortar las demás limpiezas. Un fallo de base en el
  registro o en el volcado se registra sin datos personales y no rompe la respuesta.
- Escritura: el middleware encola en un búfer acotado (`MAX_PENDIENTES = 2048`). El volcado
  se ejecuta cada 5 s, al apagar y antes de consultar la API. Si el búfer está lleno se
  descartan visitas (fail-open). La landing nunca llama al volcado en el render.

## Ventanas

Todas son móviles y se agrupan en UTC (el día empieza a las 00:00 UTC); la ventana por
defecto es `mensual`:

| Ventana | Rango | Granularidad de la serie |
|---|---|---|
| `diario` | últimas 24 horas | 24 horas |
| `semanal` | últimos 7 días | 7 días |
| `mensual` | últimos 30 días | 30 días |
| `anual` | últimos 12 meses | 12 meses |

La API devuelve `ventana`, `desde`, `hasta`, `granularidad`, `total`, `ciudades_distintas`,
`ciudades` (top 10), `otras_ciudades`, `sin_ciudad`, `serie`, `geo_disponible`, `hay_datos`,
`promedio`, `pico`, `total_periodo_anterior`, `variacion_porcentaje` y `con_ciudad`.
`promedio` divide el total entre los buckets de la ventana (horas, días o meses), `pico`
identifica el bucket con más páginas vistas, `variacion_porcentaje` compara con el periodo
inmediatamente anterior de igual duración (`null` si aquel tenía cero) y `con_ciudad` resume
la cobertura de ubicación conocida. Los porcentajes se calculan sobre el total de la
ventana, incluidas las visitas sin ciudad y las agrupadas en «Otras ciudades».

## Estado actual de usuarios y suscripciones (#365, #369)

La tarjeta `#estadisticas-web` incluye el bloque **«Estado actual (UTC)»**, una foto
independiente de la ventana de tráfico. Se calcula con un único `ahora` UTC y se expone en
`estado_actual` de la API de superadministración; la landing pública no lo muestra.

| Campo | Definición |
|---|---|
| `corte_utc` | Momento de la foto en ISO UTC |
| `suscripciones_activas` | Conjuntos con estado efectivo `activa` o `cancelada_al_final` (pagos vigentes; la cancelación conserva el periodo pagado) |
| `suscripciones_vencidas` | Conjuntos con estado efectivo `vencida` |
| `suscripciones_canceladas` | Conjuntos con estado efectivo `cancelada` |
| `suscripciones_pendientes` | Conjuntos con estado efectivo `pendiente` (sin prueba activa ni vencida) |
| `pruebas_activas` | Conjuntos con estado efectivo `prueba` (`inicio_en <= ahora < fin_en`, prueba no convertida ni purgada) |
| `pruebas_por_vencer` | Pruebas activas cuyo `fin_en` cae dentro de `prueba_dias_aviso` días |
| `pruebas_vencidas` | Conjuntos con estado efectivo `prueba_vencida` |
| `en_gracia` | Conjuntos con estado efectivo `gracia`; se muestra aparte y no suma a las activas |
| `exentas` | Conjuntos sin fila en `Suscripcion` (estado efectivo `exenta`), sin filtrar por `Conjunto.active` |
| `usuarios_registrados` | Usuarios con `conjunto_id` no nulo, activos e inactivos; excluye al superadmin |
| `usuarios_habilitados` | Usuarios con `active=True` y `conjunto_id` no nulo; no mide sesiones |
| `usuarios_inactivos` | Usuarios con `active=False` y `conjunto_id` no nulo |

Los estados no activos se muestran separados y no se suman a `suscripciones_activas`; una
suscripción `pendiente` con `cancelar_al_final=True` sigue siendo pendiente salvo que esté
en su prueba vigente. No se guardan ni devuelven nombres, correos, usuarios ni
identificadores; solo conteos agregados. La asamblea funcional de #365 decidió mantener
estas métricas solo en la superadministración y no exponerlas en la landing.

## Ciudades y geolocalización

La ciudad se estima sin llamadas externas por visita:

1. **Base local MMDB** en `VIE_GEOIP_DB` (MaxMind GeoLite2 City o DB-IP City Lite),
   leída con `geoip2` (incluido en `requirements.txt`). Solo se consultan IPs globales; las
   privadas, loopback o inválidas quedan sin ciudad. La IP no se persiste ni se registra.
2. **Cabeceras de borde** `CF-IPCity`/`CF-IPCountry` únicamente si
   `VIE_CLIENT_IP_HEADER=cf-connecting-ip`, `VIE_TRUSTED_PROXIES` está definido y el peer
   pertenece a esas redes. Sin esa frontera confiable las cabeceras se ignoran para evitar
   ciudades falsificadas.
3. País y ciudad se normalizan (NFC, sin controles ni caracteres raros, espacios
   colapsados, país ISO de dos letras válido, largo máximo 120). Cualquier valor inválido o
   ausente cae a «Sin ciudad».

Sin `VIE_GEOIP_DB` ni cabeceras confiables, `geo_disponible` es falso y todas las visitas se
agrupan en «Sin ciudad»; el panel lo explica con un aviso. La base debe descargarse aparte
(por ejemplo GeoLite2-City.mmdb) y montarse en el servidor; no se versiona en el repositorio.

## API y panel de superadministración

- `GET /api/plataforma/estadisticas-web?ventana=diario|semanal|mensual|anual`:
  solo `superadmin` (`require_api(ROLE_SUPERADMIN)`), `Cache-Control: no-store`, valida la
  ventana por lista blanca (400 en caso contrario), vuelca el búfer antes de leer y añade
  `estado_actual` calculado con el mismo corte UTC.
- `PATCH /api/plataforma/estadisticas-web/config` con
  `{"mostrar_en_landing": true|false}`: solo `superadmin`, valida `Origin`/`Referer`/
  `Sec-Fetch-Site` con `exigir_origen`, guarda el actor cifrado y devuelve el estado.
  Nace apagado; el apagado retira la sección de la landing de inmediato porque el HTML no se
  cachea.
- La tarjeta `#estadisticas-web` en `/plataforma` nace plegada, se ubica tras
  `#asistente-uso`, carga solo al abrirse o si la URL trae `?web_ventana=` o el hash
  `#estadisticas-web`, y refleja la ventana en la URL con `replaceState` sin tocar `org`,
  `conjunto` ni otros parámetros. Muestra páginas vistas totales, ciudades distintas,
  promedio por hora/día/mes, pico del periodo, variación frente al periodo anterior y
  porcentaje con ubicación conocida, además de la serie, el top 10 de ciudades y el
  interruptor de la landing con botón **Guardar** explícito. Encima del bloque de tráfico
  muestra el estado actual UTC agrupado en **Suscripciones y pruebas** (activas, en gracia,
  pruebas activas/por vencer/vencidas, vencidas, canceladas, pendientes y exentas) y
  **Usuarios** (registrados, habilitados e inactivos).

## Versión pública en la landing

Con `mostrar_en_landing=True` y datos en los últimos 30 días, la landing (`/`) muestra un
bloque estático entre «Cómo funciona» y «Código abierto» con:

- título y periodo «últimos 30 días (UTC)»;
- total de **páginas vistas**;
- cantidad de **ciudades distintas** solo si hay ciudad disponible y es mayor que cero;
- nota de conteo anónimo.

No muestra nombres de ciudades, series, tablas ni IP, no usa JavaScript y no crea un endpoint
público. El resumen público se cachea 60 s en memoria y se invalida al cambiar el interruptor;
si no hay datos, la consulta falla o el interruptor está apagado, la sección se omite sin
romper la landing.

## Privacidad y cumplimiento

- No se guarda IP ni identificador personal; la ciudad/país se usa en memoria en el momento
  de la visita para agregar el contador. La política y el inventario están en
  [`docs/pii.md`](pii.md) y [`docs/pii-en.md`](pii-en.md), y la retención en
  [`docs/soc2/06-retencion-privacidad.md`](soc2/06-retencion-privacidad.md).
- La IP no se envía a terceros. Si se usa una base local, el archivo debe mantenerse
  actualizado fuera del repositorio.
- Los conteos bajos por ciudad pueden ser sensibles en teoría; por eso la landing no
  publica nombres de ciudades y los agregados se purgan a los 13 meses.
- El actor del interruptor se guarda cifrado (`actualizado_por`); no se escribe en logs ni se
  devuelve en respuestas.

## Variables de entorno

| Variable | Uso |
|---|---|
| `VIE_GEOIP_DB` | Ruta a una base MMDB local (`GeoLite2-City.mmdb` o `dbip-city-lite.mmdb`); vacío = sin ciudad salvo cabeceras confiables |
| `VIE_CLIENT_IP_HEADER` | Debe ser `cf-connecting-ip` para leer `CF-IPCity`/`CF-IPCountry` |
| `VIE_TRUSTED_PROXIES` | Redes CIDR de proxies confiables; obligatorio para aceptar cabeceras de ciudad de Cloudflare |

`VIE_RETENCION_VISITAS` no cambia esta retención: los agregados web usan la constante de 13
meses del módulo.

## Pruebas y QA

- `tests/test_estadisticas_web.py`: permiso 401/403, ventanas y series, top 10 + otras + sin
  ciudad, búfer/fail-open, cabeceras confiables, privacidad, retención, landing opcional,
  CSP, IDs y claves i18n.
- `tests/test_estadisticas_usuarios_365.py`: definiciones de estados activos y no activos,
  prueba por vencer/vencida, usuarios registrados/habilitados/inactivos, exclusión de
  superadmin y contrato `estado_actual` de la API.
- `tests/test_idiomas.py` valida la paridad de los cuatro catálogos y
  `tests/test_sintaxis_js.py` la sintaxis de `app/static/js/estadisticas_web.js`.
- Evidencia visual en `docs/qa/estadisticas-web-363/` (panel abierto/cerrado y landing en
  escritorio y móvil, con datos sintéticos), `docs/qa/estadisticas-usuarios-365/` (primera
  versión del bloque de usuarios) y `docs/qa/estadisticas-usuarios-369/` (estado ampliado
  con no activos y usuarios registrados/habilitados/inactivos en escritorio y móvil).

## Reversión

Revertir el cambio retira el modelo, el middleware, los endpoints, la tarjeta, la sección
pública y las claves i18n. Las tablas `visitas_web_hora` y `estadisticas_web_config` quedan
inertes si no se borran; se pueden eliminar con SQL documentado en una operación autorizada.
Apagar `mostrar_en_landing` ya oculta la sección pública sin desplegar código.
