import torch
import torch.nn as nn

# Contrato compartido con LARGO_PERFIL/PASOS_CTC de app/static/js/lector_ctc.js.
# PASOS_CTC = LARGO_PERFIL / 2 por el único down con stride=2 de LectorCTC1D.
LARGO_PERFIL = 640
PASOS_CTC = 320
MAX_DATOS = 24
UMBRAL_CONFIANZA = -0.316
CLASES = 108
BLANK = 107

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


class BloqueResidualCTC(nn.Module):
    """Bloque residual 1D sin activación después de la segunda convolución.

    Reproduce el grafo de app/static/js/lector_ctc.js: conv1 GELU -> conv2 ->
    suma con la entrada. Los kernels están fijados por el contrato de
    `leerPesos` del lector JS: conv1 k=5 y conv2 k=3. No deben parametrizarse
    sin actualizar el manifiesto exportado (`bloques.i.conv1`, `bloques.i.conv2`).
    """

    def __init__(self, ch, dil=1):
        super().__init__()
        self.conv1 = nn.Conv1d(ch, ch, 5, padding=2 * dil, dilation=dil)
        self.act = nn.GELU()
        self.conv2 = nn.Conv1d(ch, ch, 3, padding=1)

    def forward(self, x):
        return x + self.conv2(self.act(self.conv1(x)))


class LectorCTC1D(nn.Module):
    """Decodificador directo del perfil 1D a símbolos Code128 con CTC.

    `aux=True` añade una cabeza de perfil limpio usada solo durante el
    entrenamiento; en inferencia se descarta y se conserva la cabeza CTC.
    Los nombres de parámetros coinciden con los metadatos de
    modelo_lector_ctc_{b,d}.json y con app/static/js/lector_ctc.js.

    Formas de salida: `logits` es `(B, clases, T)` (canal primero, como
    Conv1d) y `aux` es `(B, 1, L)` con la longitud del perfil de entrada;
    con `aux=False`, `aux` es `None`. `aux_head` se exporta con nombres
    posicionales `aux_head.0`/`aux_head.2` que `leerPesos` del JS espera.
    El despliegue actual usa `c=48`; `leerPesos` deriva `c` de `meta.c`.
    Si `aux=False`, `self.aux_head` es `None` y `state_dict()` no contiene
    claves `aux_head.*`, igual que el manifiesto exportado.
    """

    def __init__(self, c=48, aux=False, clases=CLASES):
        super().__init__()
        if PASOS_CTC * 2 != LARGO_PERFIL:
            raise RuntimeError("Contrato CTC roto: PASOS_CTC debe ser LARGO_PERFIL/2")
        if int(clases) != CLASES:
            raise ValueError(
                f"LectorCTC1D fija {CLASES} clases por el contrato de lector_ctc.js"
            )
        if int(c) <= 0:
            raise ValueError(f"LectorCTC1D requiere c > 0, recibió {c!r}")
        self.c = int(c)
        self.aux = bool(aux)
        self.clases = int(clases)
        self.stem = nn.Sequential(
            nn.Conv1d(1, self.c, 7, padding=3),
            nn.GELU(),
            nn.Conv1d(self.c, self.c, 5, padding=2),
            nn.GELU(),
        )
        self.bloques = nn.ModuleList(
            [BloqueResidualCTC(self.c, dil) for dil in (1, 2, 4, 8)]
        )
        self.down = nn.Conv1d(self.c, self.c * 2, 3, padding=1, stride=2)
        self.bloques2 = nn.ModuleList(
            [BloqueResidualCTC(self.c * 2, dil) for dil in (1, 2, 4, 8)]
        )
        self.head = nn.Conv1d(self.c * 2, self.clases, 1)
        if self.aux:
            if self.c % 2 != 0:
                raise ValueError("La cabeza auxiliar requiere canales pares")
            self.aux_head = nn.Sequential(
                nn.Conv1d(self.c, self.c // 2, 3, padding=1),
                nn.GELU(),
                nn.Conv1d(self.c // 2, 1, 3, padding=1),
            )
        else:
            self.aux_head = None

    def forward(self, x, devolver_aux=False):
        if x.ndim != 3 or x.shape[1] != 1:
            raise ValueError(
                f"LectorCTC1D espera (B, 1, {LARGO_PERFIL}), recibió {tuple(x.shape)}"
            )
        if x.shape[-1] != LARGO_PERFIL:
            raise ValueError(
                f"LectorCTC1D espera {LARGO_PERFIL} muestras, recibió {x.shape[-1]}"
            )
        h = self.stem(x)
        aux = None
        if devolver_aux and self.aux_head is not None:
            aux = self.aux_head(h)
            if aux.shape[-1] != x.shape[-1]:
                raise ValueError(
                    f"La cabeza auxiliar produjo longitud {aux.shape[-1]} "
                    f"para una entrada de longitud {x.shape[-1]}"
                )
        for bloque in self.bloques:
            h = bloque(h)
        h = self.down(h)
        for bloque in self.bloques2:
            h = bloque(h)
        logits = self.head(h)
        if logits.shape[-1] != PASOS_CTC:
            raise ValueError(
                f"LectorCTC1D debe producir T={PASOS_CTC} (down stride=2 sobre "
                f"{LARGO_PERFIL}), produjo {logits.shape[-1]}"
            )
        if devolver_aux:
            return logits, aux
        return logits
