"""Benchmark de robustez y generalización de modelos de restauración Code128 1D.

Entrena candidatos con los mismos datos/épocas y evalúa:
- precisión de bits, BCE/L1, ECE (calibración)
- robustez ante corrupciones (blur, ruido, baja resolución, contraste, desplazamiento, oclusión)
- peor grupo (video/etiqueta), predicción selectiva (AUGRC)
- generalización a dominio no visto (videos nuevos excluidos de train)
"""
import argparse, json, sys, time
from pathlib import Path
import numpy as np
import torch
import torch.nn.functional as F
from scipy.ndimage import gaussian_filter1d

AQUI = Path(__file__).resolve().parent
ROOT = AQUI.parents[1]
sys.path.insert(0, str(AQUI))
from modelos_candidatos import CANDIDATOS, crear_modelo, preparar_entrada, perdida
from modelo import Restaurador1D, TCN1D

DEV = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
DATA = ROOT / 'ignored/research167_v15/bench_data.npz'
CKPT = ROOT / 'ignored/research167_v15/ckpts'
RES = ROOT / 'ignored/research167_v15/resultados_benchmark.json'


def cargar_datos():
    z = np.load(DATA)
    d = {k: z[k] for k in z.files}
    requeridas = ('Xsyn', 'Ysyn', 'Xvsyn', 'Yvsyn', 'Xtr_aug', 'Ytr_aug',
                  'Xtr_aug_old', 'Ytr_aug_old', 'Xva', 'Yva', 'Xva_old', 'Yva_old', 'Xte', 'Yte',
                  'Xnew', 'Ynew', 'Vte', 'Tte', 'Vnew', 'Tnew')
    faltan = [k for k in requeridas if k not in d]
    if faltan:
        raise ValueError(f"Faltan claves en {DATA}: {', '.join(faltan)}")
    return d


def evaluar(net, in_ch, X, Y, batch=512):
    net.eval()
    n = len(X)
    if n != len(Y):
        raise ValueError(f"X tiene {n} perfiles y Y {len(Y)}")
    L = X.shape[1]
    if L % 8 != 0:
        raise ValueError(f"La longitud del perfil debe ser múltiplo de 8; recibido {L}")
    if Y.shape[-1] != L:
        raise ValueError(f"Y tiene longitud {Y.shape[-1]} y X {L}")
    probs = np.empty((n, L), np.float32)
    with torch.no_grad():
        for k in range(0, n, batch):
            xb = torch.from_numpy(X[k:k + batch]).to(DEV)
            if xb.ndim == 2:
                xb = xb[:, None, :]
            xb = preparar_entrada(xb, in_ch)
            probs[k:k + batch] = torch.sigmoid(net(xb)).cpu().numpy()
    y = Y.astype(np.float32)
    p = torch.from_numpy(probs).clamp(1e-6, 1 - 1e-6)
    bce = float(F.binary_cross_entropy(p, torch.from_numpy(y)).item())
    l1 = float(np.abs(probs - y).mean())
    bit_acc = float(((probs > 0.5) == (y > 0.5)).mean())
    # correlación media por perfil
    cors = []
    for i in range(n):
        a = probs[i] - probs[i].mean(); b = y[i] - y[i].mean()
        den = np.linalg.norm(a) * np.linalg.norm(b) + 1e-9
        cors.append(float(np.dot(a, b) / den))
    corr = float(np.mean(cors))
    # ECE de probabilidad por píxel (15 bins)
    bins = np.linspace(0, 1, 16)
    ece = 0.0
    for j in range(15):
        m = (probs >= bins[j]) & (probs < bins[j + 1]) if j < 14 else (probs >= bins[j])
        if m.sum() == 0:
            continue
        conf = float(probs[m].mean()); acc = float((y[m] > 0.5).mean())
        ece += float(m.mean()) * abs(acc - conf)
    # error y confianza por perfil para predicción selectiva
    err = 1.0 - ((probs > 0.5) == (y > 0.5)).mean(axis=1)
    conf = np.abs(probs - 0.5).mean(axis=1)
    return {
        'bce': bce, 'l1': l1, 'bit_acc': bit_acc, 'corr': corr, 'ece': ece,
        'perfil_err': err.tolist(), 'perfil_conf': conf.tolist(),
    }


