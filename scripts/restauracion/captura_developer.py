"""Curación automática de capturas de ``/developer`` al dataset versionado.

Este módulo no toca la base de datos: valida y extrae perfiles reales del video
WebM/MP4 de una captura, calcula los splits con guarda de vecinos y construye
los bytes de la nueva versión de ``datasets/escaneo-guias/``. La confirmación
de la etiqueta y la escritura en ``developer_captures`` viven en el CLI
``scripts/curar_captura_developer.py``.

Las funciones de extracción y de construcción del NPZ requieren ``numpy``,
``scipy``, ``Pillow`` y un ``ffmpeg`` disponible (``imageio_ffmpeg`` o el del
sistema), las mismas dependencias del pipeline de investigación del dataset.
Las utilidades de versión, filtro y splits son Python puro para poder probarlas
sin esas dependencias.
"""
from __future__ import annotations

import hashlib
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ESPACIO_PERFIL = 640
ALTO_CUADRO = 480
FPS_MUESTREO = 10
# Ventanas de detección de filas calibradas sobre 480 px; se derivan del alto.
Y_BANDA_INICIO = int(round(ALTO_CUADRO * 70 / 480))
Y_BANDA_FIN = int(round(ALTO_CUADRO * 420 / 480))
Y_PICO_INICIO = int(round(ALTO_CUADRO * 75 / 480))
Y_PICO_FIN = int(round(ALTO_CUADRO * 415 / 480))
SEPARACION_CANDIDATOS = 25
ANCHO_SUAVIZADO_YC = 15
RADIO_ALINEACION = 16

# Mismo patrón alterno 70/15/15 usado por los videos nuevos del dataset.
PATRON_SPLITS = (
    "train", "train", "train", "train", "val", "train", "train", "test",
    "train", "train", "train", "val", "train", "train", "test", "train",
    "train", "val", "train", "test",
)
MIN_ANCHO_ETIQUETA = 100.0
MIN_FILAS_ALINEADAS = 5
MIN_CORR_HP = 0.36
MIN_CORR_XY = 0.30
MIN_ANCHO_MODULO = 0.8
MAX_X_RAW = 260.0
MAX_X_NORM = 1.3
# Geometría de búsqueda, ajuste y selección de perfiles Code128.
BUSQUEDA_ANCHO_MIN = 0.9
BUSQUEDA_ANCHO_MAX = 3.4
BUSQUEDA_SIGMA = 2.5
BUSQUEDA_MAXITER = 80
BUSQUEDA_XATOL = 0.02
AJUSTE_X0_MIN = -20.0
AJUSTE_ANCHO_MIN = 0.7
AJUSTE_ANCHO_MAX = 3.6
AJUSTE_SIGMA_MIN = 0.3
AJUSTE_SIGMA_MAX = 9.5
AJUSTE_MARGEN_DERECHO = 10.0
SELECCION_ANCHO_MIN = MIN_ANCHO_MODULO
SELECCION_ANCHO_MAX = 3.6
SELECCION_SIGMA_MIN = 0.3
SELECCION_SIGMA_MAX = 9.5
SELECCION_BORDE_MAX = 680.0

CAMPOS_PERFILES = (
    "x_raw", "x_norm", "y", "text", "video_id", "frame", "split", "g",
    "quality", "yc", "nr",
)


class ErrorCuracion(RuntimeError):
    """Error de validación o de dependencias de la curación."""


class CapturaYaCurada(ErrorCuracion):
    """La captura ya está incorporada al dataset curado."""


def siguiente_version(version_actual: str, fecha: str | None = None) -> str:
    """Incrementa el consecutivo global; no se reinicia al cambiar de día."""
    match = re.fullmatch(r"(\d{4}-\d{2}-\d{2})\.(\d+)", str(version_actual or ""))
    if not match:
        raise ErrorCuracion(f"Versión de dataset inválida: {version_actual!r}")
    numero = int(match.group(2)) + 1
    dia = fecha or datetime.now(timezone.utc).date().isoformat()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", dia):
        raise ErrorCuracion(f"Fecha de versión inválida: {dia!r}")
    if dia < match.group(1):
        raise ErrorCuracion(
            f"La fecha de la nueva versión ({dia}) no puede ser anterior a la actual ({match.group(1)})."
        )
    return f"{dia}.{numero}"


def perfil_califica(texto: str, g, nr: int, quality) -> bool:
    """Aplica el filtro de calidad documentado para perfiles reales.

    ``g`` es ``[x0, ancho_modulo, sigma]`` y ``quality`` es
    ``[corr_hp, corr_ls, corr_xy, score]``.
    """
    if not texto or len(g) < 2 or len(quality) < 3:
        return False
    try:
        x0 = float(g[0])
        ancho_modulo = float(g[1])
        corr_hp = float(quality[0])
        corr_ls = float(quality[1])
        corr_xy = float(quality[2])
        filas = int(nr)
    except (TypeError, ValueError, IndexError):
        return False
    if not all(math.isfinite(v) for v in (x0, ancho_modulo, corr_hp, corr_ls, corr_xy)):
        return False
    # Aproximación del ancho Code128B en módulos: (len(texto)*11 + 13) módulos.
    ancho_etiqueta = (len(str(texto)) * 11 + 13) * ancho_modulo
    return (
        ancho_etiqueta >= MIN_ANCHO_ETIQUETA
        and ancho_modulo >= MIN_ANCHO_MODULO
        and filas >= MIN_FILAS_ALINEADAS
        and corr_hp >= MIN_CORR_HP
        and corr_xy >= MIN_CORR_XY
    )


