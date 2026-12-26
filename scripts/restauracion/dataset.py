"""Generador determinista de perfiles 1D Code128B borrosos para entrenar/validar restauración.

Reutiliza los patrones Code128 de la app y genera condiciones de cámara:
módulos de 1.2-3.0 px, desenfoque gaussiano/defocus/movimiento, iluminación,
ruido, deformación local suave y cadenas de guía variables.
"""
import re
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
JS = (ROOT / "app/static/js/escaneo_barras.js").read_text(encoding="utf-8")
_M = re.search(r'const PATRONES_TEXTO = \[(.*?)\]\.join\(""\);', JS, re.S)
if _M is None:
    raise RuntimeError("No se encontró PATRONES_TEXTO en app/static/js/escaneo_barras.js")
_TXT = "".join(re.findall(r'"(\d+)"', _M.group(1)))
PAT = [tuple(int(c) for c in _TXT[i*6:(i+1)*6]) for i in range(106)]
if len(_TXT) != 106 * 6 or any(len(p) != 6 or sum(p) != 11 for p in PAT):
    raise RuntimeError("PATRONES_TEXTO no contiene 106 símbolos Code128 de 6 anchos y 11 módulos")
STOP = (2, 3, 3, 1, 1, 1, 2)

def bits_code128b(texto):
    vals = [104] + [ord(c) - 32 for c in texto]
    chk = (vals[0] + sum(i * v for i, v in enumerate(vals) if i > 0)) % 103
    bits = []
    for v in vals + [chk]:
        for k, w in enumerate(PAT[v]):
            bits.extend([1 if k % 2 == 0 else 0] * w)
    bits.extend([1 if k % 2 == 0 else 0 for k, w in enumerate(STOP) for _ in range(w)])
    return np.array(bits, dtype=np.float32)

def _psf_disco(r):
    if r <= 0.2: return None
    rad = int(np.ceil(r)) + 1
    x = np.arange(-rad, rad + 1, dtype=np.float32)
    k = np.sqrt(np.clip(r * r - x * x, 0, None))
    s = k.sum()
    return k / s if s > 0 else None

