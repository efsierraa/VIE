"""Entrena y evalúa el lector directo CTC 1D de perfiles Code128.

El modelo recibe un perfil de 640 muestras y produce logits CTC sobre 108
símbolos (107 símbolos Code128 + blank). Esta es la rama de decodificación
directa: no restaura el perfil para binarizarlo después. Los pesos exportados
del navegador (`modelo_lector_ctc_{b,d}.json/.bin`) pueden cargarse como punto
de partida y el checkpoint resultante se exporta con el mismo formato.

Uso mínimo (evaluación de los modelos actuales sobre el dataset vigente):

    .venv/Scripts/python scripts/restauracion/entrenar_lector_ctc.py --solo-evaluar

Entrenamiento del D3 desde D2 sobre `2026-12-30.18`:

    .venv/Scripts/python scripts/restauracion/entrenar_lector_ctc.py \
        --entrenar --modelo-inicial ignored/.../d2.pt --epocas 12
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

AQUI = Path(__file__).resolve().parent
ROOT = AQUI.parents[1]
sys.path.insert(0, str(AQUI))

import dataset as dataset_sintetico  # noqa: E402
from modelo import (  # noqa: E402
    BLANK,
    CLASES,
    LARGO_PERFIL,
    LectorCTC1D,
    MAX_DATOS,
    PASOS_CTC,
    UMBRAL_CONFIANZA,
)

INICIO_B = 104
PARADA = 106
ALFABETO_APP = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-"
PATRON_APP = set(ALFABETO_APP)
# El beam del lector solo acepta PATRON_APP; no se generan etiquetas con
# caracteres que el decodificador desplegado no pueda devolver.
ALFABETO_ARBITRARIO = ALFABETO_APP  # el beam desplegado solo acepta este alfabeto
ALFABETO_SUBPIXEL = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-"
W_ARBITRARIO = (0.7, 3.0)
W_SUBPIXEL = (0.7, 1.6)
W_BASE = (1.15, 3.0)
LONG_ARBITRARIO = (6, 24)
LONG_SUBPIXEL = (6, 20)
# Cualquier parámetro nuevo de generar_sinteticos debe añadirse a esta firma.
FIRMA_GENERADOR = "lector-ctc-v3:" + hashlib.sha256(
    "|".join(str(x) for x in (
        ALFABETO_APP, ALFABETO_ARBITRARIO, ALFABETO_SUBPIXEL,
        W_ARBITRARIO, W_SUBPIXEL, W_BASE, LONG_ARBITRARIO, LONG_SUBPIXEL,
        LARGO_PERFIL,
    )).encode("utf-8")
).hexdigest()[:16]
HELD_OUT_VIDEOS = {
    "2026-12-26 07-28-18.mp4",
    "2026-12-26 07-28-49.mp4",
    "2026-12-26 07-29-19.mp4",
    "captura-3ffbdc91-bac5-4e41-946c-1c34a34c9ab9.webm",
    "captura-bd2c9e06-5225-4ab0-bcb7-488cf7763b81.webm",
    "captura-0a4375db-4c16-401e-bb58-b2b73fdd94f4.webm",
}


def checksum_code128b(datos) -> int:
    """Checksum Code128B con inicio de peso 0 y datos con pesos 1..n."""
    acc = INICIO_B % 103
    for i, valor in enumerate(datos, start=1):
        acc = (acc + i * valor) % 103
    return acc


def simbolos_code128b(texto: str) -> np.ndarray:
    if not texto:
        raise ValueError("La etiqueta no puede estar vacía")
    datos = [ord(c) - 32 for c in texto]
    if any(v < 0 or v > 94 for v in datos):
        raise ValueError(f"Texto fuera de Code128B: {texto!r}")
    valores = [INICIO_B] + datos
    checksum = checksum_code128b(datos)
    return np.asarray(valores + [checksum, PARADA], dtype=np.int64)


def cargar_pesos_exportados(meta_path: Path, bin_path: Path) -> tuple[LectorCTC1D, dict]:
    meta = json.loads(Path(meta_path).read_text(encoding="utf-8"))
    if meta.get("arch") != "LectorCTC1D":
        raise ValueError(f"Modelo no CTC: {meta.get('arch')!r}")
    if (
        meta.get("classes") != CLASES
        or meta.get("T") != PASOS_CTC
        or meta.get("blank") != BLANK
    ):
        raise ValueError(f"Metadatos CTC incoherentes en {meta_path}")
    datos_bin = Path(bin_path).read_bytes()
    sha_esperado = meta.get("sha256")
    if not sha_esperado:
        raise ValueError(f"El manifiesto {meta_path} no declara sha256")
    if hashlib.sha256(datos_bin).hexdigest() != sha_esperado:
        raise ValueError(f"SHA-256 no coincide para {bin_path}")
    crudo = np.frombuffer(datos_bin, dtype="<f4")
    esperado = meta.get("total")
    if esperado != sum(int(np.prod(capa["shape"])) for capa in meta["layers"]):
        raise ValueError("meta.total no coincide con las formas")
    if crudo.size != esperado:
        raise ValueError(f"Pesos incompletos: {crudo.size} != {esperado}")
    modelo = LectorCTC1D(c=int(meta["c"]), aux=bool(meta.get("aux")))
    estado = {}
    pos = 0
    for capa in meta["layers"]:
        n = int(np.prod(capa["shape"]))
        arreglo = crudo[pos:pos + n].reshape(capa["shape"])
        pos += n
        estado[capa["name"]] = torch.from_numpy(arreglo.copy())
    esperado_estado = modelo.state_dict()
    faltan = set(esperado_estado) - set(estado)
    sobran = set(estado) - set(esperado_estado)
    if faltan or sobran:
        raise ValueError(f"Capas no coinciden; faltan={sorted(faltan)} sobran={sorted(sobran)}")
    for nombre, tensor in esperado_estado.items():
        if tuple(estado[nombre].shape) != tuple(tensor.shape):
            raise ValueError(
                f"Forma inesperada en {nombre}: esperada {tuple(tensor.shape)}, "
                f"recibida {tuple(estado[nombre].shape)}"
            )
    modelo.load_state_dict(estado)
    return modelo, meta


def exportar_modelo_web(modelo: LectorCTC1D, meta_path: Path, bin_path: Path) -> dict:
    # Los nombres posicionales aux_head.0/aux_head.2 coinciden con las formas
    # que espera leerPesos en app/static/js/lector_ctc.js.
    capas = []
    trozos = []
    total = 0
    for nombre, parametro in modelo.named_parameters():
        arreglo = parametro.detach().cpu().numpy().astype("<f4")
        capas.append({"name": nombre, "shape": list(arreglo.shape)})
        trozos.append(arreglo.tobytes())
        total += arreglo.size
    datos = b"".join(trozos)
    meta = {
        "arch": "LectorCTC1D",
        "c": int(modelo.c),
        "aux": bool(modelo.aux),
        "classes": int(modelo.clases),
        "blank": BLANK,
        "T": PASOS_CTC,
        "layers": capas,
        "total": total,
        "sha256": hashlib.sha256(datos).hexdigest(),
    }
    bin_path = Path(bin_path)
    meta_path = Path(meta_path)
    tmp_bin = bin_path.with_name(bin_path.name + ".tmp")
    tmp_meta = meta_path.with_name(meta_path.name + ".tmp")
    tmp_bin.write_bytes(datos)
    tmp_bin.replace(bin_path)
    tmp_meta.write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    tmp_meta.replace(meta_path)
    return meta


def cargar_checkpoint_pt(ruta: Path) -> LectorCTC1D:
    if not ruta.is_file():
        raise FileNotFoundError(f"No existe el checkpoint: {ruta}")
    try:
        try:
            datos = torch.load(ruta, map_location="cpu", weights_only=True)
        except TypeError:
            # Compatibilidad con versiones antiguas de PyTorch sin weights_only.
            datos = torch.load(ruta, map_location="cpu")
    except Exception as exc:  # noqa: BLE001 - se reporta el contexto de carga
        raise ValueError(f"No se pudo cargar el checkpoint {ruta}: {exc}") from exc
    if not isinstance(datos, dict) or "state_dict" not in datos:
        raise ValueError(f"El checkpoint {ruta} no contiene state_dict")
    if datos.get("arch") not in (None, "LectorCTC1D"):
        raise ValueError(f"Checkpoint no CTC: {datos.get('arch')!r}")
    estado = datos["state_dict"]
    if not isinstance(estado, dict):
        raise ValueError(f"state_dict inválido en {ruta}")
    c = int(datos.get("c", 48))
    if "stem.0.weight" in estado:
        c = int(estado["stem.0.weight"].shape[0])
    aux = bool(datos["aux"]) if "aux" in datos else any(
        nombre.startswith("aux_head.") for nombre in estado
    )
    modelo = LectorCTC1D(c=c, aux=aux)
    try:
        modelo.load_state_dict(estado)
    except Exception as exc:  # noqa: BLE001 - se reporta incompatibilidad
        raise ValueError(f"Checkpoint incompatible con LectorCTC1D: {ruta}: {exc}") from exc
    return modelo


def cargar_checkpoint_o_exportado(ruta: Path) -> LectorCTC1D:
    ruta = Path(ruta)
    if not ruta.is_file():
        raise FileNotFoundError(f"No existe el modelo: {ruta}")
    if ruta.suffix.lower() == ".pt":
        return cargar_checkpoint_pt(ruta).eval()
    if ruta.suffix.lower() == ".json":
        meta = ruta
        binario = ruta.with_suffix(".bin")
    elif ruta.suffix.lower() == ".bin":
        binario = ruta
        meta = ruta.with_suffix(".json")
    else:
        raise ValueError(f"Modelo debe ser .pt, .json o .bin: {ruta}")
    if not meta.is_file() or not binario.is_file():
        raise FileNotFoundError(f"Faltan manifiesto o pesos para el modelo {ruta}")
    modelo, _ = cargar_pesos_exportados(meta, binario)
    return modelo.eval()


def cargar_reales(dataset_dir: Path) -> dict:
    z = np.load(dataset_dir / "real" / "perfiles.npz", allow_pickle=False)
    if "split" not in z.files:
        raise ValueError(
            "El dataset real no contiene la columna 'split'; "
            "regenera el dataset versionado con el esquema esperado"
        )
    # x_norm ya viene normalizado con percentiles 2/98 y clip [0, 1.3] por
    # captura_developer.py; no se vuelve a normalizar para no alterar val/test.
    salida = {
        "x_raw": z["x_raw"].astype(np.float32),
        "x_norm": z["x_norm"].astype(np.float32),
        "y": z["y"].astype(np.float32),
        "text": z["text"].astype(str),
        "video_id": z["video_id"].astype(str),
        "split": z["split"].astype(str),
    }
    for texto in salida["text"]:
        if (
            not (6 <= len(texto) <= MAX_DATOS)
            or any(c not in PATRON_APP for c in texto)
        ):
            raise ValueError(f"Etiqueta real fuera del contrato del lector: {texto!r}")
    for split in ("train", "val", "test"):
        indice = salida["split"] == split
        salida[split] = {
            "x": salida["x_norm"][indice],
            "x_raw": salida["x_raw"][indice],
            "y": salida["y"][indice],
            "text": salida["text"][indice],
            "video_id": salida["video_id"][indice],
        }
    indice_held = np.isin(salida["video_id"], list(HELD_OUT_VIDEOS)) & np.isin(
        salida["split"], ["val", "test"]
    )
    salida["heldout"] = {
        "x": salida["x_norm"][indice_held],
        "x_raw": salida["x_raw"][indice_held],
        "y": salida["y"][indice_held],
        "text": salida["text"][indice_held],
        "video_id": salida["video_id"][indice_held],
    }
    return salida


def texto_aleatorio(rng: np.random.Generator, alfabeto: str, minimo=6, maximo=24) -> str:
    n = int(rng.integers(minimo, maximo + 1))
    letras = np.array(list(alfabeto))
    return "".join(rng.choice(letras, size=n).tolist())


def generar_sinteticos(
    n_arbitrarios=26000,
    n_subpixel=16000,
    n_base=10000,
    seed=20261230,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    total = n_arbitrarios + n_subpixel + n_base
    X = np.zeros((total, LARGO_PERFIL), dtype=np.float32)
    Y = np.zeros((total, LARGO_PERFIL), dtype=np.float32)
    textos = np.empty(total, dtype="<U32")
    i = 0
    t0 = time.time()
    for _ in range(n_arbitrarios):
        texto = texto_aleatorio(rng, ALFABETO_ARBITRARIO, *LONG_ARBITRARIO)
        for intento in range(3):
            try:
                x, y, texto = dataset_sintetico.genera_perfil(
                    rng, texto=texto, L=LARGO_PERFIL,
                    w_min=W_ARBITRARIO[0], w_max=W_ARBITRARIO[1]
                )
                break
            except ValueError:
                if intento == 2 or len(texto) <= 6:
                    raise
                # Se acorta en lugar de remuestrear para conservar la semilla y
                # converger rápido; el texto resultante sigue en [6, 24].
                texto = texto[:max(6, len(texto) - 4)]
        X[i], Y[i], textos[i] = x, y, texto
        i += 1
    # La distribución subpíxel conserva longitudes 6-20 de la receta original;
    # el cubo arbitrario cubre longitudes 6-24.
    for _ in range(n_subpixel):
        texto = texto_aleatorio(rng, ALFABETO_SUBPIXEL, *LONG_SUBPIXEL)
        x, y, _ = dataset_sintetico.genera_perfil(
            rng, texto=texto, L=LARGO_PERFIL, w_min=W_SUBPIXEL[0], w_max=W_SUBPIXEL[1]
        )
        X[i], Y[i], textos[i] = x, y, texto
        i += 1
    for _ in range(n_base):
        x, y, texto = dataset_sintetico.genera_perfil(
            rng, texto=None, L=LARGO_PERFIL, w_min=W_BASE[0], w_max=W_BASE[1]
        )
        X[i], Y[i], textos[i] = x, y, texto
        i += 1
    print(f"sintéticos: {total} en {time.time() - t0:.1f}s", flush=True)
    return X, Y, textos


def normalizar_perfil(x):
    """Misma normalización percentil 2/98 y clip que el lector JS.

    Si la señal es plana, el lector JS se abstiene; en entrenamiento se
    devuelven ceros para no dar al modelo una entrada con otra escala.
    """
    lo, hi = np.percentile(x, [2, 98])
    if hi - lo <= 1e-6:
        return np.zeros_like(x, dtype=np.float32)
    return np.clip((x - lo) / (hi - lo), 0, 1.3).astype(np.float32)


def aumentar_reales(xs, ys, copias, rng):
    """Desplaza y añade ruido a `x_raw`; normaliza después como el lector JS.

    Recibe perfiles crudos para que `normalizar_perfil` reproduzca el mismo
    pipeline percentiles 2/98 + clip que `normalizar()` del lector; `y`
    conserva la geometría desplazada para la pérdida auxiliar.
    """
    salida_x = np.empty((len(xs) * copias, LARGO_PERFIL), dtype=np.float32)
    salida_y = np.empty_like(salida_x)
    k = 0
    for _ in range(copias):
        for x0, y0 in zip(xs, ys):
            x = x0.copy()
            y = y0.copy()
            sh = int(rng.integers(-12, 13))
            if sh:
                if sh > 0:
                    x = np.pad(x, (sh, 0), mode="reflect")[:LARGO_PERFIL]
                    y = np.pad(y, (sh, 0), mode="reflect")[:LARGO_PERFIL]
                else:
                    x = np.pad(x, (0, abs(sh)), mode="reflect")[-LARGO_PERFIL:]
                    y = np.pad(y, (0, abs(sh)), mode="reflect")[-LARGO_PERFIL:]
            escala = max(1.0, float(np.percentile(x, 98) - np.percentile(x, 2)))
            ruido = rng.normal(
                0, rng.uniform(0, 0.03) * escala, LARGO_PERFIL
            ).astype(np.float32)
            salida_x[k] = normalizar_perfil(x + ruido)
            salida_y[k] = y
            k += 1
    return salida_x, salida_y


def _cache_coincide(z, argumentos) -> bool:
    claves = (
        "seed_datos", "sinteticos_arbitrarios", "sinteticos_subpixel",
        "sinteticos_base",
    )
    if not all(
        clave in z.files
        and int(z[clave]) == int(getattr(argumentos, clave))
        for clave in claves
    ):
        return False
    return "firma_generador" in z.files and str(z["firma_generador"]) == FIRMA_GENERADOR


def construir_datos(argumentos, reales):
    cache = Path(argumentos.cache_sinteticos)
    usar_cache = False
    if cache.is_file() and not argumentos.rehacer_datos:
        try:
            with np.load(cache, allow_pickle=False) as z:
                if _cache_coincide(z, argumentos):
                    Xs, Ys, textos_s = z["X"], z["Y"], z["text"]
                    usar_cache = True
                    print(f"cache sintéticos: {cache} ({len(Xs)})", flush=True)
                else:
                    print("cache sintéticos no coincide con los parámetros; se regenera", flush=True)
        except (OSError, ValueError, EOFError) as exc:
            print(f"cache sintéticos ilegible ({exc}); se regenera", flush=True)
    if not usar_cache:
        Xs, Ys, textos_s = generar_sinteticos(
            argumentos.sinteticos_arbitrarios,
            argumentos.sinteticos_subpixel,
            argumentos.sinteticos_base,
            seed=argumentos.seed_datos,
        )
        cache.parent.mkdir(parents=True, exist_ok=True)
        temporal = cache.with_name(cache.name + ".tmp")
        try:
            with temporal.open("wb") as archivo:
                np.savez_compressed(
                    archivo,
                    X=Xs,
                    Y=Ys,
                    text=textos_s,
                    seed_datos=argumentos.seed_datos,
                    sinteticos_arbitrarios=argumentos.sinteticos_arbitrarios,
                    sinteticos_subpixel=argumentos.sinteticos_subpixel,
                    sinteticos_base=argumentos.sinteticos_base,
                    firma_generador=FIRMA_GENERADOR,
                )
            temporal.replace(cache)
        finally:
            if temporal.exists():
                temporal.unlink()
    if len(reales["train"]["text"]) == 0:
        raise ValueError("El split train está vacío; no hay perfiles reales para entrenar")
    rng = np.random.default_rng(argumentos.seed_datos + 1)
    Xr, Yr = aumentar_reales(
        reales["train"]["x_raw"], reales["train"]["y"], argumentos.copias_reales, rng
    )
    textos_r = np.tile(reales["train"]["text"], argumentos.copias_reales)
    if len(textos_r) != len(Xr) or len(textos_s) != len(Xs):
        raise ValueError("Las longitudes de perfiles y textos no coinciden")
    X = np.concatenate([Xs, Xr], axis=0)
    Y = np.concatenate([Ys, Yr], axis=0)
    textos = np.concatenate([textos_s.astype(str), textos_r])
    # El orden de las copias es bloque por copia; se mezcla una vez con la
    # semilla de datos para que cada lote vea dominios mezclados.
    perm = rng.permutation(len(X))
    return X[perm], Y[perm], textos[perm]


def validacion_sintetica():
    # Conjunto fijo de 3 000 perfiles para comparar corridas; genera_lote ya
    # aplica la normalización percentil 2/98 y clip a [0, 1.3], igual que el
    # normalizar() del lector JS, así que no se vuelve a normalizar.
    X, Y, textos = dataset_sintetico.genera_lote(
        3000, seed=11, fijos=None, fijos_frac=0.0, w_min=1.15, w_max=3.0
    )
    return X[:, 0].astype(np.float32), Y.astype(np.float32), np.asarray(textos)


def log_probs_modelo(modelo, x, device, lote=256):
    salida = []
    with torch.no_grad():
        for i in range(0, len(x), lote):
            xb = torch.from_numpy(x[i:i + lote]).to(device).unsqueeze(1)
            logits = modelo(xb)
            lp = torch.log_softmax(logits, dim=1)
            salida.append(lp.detach().cpu().numpy())
    return np.concatenate(salida, axis=0)


def greedy_simbolos(logp_muestra):
    pred = logp_muestra.T.argmax(axis=1)
    salida = []
    anterior = -1
    for v in pred.tolist():
        if v != anterior:
            if v != BLANK:
                salida.append(v)
            anterior = v
    return salida


def texto_de_simbolos(seq):
    if (
        len(seq) < 4
        or len(seq) > MAX_DATOS + 3
        or seq[0] != INICIO_B
        or seq[-1] != PARADA
    ):
        return None
    if not (0 <= seq[-2] <= 102):
        return None
    datos = seq[1:-2]
    if not datos or any(v < 0 or v > 94 for v in datos):
        return None
    texto = "".join(chr(v + 32) for v in datos)
    if not (6 <= len(texto) <= MAX_DATOS):
        return None
    if any(c not in PATRON_APP for c in texto):
        return None
    # La gramática del beam ya solo acepta el checksum calculado; se vuelve a
    # validar aquí como última barrera antes de aceptar una lectura.
    if seq[-2] != checksum_code128b(datos):
        return None
    return texto


def lse(a, b):
    if a == -math.inf:
        return b
    if b == -math.inf:
        return a
    m = max(a, b)
    return m + math.log(math.exp(a - m) + math.exp(b - m))


def decodificar_beam(logp, beam=24, top_k=12, max_largo=MAX_DATOS):
    """Beam CTC con la misma gramática Code128B que app/static/js/lector_ctc.js.

    El ancho 24 y el top-12 por paso están fijados por la calibración de
    `UMBRAL_CONFIANZA`; cambiar cualquiera de los dos invalida ese umbral.
    """
    T = logp.shape[0]
    beams = {(0, ()): (0.0, -math.inf)}
    acc_cache = {}

    def acc_de(seq):
        valor = acc_cache.get(seq)
        if valor is not None:
            return valor
        acc = checksum_code128b(seq[1:])
        if len(acc_cache) > 4096:
            acc_cache.clear()
        acc_cache[seq] = acc
        return acc
    for t in range(T):
        fila = logp[t]
        top = np.argsort(-fila, kind="stable")[:top_k]
        # Orden ascendente como el top parcial del JS; los empates conservan
        # el índice menor para que la calibración sea determinista.
        top = top[np.lexsort((top, fila[top]))]
        tokens = [int(c) for c in top if int(c) != BLANK]
        blank_lp = float(fila[BLANK])
        nuevo = {}

        def acumular(seq, fase, pb=None, pnb=None):
            clave = (fase, seq)
            cur = nuevo.get(clave, (-math.inf, -math.inf))
            if pb is not None:
                cur = (lse(cur[0], pb), cur[1])
            if pnb is not None:
                cur = (cur[0], lse(cur[1], pnb))
            nuevo[clave] = cur

        def extender(seq, fase, acc, c, prob):
            # `fase` es la del estado actual; las transiciones crean el nuevo
            # estado con fase 0 (datos), 1 (checksum) o 2 (parada).
            if not seq:
                if c == INICIO_B:
                    acumular((c,), 0, pnb=prob)
                return
            n_datos = len(seq) - 1
            if fase == 1:
                if c == PARADA:
                    acumular(seq + (c,), 2, pnb=prob)
                return
            if n_datos >= 1 and c <= 102 and c == acc:
                acumular(seq + (c,), 1, pnb=prob)
            if n_datos < max_largo and c <= 94:
                acumular(seq + (c,), 0, pnb=prob)

        for (fase, seq), (pb, pnb) in beams.items():
            base_lp = lse(pb, pnb)
            if base_lp > -math.inf:
                acumular(seq, fase, pb=base_lp + blank_lp)
            ultimo = seq[-1] if seq else -1
            acc = acc_de(seq) if fase != 2 and seq else 0
            for c in tokens:
                lp = float(fila[c])
                if fase == 2:
                    if c == PARADA and pnb > -math.inf:
                        acumular(seq, fase, pnb=pnb + lp)
                    continue
                if c == ultimo:
                    if pnb > -math.inf:
                        acumular(seq, fase, pnb=pnb + lp)
                    if pb > -math.inf:
                        extender(seq, fase, acc, c, pb + lp)
                    continue
                if base_lp > -math.inf:
                    extender(seq, fase, acc, c, base_lp + lp)
        if not nuevo:
            return None
        lista = sorted(
            nuevo.items(), key=lambda kv: lse(kv[1][0], kv[1][1]), reverse=True
        )[:beam]
        beams = dict(lista)
    mejor = None
    for (fase, seq), (pb, pnb) in beams.items():
        if fase != 2:
            continue
        score = lse(pb, pnb)
        texto = texto_de_simbolos(seq)
        if texto is None:
            continue
        cand = {"texto": texto, "score": score, "puntaje": score / len(texto)}
        if mejor is None or score > mejor["score"]:
            mejor = cand
    return mejor


def evaluar_lecturas(modelo, x, device):
    lp = log_probs_modelo(modelo, x, device)
    lecturas = []
    for i in range(len(x)):
        res = decodificar_beam(lp[i].T)
        lecturas.append(res)
    return lecturas


def politica(lectura_b, lectura_d, umbral):
    tb = lectura_b["texto"] if lectura_b else None
    td = lectura_d["texto"] if lectura_d else None
    rb = lectura_b["puntaje"] if lectura_b else -math.inf
    rd = lectura_d["puntaje"] if lectura_d else -math.inf
    if tb is not None and tb == td:
        return {"texto": tb, "puntaje": max(rb, rd), "acuerdo": True}
    # Misma asimetría >= (B) / > (D) y mismo respaldo que el lector JS: si no
    # hay umbral finito se usa UMBRAL_CONFIANZA. En GPU/CPU los puntajes pueden
    # diferir por redondeo, pero solo se elige entre lecturas que ya pasan.
    if umbral is None or not math.isfinite(umbral):
        umbral = UMBRAL_CONFIANZA
    if tb is not None and rb >= umbral and rb >= rd:
        return {"texto": tb, "puntaje": rb, "acuerdo": False}
    if td is not None and rd >= umbral and rd > rb:
        return {"texto": td, "puntaje": rd, "acuerdo": False}
    return None


def resumen_lecturas(lecturas, textos):
    """Resume decisiones aceptadas; las abstenciones se cuentan aparte.

    `None` es una abstención: no suma a `exactos` ni a `fp`. `n` es el total
    de perfiles evaluados, no el total de lecturas aceptadas.
    """
    exactos = 0
    fp = 0
    abstencion = 0
    for lectura, esperado in zip(lecturas, textos):
        if lectura is None:
            abstencion += 1
            continue
        if lectura["texto"] == esperado:
            exactos += 1
        else:
            fp += 1
    return {"exactos": exactos, "fp": fp, "abstencion": abstencion, "n": len(textos)}


def calibrar_umbral(val_b, val_d, textos, fp_max=5):
    candidatos = sorted({
        lec["puntaje"]
        for lec in list(val_b) + list(val_d)
        if lec is not None
    }, reverse=True)
    mejor = None
    for umbral in candidatos:
        lecturas = [politica(b, d, umbral) for b, d in zip(val_b, val_d)]
        res = resumen_lecturas(lecturas, textos)
        if res["fp"] <= fp_max:
            # A igualdad de exactos se conserva el umbral mayor (política más
            # conservadora), igual que la calibración registrada en E36.
            clave = (res["exactos"], umbral)
            if mejor is None or clave > mejor[0]:
                mejor = (clave, umbral, res)
    if mejor is None:
        # Sin umbral calibrado se aplica el respaldo UMBRAL_CONFIANZA del JS y
        # se marca umbral_calibrado=False en la salida.
        lecturas = [politica(b, d, None) for b, d in zip(val_b, val_d)]
        return None, resumen_lecturas(lecturas, textos)
    return mejor[1], mejor[2]


def evaluar_comparativa(b, d, datos, device, nombre="D2"):
    if "val" not in datos or len(datos["val"]["text"]) == 0:
        raise ValueError("evaluar_comparativa requiere un split val no vacío")
    splits = [
        s for s in ("val", "test", "heldout")
        if s in datos and len(datos[s]["text"]) > 0
    ]
    salida = {"b_nombre": "B2", "d_nombre": nombre}
    lecturas_por_split = {}
    for split in splits:
        textos = datos[split]["text"]
        lb = evaluar_lecturas(b, datos[split]["x"], device)
        ld = evaluar_lecturas(d, datos[split]["x"], device)
        lecturas_por_split[split] = (lb, ld)
        salida[split] = {
            "b": resumen_lecturas(lb, textos),
            "d": resumen_lecturas(ld, textos),
        }
    umbral, cal_val = calibrar_umbral(
        lecturas_por_split["val"][0], lecturas_por_split["val"][1], datos["val"]["text"]
    )
    salida["umbral_calibrado"] = umbral is not None
    salida["umbral_efectivo"] = (
        umbral if umbral is not None else UMBRAL_CONFIANZA
    )
    for split in splits:
        lb, ld = lecturas_por_split[split]
        lecturas = [politica(b, d, umbral) for b, d in zip(lb, ld)]
        salida[split]["acuerdo"] = resumen_lecturas(lecturas, datos[split]["text"])
    salida["umbral"] = umbral
    salida["calibracion_val"] = cal_val
    return salida


def perdida_ctc_aux(logits, aux, yb, targets, lengths):
    if logits.ndim != 3 or logits.shape[1] != CLASES:
        raise ValueError(
            f"Logits CTC inválidos: se esperaba (B, {CLASES}, T), recibido {tuple(logits.shape)}"
        )
    lp = torch.log_softmax(logits, dim=1).permute(2, 0, 1)
    ctc = F.ctc_loss(
        lp,
        targets,
        torch.full((logits.shape[0],), logits.shape[2], dtype=torch.long, device=logits.device),
        lengths,
        blank=BLANK,
        zero_infinity=True,
    )
    aux_loss = torch.tensor(0.0, device=logits.device)
    if aux is not None and yb is not None:
        p = torch.sigmoid(aux[:, 0, :])
        aux_loss = (
            F.binary_cross_entropy_with_logits(aux[:, 0, :], yb)
            + 0.3 * torch.abs(p - yb).mean()
        )
    return ctc + 0.5 * aux_loss


def perdida_lote(modelo, xb, yb, targets, target_lengths):
    logits, aux = modelo(xb.unsqueeze(1), devolver_aux=True)
    return perdida_ctc_aux(logits, aux, yb, targets, target_lengths)


def preparar_targets(textos, device):
    secuencias = [simbolos_code128b(t) for t in textos]
    if not secuencias:
        return (
            torch.zeros((0, 0), dtype=torch.long, device=device),
            torch.zeros((0,), dtype=torch.long, device=device),
        )
    largo = max(len(s) for s in secuencias)
    matriz = torch.zeros((len(secuencias), largo), dtype=torch.long, device=device)
    longitudes = torch.tensor([len(s) for s in secuencias], dtype=torch.long, device=device)
    for i, s in enumerate(secuencias):
        matriz[i, :len(s)] = torch.from_numpy(s).to(device)
    return matriz, longitudes


def evaluar_greedy(modelo, x, textos, device):
    """Exactitud greedy de la secuencia completa, incluido checksum y parada."""
    lp = log_probs_modelo(modelo, x, device)
    exactos = 0
    for i, texto in enumerate(textos):
        if tuple(greedy_simbolos(lp[i])) == tuple(simbolos_code128b(str(texto))):
            exactos += 1
    return exactos


def evaluar_perdida_total(modelo, datos, device):
    """Pérdida de validación CTC + 0,5·auxiliar cuando el modelo tiene cabeza auxiliar."""
    total = 0.0
    n = 0
    with torch.no_grad():
        conjuntos = [
            (datos["val"]["x"], datos["val"]["y"], datos["val"]["text"], 128)
        ]
        if "val_sint" in datos:
            conjuntos.append((
                datos["val_sint"]["x"], datos["val_sint"]["y"],
                datos["val_sint"]["text"], 256,
            ))
        for x, y, textos, lote in conjuntos:
            targets, lengths = preparar_targets([str(t) for t in textos], device)
            for i in range(0, len(x), lote):
                xb = torch.from_numpy(x[i:i + lote]).to(device)
                yb = torch.from_numpy(y[i:i + lote]).to(device)
                tb = targets[i:i + lote]
                lb = lengths[i:i + lote]
                logits, aux = modelo(xb.unsqueeze(1), devolver_aux=True)
                perdida = perdida_ctc_aux(logits, aux, yb, tb, lb)
                total += float(perdida.item()) * len(xb)
                n += len(xb)
    if n == 0:
        raise ValueError("No hay perfiles de validación para calcular la pérdida")
    return total / n


def entrenar(argumentos):
    if argumentos.epocas < 1:
        raise ValueError("--epocas debe ser al menos 1")
    if Path(argumentos.salida).suffix != ".pt":
        raise ValueError("--salida debe terminar en .pt")
    if bool(argumentos.exportar_json) != bool(argumentos.exportar_bin):
        raise ValueError("--exportar-json y --exportar-bin deben indicarse juntos")
    torch.manual_seed(argumentos.seed)
    np.random.seed(argumentos.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print("dispositivo", device, flush=True)
    dataset_dir = Path(argumentos.dataset)
    reales = cargar_reales(dataset_dir)
    if len(reales["val"]["text"]) == 0:
        raise ValueError("El split val está vacío; no se puede seleccionar checkpoint")
    X, Y, textos = construir_datos(argumentos, reales)
    Xv_s, Yv_s, tv_s = validacion_sintetica()
    datos_val = {
        "val": reales["val"],
        "val_sint": {"x": Xv_s, "y": Yv_s, "text": tv_s},
    }

    if argumentos.modelo_inicial:
        modelo = cargar_checkpoint_o_exportado(Path(argumentos.modelo_inicial))
        if not modelo.aux:
            print(
                "aviso: modelo inicial sin cabeza auxiliar; se entrena solo con pérdida CTC",
                flush=True,
            )
    else:
        modelo = LectorCTC1D(c=48, aux=True)
    modelo = modelo.to(device).train()

    x_t = torch.from_numpy(X).to(device)
    y_t = torch.from_numpy(Y).to(device)
    targets_all, lengths_all = preparar_targets(textos.tolist(), device)
    opt = torch.optim.AdamW(modelo.parameters(), lr=argumentos.lr, weight_decay=1e-3)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=argumentos.epocas)
    salida = Path(argumentos.salida)
    salida.parent.mkdir(parents=True, exist_ok=True)
    historial = []
    mejor = None
    t0 = time.time()
    for ep in range(argumentos.epocas):
        modelo.train()
        orden = torch.randperm(len(x_t), device=device)
        total = 0.0
        lotes = 0
        for k in range(0, len(orden), argumentos.lote):
            idx = orden[k:k + argumentos.lote]
            perdida = perdida_lote(
                modelo, x_t[idx], y_t[idx], targets_all[idx], lengths_all[idx]
            )
            opt.zero_grad()
            perdida.backward()
            torch.nn.utils.clip_grad_norm_(modelo.parameters(), 2.0)
            opt.step()
            total += float(perdida.item())
            lotes += 1
        sched.step()
        val_loss = evaluar_perdida_total(modelo, datos_val, device)
        greedy = evaluar_greedy(modelo, reales["val"]["x"], reales["val"]["text"], device)
        val_n = len(reales["val"]["text"])
        greedy_tasa = greedy / max(1, val_n)
        ruta_epoca = None
        if argumentos.guardar_epocas:
            base = salida.name.rsplit(".", 1)[0]
            ruta_epoca = salida.with_name(f"{base}_ep{ep + 1}.pt")
            torch.save({
                "arch": "LectorCTC1D", "c": modelo.c, "aux": modelo.aux,
                "state_dict": {k: v.detach().cpu() for k, v in modelo.state_dict().items()},
                "epoca": ep + 1,
            }, ruta_epoca)
        fila = {
            "epoca": ep + 1,
            "entrenamiento": total / max(1, lotes),
            "validacion": val_loss,
            "validacion_incluye_aux": bool(modelo.aux),
            "greedy_val_exactos": greedy,
            "greedy_val_tasa": greedy_tasa,
            "val_n": val_n,
            "checkpoint_epoca": str(ruta_epoca) if ruta_epoca else None,
            "segundos": time.time() - t0,
        }
        historial.append(fila)
        print(json.dumps(fila, ensure_ascii=False), flush=True)
        # Se selecciona por greedy en val para no fijar el umbral durante la
        # selección; el beam con umbral se mide después con solo_evaluar.
        clave = (greedy_tasa, -val_loss)
        if mejor is None or clave > mejor[0]:
            mejor = (clave, ep + 1, {k: v.detach().cpu().clone() for k, v in modelo.state_dict().items()})
    if mejor is None:
        raise RuntimeError("No se produjo ningún checkpoint")
    torch.save({
        "arch": "LectorCTC1D",
        "c": modelo.c,
        "aux": modelo.aux,
        "state_dict": mejor[2],
        "epoca": mejor[1],
        "historial": historial,
        "argumentos": json.loads(json.dumps(vars(argumentos), default=str)),
    }, salida)
    Path(str(salida) + ".metricas.json").write_text(
        json.dumps({"mejor_epoca": mejor[1], "historial": historial}, indent=2) + "\n",
        encoding="utf-8",
    )
    if argumentos.exportar_json or argumentos.exportar_bin:
        mejor_modelo = LectorCTC1D(c=modelo.c, aux=modelo.aux)
        mejor_modelo.load_state_dict(mejor[2])
        exportar_modelo_web(
            mejor_modelo,
            Path(argumentos.exportar_json),
            Path(argumentos.exportar_bin),
        )
        print("modelo exportado a JSON/bin", flush=True)
    print(f"mejor época {mejor[1]} -> {salida}", flush=True)


def _json_limpio(valor):
    if isinstance(valor, float) and not math.isfinite(valor):
        return None
    if isinstance(valor, dict):
        return {k: _json_limpio(v) for k, v in valor.items()}
    if isinstance(valor, list):
        return [_json_limpio(v) for v in valor]
    return valor


def _sha256_archivo(ruta: Path) -> str:
    return hashlib.sha256(Path(ruta).read_bytes()).hexdigest()


def solo_evaluar(argumentos):
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    dataset_dir = Path(argumentos.dataset)
    reales = cargar_reales(dataset_dir)
    b_meta = ROOT / "app/static/modelo_lector_ctc_b.json"
    b_bin = ROOT / "app/static/modelo_lector_ctc_b.bin"
    b, _ = cargar_pesos_exportados(b_meta, b_bin)
    if argumentos.modelo_eval:
        d_ruta = Path(argumentos.modelo_eval)
        d = cargar_checkpoint_o_exportado(d_ruta)
        d_fuente = {"ruta": str(d_ruta), "sha256": _sha256_archivo(d_ruta)}
    else:
        d_meta = ROOT / "app/static/modelo_lector_ctc_d.json"
        d_bin = ROOT / "app/static/modelo_lector_ctc_d.bin"
        d, _ = cargar_pesos_exportados(d_meta, d_bin)
        d_fuente = {"ruta": str(d_bin), "sha256": _sha256_archivo(d_bin)}
    b, d = b.to(device).eval(), d.to(device).eval()
    nombre = Path(argumentos.modelo_eval).stem if argumentos.modelo_eval else "D2"
    comparativa = _json_limpio(
        evaluar_comparativa(b, d, reales, device, nombre=nombre)
    )
    comparativa["modelos"] = {
        "b": {"ruta": str(b_bin), "sha256": _sha256_archivo(b_bin)},
        "d": d_fuente,
    }
    print(json.dumps(comparativa, indent=2, ensure_ascii=False, allow_nan=False))
    if argumentos.salida_eval:
        Path(argumentos.salida_eval).parent.mkdir(parents=True, exist_ok=True)
        Path(argumentos.salida_eval).write_text(
            json.dumps(comparativa, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
            encoding="utf-8",
        )


def autoverificar_gramatica():
    """Comprueba encoder, beam y validador con un logp sintético."""
    texto = "ABC123"
    secuencia = simbolos_code128b(texto)
    if texto_de_simbolos(tuple(secuencia)) != texto:
        raise AssertionError("texto_de_simbolos rechazó una secuencia válida")
    logp = np.full((len(secuencia) * 2, CLASES), -20.0, dtype=np.float32)
    for i, simbolo in enumerate(secuencia):
        logp[2 * i, simbolo] = 0.0
        logp[2 * i + 1, BLANK] = 0.0
    resultado = decodificar_beam(logp)
    if not resultado or resultado["texto"] != texto:
        raise AssertionError(f"La gramática CTC no recuperó {texto}: {resultado!r}")
    print("gramática CTC OK", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--autoverificar", action="store_true")
    ap.add_argument("--dataset", default=str(ROOT / "datasets/escaneo-guias"))
    ap.add_argument("--solo-evaluar", action="store_true")
    ap.add_argument("--modelo-eval", default="", help="Checkpoint .pt o .json para evaluar junto a B2")
    ap.add_argument("--entrenar", action="store_true")
    ap.add_argument("--modelo-inicial", default="")
    ap.add_argument("--epocas", type=int, default=12)
    ap.add_argument("--lote", type=int, default=128)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--seed", type=int, default=20261231)
    ap.add_argument("--seed-datos", type=int, default=20261230)
    ap.add_argument("--copias-reales", type=int, default=24)
    ap.add_argument("--sinteticos-arbitrarios", type=int, default=26000)
    ap.add_argument("--sinteticos-subpixel", type=int, default=16000)
    ap.add_argument("--sinteticos-base", type=int, default=10000)
    ap.add_argument("--cache-sinteticos", default=str(ROOT / "ignored/lector-ctc/sinteticos_d3.npz"))
    ap.add_argument(
        "--rehacer-datos",
        action="store_true",
        help="Ignora la caché existente y regenera/sobrescribe los sintéticos",
    )
    ap.add_argument("--salida", default=str(ROOT / "ignored/lector-ctc/d3.pt"))
    ap.add_argument(
        "--guardar-epocas",
        action="store_true",
        help="Guarda checkpoints por época junto a --salida; las rutas quedan en el historial",
    )
    ap.add_argument("--salida-eval", default="")
    ap.add_argument("--exportar-json", default="", help="Manifiesto JSON de salida opcional")
    ap.add_argument("--exportar-bin", default="", help="Pesos binarios de salida opcional")
    args = ap.parse_args()
    if args.autoverificar:
        autoverificar_gramatica()
    elif args.solo_evaluar:
        solo_evaluar(args)
    elif args.entrenar:
        entrenar(args)
    else:
        ap.error("Usa --solo-evaluar o --entrenar")


if __name__ == "__main__":
    main()
