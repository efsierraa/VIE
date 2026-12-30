# Seguridad de VIE

## Reportar una vulnerabilidad

Si encuentras una falla de seguridad, **no abras un issue público**. Usa el reporte privado de GitHub (pestaña *Security* → *Report a vulnerability*) del repositorio, o escribe directamente al mantenedor.

Respondemos en un máximo de 7 días y publicamos el fix junto con un aviso.

## Versiones con soporte

| Versión | Soporte |
|---|---|
| `main` (última en producción) | Sí |
| Versiones anteriores | No |

## Controles implementados (resumen)

- Claves con **bcrypt**; mínimo 8 caracteres; cambio de clave por el usuario y reasignación por administración
- Sesiones firmadas (HttpOnly, SameSite=Lax, Secure en producción, expiran a las 12 h)
- Autorización por conjunto, por rol y por propietario del recurso (sin IDOR conocidos); cruzar de conjunto devuelve 404
- Códigos QR firmados con HMAC y sal por dominio (visita ≠ paquete), de un solo uso, con vigencia controlada en la base de datos y marca de tiempo de emisión validada contra la vida del registro (margen de reloj de 5 min)
- Límite global por IP (token bucket, `429` con `Retry-After`), límites por ruta contra
  fuerza bruta (login, 2FA, invitaciones, escaneos, cambio de clave e integraciones) y
  tamaño máximo de solicitud (`413`) con memoria acotada; IP resuelta con política de
  proxy para Railway (`docs/seguridad-ddos.md`)
- Fotos de paquetes validadas y re-codificadas en el servidor (sin EXIF/GPS, reescalado forzado)
- Cabeceras de seguridad (CSP, nosniff, X-Frame-Options, Referrer-Policy, HSTS en producción)
- Eventos de seguridad en el log JSON (logins, 2FA, cambios de clave, altas/bajas, reinicios 2FA, entregas)
- Segundo factor TOTP obligatorio para administración y superadministración (con códigos de respaldo de un solo uso); reinicio por otro admin con motivo auditado, o por consola (`seed_platform.py --reset-2fa`) para el superadministrador
- Invitaciones de administrador de un solo uso: token hasheado, vigencia 72 h, enlace regenerable
- Retención: fotos 30 días post-entrega; visitas finalizadas/canceladas 12 meses (`VIE_RETENTION_MONTHS`)
- Reportes de soporte: adjuntos validados y limitados, guardados fuera de `app/static`; descarga solo para administración del conjunto; el issue y los assets son públicos y exigen consentimiento; el token de GitHub vive solo en el entorno
- Altas e importación CSV: al cliente solo le llegan mensajes ligados a códigos de validación; el texto de excepciones inesperadas se registra en el servidor
- Salud pública `/health` + `X-Request-Id`; HTTPS obligatorio en producción; tráfico a la base cifrado

## Secretos de base de datos y operaciones destructivas

Los agentes que trabajan en este repositorio corren con el usuario del sistema y
pueden leer archivos ignorados o variables de entorno del host, pero no leen,
imprimen, copian, registran ni usan secretos de base de datos de producción
(`.env`, `ignored/secrets.env`, variables de entorno del host ni credenciales
equivalentes), salvo instrucción explícita del mantenedor para una tarea concreta.
Usan únicamente bases de pruebas aisladas: `tests/conftest.py` rechaza una
`VIE_TEST_DATABASE_URL` cuyo nombre de base no contenga `test`, exige
`VIE_TEST_DB_RESET=1` para vaciar su esquema y no toma `VIE_DATABASE_URL` cuando no
hay una base de pruebas definida.

Toda operación destructiva o potencialmente irreversible sobre una base de datos
(`DROP`, `TRUNCATE`, `DELETE` masivo o sin `WHERE`, purgas, resets, restauraciones,
migraciones o `ALTER` con pérdida de datos, borrado de tablas o columnas) requiere
aprobación explícita previa de un mantenedor humano, por operación. Antes de
ejecutarla, el agente expone el comando o SQL exacto, la base y el entorno objetivo
y el impacto, y espera la aprobación; no la ejecuta ni la rodea por su cuenta. El
manejo de secretos y las operaciones destructivas son responsabilidad humana; los
archivos `.env` e `ignored/` no se versionan ni se comparten. La regla completa
está en [AGENTS.md](AGENTS.md).

## Dependencias y CI

`pip-audit` audita las dependencias fijadas en `uv.lock` (exportadas con `uv export` antes de la auditoría) y es un check requerido junto con `tests`; corre
después de `tests` (`needs: tests`) en cada push, PR y `workflow_dispatch`. Así el
resultado del feed de vulnerabilidades se calcula cerca del momento en que se cumplen los
checks requeridos.

