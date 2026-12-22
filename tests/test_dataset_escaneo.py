"""Valida el dataset versionado de escaneo de guías."""
import json
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DATASET = RAIZ / "datasets" / "escaneo-guias"


def test_dataset_valido_y_reproducible():
    r = subprocess.run(
        [sys.executable, str(DATASET / "validar.py")],
        cwd=RAIZ,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    assert r.returncode == 0, r.stderr + r.stdout
    assert "OK" in r.stdout
    manifiesto = json.loads((DATASET / "manifest.json").read_text(encoding="utf-8"))
    assert manifiesto["name"] == "escaneo-guias"
    assert manifiesto["main_video"] == "2026-12-21 21-45-49.mp4"
    assert manifiesto["labels"] == ["48751783997", "JTC000272949224", "JTC000282490061", "48849795524", "48856449971", "48856449945", "48861231231", "48869477736", "JTC000270453477"]
    assert manifiesto["real"]["splits"] == {"train": 1412, "val": 219, "test": 190}
    assert any(p["license"] == "MIT" for p in manifiesto["public"])
    assert manifiesto["raw_material"]["path"] == "raw-material.json"


def test_dataset_arreglos_con_numpy():
    pytest = __import__("pytest")
    pytest.importorskip("numpy")
    r = subprocess.run(
        [sys.executable, str(DATASET / "validar.py")],
        cwd=RAIZ,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    assert r.returncode == 0, r.stderr + r.stdout
    assert "muestra sintética reproducible" in r.stdout
