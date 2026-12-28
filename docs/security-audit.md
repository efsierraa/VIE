# Revisión de seguridad con `security-audit`

VIE usa la skill [`cloudflare/security-audit-skill`](https://github.com/cloudflare/security-audit-skill)
(MIT) para preguntas de seguridad, revisión de cambios sensibles y auditorías enfocadas.
La skill está versionada en `.agents/skills/security-audit/`, fijada en `skills-lock.json`
(commit `ff8913ca900023b4b50b7d0db54fb9c321d7d29f`) y se carga con
`skill://security-audit`. La regla operativa está en `AGENTS.md`.

## Modos de uso

| Modo | Cuándo se usa | Qué hace |
|---|---|---|
| Guía | Preguntas, revisión de un archivo o flujo concreto. | Lee el código indicado, contrasta límites de confianza y reporta hallazgos con evidencia; no crea archivos de auditoría ni lanza agentes masivos. |
| Diff review | PR que toca autenticación, sesiones, permisos, PII, pagos, webhooks, CSP, subidas o dependencias. | Revisa el diff contra la base y el código que lo llama; los hallazgos confirmados se corrigen o se rechazan con motivo técnico en la PR. |
| Auditoría completa | Pedido explícito con alcance y presupuesto. | Ejecuta primero `node .agents/skills/security-audit/advise.cjs --repo .`, acota unidades si hace falta, reparte paquetes y consolida resultados. |

La revisión es de solo lectura sobre el repositorio: no lee `.env`, `ignored/secrets.env`,
variables de entorno del host ni secretos; no consulta producción ni endpoints vivos; no
ejecuta código del objetivo fuera de un sandbox con red bloqueada. Los informes, planes y
baselines quedan en `ignored/` o en un directorio privado, nunca en el repositorio.

## Diagnóstico inicial

El 2026-12-28 se ejecutó `node .agents/skills/security-audit/advise.cjs --repo .`:

- Repositorio completo: 53 unidades, 206 archivos, 138 agentes, costo estimado de 2,6 h.
  El plan pide aprobación para consultar dependencias por red (OSV) y no tiene modelo de
  amenazas ni virtualenv.
- Alcance acotado a `app/auth.py`, `app/security.py`, `app/pii.py`,
  `app/routers/api.py` y `app/routers/web.py`: 3 unidades, 5 archivos, 47 agentes y costo
  estimado de 1 h.

La auditoría completa de 138 agentes no se ejecutó: requiere un pedido explícito con
alcance y presupuesto, y la consulta de dependencias por red. En su lugar se hizo una
revisión enfocada en modo guía sobre los bordes de mayor riesgo, separada en dos
revisiones de solo lectura: autenticación/sesión/CSRF/CSP y PII/webhooks/subidas/límites.

## Hallazgos corregidos

| Severidad | Hallazgo | Corrección |
|---|---|---|
| Alta | Un texto controlado por el usuario que empieza por `enc:v1:` se guardaba sin cifrar como si ya fuera un token. Al leerlo o migrarlo, el descifrado fallaba y podía tumbar la lectura de feedback/paquetes y el arranque (`_migrar_pii`). | `app/pii.py`: `cifrar_texto` solo conserva el valor si el token descifra con una clave configurada; si el prefijo es literal, lo cifra como dato normal. Un token con formato Fernet válido que no abre con ninguna clave configurada levanta `PiiDescifradoError` en lugar de re-cifrarse y perder el dato. `PiiText.process_bind_param` usa `cifrar_texto`. Un token no ASCII ahora reporta `PiiDescifradoError`. Pruebas en `tests/test_pii.py::test_texto_con_prefijo_literal_se_cifra_y_se_recupera` y `test_token_de_clave_retirada_no_se_recifra`. |
| Media | `POST /login` no validaba origen: un formulario cruzado podía iniciar sesión con la cuenta del atacante (login CSRF) y dejar la víctima en ese conjunto. | `app/routers/web.py`: `exigir_origen(..., requerido=True)` en `/login`, `/login/2fa` y `/login/2fa-setup` antes de crear la sesión. El navegador envía `Origin`/`Referer` o `Sec-Fetch-Site`; un cliente sin navegador que llame a esos POST debe enviar `Origin` propio o `Referer` del mismo origen. Prueba en `tests/test_seguridad.py::test_login_rechaza_origen_cruzado_sin_crear_sesion`. |
| Media | Las rutas de gestión 2FA (`/api/me/2fa/setup/start`, `/setup/verify`, `/disable`, `/backup/regenerar`) verificaban contraseña o TOTP sin límite por ruta; una sesión robada podía probar contraseñas o códigos contra el límite global de 600/min. | `app/routers/api.py`: las cuatro rutas comparten el contador `2fa-me` (10 intentos por 600 s) y registran cada contraseña o código incorrecto. Prueba en `tests/test_seguridad.py::test_2fa_gestion_frena_intentos_de_clave`. |
| Baja | El login con un par conjunto/usuario inexistente respondía sin ejecutar bcrypt, lo que filtraba por tiempo la existencia de cuentas. | `app/routers/web.py`: `_verificar_password_login` ejecuta bcrypt contra un hash ficticio cuando el usuario no existe. |

Las pruebas enfocadas de PII, seguridad, 2FA, sesión única y feedback se ejecutaron
después de los cambios: **65 passed** en 3,51 s.

## Puntos de despliegue que no se cambian en código

- **Cookies `Secure` y HSTS:** `app/auth.py` y `app/main.py` los activan con
  `VIE_COOKIE_SECURE=1`. La variable está documentada en `README.md` y `.env.example`,
  pero su valor real vive en el panel de despliegue y no se consultó en esta revisión.
  Debe estar en `1` en producción y el borde debe redirigir HTTP a HTTPS.
- **IP real del cliente:** los límites confían en `VIE_CLIENT_IP_HEADER` solo con
  `VIE_TRUSTED_PROXIES` o `VIE_PROXY_CONFIABLE=1`, y Uvicorn debe arrancar con
  `--no-proxy-headers` según `docs/seguridad-ddos.md` y `.env.example`. La configuración
  efectiva del servicio no se leyó; queda como verificación de operación, no como cambio
  de esta PR.

## Revisado sin hallazgo confirmado

- Firma HMAC y tolerancia temporal de webhooks de Mercado Pago; consumo del recurso real
  antes de activar una suscripción.
- Descargas de adjuntos y lectura de imágenes de la wiki: validación de ruta base,
  `O_NOFOLLOW`, tamaño y pertenencia.
- IDOR y cruce de conjuntos en rutas operativas; asignación por `conjunto_id`,
  `objeto_conjunto` y `usuario_conjunto`.
- Límites de tasa globales, tamaño máximo de solicitud, validación de IP de proxy y
  limpieza de cabeceras.
- Subidas de fotos, documentos, feedback y video developer: validación de tipo, tamaño,
  recodificación con Pillow y hash.
- CSP, `frame-ancestors 'none'`, redirección de `/idioma` y validación de destinos locales.
- Cookies de sesión: `HttpOnly`, `SameSite=Lax`, `sid` aleatorio y hash en base de datos.
