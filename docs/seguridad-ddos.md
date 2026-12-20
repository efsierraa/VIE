# Protección contra abuso y DDoS

VIE atiende el tráfico HTTP detrás del borde de Render. Este documento explica
qué protege el código de la aplicación, qué queda a cargo del borde y cómo se
configuran los límites. El código reduce abuso dirigido a la lógica de la app
(fuerza bruta, ráfagas de solicitudes, cuerpos enormes y rotación de IPs), pero
**no sustituye una protección volumétrica de red**.

## Alcance y decisiones

- **Una instancia.** Render plan gratuito ejecuta una sola instancia y suspende
  el servicio tras 15 minutos sin tráfico; los contadores viven en memoria y se
  reinician al redesplegar o despertar. Para varias instancias habría que
  compartir los contadores en un almacén externo (Redis o similar). No se añaden
  dependencias ni servicios pagos.
- **Límite global por IP.** Token bucket configurable por variables de entorno:
  600 solicitudes de ráfaga y recarga de 600 cada 60 segundos por defecto. Al
  excederlo responde `429` con `Retry-After` en segundos.
- **Límites por ruta existentes.** Login, 2FA, invitación, escaneos, cambio de
  clave y prueba de integraciones conservan sus reglas y ahora comparten la IP
  resuelta y devuelven `Retry-After`.
- **Memoria acotada.** Cada mapa de contadores tiene un máximo de claves; las
  claves vencidas se limpian y las IPs sin actividad se descartan. Un cubo por
  IP guarda solo dos números (tokens y último uso), así que la memoria no crece
  con la cantidad de solicitudes.
- **Tamaño de solicitud.** Límite configurable de 32 MiB por defecto; responde
  `413` antes de leer si `Content-Length` ya lo supera y corta el conteo durante
  la lectura si el cuerpo viene troceado o sin longitud declarada.
- **IP del cliente.** Por defecto se usa la IP del socket y se ignoran las
  cabeceras. En Render el blueprint activa `CF-Connecting-IP` y desactiva los
  proxy headers de uvicorn; no se confía en la primera entrada de
  `X-Forwarded-For`.
- **`/health`, `/i18n` y `/static`.** No consumen el límite global. `/health`
  debe responder a Render y a monitores de disponibilidad; `/i18n` sirve el
  catálogo de textos del idioma activo y `/static` los recursos de una misma
  pantalla; bloquearlos dejaría la interfaz rota sin proteger las rutas que usan
  la base. Las rutas dinámicas sí consumen el límite.

## Dónde se aplican los límites

```mermaid
flowchart TD
  C[Cliente] --> E[Borde Render / Cloudflare]
  E --> U[uvicorn --no-proxy-headers]
  U --> H[Cabeceras de seguridad + X-Request-Id]
  H --> P{¿Ruta /health, /i18n o /static?}
  P -- sí --> R[Ruta o estático]
  P -- no --> G[Límite global por IP: token bucket]
  G -- sin token --> R429[429 + Retry-After]
  G -- con token --> T[Límite de tamaño: 413 si excede]
  T --> S[Espera de esquema y ruta]
  S --> L[Límite por ruta: 429 + Retry-After]
  L --> R
```

El middleware de tamaño va por dentro del límite global y por fuera de
`GZipMiddleware` y de la espera de esquema: una solicitud enorme se rechaza
antes de esperar a la base. Si una IP ya superó el límite global, el `429` se
responde antes del límite de tamaño y sin leer el cuerpo. Las respuestas `429`
y `413` pasan por los middleware externos y conservan `X-Request-Id` y las
cabeceras de seguridad.

## Límite global por IP

Variables de entorno:

| Variable | Qué hace | Por defecto |
|---|---|---|
| `VIE_RATE_LIMIT` | `1` activa los límites de tasa (global y por ruta); `0` los desactiva para pruebas | `1` |
| `VIE_RATE_LIMIT_GLOBAL` | Ráfaga máxima de solicitudes por IP; `0` desactiva solo el límite global | `600` |
| `VIE_RATE_LIMIT_GLOBAL_VENTANA` | Segundos en que se recarga la ráfaga completa | `60` |
| `VIE_RATE_LIMIT_MAX_CLAVES` | Máximo de IPs guardadas en cada mapa de contadores | `10000` |
| `VIE_MAX_REQUEST_BYTES` | Tamaño máximo de solicitud en bytes; `0` lo desactiva | `33554432` (32 MiB) |

