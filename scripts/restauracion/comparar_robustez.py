"""Genera la gráfica comparativa de robustez y generalización para la bitácora."""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
AQUI = ROOT / 'ignored/research167_v15'
RES = AQUI / 'resultados_benchmark.json'
DEC = AQUI / 'resultados_decoder.json'
OUT_PNG = ROOT / 'docs/evidencia/restauracion-robustez-2026-12-26.png'

NOMBRES = {
    'clasico_wiener': 'Clásico Wiener',
    'unet24': 'U-Net 24',
    'unet32': 'U-Net 32',
    'unet48': 'U-Net 48',
    'unet24_hp': 'U-Net 24 + alta frec.',
    'unet24_dil4': 'U-Net 24 dilatada',
    'tcn64': 'TCN 64',
    'unet24_edge': 'U-Net 24 + bordes',
    'v19_prod': 'v19 producción',
}
ORDEN = ['unet24', 'unet32', 'unet48', 'unet24_hp', 'unet24_dil4', 'tcn64', 'unet24_edge', 'v19_prod', 'clasico_wiener']


def get_modelo(res, k):
    return res.get(k) if k in res else res.get(k + '_old')


def dominio_nuevo(res, k):
    """Precisión en videos nuevos; prioriza el modelo `_old` (entrenado sin ellos).

    Si existe `k + '_old'`, se usa su métrica de dominio nuevo porque es la que mide
    generalización a videos no vistos; si no, se usa la entrada normal.
    """
    if k + '_old' in res:
        return res[k + '_old'].get('dominio_nuevo', {}).get('bit_acc', float('nan'))
    return float('nan')


def _g(d, *keys):
    for k in keys:
        if not isinstance(d, dict):
            return float('nan')
        d = d.get(k)
    return float('nan') if d is None else d


def metricas(res, dec):
    defs = [
        ('Bits limpio', lambda k: _g(get_modelo(res, k), 'clean', 'bit_acc')),
        ('mCA', lambda k: _g(get_modelo(res, k), 'mCA')),
        ('Peor corrupción', lambda k: _g(get_modelo(res, k), 'worst_acc')),
        ('Dominio nuevo (old)', lambda k: dominio_nuevo(res, k)),
        ('DSR limpio', lambda k: _g(dec.get(k), 'test', 'clean', 'dsr')),
    ]
    err = [
        ('mCE', lambda k: _g(get_modelo(res, k), 'mCE')),
        ('AURC', lambda k: _g(get_modelo(res, k), 'selectivo', 'aurc')),
    ]
    return defs, err


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--res', default=str(RES), help='resultados_benchmark.json')
    ap.add_argument('--dec', default=str(DEC), help='resultados_decoder.json')
    args = ap.parse_args()
    res_path = Path(args.res)
    dec_path = Path(args.dec)
    if not res_path.is_file():
        sys.exit(f"No existe {res_path}; ejecuta primero scripts/restauracion/benchmark_robustez.py")
    res = json.loads(res_path.read_text())
    if dec_path.is_file():
        dec = json.loads(dec_path.read_text())
    else:
        print(f"aviso: no existe {dec_path}; las barras de DSR quedarán vacías", file=sys.stderr)
        dec = {}
    claves = [k for k in ORDEN if k in res or k + '_old' in res]
    if not claves:
        sys.exit("No hay modelos reconocibles en resultados_benchmark.json")
    etiquetas = [NOMBRES.get(k, k) for k in claves]
    defs, err = metricas(res, dec)
    x = np.arange(len(etiquetas))

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 8), gridspec_kw={'height_ratios': [3, 1.6]})
    ancho = 0.8 / len(defs)
    for i, (lab, fn) in enumerate(defs):
        vals = [fn(k) for k in claves]
        if any(v != v for v in vals):
            print(f"aviso: métrica {lab} con NaN; la barra faltante queda vacía", file=sys.stderr)
            vals = [np.nan if v != v else v for v in vals]
        ax1.bar(x + (i - (len(defs) - 1) / 2) * ancho, vals, ancho, label=lab)
    ax1.set_xticks(x); ax1.set_xticklabels(etiquetas, rotation=22, ha='right')
    ax1.set_ylim(0, 1.02); ax1.set_ylabel('Mayor es mejor')
    ax1.set_title('Robustez y generalización de restauración Code128 1D (test real, 208 perfiles)')
    ax1.legend(ncol=5, loc='upper center', bbox_to_anchor=(0.5, -0.18), frameon=False)
    ax1.grid(axis='y', alpha=0.25)

    ancho2 = 0.7 / len(err)
    for i, (lab, fn) in enumerate(err):
        vals = [fn(k) for k in claves]
        if any(v != v for v in vals):
            print(f"aviso: métrica {lab} con NaN; la barra faltante queda vacía", file=sys.stderr)
        ax2.bar(x + (i - (len(err) - 1) / 2) * ancho2, vals, ancho2, label=lab)
    ax2.set_xticks(x); ax2.set_xticklabels(etiquetas, rotation=22, ha='right')
    ax2.set_ylabel('Menor es mejor')
    ax2.set_title('Error medio de corrupción y riesgo selectivo')
    ax2.legend(ncol=2, loc='upper right', frameon=False)
    ax2.grid(axis='y', alpha=0.25)
    fig.tight_layout()
    OUT_PNG.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT_PNG, dpi=160, bbox_inches='tight')
    print('gráfica ->', OUT_PNG)


if __name__ == '__main__':
    main()