def aurc(err, conf):
    """Área bajo la curva riesgo-cobertura (AURC): riesgo medio selectivo, menor es mejor."""
    err = np.asarray(err, dtype=float); conf = np.asarray(conf, dtype=float)
    if err.size == 0:
        return float('nan')
    orden = np.argsort(-conf, kind='mergesort')
    err = err[orden]
    n = len(err)
    riesgo = np.cumsum(err) / np.arange(1, n + 1)
    return float(np.mean(riesgo))


def riesgo_cobertura(err, conf, cobertura=0.8):
    if not (0 < cobertura <= 1):
        raise ValueError(f"cobertura debe estar en (0, 1]; recibido {cobertura}")
    err = np.asarray(err, dtype=float); conf = np.asarray(conf, dtype=float)
    if err.size == 0:
        return float('nan')
    orden = np.argsort(-conf, kind='mergesort')
    err = err[orden]
    k = min(len(err), max(1, int(round(len(err) * cobertura))))
    return float(err[:k].mean())


def cobertura_riesgo(err, conf, riesgo_max=0.05):
    if riesgo_max < 0:
        raise ValueError(f"riesgo_max no puede ser negativo: {riesgo_max}")
    err = np.asarray(err, dtype=float); conf = np.asarray(conf, dtype=float)
    if err.size == 0:
        return float('nan')
    orden = np.argsort(-conf, kind='mergesort')
    err = err[orden]
    acum = np.cumsum(err) / np.arange(1, len(err) + 1)
    ok = np.where(acum <= riesgo_max)[0]
    return float((ok[-1] + 1) / len(err)) if len(ok) else 0.0


