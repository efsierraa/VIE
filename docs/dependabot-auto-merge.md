# Auto-merge de Dependabot

[`.github/workflows/dependabot-auto-merge.yml`](../.github/workflows/dependabot-auto-merge.yml) aprueba y activa auto-merge (`gh pr merge --auto --squash --delete-branch`) en los PRs que abre Dependabot. No salta la protección: `main` exige una aprobación y los checks requeridos `tests` y `pip-audit`; `pip-audit` corre después de `tests` y antes de mergear se verifica que su resultado sea fresco.

## Qué prueba el CI antes del merge

El check requerido `tests` corre la suite completa dos veces: contra SQLite y contra PostgreSQL. Producción usa PostgreSQL, así que una actualización de SQLAlchemy, psycopg, FastAPI o uvicorn que rompa el arranque, las migraciones o una consulta no llega a `main`. `pip-audit` es también un check requerido: una vulnerabilidad conocida bloquea el merge aunque el resto del CI pase.

## Autoaprobación de Dependabot

Los PRs de Dependabot se autoaprueban: el workflow ejecuta `gh pr review --approve` con `github-actions` cuando el autor es `dependabot[bot]` y ninguna persona solicitó cambios (`reviewDecision` distinto de `CHANGES_REQUESTED`); si el PR ya está `APPROVED`, no vuelve a aprobar. Si una persona solicitó cambios, el workflow no aprueba y el PR sigue bloqueado hasta que esa persona lo apruebe o descarte la solicitud.

Para que la aprobación cuente, el repositorio tiene activada la opción «Allow GitHub Actions to create and approve pull requests» en la configuración de Actions; sin ella, `gh pr review --approve` falla con «GitHub Actions is not permitted to approve pull requests». El paso usa `set -euo pipefail`: si falla la consulta del estado del PR o la aprobación, el job falla y no activa auto-merge, y el PR queda bloqueado hasta que una persona lo apruebe. La opción se verifica y se activa así:

```sh
gh api repos/mapacho314/VIE/actions/permissions/workflow
gh api -X PUT repos/mapacho314/VIE/actions/permissions/workflow \
  -F default_workflow_permissions=read \
  -F can_approve_pull_request_reviews=true
```

La aprobación automática vale solo para PRs de Dependabot y no relaja los checks: el merge sigue esperando `tests` y `pip-audit` en verde y la rama actualizada con `main`. Si el mantenedor pide activar el auto-merge en una PR que no es de Dependabot, esa solicitud cuenta como aprobación tácita según `AGENTS.md`; el agente solo completa el merge con checks frescos, Code Scanning y OpenCodeReview en verde.

## Checks frescos sin cola de merge

GitHub no vuelve a ejecutar los checks al mergear una PR: reutiliza el último resultado del SHA de la PR. El 2026-12-22 el `pip-audit` de la PR #288 terminó a las 00:33:38 UTC sin hallazgos, el aviso `GHSA-rr9w-vmjp-9cg9` (`CVE-2026-137940`, Pillow 13.0.0) se actualizó en OSV a las 00:45:13 UTC, `tests` terminó a las 00:47:17 UTC y el merge ocurrió a las 00:48:06 UTC; el CI de `push` a `main` falló a las 00:48:42 UTC (run 50938539998, issue #292).