def genera_perfil(rng, texto=None, L=640, w_min=1.15, w_max=3.0):
    """Genera un perfil y su patrón limpio.

    `w_min`/`w_max` acotan el ancho de módulo. Si el texto es tan largo que el ancho
    máximo que cabe (`maxw`) es menor que `w_min`, se usa `w_min` como ancho único
    para ese texto (el límite superior efectivo es `max(w_min, min(w_max, maxw))`).
    """
    if w_min <= 0 or w_max < w_min:
        raise ValueError(f"Rango de ancho de módulo inválido: w_min={w_min}, w_max={w_max}")
    if texto is None:
        tipo = rng.random()
        if tipo < 0.22:
            n = int(rng.integers(8, 14))
            texto = "".join(rng.choice(np.array(list("0123456789")), size=n))
        elif tipo < 0.44:
            n = int(rng.integers(8, 14))
            texto = "JTC" + "".join(rng.choice(np.array(list("0123456789")), size=n))
        else:
            n = int(rng.integers(6, 21))
            alfabeto = np.array(list("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-"))
            texto = "".join(rng.choice(alfabeto, size=n))
    bits = bits_code128b(texto)
    nmod = len(bits)
    # ancho de módulo para que quepa con márgenes
    maxw = max(0.9, (L - 60.0) / nmod)
    w = float(rng.uniform(w_min, max(w_min, min(w_max, maxw))))
    ancho = nmod * w
    if ancho > L - 44:
        raise ValueError(f"El perfil no cabe en L={L}: ancho={ancho:.1f}, nmod={nmod}, w={w:.2f}")
    x0 = float(rng.uniform(22, L - 22 - ancho))
    # warp suave (etiqueta curva/tilt)
    amp1 = rng.uniform(-1.8, 1.8); amp2 = rng.uniform(-1.2, 1.2)
    def borde(j):
        t = (j * w + x0) / L
        return x0 + j * w + amp1 * np.sin(np.pi * t) + amp2 * np.sin(2 * np.pi * t)
    # bordes de módulos; render limpio con cobertura analítica
    xs = np.arange(L, dtype=np.float32) + 0.5
    clean = np.zeros(L, dtype=np.float32)
    edges = np.array([borde(j) for j in range(nmod + 1)], dtype=np.float32)
    for j in range(nmod):
        if bits[j] > 0.5:
            l, r = edges[j], edges[j + 1]
            clean += np.clip(np.minimum(r, xs + 0.5) - np.maximum(l, xs - 0.5), 0, 1)
    clean = np.clip(clean, 0, 1)
    # PSF: gauss + disco + movimiento; trabajamos a 4x para aliasing y ancho de módulo
    S = 4
    # Reconstruimos desde los bordes a Sx para no perder detalle del limpio.
    Xh = (np.arange(L * S, dtype=np.float32) + 0.5) / S
    hi = np.zeros(L * S, dtype=np.float32)
    for j in range(nmod):
        if bits[j] > 0.5:
            l, r = edges[j], edges[j + 1]
            hi += np.clip(np.minimum(r, Xh + 0.25) - np.maximum(l, Xh - 0.25), 0, 0.5) / 0.5
    if rng.random() < 0.6:
        sigma = rng.uniform(0.0, 3.2)
    else:
        sigma = rng.uniform(3.0, min(8.0, max(3.2, w * 4.3)))
    if sigma > 0.05:
        krad = max(1, int(np.ceil(4 * sigma * S)))
        xk = np.arange(-krad, krad + 1, dtype=np.float32)
        g = np.exp(-0.5 * (xk / (sigma * S)) ** 2); g /= g.sum()
        hi = np.convolve(hi, g, mode='same')
    if rng.random() < 0.35:
        kd = _psf_disco(rng.uniform(0.6, 4.5) * S)
        if kd is not None:
            hi = np.convolve(hi, kd, mode='same')
    if rng.random() < 0.35:
        ml = int(round(rng.uniform(1, 7) * S))
        if ml > 1:
            hi = np.convolve(hi, np.ones(ml, dtype=np.float32) / ml, mode='same')
    blurred = hi.reshape(L, S).mean(axis=1)
    # iluminacion: línea base y ganancia suaves
    t = np.linspace(0, 1, L, dtype=np.float32)
    base = rng.uniform(0.35, 0.75) + rng.uniform(-0.12, 0.12) * (t - 0.5) + rng.uniform(-0.06, 0.06) * np.sin(2 * np.pi * t)
    gain = rng.uniform(0.55, 1.35) * (1 + rng.uniform(-0.18, 0.18) * (t - 0.5) + rng.uniform(-0.10, 0.10) * np.sin(np.pi * t))
    y = base + gain * 0.55 * blurred + rng.normal(0, rng.uniform(0.008, 0.055), L).astype(np.float32)
    lo, hiq = np.percentile(y, [2, 98])
    y = np.clip((y - lo) / (hiq - lo + 1e-6), 0, 1.3)
    return y.astype(np.float32), clean.astype(np.float32), texto

def genera_lote(n, seed=0, fijos=None, fijos_frac=0.08, w_min=1.15, w_max=3.0, L=640):
    if w_min <= 0 or w_max < w_min:
        raise ValueError(f"Rango de ancho de módulo inválido: w_min={w_min}, w_max={w_max}")
    rng = np.random.default_rng(seed)
    X = np.zeros((n, 1, L), dtype=np.float32)
    Y = np.zeros((n, L), dtype=np.float32)
    T = []
    for i in range(n):
        texto = None
        if fijos and rng.random() < fijos_frac:
            texto = fijos[int(rng.integers(0, len(fijos)))]
        x, y, texto = genera_perfil(rng, texto=texto, L=L, w_min=w_min, w_max=w_max)
        X[i, 0] = x; Y[i] = y; T.append(texto)
    return X, Y, T