GitHub no ofrece cola de merge para repositorios públicos de una cuenta personal (la API
rechaza la regla `merge_queue` con 422; issue #295), así que la protección adicional es
operativa: el ruleset `pr-requerido` exige la rama actualizada con `main` y `AGENTS.md`
obliga a reejecutar el CI sobre el SHA exacto de la PR si `pip-audit` terminó hace más de
10 minutos o `main` recibió commits nuevos, esperar a que termine y mergear con ese
resultado. El incidente del run 50938539998 (issue #292) ocurrió porque el aviso se
publicó entre un `pip-audit` de 00:33 UTC y un merge de 00:48 UTC; con la auditoría al
final del CI y la reejecución previa al merge, esa ventana no queda abierta.

Mientras Pillow 13.0.0 no tenga una versión corregida publicada para `CVE-2026-137940`
(`GHSA-rr9w-vmjp-9cg9`; rango afectado `<= 13.0.0`), el CI pasa
`--ignore-vuln CVE-2026-137940`. La justificación: VIE usa Pillow para generar códigos QR
(`qrcode[pil]`), validar y recodificar fotos de paquetes y soporte; solo acepta JPEG, PNG y
WebP en las rutas de fotos y no llama a `ImageMath`. El fallo requiere una imagen de modo
`I` creada a partir de un TIFF manipulado y una operación `DIV_I` o `MOD_I` con divisor
`-1`. El issue #293 registra la condición de retiro: actualizar Pillow, quitar la
excepción y verificar que `pip-audit` pasa sin ella.

## Análisis estático

Code Scanning (CodeQL) revisa `main`. Un hallazgo se corrige o se descarta con una
justificación registrada en la alerta; los comentarios `codeql[...]` en el código no
silencian el análisis.

- **`js/xss-through-dom` en `app/static/js/soporte.js`**: las URLs de vista previa y
  descarga nacen de `URL.createObjectURL`, así que el navegador les asigna siempre el
  esquema `blob:`. Se usan en `img.src`, `video.src` y `a.href`, donde un `blob:` no se
  interpreta como HTML ni como JavaScript. CodeQL sigue el flujo desde `input.files`
  hasta esos destinos y reporta un riesgo que no existe; las alertas se descartan como
  falso positivo.

## Modelo de amenaza de los QR

El QR de visita y el de paquete llevan el `uuid` del registro firmado con HMAC y la
marca de tiempo de emisión de `itsdangerous.TimestampSigner`. La firma impide alterar
el contenido; no lo cifra: el uuid es legible por cualquiera que vea el código.

**Qué protege.**

- Cambiar el uuid, la marca de tiempo o la firma: el escaneo responde 400.
- Usar un QR de visita como pase de paquete (o al revés): cada tipo tiene su propia sal.
- Usar un QR de otro conjunto: la búsqueda filtra por el conjunto del guarda.
- Reutilizar un pase: la base solo permite una entrada y una salida por visita, y una
  entrega por paquete. Un pase de una visita finalizada o cancelada, o de un paquete
  entregado o cancelado, se rechaza por su estado, no por el token.
- Usar un token emitido fuera de la vida del registro: se rechaza si su marca de
  tiempo supera en más de 5 minutos el reloj actual o queda más de 5 minutos antes de
  `created_at`; en una visita pendiente, también si queda más de 5 minutos después de
  `expires_at`. Los 5 minutos absorben relojes desfasados entre procesos.

**Qué no protege.**

- Compartir una captura del QR mientras el registro siga vigente. El pase es
  compartible a propósito y no prueba quién sostiene el teléfono.
- Generar varias copias del mismo token. La unicidad no está en el token: está en el
  `uuid` y en el estado de la base. Un token viejo sigue sirviendo mientras su registro
  siga vigente, que es justo lo que necesita un pase impreso o reenviado.
- Un `VIE_SECRET` filtrado: con él se pueden firmar tokens nuevos. El estado de la base
  sigue limitando el uso, pero la integridad de la firma deja de ser confiable.
- Que la persona que presenta el QR sea el residente o el visitante esperado.

**Avisos y URL pública.** El correo, WhatsApp y la URL pública de reclamo son portadores
equivalentes al QR: poseer el enlace `/reclamo/<token>` equivale a poseer el QR. El QR
firmado de un residente solo va a los contactos de su cuenta (`users.email` y
`users.celular`); no existe un campo del guarda para redirigirlo. El enlace público usa el
mismo token firmado, solo sirve mientras el paquete esté `en_porteria` (deja de servir al
entregarse o cancelarse), no muestra nombre, documento, correo, celular ni foto, y se
sirve sin caché y sin indexar. El correo opcional de un no registrado se guarda cifrado
como PII. Estas exposiciones no cambian la regla de exoneración: la entrega solo queda como
`qr` cuando se escanea el reclamo firmado de un residente registrado.

No se agregaron tablas ni campos ni se cambió el formato del token. Los QR impresos
antes de este cambio tienen la misma estructura (`uuid.timestamp.firma`) y siguen
funcionando mientras el registro esté vigente. La visita vale hasta `expires_at`
—y, si ya entró, hasta que se marque la salida o la cierre la salida automática—; el
paquete vale mientras esté `en_porteria`, sin vencimiento por antigüedad. No se usa un
`max_age` absoluto justamente para no invalidar pases impresos de registros vigentes.

Guía 2FA admin: [docs/2fa-admin.md](docs/2fa-admin.md). Políticas base (multi-conjunto): [docs/soc2/](docs/soc2/). Respaldos: [docs/runbook-respaldos.md](docs/runbook-respaldos.md).

Detalle completo en [auditoria_seguridad.md](auditoria_seguridad.md).
