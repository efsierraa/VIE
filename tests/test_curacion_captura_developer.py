"""Pruebas de la curación automática de capturas developer al dataset."""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import sys
from argparse import Namespace
from pathlib import Path
from uuid import uuid4

import pytest

RAIZ = Path(__file__).resolve().parents[1]


def _modulo(nombre: str, ruta: Path):
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


curacion = _modulo("captura_developer_test", RAIZ / "scripts" / "restauracion" / "captura_developer.py")


def test_siguiente_version_incrementa_y_rechaza_invalida():
    assert curacion.siguiente_version("2026-12-26.13", "2026-12-27") == "2026-12-27.14"
    assert curacion.siguiente_version("2026-12-26.13", "2026-12-28") == "2026-12-28.14"
    with pytest.raises(curacion.ErrorCuracion):
        curacion.siguiente_version("sin-version")
    with pytest.raises(curacion.ErrorCuracion):
        curacion.siguiente_version("2026-12-26.13", "2026-12-25")


def test_asignar_splits_usa_patron_y_guarda_vecinos():
    registros = [
        {"frame": i * 10, "text": "48921117900", "g": [0, 1.5, 2.0], "nr": 10, "quality": [0.5, 0.8, 0.4, 0.6]}
        for i in range(80)
    ]
    resultado, conteo = curacion.asignar_splits(registros)
    assert len(resultado) == 80
    assert [r["split"] for r in resultado[32:40]] == ["val"] * 8
    assert [r["split"] for r in resultado[56:64]] == ["test"] * 8
    assert [r["split"] for r in resultado[40:56]] == ["train"] * 16
    assert conteo == {"train": 64, "val": 8, "test": 8}
    assert all(r["frame"] % 10 == 0 for r in resultado)

    # Con cuadros consecutivos, la guarda impide que un vecino cruce de split.
    contiguos = [
        {"frame": i, "text": "48921117900", "g": [0, 1.5, 2.0], "nr": 10, "quality": [0.5, 0.8, 0.4, 0.6]}
        for i in range(40)
    ]
    filtrados, _ = curacion.asignar_splits(contiguos)
    assert len(filtrados) < len(contiguos)
    for a, b in zip(filtrados, filtrados[1:]):
        if a["split"] != b["split"]:
            assert abs(a["frame"] - b["frame"]) > 1
    assert all(r["split"] in ("train", "val", "test") for r in filtrados)
    # La entrada original no se modifica.
    assert all("split" not in r for r in contiguos)


def test_perfil_califica_aplica_umbrales():
    g = [10.0, 1.5, 2.0]
    quality = [0.36, 0.8, 0.30, 0.5]
    assert curacion.perfil_califica("48921117900", g, 5, quality)
    assert not curacion.perfil_califica("48921117900", g, 4, quality)
    assert not curacion.perfil_califica("48921117900", g, 5, [0.35, 0.8, 0.30, 0.5])
    assert not curacion.perfil_califica("48921117900", g, 5, [0.5, 0.8, 0.29, 0.5])
    assert not curacion.perfil_califica("48921117900", [0, 0.79, 2], 5, quality)
    assert not curacion.perfil_califica("1234", g, 5, quality)
    assert not curacion.perfil_califica("48921117900", [0, 1.5, 2], 5, [float("nan"), 0.8, 0.4, 0.5])


def test_aplicar_archivos_restaura_si_falla_la_confirmacion(tmp_path):
    destino = tmp_path / "dataset"
    destino.mkdir()
    (destino / "manifest.json").write_text("viejo", encoding="utf-8")
    with pytest.raises(RuntimeError):
        curacion.aplicar_archivos(
            destino,
            {"manifest.json": b"nuevo", "real/nuevo.txt": b"dato"},
            al_confirmar=lambda: (_ for _ in ()).throw(RuntimeError("fallo")),
        )
    assert (destino / "manifest.json").read_text(encoding="utf-8") == "viejo"
    assert not (destino / "real" / "nuevo.txt").exists()
    curacion.aplicar_archivos(destino, {"manifest.json": b"nuevo", "real/nuevo.txt": b"dato"})
    assert (destino / "manifest.json").read_bytes() == b"nuevo"
    assert (destino / "real" / "nuevo.txt").read_bytes() == b"dato"


