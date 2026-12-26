"""Convierte el checkpoint PyTorch al formato binario que carga el navegador."""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import torch

AQUI = Path(__file__).resolve().parent
ROOT = AQUI.parents[1]
sys.path.insert(0, str(AQUI))
from modelo import Restaurador1D, TCN1D  # noqa: E402
from modelos_candidatos import crear_modelo  # noqa: E402

CANDIDATOS = {
    "unet24", "unet32", "unet48", "unet24_hp", "unet24_dil4", "unet24_edge", "tcn64",
}


def validar_dilaciones(valor):
    if valor is None:
        raise SystemExit("TCN1D sin dilations en el checkpoint")
    try:
        dilaciones = tuple(int(d) for d in valor)
    except (TypeError, ValueError) as exc:
        raise SystemExit(f"dilations inválidas: {valor!r}") from exc
    if not dilaciones or any(d <= 0 for d in dilaciones):
        raise SystemExit(f"dilations debe ser una lista no vacía de enteros positivos: {valor!r}")
    return dilaciones


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelo", default=str(AQUI / "modelo_restaurador.pt"))
    ap.add_argument("--json", dest="ruta_json", default=str(ROOT / "app/static/modelo_restauracion.json"))
    ap.add_argument("--bin", dest="ruta_bin", default=str(ROOT / "app/static/modelo_restauracion.bin"))
    args = ap.parse_args()
    datos = torch.load(args.modelo, map_location="cpu", weights_only=True)
    if not isinstance(datos, dict) or "state_dict" not in datos:
        raise SystemExit("El checkpoint no contiene state_dict")
    arch_raw = datos.get("arch", "Restaurador1D")
    if arch_raw in CANDIDATOS:
        red, _ = crear_modelo(arch_raw)
        arch = "TCN1D" if isinstance(red, TCN1D) else "Restaurador1D"
    elif arch_raw == "TCN1D":
        arch = "TCN1D"
        in_ch = int(datos.get("in_ch", 1))
        ch = int(datos.get("ch") or 64)
        dilaciones = validar_dilaciones(datos.get("dilations", (1, 2, 4, 8, 16, 32, 64, 1)))
        k = int(datos.get("k") or 5)
        red = TCN1D(ch, in_ch=in_ch, dilations=dilaciones, k=k)
    elif arch_raw == "Restaurador1D":
        arch = "Restaurador1D"
        if "c" not in datos:
            raise SystemExit("El checkpoint no declara la clave c de canales")
        canal = int(datos["c"])
        in_ch = int(datos.get("in_ch", 1))
        dil_bot = int(datos.get("dil_bot", 2))
        red = Restaurador1D(canal, in_ch=in_ch, dil_bot=dil_bot)
    else:
        raise SystemExit(f"Arquitectura desconocida en el checkpoint: {arch_raw!r}")
    if isinstance(red, TCN1D):
        meta_extra = {"ch": int(red.ch), "in_ch": int(red.in_ch),
                      "dilations": list(red.dilations), "k": int(red.k)}
    else:
        meta_extra = {"c": int(red.c), "in_ch": int(red.in_ch), "dil_bot": int(red.dil_bot)}
    red.load_state_dict(datos["state_dict"])
    capas = []
    trozos = []
    total = 0
    for nombre, parametro in red.named_parameters():
        arreglo = parametro.detach().cpu().numpy().astype("<f4")
        capas.append({"name": nombre, "shape": list(arreglo.shape)})
        trozos.append(arreglo.tobytes())
        total += arreglo.size
    meta = {"arch": arch, **meta_extra, "layers": capas, "total": total}
    Path(args.ruta_json).write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    Path(args.ruta_bin).write_bytes(b"".join(trozos))
    print(f"{total} parámetros -> {args.ruta_json} y {args.ruta_bin}")


if __name__ == "__main__":
    main()