def filtrar_perfiles(registros: list[dict]) -> list[dict]:
    """Conserva solo los perfiles que cumplen el filtro de calidad."""
    return [r for r in registros if perfil_califica(r.get("text", ""), r["g"], r["nr"], r["quality"])]


def asignar_splits(registros: list[dict]) -> tuple[list[dict], dict[str, int]]:
    """Asigna splits por bloques de 8 y elimina vecinos entre splits.

    Conserva el orden por ``frame`` y no modifica los registros de entrada.
    """
    if not registros:
        return [], {"train": 0, "val": 0, "test": 0}
    ordenados = sorted(registros, key=lambda r: int(r["frame"]))
    splits = [""] * len(ordenados)
    for bloque, inicio in enumerate(range(0, len(ordenados), 8)):
        asignado = PATRON_SPLITS[bloque % len(PATRON_SPLITS)]
        for i in range(inicio, min(inicio + 8, len(ordenados))):
            splits[i] = asignado
    # Lista enlazada de activos: cada descarte solo puede crear una nueva
    # adyacencia en su vecino, así que el barrido es O(n) sin rescanear todo.
    siguiente = list(range(1, len(ordenados))) + [-1]
    anterior = [-1] + list(range(len(ordenados) - 1))
    keep = [True] * len(ordenados)
    a = 0
    while a != -1:
        b = siguiente[a]
        if b == -1:
            break
        if splits[a] != splits[b] and abs(int(ordenados[a]["frame"]) - int(ordenados[b]["frame"])) <= 1:
            # Se descarta siempre el miembro no-train del par; si ambos son
            # no-train entre sí, se descarta el segundo.
            descartar = b if splits[b] != "train" else a
            keep[descartar] = False
            p, q = anterior[descartar], siguiente[descartar]
            if p != -1:
                siguiente[p] = q
            if q != -1:
                anterior[q] = p
            a = p if p != -1 else q
        else:
            a = b
    resultado = []
    conteo = {"train": 0, "val": 0, "test": 0}
    for i, registro in enumerate(ordenados):
        if not keep[i]:
            continue
        copia = dict(registro)
        copia["frame"] = int(registro["frame"])
        copia["text"] = str(registro["text"])
        copia["split"] = splits[i]
        resultado.append(copia)
        conteo[splits[i]] += 1
    return resultado, conteo


def _dependencias_extraccion():
    try:
        import numpy as np
        import scipy  # noqa: F401
        from scipy.ndimage import gaussian_filter1d, shift
        from scipy.optimize import minimize
        from scipy.signal import fftconvolve
        from scipy.special import erf
    except Exception as exc:
        raise ErrorCuracion(
            "Faltan dependencias de extracción (numpy y scipy). "
            "Instálalas en el entorno de investigación antes de curar el video."
        ) from exc
    return np, gaussian_filter1d, shift, minimize, fftconvolve, erf


def _ffmpeg():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        pass
    exe = shutil.which("ffmpeg")
    if not exe:
        raise ErrorCuracion(
            "No se encontró ffmpeg. Instala imageio-ffmpeg o agrega ffmpeg al PATH."
        )
    return exe


