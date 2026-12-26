"""Modelos candidatos para el benchmark de robustez de restauración Code128 1D."""
import torch
import torch.nn as nn
import torch.nn.functional as F


class Bloque(nn.Module):
    def __init__(self, ent, sal, k=5, dil=1):
        super().__init__()
        self.conv1 = nn.Conv1d(ent, sal, k, padding=dil * (k // 2), dilation=dil)
        self.act = nn.GELU()
        self.conv2 = nn.Conv1d(sal, sal, 3, padding=1)

    def forward(self, x):
        return self.act(self.conv2(self.act(self.conv1(x))))


class UNet1D(nn.Module):
    """U-Net 1D paramétrica; misma topología que Restaurador1D de la app."""
    def __init__(self, c=24, in_ch=1, dil_bot=2):
        super().__init__()
        self.c = c
        self.in_ch = in_ch
        self.dil_bot = dil_bot
        self.e1 = Bloque(in_ch, c, 7)
        self.e2 = Bloque(c, c * 2, 5)
        self.e3 = Bloque(c * 2, c * 4, 5)
        self.e4 = Bloque(c * 4, c * 6, 5)
        self.bot = Bloque(c * 6, c * 6, 3, dil=dil_bot)
        self.d3 = Bloque(c * 6 + c * 4, c * 4, 5)
        self.d2 = Bloque(c * 4 + c * 2, c * 2, 5)
        self.d1 = Bloque(c * 2 + c, c, 5)
        self.out = nn.Conv1d(c, 1, 3, padding=1)
        self.pool = nn.MaxPool1d(2)
        self.up = nn.Upsample(scale_factor=2, mode='nearest')

    def forward(self, x):
        e1 = self.e1(x)
        e2 = self.e2(self.pool(e1))
        e3 = self.e3(self.pool(e2))
        e4 = self.e4(self.pool(e3))
        b = self.bot(e4)
        d3 = self.d3(torch.cat([self.up(b), e3], 1))
        d2 = self.d2(torch.cat([self.up(d3), e2], 1))
        d1 = self.d1(torch.cat([self.up(d2), e1], 1))
        return self.out(d1)[:, 0, :]


class BloqueRes(nn.Module):
    def __init__(self, ch, k=5, dil=1):
        super().__init__()
        self.conv1 = nn.Conv1d(ch, ch, k, padding=dil * (k // 2), dilation=dil)
        self.act = nn.GELU()
        self.conv2 = nn.Conv1d(ch, ch, 3, padding=1)

    def forward(self, x):
        return x + self.act(self.conv2(self.act(self.conv1(x))))


class TCN1D(nn.Module):
    """Red temporal convolucional dilatada con campo receptivo amplio."""
    def __init__(self, ch=64, in_ch=1, dilations=(1, 2, 4, 8, 16, 32, 64, 1)):
        super().__init__()
        self.ent = nn.Conv1d(in_ch, ch, 5, padding=2)
        self.bloques = nn.ModuleList([BloqueRes(ch, 5, d) for d in dilations])
        self.sal = nn.Conv1d(ch, 1, 3, padding=1)

    def forward(self, x):
        h = self.ent(x)
        for b in self.bloques:
            h = b(h)
        return self.sal(h)[:, 0, :]


def alta_frecuencia(x):
    """Canal auxiliar de alta frecuencia: x menos su media móvil de 17 px."""
    # x: (B, 1, L)
    k = 17
    p = F.pad(x, (k // 2, k // 2), mode='replicate')
    sm = F.avg_pool1d(p, k, stride=1)
    return x - sm


def preparar_entrada(x, in_ch):
    if in_ch == 1:
        return x
    return torch.cat([x, alta_frecuencia(x)], 1)


def crear_modelo(nombre):
    if nombre == 'unet24':
        return UNet1D(24, 1, 2), 1
    if nombre == 'unet32':
        return UNet1D(32, 1, 2), 1
    if nombre == 'unet48':
        return UNet1D(48, 1, 2), 1
    if nombre == 'unet24_hp':
        return UNet1D(24, 2, 2), 2
    if nombre == 'unet24_dil4':
        return UNet1D(24, 1, 4), 1
    if nombre == 'tcn64':
        return TCN1D(64, 1), 1
    if nombre == 'unet24_edge':
        return UNet1D(24, 1, 2), 1
    raise ValueError(nombre)


def perdida(logits, y, tipo='base'):
    p = torch.sigmoid(logits)
    bce = F.binary_cross_entropy_with_logits(logits, y)
    l1 = torch.abs(p - y).mean()
    loss = bce + 0.3 * l1
    if tipo == 'edge':
        # Pérdida de bordes: gradiente horizontal de la probabilidad vs objetivo.
        gp = p[:, 1:] - p[:, :-1]
        gy = y[:, 1:] - y[:, :-1]
        loss = loss + 0.5 * torch.abs(gp - gy).mean()
    return loss
