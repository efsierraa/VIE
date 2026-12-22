"""Configuración de despliegue en Railway: Railpack."""

import json
from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parents[1]


def test_railpack_arranca_uvicorn_con_puerto_y_no_proxy_headers():
    config = json.loads((RAIZ_REPO / "railpack.json").read_text(encoding="utf-8"))
    comando = config["deploy"]["startCommand"]
    assert comando.startswith("uvicorn app.main:app ")
    assert "--host 0.0.0.0" in comando
    assert "--port ${PORT:-8000}" in comando
    assert "--no-proxy-headers" in comando


def test_railpack_instala_git_en_runtime_conservando_paquetes_por_defecto():
    config = json.loads((RAIZ_REPO / "railpack.json").read_text(encoding="utf-8"))
    paquetes = config["deploy"]["aptPackages"]
    assert paquetes[0] == "..."
    assert "git" in paquetes