def decodificar_cuadros_video(
    ruta_video: str | Path,
    *,
    fps: int = FPS_MUESTREO,
    recorte: dict | None = None,
) -> tuple[object, int]:
    """Decodifica el video a cuadros grises 640x480 al ritmo de muestreo."""
    np, *_ = _dependencias_extraccion()
    ruta = Path(ruta_video)
    if not ruta.is_file():
        raise ErrorCuracion(f"No existe el video local: {ruta}")
    exe = _ffmpeg()
    try:
        sonda = subprocess.run(
            [exe, "-hide_banner", "-i", str(ruta)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            timeout=30,
        )
    except (subprocess.SubprocessError, OSError) as exc:
        raise ErrorCuracion(f"No se pudo analizar el video con ffmpeg: {exc}") from exc
    coincidencia = None
    for linea in sonda.stderr.splitlines():
        if b"Stream #0:" in linea and b"Video:" in linea:
            coincidencia = re.search(rb"Video:.*?(\d{2,5})x(\d{2,5})", linea)
            if coincidencia:
                break
    if not coincidencia:
        raise ErrorCuracion("No se pudieron leer las dimensiones del video.")
    ancho, alto = int(coincidencia.group(1)), int(coincidencia.group(2))
    if (ancho, alto) != (ESPACIO_PERFIL, ALTO_CUADRO):
        raise ErrorCuracion(
            f"El video mide {ancho}x{alto}; el dataset espera "
            f"{ESPACIO_PERFIL}x{ALTO_CUADRO}."
        )
    cmd = [
        exe, "-v", "error", "-i", str(ruta),
        "-vf", f"fps={int(fps)}", "-f", "rawvideo", "-pix_fmt", "gray", "-",
    ]
    error_ffmpeg = ""
    with tempfile.TemporaryFile() as error_ffmpeg_archivo:
        try:
            proceso = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=error_ffmpeg_archivo)
        except (subprocess.SubprocessError, OSError) as exc:
            raise ErrorCuracion(f"No se pudo iniciar ffmpeg para decodificar el video: {exc}") from exc
        nbytes = ESPACIO_PERFIL * ALTO_CUADRO
        cuadros = []
        try:
            while True:
                buf = proceso.stdout.read(nbytes)
                if not buf:
                    break
                if len(buf) != nbytes:
                    raise ErrorCuracion("El video terminó con un cuadro incompleto.")
                cuadros.append(np.frombuffer(buf, np.uint8).reshape(ALTO_CUADRO, ESPACIO_PERFIL).copy())
        finally:
            if proceso.stdout:
                proceso.stdout.close()
            try:
                if proceso.poll() is None:
                    proceso.kill()
                proceso.wait(timeout=10)
            except (OSError, subprocess.TimeoutExpired):
                try:
                    proceso.kill()
                except OSError:
                    pass
                try:
                    proceso.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    pass
            error_ffmpeg_archivo.seek(0)
            error_ffmpeg = error_ffmpeg_archivo.read().decode("utf-8", "replace").strip()
    if proceso.returncode not in (0, None) or not cuadros:
        raise ErrorCuracion(
            "No se pudieron decodificar cuadros del video"
            + (f": {error_ffmpeg[:180]}" if error_ffmpeg else ".")
        )
    inicio = 0
    fin = len(cuadros)
    if recorte:
        try:
            inicio = max(0, int(round(float(recorte.get("inicio_ms", 0)) * fps / 1000.0)))
            fin_ms = recorte.get("fin_ms")
            if fin_ms is not None:
                fin = min(len(cuadros), int(round(float(fin_ms) * fps / 1000.0)))
        except (TypeError, ValueError) as exc:
            raise ErrorCuracion("El recorte del sidecar contiene valores no numéricos.") from exc
    if fin <= inicio:
        raise ErrorCuracion("El recorte declarado no contiene cuadros.")
    return np.stack(cuadros[inicio:fin]), inicio


