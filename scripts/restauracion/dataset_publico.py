"""Descarga una muestra del dataset público Code128 de 123metro (licencia MIT).

Fuente: https://huggingface.co/datasets/123metro/barcode-datasets
El conjunto eval contiene imágenes Code128 con curvatura, pliegues y reflejos,
control points en NPZ y el texto esperado en manifest.jsonl. Se usa como banco
externo de evaluación/consulta; no se versiona ni se mezcla con el entrenamiento
para evitar fuga de datos públicos.
"""
import argparse
import json
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
BASE = "https://huggingface.co/datasets/123metro/barcode-datasets/resolve/main"
EVAL = "synthetic/v1/eval"


def descargar(url: str, destino: Path):
    destino.parent.mkdir(parents=True, exist_ok=True)
    if destino.exists() and destino.stat().st_size > 0:
        return
    with urllib.request.urlopen(url, timeout=60) as r:
        destino.write_bytes(r.read())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bucket", choices=("low", "mid", "high"), default="mid")
    ap.add_argument("--muestras", type=int, default=5)
    ap.add_argument("--salida", default=str(RAIZ / "ignored" / "public_barcode_123metro"))
    args = ap.parse_args()
    salida = Path(args.salida)
    salida.mkdir(parents=True, exist_ok=True)
    descargar(f"{BASE}/{EVAL}/{args.bucket}/manifest.jsonl", salida / "manifest.jsonl")
    filas = []
    for linea in (salida / "manifest.jsonl").read_text(encoding="utf-8").splitlines():
        if linea.strip():
            filas.append(json.loads(linea))
        if len(filas) >= args.muestras:
            break
    for i in range(len(filas)):
        nombre = f"{i:05d}"
        descargar(f"{BASE}/{EVAL}/{args.bucket}/{nombre}.png", salida / f"{nombre}.png")
        descargar(f"{BASE}/{EVAL}/{args.bucket}/{nombre}.npz", salida / f"{nombre}.npz")
    (salida / "muestra.json").write_text(json.dumps(filas, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(filas)} muestras de eval/{args.bucket} en {salida}")
    print("Fuente: 123metro/barcode-datasets (MIT), https://huggingface.co/datasets/123metro/barcode-datasets")


if __name__ == "__main__":
    main()
