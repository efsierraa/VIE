# Respaldos Postgres — runbook (multi-conjunto)

Railway guarda Postgres en un volumen. En el servicio Postgres de Railway, pestaña
**Backups**:

- **Backups de volumen** programados: diarios (retención 6 días), semanales (1 mes) o
  mensuales (3 meses), además de copias manuales. Se restauran en el mismo proyecto y
  entorno ([Railway — Volumes: Backups](https://docs.railway.com/volumes/backups)).
- **PITR** opcional: archivado continuo de WAL a un bucket privado con una ventana de
  alrededor de 4 semanas; habilítalo antes de necesitarlo
  ([Railway — Point-in-Time Recovery](https://docs.railway.com/volumes/point-in-time-recovery)).

Esos respaldos viven en Railway y no son portables. Este runbook mantiene además un
respaldo lógico con `pg_dump`, restaurable en otra instancia y verificable para evidencia
SOC2.

## Hacer un respaldo

```powershell
$env:VIE_DATABASE_URL = "<DATABASE_PUBLIC_URL del servicio Postgres de Railway>"
.\scripts\backup_postgres.ps1
```

También puedes abrir un túnel local con `railway connect postgres --tunnel-only` y apuntar
`VIE_DATABASE_URL` a la URL local que imprime. El `.sql.gz` queda en tu máquina y no sale
del proyecto.

Guarda el `.sql.gz` fuera del repo (disco admin + copia). Nombra con fecha. No subas respaldos a Git.
El archivo es un gzip real, no un ZIP: se descomprime con `gunzip`/`zcat`, no con `Expand-Archive`. Si `pg_dump` falla, el script termina con error, borra el temporal y no escribe el mensaje `Respaldo:`. Tampoco sobrescribe un respaldo del mismo minuto: si repites, espera o mueve el archivo anterior.

## Probar la restauración (cada trimestre)

1. Crea una base vacía `restore_drill` en un Postgres de pruebas (local o un servicio
   aparte) y copia su connection string a `VIE_RESTORE_URL`. No uses el Postgres de
   producción.
2. Restaura ahí, nunca sobre producción: una restauración sobre producción es una
   operación destructiva y requiere aprobación explícita previa de un mantenedor humano
   por operación (ver [`AGENTS.md`](../AGENTS.md)).

   ```powershell
   $env:VIE_RESTORE_URL = "postgresql://usuario:clave@host:puerto/restore_drill"
   gzip -t .\backups\vie-YYYYMMDD-HHMM.sql.gz
   gunzip -c .\backups\vie-YYYYMMDD-HHMM.sql.gz | psql $env:VIE_RESTORE_URL
   ```

   `gzip -t` confirma que el archivo no está truncado; si falla, no lo restaures.
3. Levanta la app apuntando a la restaurada y verifica: login con el código de un
   conjunto, historial, una foto de paquete y una foto de soporte de documento (cifrada,
   visible solo a guarda/admin). Si es una base migrada, confirma que cada conjunto
   conserva sus datos.
4. Anota en `docs/respaldos-evidencia.md`: fecha, quién, tamaño, resultado, hallazgos.
   Si la prueba usa un backup de volumen o PITR de Railway, anota también el servicio y
   entorno de origen, y la fecha del backup o el instante restaurado.

## Cifrado de PII y claves (#263)

Los respaldos de la base heredan el cifrado de columna descrito en
[`docs/pii.md`](pii.md): el volcado contiene tokens `enc:v1:` y HMAC ciegos, no PII
reversible en claro. Aun así, el archivo `.sql.gz` puede contener seudónimos, UUID, conteos
y estructura; si sale del servidor, cífralo antes de salir (por ejemplo con `age` o `gpg`)
y guarda la clave de cifrado aparte del respaldo.

Para restaurar y levantar la app necesitas la misma `VIE_PII_KEY` (o la anterior en
`VIE_PII_KEY_PREVIA` si estás en medio de una rotación). Guarda la clave en el gestor de
secretos del operador, nunca junto al respaldo ni en Git. Si falta la clave o es
incorrecta, el arranque falla de forma explícita en vez de devolver datos incorrectos.
Tras una rotación, verifica login y un registro con PII antes de retirar
`VIE_PII_KEY_PREVIA`; el procedimiento está en [`docs/pii.md`](pii.md) y el script es
`scripts/rotar_clave_pii.py`.

## Baja de una prueba gratuita frente a respaldos

La purga diaria de pruebas vencidas borra datos y adjuntos locales de la base
activa, pero no reescribe los respaldos existentes. Los backups de volumen o PITR
de Railway y los `.sql.gz` externos pueden conservar copias de una prueba ya
borrada hasta que expiren o se eliminen por el procedimiento de respaldos. Los
issues y assets ya publicados en GitHub tampoco se borran automáticamente. No
prometas a un usuario que esos restos desaparecieron: el alcance legal de
respaldos y adjuntos publicados sigue pendiente de decisión del mantenedor. No
restaures una copia con datos de una prueba purgada sin aprobación previa del
mantenedor.

## Qué cubre

- Caída lógica (borrado accidental, migración mala): respaldo lógico + backups de volumen
  o PITR de Railway.
- Caída total: Railway redespliega desde Git; la base se restaura desde el `.sql.gz`, un
  backup de volumen o PITR.
- Límites del plan Free: sin réplicas ni RPO/RTO formales. Los backups de volumen y PITR
  consumen almacenamiento o egreso del crédito mensual de 5 USD, y la ventana de PITR
  depende de los backups base retenidos. Suficiente para una organización pequeña con
  pocos conjuntos; si crece a muchas organizaciones o conjuntos, sube de plan y revisa
  [`docs/soc2/05-proveedores.md`](soc2/05-proveedores.md).
