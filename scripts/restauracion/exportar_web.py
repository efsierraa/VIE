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

ARCH_ALIASES = {
    "Restaurador1D": "Restaurador1D",
    "unet24": "Restaurador1D", "unet32": "Restaurador1D", "unet48": "Restaurador1D",
    "unet24_hp": "Restaurador1D", "unet24_dil4": "Restaurador1D", "unet24_edge": "Restaurador1D",
    "TCN1D": "TCN1D", "tcn64": "TCN1D",
}
CANDIDATE_DEFAULTS = {
    "unet24": (24, 1, 2), "unet32": (32, 1, 2), "unet48": (48, 1, 2),
    "unet24_hp": (24, 2, 2), "unet24_dil4": (24, 1, 4), "unet24_edge": (24, 1, 2),
}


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
    arch = ARCH_ALIASES.get(arch_raw)
    if arch is None:
        raise SystemExit(f"Arquitectura desconocida en el checkpoint: {arch_raw!r}")
    if arch == "TCN1D":
        in_ch = int(datos.get("in_ch", 1))
        ch = int(datos.get("ch") or 64)
        dilaciones = tuple(int(d) for d in datos.get("dilations", (1, 2, 4, 8, 16, 32, 64, 1)))
        k = int(datos.get("k") or 5)
        red = TCN1D(ch, in_ch=in_ch, dilations=dilaciones)
        meta_extra = {"ch": ch, "in_ch": in_ch, "dilations": list(dilaciones), "k": k}
    else:
        defaults = CANDIDATE_DEFAULTS.get(arch_raw, (None, 1, 2))
        canal = int(datos.get("c") or defaults[0] or 0)
        if not canal:
            raise SystemExit("El checkpoint no declara la clave c de canales")
        in_ch = int(datos.get("in_ch") or defaults[1])
        dil_bot = int(datos.get("dil_bot") or defaults[2])
        red = Restaurador1D(canal, in_ch=in_ch, dil_bot=dil_bot)
        meta_extra = {"c": canal, "in_ch": in_ch, "dil_bot": dil_bot}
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