El token bucket empieza lleno. Cada solicitud consume un token; los tokens se
reponen a `VIE_RATE_LIMIT_GLOBAL / VIE_RATE_LIMIT_GLOBAL_VENTANA` por segundo.
Sin tokens, la respuesta es `429` con `Retry-After` igual a los segundos
necesarios para el siguiente token, mínimo 1.

Memoria y limpieza:

- Los cubos usan `OrderedDict` con tope `VIE_RATE_LIMIT_MAX_CLAVES`. Al llegar
  al tope se descarta el cubo menos usado recientemente en tiempo constante;
  los cubos inactivos por una ventana completa y las claves de intentos
  vencidas se podan de la cola LRU para que rotar IPs no vuelva cara cada
  solicitud. Descartar un cubo inactivo tras una ventana completa equivale a
  su recarga total a la tasa configurada; si un atacante rota más claves que
  el tope y fuerza la evicción de un cubo aún no vencido, ese cubo se recrea
  lleno al volver. Es el intercambio explícito entre memoria acotada y cupo
  exacto en una instancia sin almacén compartido; para garantías más estrictas
  hay que usar límites de borde o migrar los contadores a Redis.
- Los límites por ruta responden con la clave `error.api.demasiados_intentos`
  («Demasiados intentos; espera unos minutos»), pensada para ventanas de varios
  minutos, mientras el límite global usa `error.demasiadas_peticiones`
  («Demasiadas solicitudes; intenta de nuevo en unos segundos»), para ráfagas
  cortas; ambos incluyen `Retry-After` y se traducen según `vie_idioma`.
- Los intentos por ruta usan una cola por `(nombre de límite, IP)` con eventos
  de la última hora, tope de 1024 eventos por clave y tope de claves (`popleft`
  descarta el evento más antiguo). Los llamadores actuales usan `max_intentos`
  de 120 o menos, por debajo del tope; si alguno pidiera más, se le aplica el
  tope de 1024 en lugar de desactivar el límite. La poda revisa hasta 64 claves de cada
  mapa sin cortarse en la primera clave viva, y acelera de cada 1024 a cada 64
  operaciones cuando algún mapa alcanza el 80 % de `MAX_CLAVES`. El orden LRU de
  cada cola coincide con el último uso o intento, que es el mismo criterio de
  vencimiento.
- Si se escala a varias instancias, este estado no se comparte; los límites por
  IP seguirían siendo por proceso hasta migrar a un almacén compartido.

La ruta se normaliza (decodifica `%xx`, unifica separadores y resuelve `..`)
antes de decidir si es `/health`, `/i18n` o `/static`; una ruta como
`/static/../login` no queda excluida.

## IP del cliente detrás de un proxy

Render termina TLS y reenvía las solicitudes al servicio; el socket ve la IP del
proxy, no la del cliente. Además, Render define `FORWARDED_ALLOW_IPS=*` para
servicios Python. Uvicorn, con su middleware de proxy headers activo, toma la
primera entrada de `X-Forwarded-For` cuando confía en el peer; y Render anexa a
`X-Forwarded-For` sin borrar lo que envió el cliente. Por eso confiar en la
primera entrada (o en `request.client.host` con proxy headers activos) permite
falsificar la IP y saltar el límite.

La política implementada en `app/limitador.py` es:

| Variable | Valores | Comportamiento |
|---|---|---|
| `VIE_CLIENT_IP_HEADER` | vacío (por defecto), `cf-connecting-ip`, `x-forwarded-for` | Cabecera que se acepta como IP del cliente. Vacío ignora todas las cabeceras y usa la IP del socket |
| `VIE_PROXY_CONFIABLE` | `1` o vacío (por defecto) | Permite aceptar la cabecera sin `VIE_TRUSTED_PROXIES`, declarando que el único acceso público es el borde confiable (el blueprint de Render la define en `1`) |
| `VIE_PROXY_HOPS` | entero ≥ 1 (por defecto `1`) | Con `x-forwarded-for`, cuántas entradas confiables se cuentan desde la derecha; nunca se toma la primera entrada. Si es mayor que 1 exige `VIE_TRUSTED_PROXIES`; sin redes, la cabecera se ignora. Con `1`, el proxy confiable debe anexar la IP del cliente como última entrada |
| `VIE_TRUSTED_PROXIES` | IPs o CIDR separados por coma | Si se define, la cabecera solo se acepta cuando la IP del socket pertenece a una de esas redes; con `x-forwarded-for` también se validan los saltos intermedios desechados |

Reglas:

- Sin `VIE_TRUSTED_PROXIES` y sin `VIE_PROXY_CONFIABLE=1`, la cabecera se ignora
  y se usa la IP del socket; el arranque registra `proxy_sin_confianza`. Si se
  configura `VIE_PROXY_CONFIABLE=1` sin redes, se acepta de cualquier peer y el
  arranque registra `proxy_confiable_sin_redes`. Si la cabecera falta, viene
  duplicada, no es una IP válida o el peer no está en `VIE_TRUSTED_PROXIES`, se
  usa la IP del socket. Para `X-Forwarded-For` se exige una sola cabecera con
  la lista separada por comas (varias cabeceras se rechazan y caen al socket) y,
  si hay redes configuradas, los saltos intermedios deben pertenecer a ellas.
  Con `VIE_PROXY_HOPS > 1` y sin `VIE_TRUSTED_PROXIES`, la cabecera
  `X-Forwarded-For` se ignora y el arranque registra `xff_saltos_sin_redes`.
  La IP del socket nunca se toma de cabeceras del cliente.
- En Render, `render.yaml` usa `VIE_CLIENT_IP_HEADER=cf-connecting-ip` y
  `startCommand: uvicorn ... --no-proxy-headers`. Cloudflare documenta que
  `CF-Connecting-IP` lleva la IP del cliente que conecta a Cloudflare y
  recomienda usar esa cabecera en lugar de `X-Forwarded-For`; Render documenta
  que todo el tráfico entrante pasa por la red global de Cloudflare y que el
  puerto del servicio no se expone directamente a internet. Es el mismo
  criterio de confianza del borde que recomienda Cloudflare: si se pone un
  Cloudflare propio delante del origen, hay que autenticar la conexión al origen
  (Authenticated Origin Pulls o Cloudflare Tunnel) o restringir el peer con
  `VIE_TRUSTED_PROXIES`.
- Si se elige `x-forwarded-for`, `VIE_PROXY_HOPS` debe ser la cantidad exacta de
  proxies confiables que anexan su entrada. Una prueba pública de terceros en
  Render observó `forged, cliente, cloudflare` (dos saltos), pero Render no
  garantiza ese número; por eso el blueprint prefiere `cf-connecting-ip`.
- En `render.yaml`, `VIE_CLIENT_IP_HEADER=cf-connecting-ip` se acompaña de
  `VIE_PROXY_CONFIABLE=1` y `--no-proxy-headers`: la cabecera solo se confía
  porque el acceso público pasa por el borde de Render y la instancia no está
  expuesta directamente. Si se retira `VIE_PROXY_CONFIABLE`, la cabecera se
  ignora y se usa la IP del proxy (bucket compartido pero no falsificable).
  Con `VIE_PROXY_CONFIABLE=1`, sin `VIE_TRUSTED_PROXIES` y sin
  `--no-proxy-headers` en `sys.argv`, el arranque registra
  `proxy_headers_uvicorn_activos` como advertencia.
- `VIE_TRUSTED_PROXIES` debe incluir las redes de todos los proxies del borde y
  de los saltos intermedios (pueden ser rangos públicos de Render/Cloudflare si
  el borde y los saltos los usan); si no cubre un salto, esa cabecera se
  descarta y se usa la IP del socket.
- **Servicio existente en Render:** el `startCommand` se guarda en el dashboard
  y no se actualiza solo al cambiar `render.yaml`. Antes de confiar en
  `CF-Connecting-IP`, confirma que el Start Command efectivo incluye
  `--no-proxy-headers` (o recrea el servicio desde el blueprint). Si conserva
  el comando anterior, uvicorn seguirá reescribiendo `request.client.host` con
  la primera entrada de `X-Forwarded-For` que Render anexa sin limpiar.
- Los logs de advertencia de `login_fallido` y `cambio_clave_fallado`
  registran la IP resuelta (`ip`); el peer del socket se registra además solo
  si el nivel debug está habilitado (`login_fallido_peer` y
  `cambio_clave_fallado_peer`) para diagnosticar la configuración de proxy sin
  exponer la topología interna en los logs normales. Las pruebas eliminan el límite global y, con
  uvicorn por defecto,
  el middleware de proxy headers seguiría pudiendo reescribir
  `request.client.host`; por eso los comandos de arranque del repo usan
  `--no-proxy-headers`.

## Límite de tamaño de solicitud

`VIE_MAX_REQUEST_BYTES` vale 32 MiB por defecto (33 554 432 bytes). El valor se
eligió a partir de las cargas legítimas existentes:

