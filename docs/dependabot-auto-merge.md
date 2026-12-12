# Auto-merge de Dependabot

[`.github/workflows/dependabot-auto-merge.yml`](../.github/workflows/dependabot-auto-merge.yml) activa auto-merge (`gh pr merge --auto --squash --delete-branch`) en los PRs que abre Dependabot. No aprueba ni salta la protección: `main` exige una aprobación y el check `tests`, así que el merge ocurre cuando ambos se cumplen.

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
