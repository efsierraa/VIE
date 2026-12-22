# Política de seguridad (un conjunto)

Operador: la administración del conjunto. VIE es la herramienta.

1. Solo `main` en producción. Cambios por PR con CI verde y checks requeridos (pytest en SQLite y PostgreSQL + pip-audit bloqueante); `pip-audit` corre después de `tests` y, si su resultado tiene más de 10 minutos o `main` cambió, el CI se reejecuta sobre el SHA de la PR antes de mergear. La rama debe estar actualizada con `main`.
2. Secretos solo en variables de entorno (`VIE_SECRET`, `VIE_DATABASE_URL`, `VIE_PII_KEY`, `VIE_CREDENTIALS_KEY`). Nunca en el repo ni en respaldos subidos a Git. La PII se cifra en reposo y se busca con HMAC ciego según [`docs/pii.md`](../pii.md); la clave PII se respalda aparte de la base y se rota con `scripts/rotar_clave_pii.py`.
3. Acceso mínimo por rol: residente ve lo suyo, guarda opera portería, admin gestiona. Sin IDOR.
4. Admin exige 2FA TOTP. Sin excepciones en producción.
5. HTTPS siempre (Railway). Cookies Secure + HttpOnly + SameSite=Lax. Sesión 12 h.
6. Logs semanales: el admin revisa `login_fallido`, `2fa_fallido`, `clave_*`, `2fa_reiniciado` en Railway (retención 3 días en Free, 7 en Trial/Hobby y 30 en Pro).
7. Incidentes: ver `respuesta-incidentes.md`. Vulnerabilidades: `SECURITY.md`.
8. Abuso y tasa: límite global por IP, límites por ruta, tamaño máximo de solicitud y memoria acotada (ver `docs/seguridad-ddos.md`). Railway mitiga ataques de capa 4 y ofrece límites de capa 7 y WAF; el código no sustituye una protección volumétrica.
9. Secretos de BD y operaciones destructivas: los agentes no leen, imprimen, copian, registran ni usan secretos de base de datos de producción (`.env`, `ignored/secrets.env`, variables de entorno del host ni credenciales equivalentes) salvo instrucción explícita del mantenedor para una tarea concreta; usan solo bases de pruebas aisladas y ningún test apunta a producción. Toda operación destructiva o potencialmente irreversible sobre una base de datos (`DROP`, `TRUNCATE`, `DELETE` masivo o sin `WHERE`, purgas, resets, restauraciones, migraciones o `ALTER` con pérdida de datos, borrado de tablas o columnas) requiere aprobación explícita previa de un mantenedor humano por operación, tras exponer el comando o SQL exacto, la base y el entorno objetivo y el impacto. El manejo de secretos y las operaciones destructivas son responsabilidad humana; los archivos `.env` e `ignored/` no se versionan ni se comparten. Regla completa en [`AGENTS.md`](../../AGENTS.md).
