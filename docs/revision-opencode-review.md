# Revisión de PRs con OpenCodeReview

[OpenCodeReview](https://open-codereview.ai/) revisa el diff de una PR con un modelo y publica los hallazgos como comentarios en la PR. Lo ejecuta [`.github/workflows/ocr-review.yml`](../.github/workflows/ocr-review.yml).

## Por qué la invocación es manual

Cada ejecución manda el diff al proveedor del modelo y consume presupuesto. Si el workflow se disparara al abrir o actualizar cada PR, cualquier cambio —incluidos PRs de forks y de Dependabot— gastaría presupuesto sin que nadie lo haya pedido, y un participante sin permisos de mantenimiento podría provocar ejecuciones comentando en la PR. Por eso la revisión solo arranca cuando un mantenedor del repositorio la pide de forma explícita.

## Cómo se invoca

Un mantenedor comenta en la PR, empezando por una de estas dos formas:

- `/open-code-review`
- `@open-code-review`

Puede llevar texto después del comando. El comentario debe estar en una PR; un comentario en un issue común no dispara nada.

```mermaid
flowchart TD
    A[Comentario creado] --> B{¿Es en una PR?}
    B -- No --> Z[Ignorar]
    B -- Sí --> C{¿Autor es bot?}
    C -- Sí --> Z
    C -- No --> D{¿Empieza por /open-code-review<br/>o @open-code-review?}
    D -- No --> Z
    D -- Sí --> E[Job permisos:<br/>getCollaboratorPermissionLevel]
    E --> F{¿admin, maintain o write?}
    F -- No --> Z2[Omitir OpenCodeReview<br/>sin exponer secretos]
    F -- Sí --> G[Job review]
    G --> H{¿Existen OCR_LLM_URL,<br/>OCR_LLM_AUTH_TOKEN y OCR_LLM_MODEL?}
    H -- No --> I[Aviso y fin en verde]
    H -- Sí --> J[OpenCodeReview sobre el diff]
```

## Verificación de permisos

El job `permisos` consulta `GET /repos/{owner}/{repo}/collaborators/{username}/permission` (`repos.getCollaboratorPermissionLevel` en `actions/github-script`) con el autor del comentario. Acepta estos niveles:

| Permiso de la API | Se ejecuta OpenCodeReview |
|---|---|
| `admin` | Sí |
| `maintain` | Sí |
| `write` | Sí |
| `read` | No |
| `triage` | No |
| `none` | No |

No se usa `author_association` como única condición: `COLLABORATOR` incluye colaboradores externos con permiso de solo lectura o triage. La API devuelve el permiso efectivo, que es el criterio que decide si el job `review` corre.

Los secretos `OCR_LLM_*` solo se referencian en el job `review`; si el job `permisos` no devuelve `es_mantenedor=true`, `review` se salta y no llega a ejecutarse la acción ni se consumen credenciales.

## Credenciales y ejecución

Configura en GitHub → *Settings → Secrets and variables → Actions*:

| Tipo | Nombre | Valor |
|---|---|---|
| Secret | `OCR_LLM_URL` | Endpoint del modelo (por ejemplo, `https://api.openai.com/v1/chat/completions`) |
| Secret | `OCR_LLM_AUTH_TOKEN` | Token del proveedor |
| Variable | `OCR_LLM_MODEL` | Nombre del modelo |
| Variable | `OCR_LLM_USE_ANTHROPIC` | `true` para Claude; `false` o vacío para OpenAI-compatible |

Si faltan `OCR_LLM_URL`, `OCR_LLM_AUTH_TOKEN` o `OCR_LLM_MODEL`, el job `review` publica un aviso y termina en verde sin ejecutar la acción.

El workflow no hace `actions/checkout` ni lee archivos locales del PR: el paso previo consulta los metadatos de la PR (`base_ref` y `head_sha`) con la API y la acción trabaja con esos datos. Usa la configuración de `main` con el token del repositorio base y permisos mínimos (`contents: read`, `pull-requests: write`). No usa `pull_request_target`.

## Para volver a revisar

Después de subir correcciones, un mantenedor vuelve a comentar `/open-code-review` o `@open-code-review` en la PR. El workflow usa el SHA actual del head de la PR y conserva la sesión de OpenCode Go asociada al número de PR.

## Cómo comprobar el workflow

`tests/test_ocr_workflow.py` valida que el YAML:

- no tenga disparador `pull_request` ni `pull_request_target`;
- se active solo por `issue_comment` de tipo `created`;
- exija PR, autor no bot, comando al inicio del cuerpo y permiso de mantenedor consultado con la API;
- acepte `admin`, `maintain` y `write`, y rechace el resto;
- conserve los permisos `contents: read` y `pull-requests: write` y el aviso sin credenciales.

En GitHub, el evento `issue_comment` ejecuta la versión del workflow que está en la rama por defecto (`main`). Para probar un cambio del workflow en una PR hay que fusionarlo o ejecutar la lógica de la prueba en local.
