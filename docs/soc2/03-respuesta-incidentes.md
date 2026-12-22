# Respuesta a incidentes

1. Contén: desactiva la cuenta afectada, rota `VIE_SECRET` si hay fuga de firmas/sesiones, redeploya. Ante abuso o saturación, revisa métricas/logs de Railway, ajusta `VIE_RATE_LIMIT_GLOBAL` o los límites de borde y sigue `docs/seguridad-ddos.md`; no bloquees una IP compartida sin confirmar.
2. Evalúa: qué datos (nombres, cédulas de reclamo, fotos), cuántos afectados, ventana de tiempo. Usa logs + EditLog + historial.
3. Avisa: a los afectados y al consejo en máximo 72 h si hay datos personales. Reporte privado primero (`SECURITY.md`), nunca issue público.
4. Recupera: restaura desde un backup de volumen o PITR de Railway, o desde el respaldo lógico (`docs/runbook-respaldos.md`). Restaurar sobre producción es una operación destructiva y requiere aprobación explícita previa de un mantenedor humano por operación (`AGENTS.md`). Verifica login + historial.
5. Aprende: post-mortem de 1 página (causa, fix, cómo evitar). Guarda en `docs/soc2/postmortem-YYYY-MM-DD.md`.
