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
    assert manifiesto["version"] == "2026-12-30.18"
    assert manifiesto["main_video"] == "2026-12-26 07-29-19.mp4"
    assert "48921117900" in manifiesto["labels"]
    raw = json.loads((DATASET / "raw-material.json").read_text(encoding="utf-8"))
    expected_labels = {t for e in raw["files"] for t in e.get("groundtruth", [])}
    assert set(manifiesto["labels"]) == expected_labels
    assert set(manifiesto["real"]["by_label"]) == expected_labels
    assert manifiesto["real"]["splits"] == {"train": 1783, "val": 270, "test": 217}
    assert manifiesto["real"]["count"] == 2270
    assert manifiesto["real"]["by_label"]["48921117900"] == 57
    assert manifiesto["real"]["by_label"]["798861009405001"] == 44
    assert manifiesto["real"]["by_label"]["3272113006"] == 81
    assert manifiesto["real"]["by_label"]["48921117494"] == 13
    assert manifiesto["real"]["by_label"]["48941956856"] == 3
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