GitHub solo ofrece cola de merge en repositorios públicos de una organización; este repo pertenece a la cuenta personal `mapacho314` y la API rechaza la regla `merge_queue` con `422 Invalid rule 'merge_queue'` (issue #295). El workflow conserva el evento `merge_group` listo para si el repositorio pasa a una organización; mientras tanto la protección se aplica en dos capas:

- `pip-audit` tiene `needs: tests`: corre al final del CI, después de la suite contra SQLite y PostgreSQL, así que su resultado se calcula cerca del momento en que se cumplen los checks requeridos.
- `AGENTS.md` y el ruleset `pr-requerido` (que exige la rama actualizada con `main`) obligan a reejecutar el CI sobre el SHA exacto de la PR si `pip-audit` terminó hace más de 10 minutos o `main` recibió commits nuevos; el merge espera esa ejecución.

Para relanzar el CI de una rama:

```sh
gh workflow run ci.yml --ref <rama> --repo mapacho314/VIE
gh run list --workflow ci.yml --branch <rama> --repo mapacho314/VIE --limit 5
```

Si el run ya existe, `gh run rerun <id> --repo mapacho314/VIE` repite el workflow sobre el mismo SHA. El merge no se hace hasta que `tests` y `pip-audit` del run fresco terminen en verde.

## Excepción vigente de pip-audit

Pillow 13.0.0 no tiene versión corregida publicada (`fixed_in: []`; la última versión en PyPI es 13.0.0) y el rango afectado es `<= 13.0.0`. Mientras dure, `ci.yml` pasa `--ignore-vuln CVE-2026-137940`. VIE solo acepta JPEG, PNG y WebP en las rutas de fotos y no llama a `ImageMath`; el fallo requiere `ImageMath` con enteros sobre un TIFF manipulado. El issue #293 registra la condición de retiro y los pasos para quitar la excepción.

## Cómo verificar

- Una PR con `tests` y `pip-audit` en verde deja el commit en `main` con el CI de `push` en verde.
- Si `pip-audit` tiene más de 10 minutos o `main` cambió, el CI se relanza sobre el SHA de la PR y el merge espera ese run fresco.

## Qué no cubre

OpenCodeReview revisa el diff con un modelo; no instala dependencias, no ejecuta la app y no sustituye los tests. Como en cualquier PR, solo se ejecuta si un mantenedor la invoca comentando `@open-code-review` (o `/open-code-review` si el shell no convierte la barra en una ruta); abrir el PR de Dependabot no la dispara. El mecanismo está en [`docs/revision-opencode-review.md`](revision-opencode-review.md).

El CI no levanta un despliegue de vista previa ni ejecuta pruebas de navegador. Las versiones quedan fijadas en `uv.lock`: el CI instala con `uv sync --frozen` y Railpack construye desde `pyproject.toml` y `uv.lock`, así que Railway instala las mismas versiones probadas en la PR.

## Por qué usa `pull_request_target`

El workflow necesita el token de escritura del repo base. No ejecuta código del PR: no usa `actions/checkout`, no lee archivos del head y solo pasa la URL del PR a `gh pr merge`. Por eso `pull_request_target` es seguro aquí.

Desde el 2 de diciembre de 2026 GitHub bloquea `pull_request_target` por defecto en los repos públicos ([changelog](https://github.blog/changelog/2026-11-02-pull_request_target-blocked-by-default-december-2/), [documentación](https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target#default-policy-for-pull_request_target)). Los runs bloqueados terminan en `startup_failure`, con 0 jobs y sin logs ni anotaciones; el YAML no tiene nada que corregir.

## La política que lo habilita

El repo permite el evento solo para este archivo con una política de Actions a nivel de repositorio:

- Nombre: `Permitir pull_request_target en dependabot-auto-merge`.
- Condición: `workflow_path.include = [".github/workflows/dependabot-auto-merge.yml"]`.
- Regla: `restrict_action_events` con `allowed_events = ["pull_request_target"]`.

Cuerpo para recrearla:

```json
{
  "name": "Permitir pull_request_target en dependabot-auto-merge",
  "enforcement": "active",
  "conditions": {
    "workflow_path": {
      "include": [".github/workflows/dependabot-auto-merge.yml"],
      "exclude": []
    }
  },
  "rules": [
    {
      "type": "restrict_action_events",
      "parameters": { "allowed_events": ["pull_request_target"] }
    }
  ]
}
```

```sh
gh api -X POST repos/mapacho314/VIE/actions/policies \
  -H 'X-GitHub-Api-Version: 2026-03-10' \
  --input policy.json
```

La política se ve en [Settings → Actions](https://github.com/mapacho314/VIE/settings/actions). No vive en el repositorio: si se borra, el workflow vuelve a fallar en el arranque. Si el archivo se renombra o se mueve, actualiza `workflow_path`.

## Alternativas descartadas

- `pull_request`: GitHub trata los runs de Dependabot como los de un fork; el `GITHUB_TOKEN` es de solo lectura por defecto y no hay secrets de Actions. Para escribir hay que ampliar `permissions`, y el workflow que corre es el del merge del PR, no el de `main`.
- `workflow_run`: funciona, pero añade un workflow encadenado con permisos de escritura que solo se activa desde `main`; no se puede probar antes de fusionar el cambio y mueve el momento en que se activa el auto-merge.

La política con alcance a un archivo conserva el disparador y las garantías actuales: el workflow sale de `main` y nunca ejecuta código del PR.

## Cómo verificar

- Un PR de Dependabot debe dejar el run de `Dependabot auto-merge` en `success` y el PR con auto-merge activado; cuando `tests` y `pip-audit` terminan en verde, el PR se fusiona sin aprobación humana.
- Un PR de Dependabot con cambios solicitados por una persona debe quedar bloqueado (`CHANGES_REQUESTED`) sin aprobación automática.
- Un PR que no es de Dependabot debe dejar el run en `skipped` por el `if` del job, sin `startup_failure`.
