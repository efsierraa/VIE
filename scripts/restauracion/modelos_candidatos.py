"""Modelos candidatos para el benchmark de robustez de restauración Code128 1D.

Reutiliza Restaurador1D y TCN1D de modelo.py para que el benchmark y la app
compartan una sola definición de arquitectura.
"""
import sys
from pathlib import Path

import torch
import torch.nn.functional as F

AQUI = Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

from modelo import Restaurador1D, TCN1D  # noqa: E402



def alta_frecuencia(x):
    """Canal auxiliar de alta frecuencia: x menos su media móvil de 17 px.

    Ventana fija de 17 px (radio 8): contrato compartido con
    RADIO_ALTA_FRECUENCIA en app/static/js/restauracion_barras.js. Si se cambia,
    hay que actualizar ambos lados.
    """
    k = 17
    p = F.pad(x, (k // 2, k // 2), mode='replicate')
    sm = F.avg_pool1d(p, k, stride=1)
    return x - sm


def preparar_entrada(x, in_ch):
    if x.ndim != 3 or x.shape[1] != 1:
        raise ValueError(f"Se esperaba x de forma (B, 1, L); recibida {tuple(x.shape)}")
    if in_ch == 1:
        return x
    if in_ch == 2:
        return torch.cat([x, alta_frecuencia(x)], 1)
    raise ValueError(f"in_ch no soportado: {in_ch}")


CANDIDATOS = ('unet24', 'unet32', 'unet48', 'unet24_hp', 'unet24_dil4', 'tcn64', 'unet24_edge')


def crear_modelo(nombre):
    if nombre == 'unet24':
        return Restaurador1D(24, 1, 2), 1
    if nombre == 'unet32':
        return Restaurador1D(32, 1, 2), 1
    if nombre == 'unet48':
        return Restaurador1D(48, 1, 2), 1
    if nombre == 'unet24_hp':
        return Restaurador1D(24, 2, 2), 2
    if nombre == 'unet24_dil4':
        return Restaurador1D(24, 1, 4), 1
    if nombre == 'tcn64':
        return TCN1D(64, 1), 1
    if nombre == 'unet24_edge':
        return Restaurador1D(24, 1, 2), 1
    raise ValueError(nombre)


def perdida(logits, y, tipo='base'):
    if tipo not in ('base', 'edge'):
        raise ValueError(f"tipo de pérdida no soportado: {tipo!r}")
    if y.shape != logits.shape:
        if (y.ndim == logits.ndim + 1 and y.shape[1] == 1
                and y.shape[0] == logits.shape[0] and y.shape[2] == logits.shape[1]):
            y = y[:, 0]
        else:
            raise ValueError(f"y tiene forma {tuple(y.shape)} y logits {tuple(logits.shape)}")
    p = torch.sigmoid(logits)
    bce = F.binary_cross_entropy_with_logits(logits, y)
    l1 = torch.abs(p - y).mean()
    loss = bce + 0.3 * l1
    if tipo == 'edge':
        gp = p[:, 1:] - p[:, :-1]
        gy = y[:, 1:] - y[:, :-1]
        loss = loss + 0.5 * torch.abs(gp - gy).mean()
    return loss