def test_construir_actualizacion_dataset_conserva_dataset_y_texto_largo(tmp_path):
    np = pytest.importorskip("numpy")
    Image = pytest.importorskip("PIL.Image")
    ds = tmp_path / "dataset"
    (ds / "real" / "muestras").mkdir(parents=True)
    viejo = np.zeros((1, 640), dtype=np.float32)
    np.savez_compressed(
        ds / "real" / "perfiles.npz",
        x_raw=viejo,
        x_norm=viejo,
        y=np.zeros((1, 640), dtype=np.float32),
        text=np.array(["VIEJO001"]),
        video_id=np.array(["2026-12-26 07-29-19.mp4"]),
        frame=np.array([0], dtype=np.int64),
        split=np.array(["train"]),
        g=np.ones((1, 3), dtype=np.float32),
        quality=np.ones((1, 4), dtype=np.float32),
        yc=np.array([100], dtype=np.int64),
        nr=np.array([10], dtype=np.int64),
    )
    raw = {"schema_version": "1.0", "root": "ignored/test_material", "updated": "2026-12-26", "files": []}
    raw_bytes = (json.dumps(raw, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    (ds / "raw-material.json").write_bytes(raw_bytes)
    manifest = {
        "schema_version": "1.0",
        "name": "escaneo-guias",
        "version": "2026-12-26.13",
        "updated": "2026-12-26",
        "labels": ["VIEJO001"],
        "videos": [{"id": "2026-12-26 07-29-19.mp4"}],
        "real": {"path": "real/perfiles.npz", "count": 1},
        "files": {"raw-material.json": hashlib.sha256(raw_bytes).hexdigest()},
    }
    (ds / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    uuid = "3ffbdc91-bac5-4e41-946c-1c34a34c9ab9"
    label = "48921117900"
    video = tmp_path / f"captura-{uuid}.webm"
    sidecar = tmp_path / f"captura-{uuid}.json"
    video.write_bytes(b"video")
    sidecar.write_bytes(b"{}")
    perfil = lambda i: {
        "frame": i * 10,
        "text": label,
        "x_raw": np.ones(640, np.float32),
        "x_norm": np.ones(640, np.float32) * 0.5,
        "y": np.ones(640, np.float32) * 0.5,
        "g": np.array([10.0, 1.5, 2.0], np.float32),
        "quality": np.array([0.5, 0.8, 0.4, 0.6], np.float32),
        "yc": 200,
        "nr": 10,
        "split": ("train", "val", "test")[i],
    }
    cuadros = np.zeros((21, 480, 640), dtype=np.uint8)
    captura = {
        "uuid": uuid,
        "label": label,
        "video_id": video.name,
        "video_rel": video.name,
        "sidecar_rel": sidecar.name,
        "video_sha256": hashlib.sha256(b"video").hexdigest(),
        "sidecar_sha256": hashlib.sha256(b"{}").hexdigest(),
        "video_size": 5,
        "sidecar_size": 2,
        "duration_s": 30.0,
        "duration_ms": 25148,
        "metadata": {"camara": {"fps": 30}},
    }
    actualizacion = curacion.construir_actualizacion_dataset(
        ds, captura=captura, perfiles=[perfil(0), perfil(1), perfil(2)],
        cuadros=cuadros, frame_inicial=0, version="2026-12-27.14", fecha="2026-12-27",
    )
    archivos = actualizacion["archivos"]
    manifiesto = json.loads(archivos["manifest.json"].decode("utf-8"))
    assert manifiesto["version"] == "2026-12-27.14"
    assert label in manifiesto["labels"]
    assert manifiesto["videos"][-1]["capture_uuid"] == uuid
    assert manifiesto["videos"][-1]["role"] == "developer"
    assert manifiesto["videos"][-1]["duration_s"] == 25.148
    assert manifiesto["real"]["count"] == 4
    assert manifiesto["real"]["splits"] == {"train": 2, "val": 1, "test": 1}
    assert manifiesto["real"]["by_label"][label] == 3
    assert archivos["raw-material.json"] == json.dumps(
        json.loads(archivos["raw-material.json"]), ensure_ascii=False, indent=2
    ).encode("utf-8") + b"\n"
    for muestra in actualizacion["resumen"]["muestras"]:
        assert muestra in archivos
        assert manifiesto["files"][muestra] == hashlib.sha256(archivos[muestra]).hexdigest()
    z = np.load(io.BytesIO(archivos["real/perfiles.npz"]), allow_pickle=False)
    assert len(z["text"]) == 4
    assert z["video_id"][-1] == video.name
    assert set(z["video_id"].tolist()) == {"2026-12-26 07-29-19.mp4", video.name}
    assert Image is not None

    # Aplicar y volver a intentar debe detectar que la captura ya está curada.
    curacion.aplicar_archivos(ds, archivos)
    with pytest.raises(curacion.CapturaYaCurada):
        curacion.construir_actualizacion_dataset(
            ds, captura=captura, perfiles=[perfil(0)], cuadros=cuadros,
            frame_inicial=0, version="2026-12-27.15", fecha="2026-12-27",
        )


def test_pedir_confirmacion_etiqueta_en_terminal():
    cli = _modulo("curar_captura_developer_test", RAIZ / "scripts" / "curar_captura_developer.py")
    assert cli._pedir_etiqueta_al_mantenedor("48921117900", entrada=lambda _: "48921117900") is True
    assert cli._pedir_etiqueta_al_mantenedor("48921117900", entrada=lambda _: "otra") is False
    assert cli._pedir_etiqueta_al_mantenedor("48921117900", entrada=lambda _: "") is False

    class EntradaFalsa:
        def isatty(self):
            return True
    original = cli.sys.stdin
    cli.sys.stdin = EntradaFalsa()
    try:
        args = Namespace(etiqueta_confirmada=False)
        mensajes = []
        assert cli._confirmar_etiqueta(
            {"label": "48921117900"}, args,
            entrada=lambda _: "48921117900",
            salida=mensajes.append,
        ) is True
        assert any("pendiente de confirmación" in m for m in mensajes)
        assert cli._confirmar_etiqueta(
            {"label": "48921117900"}, args,
            entrada=lambda _: "otra",
            salida=mensajes.append,
        ) is False
        assert cli._confirmar_etiqueta(
            {"label": "48921117900"}, Namespace(etiqueta_confirmada="48921117900")
        ) is True
        assert cli._confirmar_etiqueta(
            {"label": "48921117900"}, Namespace(etiqueta_confirmada="00000000000")
        ) is False
    finally:
        cli.sys.stdin = original


def _preparar_cli_temporal(tmp_path, monkeypatch):
    cli = _modulo("curar_captura_developer_main_test", RAIZ / "scripts" / "curar_captura_developer.py")
    material = tmp_path / "material"
    material.mkdir()
    uuid = "3ffbdc91-bac5-4e41-946c-1c34a34c9ab9"
    label = "48921117900"
    video = material / f"captura-{uuid}.webm"
    sidecar = material / f"captura-{uuid}.json"
    video.write_bytes(b"video")
    sidecar.write_text("{}", encoding="utf-8")
    payload = {
        "uuid": uuid,
        "label": label,
        "label_status": "pendiente_confirmacion",
        "video_archivo": video.name,
        "video_sha256": hashlib.sha256(b"video").hexdigest(),
        "video_mime": "video/webm",
        "video_size": 5,
        "duration_ms": 30000,
        "recorte": {"inicio_ms": 0, "fin_ms": 30000},
        "metadata": {"camara": {"fps": 30}},
    }
    dataset = tmp_path / "dataset"
    dataset.mkdir()
    (dataset / "manifest.json").write_text(json.dumps({
        "version": "2026-12-26.13", "videos": [], "labels": ["VIEJO001"],
    }), encoding="utf-8")
    monkeypatch.setattr(cli.curacion, "extraer_perfiles_de_video", lambda *a, **k: ([
        {"frame": 10, "text": label, "g": [0, 1.5, 2.0], "nr": 10, "quality": [0.5, 0.8, 0.4, 0.6]}
    ], object(), 0))
    monkeypatch.setattr(cli.curacion, "construir_actualizacion_dataset", lambda *a, **k: {
        "archivos": {"manifest.json": b'{"version":"2026-12-27.14"}\n'},
        "resumen": {"version": "2026-12-27.14", "perfiles_nuevos": 1, "total_perfiles": 1},
    })
    monkeypatch.setattr(cli, "_validar_dataset", lambda ds: None)
    class CapturaFalsa:
        def __init__(self):
            self.label_status = "pendiente_confirmacion"
            self.dataset_version = None
    class DbFalsa:
        def __enter__(self): return self
        def __exit__(self, *args): return False
    monkeypatch.setattr(cli, "_cargar_captura_db", lambda db, p, **k: (CapturaFalsa(), None))
    monkeypatch.setattr(cli, "_actualizar_captura_db", lambda *a, **k: None)
    import app.database as database
    import app.modo_developer as modo_developer
    monkeypatch.setattr(database, "SessionLocal", DbFalsa)
    monkeypatch.setattr(modo_developer, "cargar_sidecar_manual", lambda *a, **k: payload)
    return cli, material, video, sidecar, dataset, uuid, label


def test_cli_dry_run_y_exige_confirmacion_antes_de_aplicar(tmp_path, monkeypatch, capsys):
    cli, material, video, sidecar, dataset, uuid, label = _preparar_cli_temporal(tmp_path, monkeypatch)
    original = (dataset / "manifest.json").read_bytes()
    base_args = ["--json", str(sidecar), "--video", str(video), "--raiz-material", str(material),
                 "--dataset", str(dataset)]
    assert cli.main(base_args) == 0
    salida = capsys.readouterr()
    assert "Pendiente de confirmación" in salida.err or "pendiente de confirmación" in salida.err
    assert (dataset / "manifest.json").read_bytes() == original
    assert cli.main(base_args + ["--aplicar"]) == 2
    assert "pendiente de confirmación" in capsys.readouterr().err
    assert (dataset / "manifest.json").read_bytes() == original
    assert cli.main(base_args + ["--aplicar", "--etiqueta-confirmada", "otra-etiqueta"]) == 2
    assert (dataset / "manifest.json").read_bytes() == original
    assert cli.main(base_args + ["--aplicar", "--etiqueta-confirmada", label]) == 0
    salida = capsys.readouterr()
    assert "Captura confirmada en la base" in salida.out
    assert (dataset / "manifest.json").read_bytes().startswith(b'{"version":"2026-12-27.14"}')


def test_actualizar_captura_db_confirma_version_y_revierte_si_commit_falla():
    cli = _modulo("curar_captura_developer_db_test", RAIZ / "scripts" / "curar_captura_developer.py")

    class Captura:
        user_id = 7
        label_status = "pendiente_confirmacion"
        dataset_version = None
        ingested_from = "app"
        ingestado_at = None
        label_confirmed_at = None
        label_confirmed_by_id = None
        updated_at = None

    class Db:
        def __init__(self, falla=False):
            self.falla = falla
            self.commits = 0
            self.rollbacks = 0
            self.refreshes = 0

        def commit(self):
            self.commits += 1
            if self.falla:
                raise RuntimeError("fallo")

        def rollback(self):
            self.rollbacks += 1

        def refresh(self, obj):
            self.refreshes += 1

    captura = Captura()
    db = Db()
    salida = cli._actualizar_captura_db(
        db, {"uuid": "3ffbdc91-bac5-4e41-946c-1c34a34c9ab9"},
        captura, None, "2026-12-27.14",
    )
    assert salida is captura
    assert captura.label_status == "confirmada"
    assert captura.dataset_version == "2026-12-27.14"
    assert captura.ingested_from == "manual"
    assert captura.ingestado_at is not None
    assert captura.label_confirmed_at is not None
    assert captura.label_confirmed_by_id == 7
    assert db.commits == 1 and db.refreshes == 1

    with pytest.raises(cli.curacion.ErrorCuracion):
        cli._actualizar_captura_db(
            db, {"uuid": "3ffbdc91-bac5-4e41-946c-1c34a34c9ab9"},
            captura, None, "2026-12-27.15",
        )

    falla = Captura()
    db_falla = Db(falla=True)
    with pytest.raises(RuntimeError):
        cli._actualizar_captura_db(
            db_falla, {"uuid": "3ffbdc91-bac5-4e41-946c-1c34a34c9ab9"},
            falla, None, "2026-12-27.15",
        )
    assert db_falla.rollbacks == 1


def test_cli_revierte_dataset_si_falla_base(tmp_path, monkeypatch, capsys):
    cli, material, video, sidecar, dataset, uuid, label = _preparar_cli_temporal(tmp_path, monkeypatch)
    original = (dataset / "manifest.json").read_bytes()
    def falla(*args, **kwargs):
        raise RuntimeError("fallo de base")
    monkeypatch.setattr(cli, "_actualizar_captura_db", falla)
    args = ["--json", str(sidecar), "--video", str(video), "--raiz-material", str(material),
            "--dataset", str(dataset), "--aplicar", "--etiqueta-confirmada", label]
    assert cli.main(args) == 1
    assert (dataset / "manifest.json").read_bytes() == original