| Carga legítima | Límite actual |
|---|---|
| Adjuntos de soporte (`POST /api/feedback`) | 4 archivos; 5 MiB por imagen, 15 MiB por video y **25 MiB en total** (`FEEDBACK_TOTAL`) más el sobre multipart |
| Fotos de paquete o de documento en JSON base64 | cadena `data:` de hasta 3 000 000 caracteres (foto cruda de 2 MB máximo) |
| Importación CSV (`POST /api/users/csv`) | 2 000 000 bytes, con `400` si se supera |

Con 32 MiB entran los 25 MiB de adjuntos y el sobre multipart con margen. Las
validaciones por archivo y por ruta siguen vigentes: el límite global solo evita
que un cuerpo arbitrariamente grande llegue a parsearse.

Comportamiento:

1. Si `Content-Length` declarado supera el límite, se responde `413` sin leer el
   cuerpo.
2. Si el cuerpo llega troceado, sin `Content-Length` o con una longitud menor a
   la real, el middleware cuenta los bytes en cada lectura y lanza `413` en
   cuanto se supera el límite; no acumula el cuerpo en memoria.
3. La respuesta es JSON con `detail` y conserva las cabeceras de seguridad y
   `X-Request-Id`.

## Límites por ruta existentes

Todos usan la IP resuelta y conservan su ventana; el `429` ahora incluye
`Retry-After`.

| Límite | Ruta o acción | Máximo en ventana |
|---|---|---|
| `login` | `POST /login` (fallos) | 10 en 600 s |
| `login-2fa` | `POST /login/2fa` y `/login/2fa-setup` (fallos) | 5 en 300 s |
| `invitacion` | `POST /invitacion/{token}` (errores) | 10 en 600 s |
| `scan` | `POST /api/scan` y `/api/scan/qr` | 120 en 600 s |
| `scan-pkg` | `POST /api/packages/scan` | 60 en 600 s |
| `pw-me` | `POST /api/me/password` (fallos) | 10 en 600 s |
| `probar-integracion` | `POST /api/plataforma/integraciones/probar` | 10 en 60 s |
| Reportes de soporte | `POST /api/feedback` | 5 por cuenta y hora (consulta en base, no en memoria) |

## Capas de borde recomendadas

El código no puede absorber un ataque volumétrico: la instancia gratuita de
Render tiene 0.1 CPU y 512 MB de RAM y un solo proceso. La primera capa es el
borde:

1. **Render (incluido en todos los planes).** Render documenta protección DDoS
   gratuita para todos los servicios web usando la infraestructura de Cloudflare:
   mitiga capas 3/4 y filtros heurísticos de capa 7. El mismo artículo aclara
   que el tráfico de capa 7 dirigido a la lógica de la app (credential stuffing,
   abuso de API, solicitudes lentas) puede llegar a la aplicación y debe
   defenderse con límites de aplicación. No requiere configuración.
2. **Cloudflare delante del servicio (opcional si aparece abuso sostenido).**
   Cloudflare ofrece DDoS en todos los planes y reglas de rate limiting por
   zona. Según su documentación, el plan gratuito permite **1 regla**, con
   campos de expresión `Path` y `Verified Bot`, conteo por IP y periodo de 10 s;
   Pro permite 2 reglas y periodos de hasta 1 minuto; los planes mayores añaden
   más reglas, campos y duración de mitigación. Los contadores pueden tardar
   unos segundos en actualizarse, así que algunas solicitudes de exceso pueden
   llegar al origen antes del bloqueo. Si se usa Cloudflare propio delante de
   Render, hay que autenticar la conexión al origen (Authenticated Origin Pulls
   o Cloudflare Tunnel) y revisar qué cabecera de IP se configura con
   `VIE_CLIENT_IP_HEADER`; un `onrender.com` público sigue siendo alcanzable
   fuera de esa ruta salvo que se restrinja.
3. **Aplicación (este cambio).** Límite global por IP, límites por ruta, tamaño
   máximo de solicitud y memoria acotada para frenar ráfagas pequeñas y abuso
   dirigido sin esperar a que el borde bloquee.
4. **Operación.** Revisar las métricas de Render (solicitudes, CPU, memoria) y
   los logs ante un pico; ajustar `VIE_RATE_LIMIT_GLOBAL` y su ventana si el
   tráfico legítimo de un conjunto compartido por NAT necesita más margen. Los
   servicios gratuitos de Render se suspenden a los 15 minutos sin tráfico y
   tienen límite de horas mensuales; la protección de borde no evita esa
   suspensión.

