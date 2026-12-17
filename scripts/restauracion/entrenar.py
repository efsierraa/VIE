"""Entrena Restaurador1D con perfiles Code128 sintéticos y, si existen, reales.

Los perfiles reales se preparan fuera del repo con el video de cámara
(ignored/test_material) y se pasan con --datos-video. Sin ese archivo, el
modelo se entrena solo con la base sintética determinista de dataset.py.
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn

AQUI = Path(__file__).resolve().parent
ROOT = AQUI.parents[1]
sys.path.insert(0, str(AQUI))
from dataset import genera_lote  # noqa: E402
from modelo import Restaurador1D  # noqa: E402

FIJOS = ["48751783997", "JTC000272949224", "JTC000282490061"]


def cargar_reales(archivos, tamano=640):
    xs, ys = [], []
    for nombre in archivos:
        ruta = Path(nombre)
        if not ruta.is_absolute():
            ruta = ROOT / ruta
        if not ruta.exists():
            print("aviso: no existe", ruta, flush=True)
            continue
        z = np.load(ruta, allow_pickle=False)
        Xr, Yr = z["X"], z["Y"]
        if Xr.ndim == 3:
            Xr = Xr[:, 0]
        for x, y in zip(Xr, Yr):
            x = np.asarray(x, np.float32).ravel()
            y = np.asarray(y, np.float32).ravel()
            if len(x) < tamano:
                faltan = tamano - len(x)
                x = np.concatenate([x, np.zeros(faltan, np.float32)])
                y = np.concatenate([y, np.zeros(faltan, np.float32)])
            xs.append(x[:tamano])
            ys.append(y[:tamano])
    return xs, ys


def aumenta_reales(xs, ys, copias, rng):
    salida_x, salida_y = [], []
    for _ in range(copias):
        for x0, y0 in zip(xs, ys):
            x = x0.copy()
            y = y0.copy()
            sh = int(rng.integers(-15, 16))
            if sh:
                relleno = np.zeros(abs(sh), np.float32)
                if sh > 0:
                    x = np.concatenate([relleno, x[:-sh]])
                    y = np.concatenate([relleno, y[:-sh]])
                else:
                    x = np.concatenate([x[abs(sh):], relleno])
                    y = np.concatenate([y[abs(sh):], relleno])
            ruido = rng.normal(0, rng.uniform(0, 0.03), len(x)).astype(np.float32)
            salida_x.append(np.clip(x + ruido, 0, 1.3).astype(np.float32))
            salida_y.append(y.astype(np.float32))
    return salida_x, salida_y


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pasos", type=int, default=45)
    ap.add_argument("--canal", type=int, default=24)
    ap.add_argument("--lote", type=int, default=192)
    ap.add_argument("--sinteticos", type=int, default=32000)
    ap.add_argument("--validacion", type=int, default=2000)
    ap.add_argument("--datos-video", nargs="*", default=[])
    ap.add_argument("--copias-reales", type=int, default=24)
    ap.add_argument("--salida", default=str(AQUI / "modelo_restaurador.pt"))
    ap.add_argument("--metricas", default=str(AQUI / "metricas_entrenamiento.json"))
    ap.add_argument("--cache", default="")
    args = ap.parse_args()

    torch.manual_seed(1)
    rng = np.random.default_rng(1)
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print("dispositivo", dev, flush=True)
    t0 = time.time()
    if args.cache and Path(args.cache).exists():
        z = np.load(args.cache)
        Xtr, Ytr, Xva, Yva = z["Xtr"], z["Ytr"], z["Xva"], z["Yva"]
        if (
            Xtr.ndim != 3 or Xtr.shape[1:] != (1, 640)
            or Ytr.ndim != 2 or Ytr.shape != (len(Xtr), 640)
            or Xva.ndim != 3 or Xva.shape[1:] != (1, 640)
            or Yva.ndim != 2 or Yva.shape != (len(Xva), 640)
        ):
            raise ValueError("La caché no tiene formas (N, 1, 640) / (N, 640)")
    else:
        Xtr, Ytr, _ = genera_lote(args.sinteticos, seed=10, fijos=FIJOS, fijos_frac=0.12)
        Xva, Yva, _ = genera_lote(args.validacion, seed=11, fijos=FIJOS, fijos_frac=0.25)
        if args.cache:
            np.savez_compressed(args.cache, Xtr=Xtr, Ytr=Ytr, Xva=Xva, Yva=Yva)
    if args.datos_video:
        xs, ys = cargar_reales(args.datos_video)
        if xs:
            rx, ry = aumenta_reales(xs, ys, args.copias_reales, rng)
            Xtr = np.concatenate([Xtr.astype(np.float32), np.array(rx, np.float32)[:, None, :]], axis=0)
            Ytr = np.concatenate([Ytr.astype(np.float32), np.array(ry, np.float32)], axis=0)
            perm = rng.permutation(len(Xtr))
            Xtr, Ytr = Xtr[perm], Ytr[perm]
            print("pares reales", len(xs), "augmentados", len(rx), "total", len(Xtr), flush=True)
    if len(Xtr) == 0 or len(Xva) == 0:
        raise ValueError("Se necesitan datos de entrenamiento y validación no vacíos")
    print("datos", round(time.time() - t0, 1), "s", flush=True)

    Xtr = torch.from_numpy(Xtr).to(dev)
    Ytr = torch.from_numpy(Ytr).to(dev)
    Xva = torch.from_numpy(Xva).to(dev)
    Yva = torch.from_numpy(Yva).to(dev)
    net = Restaurador1D(args.canal).to(dev)
    nparams = sum(p.numel() for p in net.parameters())
    print("parámetros", nparams, flush=True)
    opt = torch.optim.AdamW(net.parameters(), lr=2.0e-3, weight_decay=5e-4)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=args.pasos)
    bce = nn.BCEWithLogitsLoss()
    mejor = 1e9
    mejor_estado = None
    mejor_acc = 0.0
    t_ent = time.time()
    for ep in range(args.pasos):
        net.train()
        idx = torch.randperm(len(Xtr), device=dev)
        total = 0.0
        lotes = 0
        for k in range(0, len(idx), args.lote):
            b = idx[k:k + args.lote]
            logits = net(Xtr[b])
            perdida = bce(logits, Ytr[b]) + 0.3 * torch.abs(torch.sigmoid(logits) - Ytr[b]).mean()
            opt.zero_grad()
            perdida.backward()
            opt.step()
            total += perdida.item()
            lotes += 1
        sched.step()
        if ep % 5 == 0 or ep == args.pasos - 1:
            net.eval()
            pval = 0.0
            vb = 0
            acc = 0
            n = 0
            with torch.no_grad():
                for k in range(0, len(Xva), 256):
                    b = Xva[k:k + 256]
                    y = Yva[k:k + 256]
                    logits = net(b)
                    pval += (bce(logits, y) + 0.3 * torch.abs(torch.sigmoid(logits) - y).mean()).item()
                    acc += ((torch.sigmoid(logits) > 0.5) == (y > 0.5)).float().sum().item()
                    n += y.numel()
                    vb += 1
            v = pval / vb
            acc = acc / n
            if v < mejor:
                mejor = v
                mejor_acc = acc
                mejor_estado = {k: p.detach().cpu().clone() for k, p in net.state_dict().items()}
            print(
                f"ep {ep + 1}/{args.pasos} entrenamiento {total / lotes:.4f} validación {v:.4f} "
                f"mejor {mejor:.4f} precisión_bits {acc:.4f} t {time.time() - t_ent:.1f}s",
                flush=True,
            )
    if mejor_estado is None:
        mejor_estado = net.state_dict()
    torch.save({"state_dict": mejor_estado, "arch": "Restaurador1D", "c": args.canal}, args.salida)
    Path(args.metricas).write_text(
        json.dumps(
            {
                "parametros": nparams,
                "pasos": args.pasos,
                "mejor_validacion": mejor,
                "precision_bits": mejor_acc,
                "dispositivo": str(dev),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
