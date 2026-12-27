"""Valida integridad, splits, etiquetas y reproducibilidad del dataset escaneo-guias."""
import hashlib
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
DS = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ / "scripts" / "restauracion"))


def sha256(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


def falla(mensaje: str):
    print("ERROR:", mensaje, file=sys.stderr)
    raise SystemExit(1)


def validar_manifiesto(manifiesto):
    for clave in ("schema_version", "name", "version", "main_video", "labels", "videos",
                  "real", "synthetic", "public", "files", "preprocessing"):
        if clave not in manifiesto:
            falla(f"falta la clave {clave} en manifest.json")
    rm = json.loads((DS / "raw-material.json").read_text(encoding="utf-8"))
    esperadas = {t for e in rm.get("files", []) for t in e.get("groundtruth", [])}
    if set(manifiesto["labels"]) != esperadas:
        falla("las etiquetas del manifiesto no coinciden con el groundtruth de raw-material.json")
    for rel, esperado in manifiesto["files"].items():
        ruta = DS / rel
        if not ruta.is_file():
            falla(f"no existe {rel}")
        if sha256(ruta) != esperado:
            falla(f"SHA-256 distinto para {rel}")
    ids_videos = [v["id"] for v in manifiesto["videos"]]
    ids_unicos = set(ids_videos)
    if len(ids_videos) != len(ids_unicos):
        duplicados = sorted({v for v in ids_videos if ids_videos.count(v) > 1})
        falla(f"hay ids de video duplicados: {duplicados}")
    for video in manifiesto["videos"]:
        if video.get("role") not in {"principal", "secundario", "developer"}:
            falla(f"rol de video inválido en {video.get('id')!r}")
    if manifiesto["main_video"] not in ids_unicos:
        falla("main_video no está en videos")
    capturas = [v.get("capture_uuid") for v in manifiesto["videos"] if v.get("capture_uuid")]
    if len(capturas) != len(set(capturas)):
        duplicadas = sorted({c for c in capturas if capturas.count(c) > 1})
        falla(f"hay capture_uuid duplicados: {duplicadas}")
    pub = DS / "public" / "123metro"
    for nombre in ("00000.png", "00000.npz", "00001.png", "00001.npz", "manifest-muestra.jsonl"):
        if not (pub / nombre).is_file():
            falla(f"falta archivo público {nombre}")
    entradas = [e for e in manifiesto["public"] if e["name"] == "123metro/barcode-datasets"]
    if not entradas or entradas[0].get("license") != "MIT" or "no se mezcla" not in entradas[0].get("role", ""):
        falla("falta licencia/rol de evaluación del dataset público")


def validar_arreglos(manifiesto):
    import numpy as np
    from collections import Counter
    from dataset import genera_lote
    z = np.load(DS / manifiesto["real"]["path"], allow_pickle=True)
    textos = [str(t) for t in z["text"]]
    if len(textos) != manifiesto["real"]["count"]:
        falla("count real no coincide")
    if not set(textos) <= set(manifiesto["labels"]):
        falla("hay textos fuera del groundtruth")
    for campo in ("x_raw", "x_norm", "y"):
        if z[campo].shape != (len(textos), 640):
            falla(f"forma inesperada de {campo}")
    if float(z["x_raw"].min()) < -0.01 or float(z["x_raw"].max()) > 260.0:
        falla("x_raw fuera de rango de cámara")
    if float(z["x_norm"].min()) < -0.01 or float(z["x_norm"].max()) > 1.301:
        falla("x_norm fuera de [0, 1.3]")
    if float(z["y"].min()) < -0.001 or float(z["y"].max()) > 1.001:
        falla("y fuera de [0, 1]")
    splits = [str(s) for s in z["split"]]
    if set(splits) - {"train", "val", "test"}:
        falla("split desconocido")
    conteo = Counter(splits)
    for nombre, valor in manifiesto["real"]["splits"].items():
        if conteo[nombre] != valor:
            falla(f"conteo de split {nombre} no coincide")
    claves = list(zip(z["video_id"].tolist(), z["frame"].tolist(), textos))
    if len(set(claves)) != len(claves):
        falla("hay cuadros duplicados en el dataset real")
    por_split = {s: {k for k, sp in zip(claves, splits) if sp == s} for s in ("train", "val", "test")}
    if (por_split["train"] & por_split["val"] or por_split["train"] & por_split["test"]
            or por_split["val"] & por_split["test"]):
        falla("fuga entre splits: un cuadro aparece en más de un split")
    if not (np.isfinite(z["g"]).all() and np.isfinite(z["quality"]).all()):
        falla("geometría o calidad con NaN/Inf")
    X, Y, T = genera_lote(manifiesto["synthetic"]["count_sample"], seed=manifiesto["synthetic"]["seed_sample"],
                          fijos=manifiesto["synthetic"]["fijos"], fijos_frac=0.15)
    zs = np.load(DS / manifiesto["synthetic"]["path"])
    if not (np.array_equal(zs["X"], X) and np.array_equal(zs["Y"], Y) and [str(t) for t in zs["T"]] == list(T)):
        falla("la muestra sintética no coincide con el generador determinista")
    return len(textos), conteo


def main():
    manifiesto = json.loads((DS / "manifest.json").read_text(encoding="utf-8"))
    validar_manifiesto(manifiesto)
    try:
        total, conteo = validar_arreglos(manifiesto)
    except ImportError:
        print(f"OK (manifiesto y {len(manifiesto['files'])} archivos verificados; numpy no disponible para revisar arreglos)")
        return
    print(f"OK: {total} perfiles reales, {conteo['train']} train / {conteo['val']} val / {conteo['test']} test, "
          f"{len(manifiesto['files'])} archivos verificados, muestra sintética reproducible")


if __name__ == "__main__":
    main()
