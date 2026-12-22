# Auto-merge de Dependabot

[`.github/workflows/dependabot-auto-merge.yml`](../.github/workflows/dependabot-auto-merge.yml) activa auto-merge (`gh pr merge --auto --squash --delete-branch`) en los PRs que abre Dependabot. No aprueba ni salta la protección: `main` exige una aprobación y los checks requeridos `tests` y `pip-audit`; con la regla `merge_queue` del ruleset `pr-requerido`, el merge entra por la cola y ejecuta ambos checks con `merge_group` sobre el resultado integrado justo antes de entrar a `main`.

## Qué prueba el CI antes del merge

El check requerido `tests` corre la suite completa dos veces: contra SQLite y contra PostgreSQL. Producción usa PostgreSQL, así que una actualización de SQLAlchemy, psycopg, FastAPI o uvicorn que rompa el arranque, las migraciones o una consulta no llega a `main`. `pip-audit` es también un check requerido: una vulnerabilidad conocida bloquea el merge aunque el resto del CI pase.

La aprobación sigue siendo humana. Antes de aprobar un PR de Dependabot, revisa las notas de la versión y confirma que el cambio y sus checks corresponden a lo esperado.

## Checks frescos y cola de merge

GitHub no vuelve a ejecutar los checks al mergear una PR: reutiliza el último resultado del SHA de la PR. El 2026-12-22 el `pip-audit` de la PR #288 terminó a las 00:33:38 UTC sin hallazgos, el aviso `GHSA-rr9w-vmjp-9cg9` (`CVE-2026-137940`, Pillow 13.0.0) se actualizó en OSV a las 00:45:13 UTC y el merge ocurrió a las 00:48:06 UTC; el CI de `push` a `main` falló a las 00:48:42 UTC (run 50938539998, issue #292).

La regla `merge_queue` del ruleset `pr-requerido` y el evento `merge_group` de `ci.yml` cierran ese hueco: la cola crea un commit de fusión temporal y ejecuta `tests` y `pip-audit` sobre él justo antes de avanzar `main`. Los jobs de `merge_group` conservan los nombres `tests` y `pip-audit`, que son los checks requeridos. La regla del ruleset se activa después de que `main` tenga el evento `merge_group`; si se activa antes, las PRs encoladas no reportan los checks requeridos y la cola no avanza.

## Excepción vigente de pip-audit

Pillow 13.0.0 no tiene versión corregida publicada (`fixed_in: []`; la última versión en PyPI es 13.0.0) y el rango afectado es `<= 13.0.0`. Mientras dure, `ci.yml` pasa `--ignore-vuln CVE-2026-137940`. VIE solo acepta JPEG, PNG y WebP en las rutas de fotos y no llama a `ImageMath`; el fallo requiere `ImageMath` con enteros sobre un TIFF manipulado. El issue #293 registra la condición de retiro y los pasos para quitar la excepción.

## Cómo verificar

- Una PR con `tests` y `pip-audit` en verde entra a la cola y vuelve a ejecutar ambos checks en el grupo de merge antes de aparecer en `main`.
- El run de `merge_group` deja los checks `tests` y `pip-audit` en verde y el commit de merge en `main` con el CI de `push` en verde.

## Qué no cubre

OpenCodeReview revisa el diff con un modelo; no instala dependencias, no ejecuta la app y no sustituye los tests. Como en cualquier PR, solo se ejecuta si un mantenedor la invoca comentando `/open-code-review` o `@open-code-review`; abrir el PR de Dependabot no la dispara. El mecanismo está en [`docs/revision-opencode-review.md`](revision-opencode-review.md).

El CI no levanta un despliegue de vista previa ni ejecuta pruebas de navegador. Las versiones de `requirements.txt` usan rangos `>=`; una instalación en Render puede resolver una versión más nueva que la probada en el PR. Para cerrar ese hueco hace falta fijar las versiones en un lockfile y desplegar desde él.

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
gh api -X POST repos/efsierraa/VIE/actions/policies \
  -H 'X-GitHub-Api-Version: 2026-03-10' \
  --input policy.json
```

La política se ve en [Settings → Actions](https://github.com/efsierraa/VIE/settings/actions). No vive en el repositorio: si se borra, el workflow vuelve a fallar en el arranque. Si el archivo se renombra o se mueve, actualiza `workflow_path`.

## Alternativas descartadas

- `pull_request`: GitHub trata los runs de Dependabot como los de un fork; el `GITHUB_TOKEN` es de solo lectura por defecto y no hay secrets de Actions. Para escribir hay que ampliar `permissions`, y el workflow que corre es el del merge del PR, no el de `main`.
- `workflow_run`: funciona, pero añade un workflow encadenado con permisos de escritura que solo se activa desde `main`; no se puede probar antes de fusionar el cambio y mueve el momento en que se activa el auto-merge.

La política con alcance a un archivo conserva el disparador y las garantías actuales: el workflow sale de `main` y nunca ejecuta código del PR.

## Cómo verificar

- Un PR de Dependabot debe dejar el run de `Dependabot auto-merge` en `success` y el PR con auto-merge activado, en espera de la aprobación.
- Un PR que no es de Dependabot debe dejar el run en `skipped` por el `if` del job, sin `startup_failure`.
