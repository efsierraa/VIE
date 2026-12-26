"""Genera la gráfica comparativa de robustez y generalización para la bitácora."""
import json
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
ORDEN = ['unet24', 'unet32', 'unet48', 'unet24_hp', 'unet24_dil4', 'tcn64', 'unet24_edge', 'clasico_wiener']


def dominio_nuevo(res, k):
    if k + '_old' in res:
        return res[k + '_old'].get('dominio_nuevo', {}).get('bit_acc', float('nan'))
    return res[k].get('dominio_nuevo', {}).get('bit_acc', float('nan'))


def main():
    res = json.loads(RES.read_text())
    dec = json.loads(DEC.read_text()) if DEC.exists() else {}
    claves = [k for k in ORDEN if k in res]
    etiquetas = [NOMBRES.get(k, k) for k in claves]
    metricas = [
        ('Bits limpio', lambda k: res[k]['clean']['bit_acc']),
        ('mCA', lambda k: res[k]['mCA']),
        ('Peor corrupción', lambda k: res[k]['worst_acc']),
        ('Dominio nuevo', lambda k: dominio_nuevo(res, k)),
        ('DSR limpio', lambda k: dec.get(k, {}).get('test', {}).get('clean', {}).get('dsr', float('nan'))),
    ]
    x = np.arange(len(etiquetas)); ancho = 0.15
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 8), gridspec_kw={'height_ratios': [3, 1.6]})
    for i, (lab, fn) in enumerate(metricas):
        ax1.bar(x + (i - 2) * ancho, [fn(k) for k in claves], ancho, label=lab)
    ax1.set_xticks(x); ax1.set_xticklabels(etiquetas, rotation=22, ha='right')
    ax1.set_ylim(0, 1.02); ax1.set_ylabel('Mayor es mejor')
    ax1.set_title('Robustez y generalización de restauración Code128 1D (test real, 208 perfiles)')
    ax1.legend(ncol=5, loc='upper center', bbox_to_anchor=(0.5, -0.18), frameon=False)
    ax1.grid(axis='y', alpha=0.25)
    err_metricas = [
        ('mCE', lambda k: res[k]['mCE']),
        ('AUGRC', lambda k: res[k]['selectivo']['augrc']),
    ]
    ancho2 = 0.34
    for i, (lab, fn) in enumerate(err_metricas):
        ax2.bar(x + (i - 0.5) * ancho2, [fn(k) for k in claves], ancho2, label=lab)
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