def extraer_perfiles_de_cuadros(
    cuadros,
    texto: str,
    *,
    frame_inicial: int = 0,
    progreso=None,
) -> list[dict]:
    """Extrae perfiles reales de los cuadros y ajusta geometría Code128B.

    Devuelve todos los candidatos válidos antes del filtro de calidad final;
    usa :func:`filtrar_perfiles` y :func:`asignar_splits` antes de guardar.
    """
    np, gaussian_filter1d, shift, minimize, fftconvolve, erf = _dependencias_extraccion()
    ruta_src = Path(__file__).resolve().parent
    if str(ruta_src) not in sys.path:
        sys.path.insert(0, str(ruta_src))
    from dataset import bits_code128b

    bits = np.asarray(bits_code128b(texto), dtype=float)

    def corr(a, b):
        a = a - a.mean()
        b = b - b.mean()
        denom = np.linalg.norm(a) * np.linalg.norm(b) + 1e-9
        valor = float(np.dot(a, b) / denom)
        return valor if math.isfinite(valor) else -1.0

    def correlacion_segura(a, b):
        a = np.asarray(a, dtype=float)
        b = np.asarray(b, dtype=float)
        if a.size != b.size or a.size < 2:
            return -1.0
        if float(np.std(a)) <= 1e-12 or float(np.std(b)) <= 1e-12:
            return -1.0
        valor = float(np.corrcoef(a, b)[0, 1])
        return valor if math.isfinite(valor) else -1.0

    def plantilla(x0, w, sigma=3.0, largo=ESPACIO_PERFIL, s=2):
        n = len(bits)
        if x0 >= largo or x0 + n * w <= -2:
            return np.zeros(largo, dtype=np.float32)
        xs = (np.arange(largo * s, dtype=np.float32) + 0.5) / s
        bordes = x0 + np.arange(n + 1, dtype=np.float32) * w
        idx = np.searchsorted(bordes, xs, side="right") - 1
        val = np.where((idx >= 0) & (idx < n), bits[np.clip(idx, 0, n - 1)], 0).astype(np.float32)
        arr = val.reshape(largo, s).mean(axis=1)
        if sigma and sigma > 0.1:
            arr = gaussian_filter1d(arr, sigma)
        return arr

    def ajustar_robusto(
        prof,
        ancho_min=BUSQUEDA_ANCHO_MIN,
        ancho_max=BUSQUEDA_ANCHO_MAX,
        sigma_grueso=BUSQUEDA_SIGMA,
    ):
        ancho_perfil = len(prof)
        hp = prof - gaussian_filter1d(prof, 30)
        hp = hp - hp.mean()
        hp = hp / (hp.std() + 1e-9)
        mejor = (-2, None)
        for w in np.linspace(ancho_min, ancho_max, 51):
            n = len(bits)
            # ``n`` cuenta módulos, no caracteres: ``n * w`` es el ancho total
            # del código en píxeles y se descarta si no cabe en el perfil.
            if n * w > ancho_perfil:
                continue
            t = plantilla(0, w, sigma_grueso, ancho_perfil)
            tc = t - t.mean()
            den = np.linalg.norm(tc) + 1e-9
            if den < 1e-6:
                continue
            c = fftconvolve(hp, tc[::-1], mode="full") / (np.linalg.norm(hp) * den + 1e-9)
            lag = int(np.argmax(c)) - (ancho_perfil - 1)
            if lag < -5 or lag > ancho_perfil - 10:
                continue
            corr_ = float(c.max())
            if corr_ > mejor[0]:
                mejor = (corr_, (float(lag), float(w), sigma_grueso))
        if mejor[1] is None:
            return None
        x0c, wc, sc = mejor[1]
        xs = np.arange(ancho_perfil) + 0.5
        tlin = (xs - xs.mean()) / xs.std()
        ones = np.ones(ancho_perfil)

        def objetivo(p):
            x0, w, sig = p
            if (
                x0 < AJUSTE_X0_MIN
                or w < AJUSTE_ANCHO_MIN
                or w > AJUSTE_ANCHO_MAX
                or sig < AJUSTE_SIGMA_MIN
                or sig > AJUSTE_SIGMA_MAX
            ):
                return 1e8
            if x0 + len(bits) * w > ancho_perfil + AJUSTE_MARGEN_DERECHO:
                return 1e8
            t = plantilla(x0, w, sig, ancho_perfil)
            matriz = np.vstack([t, tlin, tlin ** 2, tlin ** 3, tlin ** 4, ones, t * tlin]).T
            coef = np.linalg.lstsq(matriz, prof, rcond=None)[0]
            err = matriz @ coef - prof
            return float(np.mean(err * err))

        r = minimize(
            objetivo,
            [x0c, wc, max(1.0, sc)],
            method="Nelder-Mead",
            options={"maxiter": BUSQUEDA_MAXITER, "xatol": BUSQUEDA_XATOL},
        )
        x0, w, sig = r.x
        t = plantilla(x0, w, sig, ancho_perfil)
        thp = t - gaussian_filter1d(t, 30)
        corr_hp = corr(prof - gaussian_filter1d(prof, 30), thp)
        matriz = np.vstack([t, tlin, tlin ** 2, tlin ** 3, tlin ** 4, ones, t * tlin]).T
        coef = np.linalg.lstsq(matriz, prof, rcond=None)[0]
        pred = matriz @ coef
        corr_ls = corr(pred, prof)
        return {"g": np.array([x0, w, sig], float), "corr_hp": corr_hp, "corr_ls": corr_ls}

    def candidatos_yc(a):
        p = np.zeros(a.shape[0])
        for y in range(Y_BANDA_INICIO, min(Y_BANDA_FIN, a.shape[0])):
            row = a[y]
            su = gaussian_filter1d(row, 1.2)
            base = gaussian_filter1d(row, 20)
            osc = su < base * 0.98
            p[y] = np.sum(osc[1:] != osc[:-1])
        suavizado = np.ones(ANCHO_SUAVIZADO_YC) / ANCHO_SUAVIZADO_YC
        sm = np.convolve(p, suavizado, "same")
        cands = []
        for y in range(Y_PICO_INICIO, min(Y_PICO_FIN, a.shape[0])):
            if sm[y] >= sm[y - 1] and sm[y] >= sm[y + 1]:
                cands.append((sm[y], y))
        cands.sort(reverse=True)
        out = []
        for _, y in cands:
            if all(abs(y - e) > SEPARACION_CANDIDATOS for e in out):
                out.append(y)
            if len(out) >= 4:
                break
        return out

    def delta_c(c, idx):
        if 0 < idx < len(c) - 1:
            l, cc, r = c[idx - 1], c[idx], c[idx + 1]
            den = l - 2 * cc + r
            return 0.5 * (l - r) / den if abs(den) > 1e-9 else 0.0
        return 0.0

    def perfil_en(a, yc, radio=RADIO_ALINEACION):
        ref = 255 - a[yc]
        ref = ref - gaussian_filter1d(ref, 30)
        ref = ref - ref.mean()
        filas = []
        for y in range(max(0, yc - radio), min(ALTO_CUADRO, yc + radio + 1)):
            p = 255 - a[y]
            hp = p - gaussian_filter1d(p, 30)
            hp = hp - hp.mean()
            c = fftconvolve(hp, ref[::-1], mode="same")
            idx = int(np.argmax(c))
            corr_ = float(c.max() / (np.linalg.norm(hp) * np.linalg.norm(ref) + 1e-9))
            if corr_ > 0.8:
                filas.append((idx - len(ref) // 2 + delta_c(c, idx), p))
        if len(filas) < MIN_FILAS_ALINEADAS:
            return None
        acc = np.zeros(ESPACIO_PERFIL)
        for desplazamiento, p in filas:
            acc += shift(p, -desplazamiento, order=1, mode="nearest")
        return acc / len(filas), len(filas)

    def clean_target(x0, w):
        xs = np.arange(ESPACIO_PERFIL) + 0.5
        s = np.zeros(ESPACIO_PERFIL, np.float32)
        for j in range(len(bits)):
            if bits[j] > 0.5:
                l = x0 + j * w
                r = l + w
                s += 0.5 * (erf((r - xs) / (np.sqrt(2) * 0.45)) - erf((l - xs) / (np.sqrt(2) * 0.45)))
        return np.clip(s, 0, 1).astype(np.float32)

    registros = []
    for idx, a0 in enumerate(cuadros):
        a = np.asarray(a0, dtype=float)
        if a.shape != (ALTO_CUADRO, ESPACIO_PERFIL):
            raise ErrorCuracion(
                f"Cuadro con forma {a.shape}; se esperaba {(ALTO_CUADRO, ESPACIO_PERFIL)}."
            )
        mejor = None
        for yc in candidatos_yc(a)[:3]:
            datos = perfil_en(a, yc)
            if not datos:
                continue
            prof, nr = datos
            fit = ajustar_robusto(prof)
            if not fit:
                continue
            g = fit["g"]
            x0, w, sig = g
            if not (
                AJUSTE_X0_MIN <= x0
                and SELECCION_ANCHO_MIN <= w <= SELECCION_ANCHO_MAX
                and SELECCION_SIGMA_MIN <= sig <= SELECCION_SIGMA_MAX
                and x0 + len(bits) * w <= SELECCION_BORDE_MAX
            ):
                continue
            clean = clean_target(x0, w)
            lo, hi = np.percentile(prof, [2, 98])
            xn = np.clip((prof - lo) / (hi - lo + 1e-6), 0, 1.3).astype(np.float32)
            ia = max(0, int(x0) - 3)
            ib = min(ESPACIO_PERFIL, int(x0 + len(bits) * w) + 3)
            cbbox = correlacion_segura(xn[ia:ib], clean[ia:ib]) if ib - ia > 20 else -1.0
            cfull = correlacion_segura(xn, clean)
            corrxy = max(cbbox, cfull)
            score = fit["corr_hp"] * 0.6 + max(0.0, fit["corr_ls"] - 0.75) * 0.2 + max(0.0, corrxy) * 0.2
            if not all(math.isfinite(v) for v in (fit["corr_hp"], fit["corr_ls"], corrxy, score)):
                continue
            if mejor is None or score > mejor[0]:
                mejor = (
                    score, g, fit["corr_hp"], fit["corr_ls"], corrxy,
                    np.asarray(prof, np.float32), xn, clean, nr, yc,
                )
        if mejor is None:
            continue
        score, g, chp, cls, cxy, prof, xn, clean, nr, yc = mejor
        if chp < MIN_CORR_HP or cxy < MIN_CORR_XY:
            continue
        registros.append({
            "frame": int(frame_inicial) + idx,
            "text": texto,
            "x_raw": prof.astype(np.float32),
            "x_norm": xn.astype(np.float32),
            "y": clean.astype(np.float32),
            "g": np.asarray(g, np.float32),
            "quality": np.array([chp, cls, cxy, score], np.float32),
            "yc": int(yc),
            "nr": int(nr),
        })
        if progreso:
            progreso(int(frame_inicial) + idx, len(registros))
    return registros


def extraer_perfiles_de_video(
    ruta_video: str | Path,
    texto: str,
    *,
    recorte: dict | None = None,
    progreso=None,
) -> tuple[list[dict], object, int]:
    """Devuelve ``(perfiles_brutos, cuadros, frame_inicial)`` del video."""
    cuadros, frame_inicial = decodificar_cuadros_video(ruta_video, recorte=recorte)
    registros = extraer_perfiles_de_cuadros(
        cuadros, texto, frame_inicial=frame_inicial, progreso=progreso
    )
    return registros, cuadros, frame_inicial


def sha256_bytes(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def _ruta_relativa_segura(ruta: str) -> str:
    texto = str(ruta or "").strip()
    if not texto or Path(texto).is_absolute() or ".." in Path(texto).parts:
        raise ErrorCuracion("La ruta debe ser relativa a la raíz de material crudo y sin '..'.")
    return Path(texto).as_posix()


def _agregar_entrada_raw(raw: dict, *, ruta: str, size: int, sha256: str, tipo: str, groundtruth=None):
    """Registra una entrada con ruta relativa a la raíz de material crudo."""
    ruta = _ruta_relativa_segura(ruta)
    if tipo not in ("video", "sidecar"):
        raise ErrorCuracion(f"Tipo de material crudo no soportado: {tipo!r}.")
    entradas = raw.setdefault("files", [])
    existente = next((e for e in entradas if e.get("path") == ruta), None)
    if existente is not None:
        if existente.get("sha256") != sha256 or existente.get("size") != int(size):
            raise ErrorCuracion(f"El material local {ruta!r} no coincide con raw-material.json.")
        if groundtruth:
            lista = list(groundtruth)
            if existente.get("groundtruth") not in (None, lista):
                raise ErrorCuracion(f"El groundtruth de {ruta!r} no coincide con raw-material.json.")
            existente["groundtruth"] = lista
        return
    entrada = {
        "path": ruta,
        "size": int(size),
        "sha256": str(sha256),
        "type": tipo,
    }
    if groundtruth:
        entrada["groundtruth"] = list(groundtruth)
    entradas.append(entrada)


def construir_actualizacion_dataset(
    dataset_dir: str | Path,
    *,
    captura: dict,
    perfiles: list[dict],
    cuadros,
    frame_inicial: int,
    version: str,
    fecha: str,
) -> dict:
    """Construye los bytes de los archivos modificados del dataset.

    No escribe en disco. ``captura`` debe incluir ``uuid``, ``label``,
    ``video_id``, ``video_sha256``, ``sidecar_sha256``, ``video_size``,
    ``sidecar_size``, ``duration_ms``, ``metadata`` y ``video_rel`` /
    ``sidecar_rel`` (rutas relativas a la raíz de material crudo).
    """
    try:
        import numpy as np
        from PIL import Image
    except Exception as exc:
        raise ErrorCuracion(
            "Faltan numpy o Pillow para actualizar el dataset versionado."
        ) from exc
    if not perfiles:
        raise ErrorCuracion("No hay perfiles reales que incorporar al dataset.")
    ds = Path(dataset_dir)
    npz_path = ds / "real" / "perfiles.npz"
    manifest_path = ds / "manifest.json"
    raw_path = ds / "raw-material.json"
    if not npz_path.is_file() or not manifest_path.is_file() or not raw_path.is_file():
        raise ErrorCuracion("La carpeta del dataset no contiene perfiles.npz, manifest.json y raw-material.json.")
    manifiesto = json.loads(manifest_path.read_text(encoding="utf-8"))
    raw = json.loads(raw_path.read_text(encoding="utf-8"))
    uuid = str(captura["uuid"])
    label = str(captura["label"])
    video_id = str(captura["video_id"])
    for video in manifiesto.get("videos", []):
        if video.get("capture_uuid") == uuid or video.get("id") == video_id:
            raise CapturaYaCurada(f"La captura {uuid} ya está en el dataset versionado.")
    with np.load(npz_path, allow_pickle=False) as old_npz:
        old = {campo: old_npz[campo] for campo in CAMPOS_PERFILES if campo in old_npz.files}
    faltan = [campo for campo in CAMPOS_PERFILES if campo not in old]
    if faltan:
        raise ErrorCuracion(f"Al dataset le faltan campos: {', '.join(faltan)}.")
    if len(old["text"]) != manifiesto.get("real", {}).get("count"):
        raise ErrorCuracion("El conteo de perfiles.npz no coincide con manifest.json.")
    if video_id in {str(v) for v in old["video_id"].tolist()}:
        raise CapturaYaCurada(f"El video {video_id} ya tiene perfiles en el dataset.")

    ordenados = sorted(perfiles, key=lambda r: int(r["frame"]))
    for registro in ordenados:
        if str(registro.get("text", "")) != label:
            raise ErrorCuracion("Un perfil no corresponde a la etiqueta de la captura.")
        if str(registro.get("split", "")) not in ("train", "val", "test"):
            raise ErrorCuracion("Split inválido en los perfiles nuevos.")
        if getattr(registro["x_raw"], "shape", ()) != (ESPACIO_PERFIL,):
            raise ErrorCuracion("x_raw debe tener 640 muestras.")
        if getattr(registro["x_norm"], "shape", ()) != (ESPACIO_PERFIL,):
            raise ErrorCuracion("x_norm debe tener 640 muestras.")
        if getattr(registro["y"], "shape", ()) != (ESPACIO_PERFIL,):
            raise ErrorCuracion("y debe tener 640 muestras.")

    nuevos = {
        "x_raw": np.stack([np.asarray(r["x_raw"], np.float32) for r in ordenados]),
        "x_norm": np.stack([np.asarray(r["x_norm"], np.float32) for r in ordenados]),
        "y": np.stack([np.asarray(r["y"], np.float32) for r in ordenados]),
        "text": np.asarray([label] * len(ordenados), dtype=str),
        "video_id": np.asarray([video_id] * len(ordenados), dtype=str),
        "frame": np.asarray([int(r["frame"]) for r in ordenados], np.int64),
        "split": np.asarray([str(r["split"]) for r in ordenados], dtype="<U5"),
        "g": np.stack([np.asarray(r["g"], np.float32) for r in ordenados]),
        "quality": np.stack([np.asarray(r["quality"], np.float32) for r in ordenados]),
        "yc": np.asarray([int(r["yc"]) for r in ordenados], np.int64),
        "nr": np.asarray([int(r["nr"]) for r in ordenados], np.int64),
    }
    campos = {}
    for campo in CAMPOS_PERFILES:
        if old[campo].dtype.kind in ("U", "S"):
            campos[campo] = np.concatenate([old[campo].astype(str), nuevos[campo].astype(str)])
        else:
            campos[campo] = np.concatenate([old[campo], nuevos[campo]])
    claves_nuevas = {(video_id, int(r["frame"]), label) for r in ordenados}
    if len(claves_nuevas) != len(ordenados):
        raise ErrorCuracion("Los perfiles nuevos duplican una clave (video_id, frame, text).")
    if not np.isfinite(campos["g"]).all() or not np.isfinite(campos["quality"]).all():
        raise ErrorCuracion("Geometría o calidad con NaN/Inf.")
    if float(campos["x_raw"].min()) < -0.01 or float(campos["x_raw"].max()) > MAX_X_RAW:
        raise ErrorCuracion("x_raw fuera del rango esperado.")
    if float(campos["x_norm"].min()) < -0.01 or float(campos["x_norm"].max()) > MAX_X_NORM + 0.001:
        raise ErrorCuracion("x_norm fuera de [0, 1.3].")
    if float(campos["y"].min()) < -0.001 or float(campos["y"].max()) > 1.001:
        raise ErrorCuracion("y fuera de [0, 1].")
    splits = {s: int((campos["split"] == s).sum()) for s in ("train", "val", "test")}
    by_label = {
        str(t): int((campos["text"] == t).sum())
        for t in sorted(set(campos["text"].tolist()))
    }

    # Muestras de cámara: tres cuadros crudos de perfiles curados.
    n = len(ordenados)
    idx_muestras = [0] if n == 1 else ([0, n - 1] if n == 2 else [0, n // 2, n - 1])
    archivos = {}
    muestras_nuevas = []
    for i in idx_muestras:
        registro = ordenados[i]
        frame = int(registro["frame"])
        idx_cuadro = frame - int(frame_inicial)
        if idx_cuadro < 0 or idx_cuadro >= len(cuadros):
            raise ErrorCuracion("El cuadro de muestra no está dentro del video decodificado.")
        imagen = Image.fromarray(np.asarray(cuadros[idx_cuadro], dtype=np.uint8))
        buf = io.BytesIO()
        imagen.save(buf, format="PNG")
        datos_png = buf.getvalue()
        cancelo = sha256_bytes(datos_png)
        rel = f"real/muestras/dev-{uuid[:8]}-cuadro-{frame:03d}-{label}.png"
        if rel in manifiesto.get("files", {}):
            if manifiesto["files"][rel] == cancelo:
                continue
            rel = f"real/muestras/dev-{uuid[:8]}-{version}-cuadro-{frame:03d}-{label}.png"
            if rel in manifiesto.get("files", {}):
                if manifiesto["files"][rel] == cancelo:
                    continue
                raise ErrorCuracion(f"La muestra {rel} ya existe con otro contenido.")
        archivos[rel] = datos_png
        muestras_nuevas.append(rel)

    # Serializar NPZ en memoria.
    buf_npz = io.BytesIO()
    np.savez_compressed(buf_npz, **campos)
    archivos["real/perfiles.npz"] = buf_npz.getvalue()

    video_rel = _ruta_relativa_segura(str(captura["video_rel"]))
    sidecar_rel = _ruta_relativa_segura(str(captura["sidecar_rel"]))
    _agregar_entrada_raw(
        raw, ruta=video_rel, size=captura["video_size"],
        sha256=str(captura["video_sha256"]), tipo="video", groundtruth=[label],
    )
    _agregar_entrada_raw(
        raw, ruta=sidecar_rel, size=captura["sidecar_size"],
        sha256=str(captura["sidecar_sha256"]), tipo="sidecar",
    )
    raw["updated"] = fecha
    archivos["raw-material.json"] = (json.dumps(raw, ensure_ascii=False, indent=2) + "\n").encode("utf-8")

    manifiesto["version"] = version
    manifiesto["updated"] = fecha
    labels = manifiesto.setdefault("labels", [])
    label_es_nueva = label not in labels
    if label_es_nueva:
        labels.append(label)
    metadatos = captura.get("metadata") or {}
    camara = metadatos.get("camara") if isinstance(metadatos.get("camara"), dict) else {}
    fps_camara = camara.get("fps")
    try:
        fps_camara = int(round(float(fps_camara))) if fps_camara not in (None, "") else FPS_MUESTREO
    except (TypeError, ValueError):
        fps_camara = FPS_MUESTREO
    inicio_segmento = int(frame_inicial)
    fin_segmento = int(frame_inicial + len(cuadros))
    manifiesto.setdefault("videos", []).append({
        "id": video_id,
        "role": "developer",
        "source_path": f"ignored/test_material/{video_rel}",
        "sidecar_path": f"ignored/test_material/{sidecar_rel}",
        "capture_uuid": uuid,
        "duration_s": round(float(captura["duration_ms"]) / 1000.0, 3),
        "resolution": [ESPACIO_PERFIL, ALTO_CUADRO],
        "fps": fps_camara,
        "sample_fps": FPS_MUESTREO,
        "camera_crop": {"x": 0, "y": 0, "width": ESPACIO_PERFIL, "height": ALTO_CUADRO},
        "labels": [label],
        "segments": [{"label": label, "frames": [inicio_segmento, fin_segmento]}],
        "source_sha256": str(captura["video_sha256"]),
        "sidecar_sha256": str(captura["sidecar_sha256"]),
    })
    real = manifiesto.setdefault("real", {})
    real["sha256"] = sha256_bytes(archivos["real/perfiles.npz"])
    real["count"] = len(campos["text"])
    real["splits"] = splits
    real["by_label"] = by_label
    sample_frames = list(real.get("sample_frames", []))
    for muestra in muestras_nuevas:
        if muestra not in sample_frames:
            sample_frames.append(muestra)
    real["sample_frames"] = sample_frames
    frase_split = (
        f"captura developer {video_id}: bloques de 8 perfiles con patrón alterno "
        "70/15/15 y guarda de vecinos"
    )
    if frase_split not in real.get("split_policy", ""):
        real["split_policy"] = (real.get("split_policy", "") + " ; " + frase_split).strip(" ;")
    frase_calidad = (
        f"captura developer {video_id}: width >= {MIN_ANCHO_ETIQUETA:.0f} px, "
        f"filas >= {MIN_FILAS_ALINEADAS}, corr_hp >= {MIN_CORR_HP:.2f}, "
        f"corr_xy >= {MIN_CORR_XY:.2f}, w >= {MIN_ANCHO_MODULO}"
    )
    if frase_calidad not in real.get("quality_filter", ""):
        real["quality_filter"] = (real.get("quality_filter", "") + " ; " + frase_calidad).strip(" ;")

    archivos["manifest.json"] = (json.dumps(manifiesto, ensure_ascii=False, indent=2) + "\n").encode("utf-8")

    # Recalcular hashes una sola vez para cada archivo versionado.
    files = manifiesto.setdefault("files", {})
    for rel, datos in archivos.items():
        if rel != "manifest.json":
            files[rel] = sha256_bytes(datos)
    for rel in list(files):
        if rel in archivos:
            continue
        ruta = ds / rel
        if not ruta.is_file():
            raise ErrorCuracion(
                f"Falta el archivo versionado {rel!r} antes de reconstruir el manifiesto."
            )
        files[rel] = sha256_bytes(ruta.read_bytes())
    manifiesto.setdefault("raw_material", {})["sha256"] = sha256_bytes(archivos["raw-material.json"])
    archivos["manifest.json"] = (json.dumps(manifiesto, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    return {
        "archivos": archivos,
        "resumen": {
            "version": version,
            "capture_uuid": uuid,
            "label": label,
            "video_id": video_id,
            "perfiles_nuevos": len(ordenados),
            "total_perfiles": len(campos["text"]),
            "splits_nuevos": splits,
            "muestras": muestras_nuevas,
            "label_nueva": label_es_nueva,
        },
    }


def _escribir_bytes_atomico(ruta: Path, datos: bytes) -> None:
    temporal = ruta.with_name(f".{ruta.name}.tmp")
    try:
        temporal.write_bytes(datos)
        os.replace(temporal, ruta)
    finally:
        if temporal.exists():
            try:
                temporal.unlink()
            except OSError:
                pass


def aplicar_archivos(dataset_dir: str | Path, archivos: dict[str, bytes], *, al_confirmar=None) -> None:
    """Escribe el dataset con reemplazo atómico y rollback ante cualquier fallo."""
    ds = Path(dataset_dir)
    respaldos: dict[str, bytes | None] = {}
    try:
        # Las sustituciones de archivos existentes van primero, luego los nuevos
        # y al final manifest.json; el respaldo se toma antes de cada escritura.
        def orden_archivo(rel: str):
            if rel == "manifest.json":
                return (2, rel)
            return (0 if (ds / rel).is_file() else 1, rel)
        claves = sorted(archivos, key=orden_archivo)
        for rel in claves:
            datos = archivos[rel]
            ruta = ds / rel
            if rel not in respaldos:
                respaldos[rel] = ruta.read_bytes() if ruta.is_file() else None
            ruta.parent.mkdir(parents=True, exist_ok=True)
            _escribir_bytes_atomico(ruta, datos)
        if al_confirmar:
            al_confirmar()
    except BaseException:
        errores_rollback = 0
        for rel, previo in respaldos.items():
            ruta = ds / rel
            try:
                if previo is None:
                    if ruta.exists():
                        ruta.unlink()
                else:
                    _escribir_bytes_atomico(ruta, previo)
            except OSError as exc:
                errores_rollback += 1
                print(f"No se pudo restaurar {rel}: {exc}", file=sys.stderr)
        if errores_rollback:
            print(
                f"El rollback del dataset quedó incompleto ({errores_rollback} archivo(s)).",
                file=sys.stderr,
            )
        else:
            print("Se revirtieron los archivos del dataset.", file=sys.stderr)
        raise
