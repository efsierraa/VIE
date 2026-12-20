"""Valida que OpenCodeReview solo se ejecute por invocación de un mantenedor."""

from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parents[1]
WORKFLOW = RAIZ / ".github" / "workflows" / "ocr-review.yml"


def cargar_workflow():
    datos = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    # PyYAML interpreta la clave `on` como booleano True.
    return datos


def disparadores(workflow):
    return workflow[True] if True in workflow else workflow["on"]


def texto_job(workflow, nombre):
    return yaml.safe_dump(workflow["jobs"][nombre], allow_unicode=True)


def test_solo_dispara_por_comentario_creado():
    workflow = cargar_workflow()
    on = disparadores(workflow)
    assert isinstance(on, dict)
    assert set(on) == {"issue_comment"}
    assert on["issue_comment"] == {"types": ["created"]}
    assert "pull_request" not in on
    assert "pull_request_target" not in on


def test_job_review_requiere_verificacion_de_permisos():
    workflow = cargar_workflow()
    jobs = workflow["jobs"]
    assert "permisos" in jobs
    review = jobs["review"]
    assert review["needs"] == "permisos"
    assert "!cancelled()" in review["if"]
    assert "needs.permisos.result == 'success'" in review["if"]
    assert "needs.permisos.outputs.es_mantenedor == 'true'" in review["if"]
    assert workflow["permissions"] == {"contents": "read"}
    assert review["permissions"] == {"contents": "read", "pull-requests": "write"}
    assert "permissions" not in jobs["permisos"]


def test_permisos_exige_pr_comando_y_autor_no_bot():
    workflow = cargar_workflow()
    condicion = workflow["jobs"]["permisos"]["if"]
    assert "github.event.issue.pull_request" in condicion
    assert "github.event.comment.user.type != 'Bot'" in condicion
    assert "startsWith(github.event.comment.body, '/open-code-review')" in condicion
    assert "startsWith(github.event.comment.body, '@open-code-review')" in condicion


def test_permisos_consulta_api_y_acepta_solo_niveles_de_mantenedor():
    workflow = cargar_workflow()
    job = workflow["jobs"]["permisos"]
    paso = next(s for s in job["steps"] if s.get("id") == "permiso")
    assert paso["uses"].startswith("actions/github-script@")
    script = paso["with"]["script"]
    assert "const username = context.payload.comment.user.login;" in script
    assert "getCollaboratorPermissionLevel" in script
    assert "username," in script
    assert "context.actor" not in script
    assert "['admin', 'maintain', 'write']" in script
    assert "let esMantenedor = false;" in script
    assert "permiso = data.permission || 'none';" in script
    assert "rol = data.role_name || 'none';" in script
    assert "permitidos.includes(permiso) || permitidos.includes(rol)" in script
    assert "try {" in script and "} catch (error) {" in script
    assert "core.setOutput('es_mantenedor', 'false');" in script
    assert "core.setOutput('es_mantenedor', String(esMantenedor))" in script
    assert "core.setFailed(mensaje)" in script
    assert "core.warning(mensaje)" in script
    assert "read" not in script.split("permitidos =")[1].split(";")[0]
    assert "triage" not in script.split("permitidos =")[1].split(";")[0]
    assert "none" not in script.split("permitidos =")[1].split(";")[0]


def test_secretos_solo_en_job_review_y_sin_checkout():
    workflow = cargar_workflow()
    assert "secrets." not in texto_job(workflow, "permisos")
    texto_review = texto_job(workflow, "review")
    assert "secrets.OCR_LLM_URL" in texto_review
    assert "secrets.OCR_LLM_AUTH_TOKEN" in texto_review

    pasos = workflow["jobs"]["review"]["steps"]
    assert not any("checkout" in str(paso.get("uses", "")) for paso in pasos)
    assert any("Aviso sin credenciales" == paso.get("name") for paso in pasos)

    ocr = next(paso for paso in pasos if paso.get("name") == "OpenCodeReview")
    assert ocr["if"] == "env.OCR_ENABLED == 'true'"
    resolver = next(paso for paso in pasos if paso.get("id") == "pr-context")
    assert resolver["if"] == "env.OCR_ENABLED == 'true'"
    assert "context.issue.number" in resolver["with"]["script"]
    assert "github.event.issue.number || github.run_id" in texto_review


def test_concurrency_solo_agrupa_invocaciones():
    workflow = cargar_workflow()
    grupo = workflow["concurrency"]["group"]
    assert "github.event.issue.pull_request" in grupo
    assert "startsWith(github.event.comment.body, '/open-code-review')" in grupo
    assert "startsWith(github.event.comment.body, '@open-code-review')" in grupo
    assert "github.event_name == 'pull_request'" not in grupo
    assert "github.event_name == 'pull_request'" not in WORKFLOW.read_text(encoding="utf-8")


def test_filtro_de_disparo_coincide_en_concurrency_y_permisos():
    workflow = cargar_workflow()
    grupo = workflow["concurrency"]["group"]
    condicion = workflow["jobs"]["permisos"]["if"]
    for predicado in (
        "github.event.issue.pull_request",
        "github.event.comment.user.type != 'Bot'",
        "startsWith(github.event.comment.body, '/open-code-review')",
        "startsWith(github.event.comment.body, '@open-code-review')",
    ):
        assert predicado in grupo
        assert predicado in condicion
