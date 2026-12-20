# Política de seguridad (un conjunto)

Operador: la administración del conjunto. VIE es la herramienta.

1. Solo `main` en producción. Cambios por PR con CI verde y checks requeridos (pytest en SQLite y PostgreSQL + pip-audit bloqueante).
2. Secretos solo en variables de entorno (`VIE_SECRET`, `VIE_DATABASE_URL`). Nunca en el repo ni en respaldos subidos a Git.
3. Acceso mínimo por rol: residente ve lo suyo, guarda opera portería, admin gestiona. Sin IDOR.
4. Admin exige 2FA TOTP. Sin excepciones en producción.
5. HTTPS siempre (Render). Cookies Secure + HttpOnly + SameSite=Lax. Sesión 12 h.
6. Logs semanales: el admin revisa `login_fallido`, `2fa_fallido`, `clave_*`, `2fa_reiniciado` en Render (retención 7 días).
7. Incidentes: ver `respuesta-incidentes.md`. Vulnerabilidades: `SECURITY.md`.
8. Abuso y tasa: límite global por IP, límites por ruta, tamaño máximo de solicitud y memoria acotada (ver `docs/seguridad-ddos.md`). Render aporta protección DDoS de borde; el código no sustituye una protección volumétrica.