## Benchmark local reproducible

Métrica: latencia p50/p95 (ms), conteo de estados y tasa de `429` de solicitudes
sintéticas locales contra `/acerca`, con `scripts/benchmark_proteccion.py`. El
script usa el transporte ASGI en proceso, sin red externa ni tráfico a otros
hosts, y calienta la plantilla antes de medir. Mide el comportamiento del
middleware en local; no pretende estimar la capacidad de Render.

Comando ejecutado el 2026-12-20 (Windows, Python 3.15.0, FastAPI 0.168.3,
Starlette 1.10.0, httpx 0.29.0):

```powershell
python scripts/benchmark_proteccion.py --requests 500 --concurrency 10 --limit 50 --window 60
```

Resultados reales de esa ejecución:

| Escenario | Solicitudes | Estados | p50 (ms) | p95 (ms) | Media (ms) | Tasa 429 | 429 con `Retry-After` |
|---|---:|---|---:|---:|---:|---:|---:|
| Base sin limitador | 500 | 200: 500 | 16.76 | 22.93 | 17.76 | 0 | 0 |
| Global con cupo holgado (1 000 000) | 500 | 200: 500 | 17.22 | 22.01 | 18.00 | 0 | 0 |
| Global limitado a 50 en 60 s | 500 | 200: 50; 429: 450 | 6.38 | 17.50 | 7.36 | 0.90 | 450 |

Lectura: el escenario con cupo holgado mide el costo del limitador sin
rechazos y no valida el `429`; para eso está el escenario limitado. La media
con cupo holgado pasó de 17.76 a 18.00 ms (ruido de la prueba en proceso;
ejecuciones sucesivas variaron según la carga del equipo); con límite de 50
pasaron 50 respuestas `200` y las 450 restantes recibieron `429`, todas con
`Retry-After`. La muestra no mide latencia de red ni la CPU limitada de Render.

## Pruebas automatizadas

`tests/test_proteccion_ddos.py` cubre:

- `429` global y por ruta con `Retry-After`, cabeceras de seguridad y
  `X-Request-Id`.
- Recuperación al terminar la ventana e aislamiento por IP.
- Política de IP con socket, `X-Forwarded-For` por saltos desde la derecha,
  `CF-Connecting-IP`, peers no confiables, cabeceras duplicadas y
  anti-spoofing.
- Tope de claves en ambos mapas, limpieza de claves vencidas y poda periódica.
- Concurrencia del token bucket (25 permitidas de 200 llamadas concurrentes).
- `413` por `Content-Length` sin leer el cuerpo, por cuerpo troceado (ASGI y app
  real) y que el límite por defecto cubra adjuntos y cargas legítimas; con
  `Transfer-Encoding` se ignora `Content-Length` y se cuenta al leer.
- Exclusión de `/health`, `/i18n` y `/static`, normalización de rutas y que la
  app siga funcionando con los limitadores activos.
- Mensajes visibles de `429` y `413` traducidos en español e inglés desde
  `app/i18n/es.json` y `app/i18n/en.json`.

La suite completa se ejecuta con `python -m pytest -q`.

## Referencias consultadas

- [Render — DDoS Protection](https://render.com/docs/ddos-protection)
- [Render — How Render handles DDoS attacks](https://render.com/articles/how-render-handles-ddos-attacks)
- [Render — Web Services (puerto no accesible directamente)](https://render.com/docs/web-services)
- [Render — Default Environment Variables (`FORWARDED_ALLOW_IPS=*`, `RENDER`)](https://render.com/docs/environment-variables)
- [Render — Deploy for Free (una instancia, spin down, límites)](https://render.com/docs/free)
- [Render Feedback — Send the correct X_FORWARDED_FOR (no limpia XFF)](https://feedback.render.com/features/p/send-the-correct-x-forwarded-for)
- [Cloudflare — HTTP headers (`CF-Connecting-IP`, `X-Forwarded-For`, confianza en el origen)](https://developers.cloudflare.com/fundamentals/reference/http-headers/)
- [Cloudflare — DDoS Protection](https://developers.cloudflare.com/ddos-protection/)
- [Cloudflare — Rate limiting rules (disponibilidad por plan)](https://developers.cloudflare.com/waf/rate-limiting-rules/)
- [GoodTurn — prueba pública en Render sobre XFF y `CF-Connecting-IP` (no oficial)](https://goodturn.ai/p/gtp_01m85j5n6seyb9ffpyt1ssekrh)