def corromper(X, tipo, nivel, seed=123):
    if nivel <= 0:
        raise ValueError(f"nivel de corrupción debe ser positivo: {nivel}")
    X = X.astype(np.float32).copy()
    if tipo == 'blur':
        for i in range(len(X)):
            X[i] = gaussian_filter1d(X[i], nivel)
    elif tipo == 'noise':
        rng = np.random.default_rng(seed)
        X = np.clip(X + rng.normal(0, nivel, X.shape).astype(np.float32), 0, 1.3)
    elif tipo == 'lowres':
        L = X.shape[1]
        n = max(8, int(round(L / nivel)))
        xs = np.linspace(0, L - 1, n)
        xo = np.linspace(0, L - 1, L)
        idx = np.clip(np.round(xs).astype(int), 0, L - 1)
        for i in range(len(X)):
            X[i] = np.interp(xo, xs, X[i][idx]).astype(np.float32)
    elif tipo == 'contrast':
        X = np.clip((X - 0.5) * nivel + 0.5, 0, 1.3)
    elif tipo == 'shift':
        L = X.shape[1]
        k = int(np.clip(nivel, -L, L))
        X = np.roll(X, k, axis=1)
        if k > 0:
            X[:, :k] = 0
        elif k < 0:
            X[:, k:] = 0
    elif tipo == 'occlusion':
        rng = np.random.default_rng(seed)
        L = X.shape[1]
        ancho = min(max(4, int(L * nivel)), max(1, L // 2))
        for i in range(len(X)):
            ini = int(rng.integers(0, max(1, L - ancho)))
            X[i, ini:ini + ancho] = 0
    elif tipo == 'combined':
        # La condición combinada tiene una severidad fija; `nivel` solo identifica
        # la condición en CORRUPCIONES.
        X = corromper(X, 'blur', 3.0, seed)
        X = corromper(X, 'noise', 0.08, seed + 1)
        X = corromper(X, 'contrast', 0.5, seed + 2)
        X = corromper(X, 'lowres', 2.0, seed + 3)
    return X


CORRUPCIONES = [
    ('blur', [1.0, 2.0, 3.0, 4.0, 6.0]),
    ('noise', [0.02, 0.05, 0.10, 0.15]),
    ('lowres', [1.5, 2.0, 3.0]),
    ('contrast', [0.7, 0.5, 0.3, 0.15]),
    ('shift', [5, 10, 20]),
    ('occlusion', [0.05, 0.10, 0.20]),
    ('combined', [1.0]),
]


def evaluar_robustez(net, in_ch, X, Y):
    base = evaluar(net, in_ch, X, Y)
    condiciones = {}
    for ci, (tipo, niveles) in enumerate(CORRUPCIONES):
        for ni, niv in enumerate(niveles):
            Xc = corromper(X, tipo, niv, seed=123 + 1000 * ci + ni)
            r = evaluar(net, in_ch, Xc, Y)
            condiciones[f'{tipo}:{niv}'] = {
                'bit_acc': r['bit_acc'], 'bce': r['bce'], 'l1': r['l1'], 'ece': r['ece'],
            }
    accs = [c['bit_acc'] for c in condiciones.values()]
    mCA = float(np.mean(accs))
    mCE = float(np.mean([1 - a for a in accs]))
    worst = float(np.min(accs))
    clean_acc = base['bit_acc']
    rel_deg = float((clean_acc - mCA) / max(clean_acc, 1e-6))
    mCE_rel = float(mCE / max(1 - clean_acc, 1e-6))
    # AUC de severidad por tipo: heurística normalizada por índice de severidad
    # (los niveles no son físicamente uniformes; se usa el orden de la lista).
    aucs = []
    for tipo, niveles in CORRUPCIONES:
        vals = [condiciones[f'{tipo}:{niv}']['bit_acc'] for niv in niveles]
        if len(vals) == 1:
            aucs.append(vals[0])
        else:
            fn = getattr(np, 'trapezoid', None) or np.trapz
            aucs.append(float(fn(vals, dx=1.0 / (len(vals) - 1))))
    return {
        'clean': {k: base[k] for k in ('bce', 'l1', 'bit_acc', 'corr', 'ece')},
        'condiciones': condiciones,
        'mCA': mCA, 'mCE': mCE, 'worst_acc': worst,
        'rel_degradation': rel_deg, 'mCE_rel': mCE_rel,
        'auc_severidad': float(np.mean(aucs)),
        'perfil_err': base['perfil_err'], 'perfil_conf': base['perfil_conf'],
    }


def metricas_grupo(err, grupos):
    grupos = np.asarray(grupos).astype(str)
    vals = {}
    for g in sorted(set(grupos.tolist())):
        m = grupos == g
        vals[str(g)] = float(1.0 - np.mean(np.asarray(err)[m]))
    if not vals:
        return {'por_grupo': {}, 'peor': None, 'peor_acc': float('nan'),
                'media': float('nan'), 'std': float('nan')}
    arr = np.array(list(vals.values()))
    peor = min(vals, key=vals.get)
    return {'por_grupo': vals, 'peor': peor, 'peor_acc': float(vals[peor]),
            'media': float(arr.mean()), 'std': float(arr.std())}


def meta_checkpoint(net, nombre, in_ch, ep, score, solo_viejos=False):
    if isinstance(net, TCN1D):
        arch = 'TCN1D'
    elif isinstance(net, Restaurador1D):
        arch = 'Restaurador1D'
    else:
        raise TypeError(f"Arquitectura no soportada para checkpoint: {type(net).__name__}")
    meta = {'state_dict': {k: p.detach().cpu().clone() for k, p in net.state_dict().items()},
            'arch': arch, 'nombre': nombre, 'solo_viejos': bool(solo_viejos),
            'in_ch': int(in_ch), 'ep': int(ep), 'score': float(score)}
    if arch == 'TCN1D':
        meta.update({'ch': int(net.ch), 'dilations': list(net.dilations), 'k': int(net.k)})
    else:
        meta.update({'c': int(net.c), 'dil_bot': int(net.dil_bot)})
    return meta


def entrenar(nombre, datos, solo_viejos=False, epocas=10, lr=1e-3, seed=2026):
    torch.manual_seed(seed); np.random.seed(seed)
    net, in_ch = crear_modelo(nombre)
    net = net.to(DEV)
    if solo_viejos:
        Xtr = np.concatenate([datos['Xsyn'], datos['Xtr_aug_old'][:, None, :]], 0).astype(np.float32)
        Ytr = np.concatenate([datos['Ysyn'], datos['Ytr_aug_old']], 0).astype(np.float32)
        Xva_real, Yva_real = datos['Xva_old'], datos['Yva_old']
    else:
        Xtr = np.concatenate([datos['Xsyn'], datos['Xtr_aug'][:, None, :]], 0).astype(np.float32)
        Ytr = np.concatenate([datos['Ysyn'], datos['Ytr_aug']], 0).astype(np.float32)
        Xva_real, Yva_real = datos['Xva'], datos['Yva']
    Xtr_t = torch.from_numpy(Xtr).to(DEV); Ytr_t = torch.from_numpy(Ytr).to(DEV)
    Xva_real_t = torch.from_numpy(Xva_real[:, None, :].astype(np.float32)).to(DEV)
    Yva_real_t = torch.from_numpy(Yva_real.astype(np.float32)).to(DEV)
    Xvsyn_t = torch.from_numpy(datos['Xvsyn']).to(DEV)
    Yvsyn_t = torch.from_numpy(datos['Yvsyn']).to(DEV)
    opt = torch.optim.AdamW(net.parameters(), lr=lr, weight_decay=1e-3)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epocas)
    tipo_loss = 'edge' if nombre == 'unet24_edge' else 'base'
    mejor = float('inf'); mejor_ep = 0; t0 = time.time()
    for ep in range(epocas):
        net.train()
        idx = torch.randperm(len(Xtr_t), device=DEV)
        tot = 0.0; nb = 0
        if len(idx) == 0:
            raise ValueError("El conjunto de entrenamiento está vacío")
        for k in range(0, len(idx), 192):
            b = idx[k:k + 192]
            xb = preparar_entrada(Xtr_t[b], in_ch)
            lg = net(xb)
            loss = perdida(lg, Ytr_t[b], tipo_loss)
            opt.zero_grad(set_to_none=True); loss.backward(); opt.step()
            tot += float(loss.item()); nb += 1
        sched.step()
        # validación: pérdida base en real y sintético
        net.eval()
        def val_loss(Xs, Ys):
            lo = 0.0; n = 0
            with torch.no_grad():
                for k in range(0, len(Xs), 512):
                    xb = preparar_entrada(Xs[k:k + 512], in_ch)
                    lg = net(xb)
                    lo += float(F.binary_cross_entropy_with_logits(lg, Ys[k:k + 512]).item()) * len(xb)
                    n += len(xb)
            return lo / n if n else float('nan')
        rv = val_loss(Xva_real_t, Yva_real_t)
        sv = val_loss(Xvsyn_t, Yvsyn_t)
        score = 0.5 * rv + 0.5 * sv
        if score < mejor:
            mejor = score; mejor_ep = ep + 1
            torch.save(meta_checkpoint(net, nombre, in_ch, ep + 1, score, solo_viejos),
                       CKPT / f'{nombre}{"_old" if solo_viejos else ""}.pt')
        print(f'{nombre}{"_old" if solo_viejos else ""} ep {ep+1}/{epocas} loss {tot/nb:.4f} valReal {rv:.4f} valSyn {sv:.4f} score {score:.4f} best {mejor:.4f} t {time.time()-t0:.1f}s', flush=True)
    return {'mejor_score': mejor, 'mejor_ep': mejor_ep, 'params': sum(p.numel() for p in net.parameters())}


def _como_texto(arr):
    a = np.asarray(arr)
    if a.dtype.kind == 'S':
        a = np.char.decode(a, 'utf-8')
    elif a.dtype.kind == 'O':
        a = np.array([v.decode('utf-8') if isinstance(v, bytes) else str(v) for v in a.ravel()]).reshape(a.shape)
    return a.astype(str)


def evaluar_modelo(nombre, datos, solo_viejos=False):
    ck_path = CKPT / f'{nombre}{"_old" if solo_viejos else ""}.pt'
    ck = torch.load(ck_path, map_location=DEV, weights_only=True)
    net, in_ch = crear_modelo(nombre)
    arch_ck = ck.get('arch')
    arch_esperada = 'TCN1D' if isinstance(net, TCN1D) else 'Restaurador1D'
    if arch_ck in ('Restaurador1D', 'TCN1D') and arch_ck != arch_esperada:
        raise ValueError(f"Checkpoint {ck_path} declara arch {arch_ck} y se construyó {arch_esperada}")
    if ck.get('in_ch') is not None and int(ck['in_ch']) != int(in_ch):
        raise ValueError(f"Checkpoint {ck_path} con in_ch={ck['in_ch']} y red in_ch={in_ch}")
    if isinstance(net, TCN1D):
        if ck.get('ch') is not None and int(ck['ch']) != int(net.ch):
            raise ValueError(f"Checkpoint {ck_path} con ch={ck['ch']} y red ch={net.ch}")
        if ck.get('dilations') is not None and list(ck['dilations']) != list(net.dilations):
            raise ValueError(f"Checkpoint {ck_path} con dilations distintas a la red")
    else:
        if ck.get('c') is not None and int(ck['c']) != int(net.c):
            raise ValueError(f"Checkpoint {ck_path} con c={ck['c']} y red c={net.c}")
        if ck.get('dil_bot') is not None and int(ck['dil_bot']) != int(net.dil_bot):
            raise ValueError(f"Checkpoint {ck_path} con dil_bot={ck['dil_bot']} y red dil_bot={net.dil_bot}")
    sd = ck.get('state_dict')
    if not isinstance(sd, dict):
        raise ValueError(f"Checkpoint {ck_path} sin state_dict")
    esperado = net.state_dict()
    faltan = [k for k in esperado if k not in sd]
    if faltan:
        raise ValueError(f"Checkpoint {ck_path} incompleto; faltan {faltan[:3]}")
    for k, v in esperado.items():
        if tuple(sd[k].shape) != tuple(v.shape):
            raise ValueError(f"Checkpoint {ck_path}: forma de {k} {tuple(sd[k].shape)} != {tuple(v.shape)}")
    net.load_state_dict(sd); net = net.to(DEV); net.eval()
    Xte, Yte = datos['Xte'], datos['Yte']
    vte = _como_texto(datos['Vte'])
    newv = set(_como_texto(datos['Vnew']).tolist())
    mask_old = ~np.isin(vte, list(newv))
    if solo_viejos and not mask_old.any():
        raise ValueError("No quedan perfiles de test fuera del dominio nuevo")
    if solo_viejos:
        Xeval, Yeval = Xte[mask_old], Yte[mask_old]
        Veval, Teval = datos['Vte'][mask_old], datos['Tte'][mask_old]
    else:
        Xeval, Yeval = Xte, Yte
        Veval, Teval = datos['Vte'], datos['Tte']
    rob = evaluar_robustez(net, in_ch, Xeval, Yeval)
    err = rob['perfil_err']; conf = rob['perfil_conf']
    out = {
        'modelo': nombre + ('_old' if solo_viejos else ''),
        'params': int(sum(p.numel() for p in net.parameters())),
        'checkpoint_ep': int(ck.get('ep', 0)),
        'clean': rob['clean'],
        'mCA': rob['mCA'], 'mCE': rob['mCE'], 'worst_acc': rob['worst_acc'],
        'rel_degradation': rob['rel_degradation'], 'mCE_rel': rob['mCE_rel'],
        'auc_severidad': rob['auc_severidad'],
        'condiciones': rob['condiciones'],
        'selectivo': {
            'aurc': aurc(err, conf),
            'riesgo_80': riesgo_cobertura(err, conf, 0.8),
            'cobertura_5': cobertura_riesgo(err, conf, 0.05),
        },
        'grupos_video': metricas_grupo(err, _como_texto(Veval)),
        'grupos_etiqueta': metricas_grupo(err, _como_texto(Teval)),
        'entrenado_sin_dominio_nuevo': bool(solo_viejos),
    }
    rnew = evaluar(net, in_ch, datos['Xnew'], datos['Ynew'])
    rnew_res = {k: rnew[k] for k in ('bce', 'l1', 'bit_acc', 'corr', 'ece')}
    rnew_res['selectivo'] = {
        'aurc': aurc(rnew['perfil_err'], rnew['perfil_conf']),
        'riesgo_80': riesgo_cobertura(rnew['perfil_err'], rnew['perfil_conf'], 0.8),
    }
    if solo_viejos:
        out['dominio_nuevo'] = rnew_res
    else:
        out['bits_nuevos'] = rnew_res
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--modo', choices=['train', 'eval', 'all'], default='all')
    ap.add_argument('--modelos', nargs='*', default=list(CANDIDATOS))
    ap.add_argument('--epocas', type=int, default=10)
    ap.add_argument('--solo-viejos', action='store_true')
    ap.add_argument('--seed', type=int, default=2026)
    args = ap.parse_args()
    CKPT.mkdir(parents=True, exist_ok=True)
    datos = cargar_datos()
    if args.modo in ('train', 'all'):
        for nombre in args.modelos:
            info = entrenar(nombre, datos, solo_viejos=args.solo_viejos, epocas=args.epocas, seed=args.seed)
            print('TRAIN', nombre, info, flush=True)
    if args.modo in ('eval', 'all'):
        res = {}
        if RES.exists():
            res = json.loads(RES.read_text())
        for nombre in args.modelos:
            out = evaluar_modelo(nombre, datos, solo_viejos=args.solo_viejos)
            res[out['modelo']] = out
            print('EVAL', out['modelo'], 'clean', round(out['clean']['bit_acc'], 4),
                  'mCA', round(out['mCA'], 4), 'worst', round(out['worst_acc'], 4),
                  'aurc', round(out['selectivo']['aurc'], 4), flush=True)
        tmp = RES.with_suffix('.json.tmp')
        tmp.write_text(json.dumps(res, indent=1, ensure_ascii=False) + '\n')
        tmp.replace(RES)
        print('guardado', RES)


if __name__ == '__main__':
    main()
