# Revisión de PRs con OpenCodeReview

[OpenCodeReview](https://open-codereview.ai/) revisa el diff de una PR con un modelo y publica los hallazgos como comentarios en la PR. Lo ejecuta [`.github/workflows/ocr-review.yml`](../.github/workflows/ocr-review.yml).

## Por qué la invocación es por comentario autorizado

Cada ejecución manda el diff al proveedor del modelo y consume presupuesto. Si el workflow se disparara al abrir o actualizar cada PR, cualquier cambio —incluidos PRs de forks y de Dependabot— gastaría presupuesto sin que nadie lo haya pedido, y un participante sin permisos de mantenimiento podría provocar ejecuciones comentando en la PR. Por eso la revisión solo arranca con un comentario explícito de una cuenta con permiso de mantenedor.

La revisión sigue siendo parte obligatoria y automática del flujo de cada PR: el mantenedor autoriza explícitamente a sus agentes y orquestador a invocarla en su nombre usando su cuenta (`mapacho314`). Tras abrir o actualizar una PR, y tras cada push, el agente comenta `@open-code-review`; el workflow lo acepta porque la cuenta tiene permiso de mantenedor. El mantenedor no tiene que intervenir en cada ronda. El guardrail es únicamente que solo una cuenta de mantenedor (`admin`, `maintain` o `write`) puede invocarlo: no se permite que terceros ni PRs no autorizadas lo disparen automáticamente.

## Cómo se invoca

Un mantenedor, o un agente u orquestador autorizado que comenta con la cuenta del mantenedor, escribe en la PR un comentario que empiece por una de estas dos formas:

- `@open-code-review` (recomendada, también en Windows)
- `/open-code-review` (solo si el shell no convierte la barra inicial en una ruta)

Puede llevar texto después del comando. El comentario debe estar en una PR; un comentario en un issue común no dispara nada.

En Git Bash/MSYS de Windows, pasar `/open-code-review` como argumento de `gh pr comment --body` puede convertirse en `C:/Program Files/Git/open-code-review`; el workflow no lo reconoce y la revisión queda omitida. Para evitarlo usa:

```powershell
gh pr comment <N> --body "@open-code-review"
```

Si necesitas el comando con barra, usa `MSYS_NO_PATHCONV=1 gh pr comment <N> --body "/open-code-review"` o la API de GitHub.

```mermaid
flowchart TD
    A[Comentario creado] --> B{¿Es en una PR?}
    B -- No --> Z[Ignorar]
    B -- Sí --> C{¿Autor es bot?}
    C -- Sí --> Z
    C -- No --> D{¿Empieza por @open-code-review<br/>o /open-code-review?}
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

La API devuelve dos campos: `permission` con los roles base (`admin`, `write`, `read`, `none`) y `role_name` con el rol efectivo más alto, que puede ser `maintain` o `triage`. El script acepta si cualquiera de los dos está en `admin`, `maintain` o `write`. No se usa `author_association` como única condición: `COLLABORATOR` incluye colaboradores externos con permiso de solo lectura o triage. El permiso efectivo es el criterio que decide si el job `review` corre.

El output `es_mantenedor` arranca en `false`. Un error 404 o 403 de la API publica un aviso y omite la revisión; un 5xx, un 429 o un fallo sin estado marcan el job `permisos` como fallido para que la PR muestre que no se pudo verificar el permiso en vez de quedar en verde sin revisión.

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

El workflow no hace `actions/checkout` ni lee archivos locales del PR: el paso previo consulta los metadatos de la PR (`base_ref` y `head_sha`) con la API y la acción trabaja con esos datos. Usa la configuración de `main` con el token del repositorio base. Los permisos son mínimos y por job: `contents: read` en todo el workflow y `pull-requests: write` solo en el job `review`, que publica los comentarios; el job `permisos` corre con `contents: read`. No usa `pull_request_target` ni amplía permisos con `issues: write`.

## Ciclo de revisión por ronda

1. El agente abre o actualiza la PR.
2. El agente comenta `@open-code-review` en la PR con la cuenta del mantenedor (en Windows evita `/open-code-review` por la conversión de rutas de Git Bash).
3. OpenCodeReview publica los hallazgos; el agente los corrige, responde cada hilo y lo resuelve.
4. El agente sube los cambios y repite desde el paso 2 hasta que no queden hallazgos abiertos.

En cada ronda el workflow usa el SHA actual del head de la PR y conserva la sesión de OpenCode Go asociada al número de PR.

## Cómo comprobar el workflow

`tests/test_ocr_workflow.py` valida que el YAML:

- no tenga disparador `pull_request` ni `pull_request_target`;
- se active solo por `issue_comment` de tipo `created`;
- exija PR, autor no bot, comando al inicio del cuerpo y permiso de mantenedor consultado con la API (lo que incluye a la cuenta del mantenedor aunque el comentario lo publique un agente autorizado);
- acepte `admin`, `maintain` y `write` en `permission` o `role_name`, y rechace el resto;
- capture errores de la API (output `false` por defecto, fallo visible en 5xx/429 y aviso en 404/403);
- conserve los permisos por job (`contents: read` en el workflow, `pull-requests: write` solo en `review`) y el aviso sin credenciales.

En GitHub, el evento `issue_comment` ejecuta la versión del workflow que está en la rama por defecto (`main`). Para probar un cambio del workflow en una PR hay que fusionarlo o ejecutar la lógica de la prueba en local.
