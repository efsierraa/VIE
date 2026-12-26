import torch
import torch.nn as nn

class Bloque(nn.Module):
    def __init__(self, ent, sal, k=5, dil=1):
        super().__init__()
        self.conv1 = nn.Conv1d(ent, sal, k, padding=dil*(k//2), dilation=dil)
        self.act = nn.GELU()
        self.conv2 = nn.Conv1d(sal, sal, 3, padding=1)
    def forward(self, x):
        return self.act(self.conv2(self.act(self.conv1(x))))

class Restaurador1D(nn.Module):
    """Red 1D pequeña: perfil gris borroso -> perfil binario nítido en la misma rejilla."""
    def __init__(self, c=16, in_ch=1, dil_bot=2):
        super().__init__()
        self.c = c
        self.in_ch = in_ch
        self.dil_bot = dil_bot
        self.e1 = Bloque(in_ch, c, 7)
        self.e2 = Bloque(c, c*2, 5)
        self.e3 = Bloque(c*2, c*4, 5)
        self.e4 = Bloque(c*4, c*6, 5)
        self.bot = Bloque(c*6, c*6, 3, dil=dil_bot)
        self.d3 = Bloque(c*6 + c*4, c*4, 5)
        self.d2 = Bloque(c*4 + c*2, c*2, 5)
        self.d1 = Bloque(c*2 + c, c, 5)
        self.out = nn.Conv1d(c, 1, 3, padding=1)
        self.pool = nn.MaxPool1d(2)
        self.up = nn.Upsample(scale_factor=2, mode='nearest')
    def forward(self, x):
        # x: (B, 1, L), L múltiplo de 8
        if x.shape[-1] % 8 != 0:
            raise ValueError(f"La longitud del perfil debe ser múltiplo de 8, recibida {x.shape[-1]}")
        e1 = self.e1(x)                     # L
        e2 = self.e2(self.pool(e1))         # L/2
        e3 = self.e3(self.pool(e2))         # L/4
        e4 = self.e4(self.pool(e3))         # L/8
        b = self.bot(e4)                    # L/8
        d3 = self.d3(torch.cat([self.up(b), e3], 1))   # L/4
        d2 = self.d2(torch.cat([self.up(d3), e2], 1))  # L/2
        d1 = self.d1(torch.cat([self.up(d2), e1], 1))  # L
        return self.out(d1)[:, 0, :]


class BloqueResidual(nn.Module):
    def __init__(self, ch, k=5, dil=1):
        super().__init__()
        self.conv1 = nn.Conv1d(ch, ch, k, padding=dil * (k // 2), dilation=dil)
        self.act = nn.GELU()
        self.conv2 = nn.Conv1d(ch, ch, 3, padding=1)

    def forward(self, x):
        return x + self.act(self.conv2(self.act(self.conv1(x))))


class TCN1D(nn.Module):
    """Red temporal convolucional dilatada con campo receptivo amplio."""
    def __init__(self, ch=64, in_ch=1, dilations=(1, 2, 4, 8, 16, 32, 64, 1), k=5):
        super().__init__()
        self.ch = ch
        self.in_ch = in_ch
        self.k = int(k)
        self.dilations = tuple(dilations)
        self.ent = nn.Conv1d(in_ch, ch, self.k, padding=self.k // 2)
        self.bloques = nn.ModuleList([BloqueResidual(ch, self.k, d) for d in self.dilations])
        self.sal = nn.Conv1d(ch, 1, 3, padding=1)

    def forward(self, x):
        h = self.ent(x)
        for b in self.bloques:
            h = b(h)
        return self.sal(h)[:, 0, :]
