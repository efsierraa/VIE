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
    def __init__(self, c=16):
        super().__init__()
        self.e1 = Bloque(1, c, 7)
        self.e2 = Bloque(c, c*2, 5)
        self.e3 = Bloque(c*2, c*4, 5)
        self.e4 = Bloque(c*4, c*6, 5)
        self.bot = Bloque(c*6, c*6, 3, dil=2)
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
