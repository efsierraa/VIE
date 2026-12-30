// Lector directo Code128 (CTC 1D) para el lector de guías con webcam.
// Infiere el texto desde el perfil 1D crudo de 640 muestras con dos modelos
// pequeños (B: CTC; D: CTC con cabeza auxiliar descartada en inferencia) y
// acepta la lectura por acuerdo o confianza calibrada en validación.
(function () {
  "use strict";

  // Contrato de los modelos exportados y de la calibración de E32. Un cambio
  // de modelo o de umbral exige reevaluar en `val` y actualizar estos valores.
  const CLASES = 108;
  const BLANK = 107;
  const INICIO_B = 104;
  const PARADA = 106;
  const LARGO_PERFIL = 640;
  const PASOS_CTC = 320;
  const UMBRAL_CONFIANZA = -0.316;
  const BEAM = 24;
  const TOP_K = 12;
  // Cotas de decodificación: las etiquetas del dataset miden <= 15 símbolos y
  // el sintético <= 21; 24 datos (y PATRON_TEXTO de 6 a 24 caracteres) cubren
  // ambos con margen; el beam CTC no explora longitudes mayores.
  const MAX_LARGO = 24;
  const DILATACIONES = [1, 2, 4, 8];
  const N_BLOQUES = DILATACIONES.length;
  const CHR = String.fromCharCode;
  const SCRIPT_ACTUAL =
    typeof document !== "undefined" && document.currentScript
      ? document.currentScript
      : null;
  let urlsResueltas = null;
  function obtenerUrls() {
    if (urlsResueltas) return urlsResueltas;
    const ds =
      SCRIPT_ACTUAL && SCRIPT_ACTUAL.dataset ? SCRIPT_ACTUAL.dataset : null;
    if (
      ds &&
      ds.modeloBMeta &&
      ds.modeloBBin &&
      ds.modeloDMeta &&
      ds.modeloDBin
    ) {
      urlsResueltas = [
        { clave: "b", meta: ds.modeloBMeta, bin: ds.modeloBBin },
        { clave: "d", meta: ds.modeloDMeta, bin: ds.modeloDBin },
      ];
      return urlsResueltas;
    }
    let base = "/static/";
    if (SCRIPT_ACTUAL && SCRIPT_ACTUAL.src) {
      try {
        base = new URL(".", SCRIPT_ACTUAL.src).pathname;
      } catch (err) {
        base = "/static/";
      }
    }
    urlsResueltas = [
      {
        clave: "b",
        meta: base + "modelo_lector_ctc_b.json",
        bin: base + "modelo_lector_ctc_b.bin",
      },
      {
        clave: "d",
        meta: base + "modelo_lector_ctc_d.json",
        bin: base + "modelo_lector_ctc_d.bin",
      },
    ];
    return urlsResueltas;
  }
  const PATRON_TEXTO = /^[A-Za-z0-9-]{6,24}$/;
  const WGSL_CTC = `
struct Parametros {
  in_c: u32,
  out_c: u32,
  len: u32,
  in_len: u32,
  k: u32,
  dil: u32,
  pad: u32,
  modo: u32,
  stride: u32,
  r0: u32,
  r1: u32,
  r2: u32,
};
@group(0) @binding(0) var<storage, read> entrada: array<f32>;
@group(0) @binding(1) var<storage, read_write> salida: array<f32>;
@group(0) @binding(2) var<storage, read> pesos: array<f32>;
@group(0) @binding(3) var<storage, read> sesgo: array<f32>;
@group(0) @binding(4) var<uniform> p: Parametros;
@group(0) @binding(5) var<storage, read> residual: array<f32>;
fn erfAprox(x: f32) -> f32 {
  let signo = select(-1.0, 1.0, x >= 0.0);
  let ax = abs(x);
  let t = 1.0 / (1.0 + 0.3275911 * ax);
  let y = 1.0 - (((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t) * exp(-ax * ax);
  return signo * y;
}
fn gelu(v: f32) -> f32 {
  return 0.5 * v * (1.0 + erfAprox(v * 0.7071067811865475));
}
@compute @workgroup_size(64)
fn conv(@builtin(global_invocation_id) gid: vec3<u32>) {
  let x = gid.x;
  let oc = gid.y;
  if (x >= p.len || oc >= p.out_c) { return; }
  var suma = sesgo[oc];
  for (var ic: u32 = 0u; ic < p.in_c; ic = ic + 1u) {
    let base_entrada = ic * p.in_len;
    let base_peso = (oc * p.in_c + ic) * p.k;
    for (var kk: u32 = 0u; kk < p.k; kk = kk + 1u) {
      let ix = i32(x * p.stride + kk * p.dil) - i32(p.pad);
      if (ix >= 0 && ix < i32(p.in_len)) {
        suma = suma + entrada[base_entrada + u32(ix)] * pesos[base_peso + kk];
      }
    }
  }
  var v = suma;
  if (p.modo == 1u) {
    v = gelu(v);
  } else if (p.modo == 3u) {
    v = suma + residual[oc * p.len + x];
  }
  salida[oc * p.len + x] = v;
}
`;

  let modelosCargados = null;
  let promesaCarga = null;
  let generacion = 0;
  const estadoGpu = {
    probado: false,
    disponible: false,
    roto: false,
    fallos: 0,
    bloqueadoHasta: 0,
    sinSoporte: false,
    device: null,
    pipeline: null,
    layout: null,
    grafos: new WeakMap(),
    pesos: new WeakMap(),
    buffers: new Set(),
    cola: Promise.resolve(),
    epoch: 0,
  };

  function marcarFalloGpu(epochEsperado, deviceEsperado) {
    if (epochEsperado !== undefined && epochEsperado !== estadoGpu.epoch)
      return;
    if (
      deviceEsperado &&
      estadoGpu.device &&
      deviceEsperado !== estadoGpu.device
    )
      return;
    estadoGpu.roto = true;
    estadoGpu.disponible = false;
    estadoGpu.fallos += 1;
    estadoGpu.bloqueadoHasta =
      Date.now() + Math.min(60000, 3000 * Math.pow(2, estadoGpu.fallos - 1));
    limpiarGpu();
    estadoGpu.device = null;
    estadoGpu.pipeline = null;
    estadoGpu.layout = null;
  }

  function registrarBufferGpu(buffer) {
    estadoGpu.buffers.add(buffer);
    return buffer;
  }

  function destruirBufferGpu(buffer) {
    if (!buffer) return;
    estadoGpu.buffers.delete(buffer);
    try {
      if (typeof buffer.destroy === "function") buffer.destroy();
    } catch (err) {
      // El buffer ya puede estar destruido o el dispositivo perdido.
    }
  }

  function limpiarGpu() {
    for (const buffer of Array.from(estadoGpu.buffers))
      destruirBufferGpu(buffer);
    estadoGpu.buffers.clear();
    estadoGpu.grafos = new WeakMap();
    estadoGpu.pesos = new WeakMap();
  }

  // Mismos coeficientes que `erfAprox` del shader WGSL_CTC: mantener ambos sincronizados.
  function erfAprox(x) {
    const signo = x >= 0 ? 1 : -1;
    const ax = Math.abs(x);
    const t = 1 / (1 + 0.3275911 * ax);
    const y =
      1 -
      ((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) *
        t +
        0.254829592) *
        t *
        Math.exp(-ax * ax);
    return signo * y;
  }

  function gelu(v) {
    return 0.5 * v * (1 + erfAprox(v * 0.7071067811865475));
  }

  function percentiles(valores) {
    const copia = Array.from(valores).sort((a, b) => a - b);
    const n = copia.length;
    const interp = (q) => {
      const pos = q * (n - 1);
      const lo = Math.floor(pos);
      const hi = Math.ceil(pos);
      return copia[lo] + (copia[hi] - copia[lo]) * (pos - lo);
    };
    return [interp(0.02), interp(0.98)];
  }

  // Mismo preprocesado que `captura_developer.py` (percentiles 2/98 y recorte
  // a [0, 1.3]) y que el `normalizar` de la cadena U-Net.
  function normalizar(perfil) {
    if (
      !perfil ||
      typeof perfil.length !== "number" ||
      perfil.length !== LARGO_PERFIL
    ) {
      const recibidas =
        perfil && typeof perfil.length === "number"
          ? perfil.length
          : "desconocidas";
      throw new Error(
        "Perfil CTC inválido: se esperaban " +
          LARGO_PERFIL +
          " muestras, recibidas " +
          recibidas,
      );
    }
    const validos = new Float32Array(LARGO_PERFIL);
    for (let i = 0; i < LARGO_PERFIL; i += 1) {
      const v = perfil[i];
      if (typeof v !== "number") {
        throw new Error("Perfil CTC inválido: muestra no numérica en " + i);
      }
      // NaN/infinito se neutraliza a 0 para no propagar NaN a percentiles,
      // logits y buffers WebGPU.
      validos[i] = Number.isFinite(v) ? v : 0;
    }
    const [lo, hi] = percentiles(validos);
    if (!(hi - lo > 1e-6)) {
      const plana = new Error("Perfil CTC inválido: señal plana sin contraste");
      plana.abstencion = true;
      throw plana;
    }
    const rango = hi - lo;
    const out = new Float32Array(LARGO_PERFIL);
    for (let i = 0; i < LARGO_PERFIL; i += 1) {
      out[i] = Math.max(0, Math.min(1.3, (validos[i] - lo) / rango));
    }
    return out;
  }

  function partirNombreCapa(nombre) {
    const m = /\.(weight|bias)$/.exec(nombre);
    if (!m) throw new Error("Capa desconocida en el modelo CTC: " + nombre);
    return { base: nombre.slice(0, -m[0].length), tipo: m[1] };
  }

  function leerPesos(meta, buffer) {
    if (!meta || meta.arch !== "LectorCTC1D") {
      throw new Error("Arquitectura CTC desconocida: " + (meta && meta.arch));
    }
    if (!Array.isArray(meta.layers)) {
      throw new Error("Modelo CTC inválido: falta meta.layers");
    }
    const c = Number(meta.c);
    if (!Number.isInteger(c) || c <= 0) {
      throw new Error("Modelo CTC sin canales válidos: meta.c=" + meta.c);
    }
    for (const capa of meta.layers) {
      if (
        !capa ||
        typeof capa.name !== "string" ||
        !Array.isArray(capa.shape) ||
        !capa.shape.length ||
        capa.shape.some((v) => !Number.isInteger(v) || v <= 0)
      ) {
        throw new Error(
          "Modelo CTC inválido: capa con nombre o shape inválidos",
        );
      }
    }
    const esperados = meta.layers.reduce(
      (s, l) => s + l.shape.reduce((a, b) => a * b, 1),
      0,
    );
    if (meta.total !== esperados) {
      throw new Error("Modelo CTC: total de capas no coincide con las shapes");
    }
    if (buffer.byteLength !== esperados * 4) {
      throw new Error("Tamaño de pesos CTC no coincide con el modelo");
    }
    if (
      meta.classes !== CLASES ||
      meta.T !== PASOS_CTC ||
      meta.blank !== BLANK
    ) {
      throw new Error("Metadatos CTC incoherentes con la implementación");
    }
    const formasEsperadas = {
      "stem.0": [[c, 1, 7], [c]],
      "stem.2": [[c, c, 5], [c]],
      down: [[2 * c, c, 3], [2 * c]],
      head: [[CLASES, 2 * c, 1], [CLASES]],
    };
    for (let i = 0; i < N_BLOQUES; i += 1) {
      formasEsperadas[`bloques.${i}.conv1`] = [[c, c, 5], [c]];
      formasEsperadas[`bloques.${i}.conv2`] = [[c, c, 3], [c]];
      formasEsperadas[`bloques2.${i}.conv1`] = [[2 * c, 2 * c, 5], [2 * c]];
      formasEsperadas[`bloques2.${i}.conv2`] = [[2 * c, 2 * c, 3], [2 * c]];
    }
    if (meta.aux) {
      if (c % 2 !== 0) {
        throw new Error("Modelo CTC con aux requiere canales pares: c=" + c);
      }
      formasEsperadas["aux_head.0"] = [[c >> 1, c, 3], [c >> 1]];
      formasEsperadas["aux_head.2"] = [[1, c >> 1, 3], [1]];
    }
    for (const capa of meta.layers) {
      const { base: nombre, tipo } = partirNombreCapa(capa.name);
      if (nombre.startsWith("aux_head.") && !meta.aux) {
        throw new Error(
          "Modelo CTC sin aux declarado con capa auxiliar: " + capa.name,
        );
      }
      const esperada = formasEsperadas[nombre];
      if (!esperada)
        throw new Error("Capa inesperada en el modelo CTC: " + capa.name);
      const forma = tipo === "weight" ? esperada[0] : esperada[1];
      if (
        capa.shape.length !== forma.length ||
        capa.shape.some((v, k) => v !== forma[k])
      ) {
        throw new Error(
          `Forma inesperada en ${capa.name}: ${capa.shape.join("x")}`,
        );
      }
    }
    const flotantes = new Float32Array(buffer);
    const capas = {};
    const vistas = new Set();
    let pos = 0;
    for (const capa of meta.layers) {
      const total = capa.shape.reduce((a, b) => a * b, 1);
      const datos = flotantes.slice(pos, pos + total);
      pos += total;
      const { base: nombre, tipo } = partirNombreCapa(capa.name);
      const clave = nombre + "." + tipo;
      if (vistas.has(clave)) {
        throw new Error("Capa duplicada en el modelo CTC: " + capa.name);
      }
      vistas.add(clave);
      if (!capas[nombre]) capas[nombre] = {};
      if (tipo === "weight") capas[nombre].w = datos;
      else capas[nombre].b = datos;
    }
    if (pos !== esperados) {
      throw new Error(
        "Modelo CTC: pesos leídos no coinciden con el tamaño esperado",
      );
    }
    const requeridas = ["head", "down", "stem.0", "stem.2"];
    for (let i = 0; i < N_BLOQUES; i += 1) {
      requeridas.push(
        `bloques.${i}.conv1`,
        `bloques.${i}.conv2`,
        `bloques2.${i}.conv1`,
        `bloques2.${i}.conv2`,
      );
    }
    if (meta.aux) requeridas.push("aux_head.0", "aux_head.2");
    for (const nombre of requeridas) {
      if (!capas[nombre] || !capas[nombre].w || !capas[nombre].b) {
        throw new Error("Modelo CTC incompleto: falta " + nombre);
      }
    }
    return { meta, capas, c };
  }

  function conv1d(entrada, inC, lenIn, capa, dil, pad, stride, activarGelu) {
    const w = capa.w;
    const b = capa.b;
    const k = w.length / (b.length * inC);
    const outC = b.length;
    const lenOut =
      Math.floor((lenIn + 2 * pad - dil * (k - 1) - 1) / stride) + 1;
    const salida = new Float32Array(outC * lenOut);
    for (let oc = 0; oc < outC; oc += 1) {
      const bias = b[oc];
      const ob = oc * lenOut;
      for (let x = 0; x < lenOut; x += 1) salida[ob + x] = bias;
      for (let ic = 0; ic < inC; ic += 1) {
        const ib = ic * lenIn;
        const wb = (oc * inC + ic) * k;
        for (let kk = 0; kk < k; kk += 1) {
          const wv = w[wb + kk];
          if (wv === 0) continue;
          const off = kk * dil - pad;
          let x0 = 0;
          let x1 = lenOut - 1;
          if (stride === 1) {
            if (off < 0) x0 = Math.max(x0, -off);
            if (off + lenOut - 1 >= lenIn) x1 = Math.min(x1, lenIn - 1 - off);
          } else {
            x0 = Math.max(0, Math.ceil(-off / stride));
            x1 = Math.min(lenOut - 1, Math.floor((lenIn - 1 - off) / stride));
          }
          for (let x = x0; x <= x1; x += 1) {
            salida[ob + x] += wv * entrada[ib + x * stride + off];
          }
        }
      }
      if (activarGelu) {
        for (let x = 0; x < lenOut; x += 1) {
          salida[ob + x] = gelu(salida[ob + x]);
        }
      }
    }
    return { datos: salida, canales: outC, largo: lenOut };
  }

  function sumarResidual(a, r) {
    for (let i = 0; i < a.length; i += 1) a[i] += r[i];
    return a;
  }

  function inferir(modelo, perfil) {
    const capas = modelo.capas;
    const c = modelo.c;
    let h = conv1d(perfil, 1, LARGO_PERFIL, capas["stem.0"], 1, 3, 1, true);
    h = conv1d(h.datos, c, LARGO_PERFIL, capas["stem.2"], 1, 2, 1, true);
    let actual = h.datos;
    for (let i = 0; i < N_BLOQUES; i += 1) {
      const dil = DILATACIONES[i];
      const residuo = actual;
      const a = conv1d(
        residuo,
        c,
        LARGO_PERFIL,
        capas[`bloques.${i}.conv1`],
        dil,
        2 * dil,
        1,
        true,
      );
      const b = conv1d(
        a.datos,
        c,
        LARGO_PERFIL,
        capas[`bloques.${i}.conv2`],
        1,
        1,
        1,
        false,
      );
      actual = sumarResidual(b.datos, residuo);
    }
    let d = conv1d(actual, c, LARGO_PERFIL, capas.down, 1, 1, 2, false);
    actual = d.datos;
    const c2 = d.canales;
    for (let i = 0; i < N_BLOQUES; i += 1) {
      const dil = DILATACIONES[i];
      const residuo = actual;
      const a = conv1d(
        residuo,
        c2,
        PASOS_CTC,
        capas[`bloques2.${i}.conv1`],
        dil,
        2 * dil,
        1,
        true,
      );
      const b = conv1d(
        a.datos,
        c2,
        PASOS_CTC,
        capas[`bloques2.${i}.conv2`],
        1,
        1,
        1,
        false,
      );
      actual = sumarResidual(b.datos, residuo);
    }
    const logits = conv1d(actual, c2, PASOS_CTC, capas.head, 1, 0, 1, false);
    const lp = logSoftmaxDesdeLogits(logits.datos, CLASES, logits.largo);
    return { logp: lp, T: logits.largo };
  }

  function logSoftmaxDesdeLogits(datos, clases, L) {
    const lp = new Float32Array(L * clases);
    for (let t = 0; t < L; t += 1) {
      let max = -Infinity;
      for (let k = 0; k < clases; k += 1) {
        const v = datos[k * L + t];
        if (v > max) max = v;
      }
      let suma = 0;
      for (let k = 0; k < clases; k += 1) {
        suma += Math.exp(datos[k * L + t] - max);
      }
      const lse = max + Math.log(suma);
      for (let k = 0; k < clases; k += 1) {
        lp[t * clases + k] = datos[k * L + t] - lse;
      }
    }
    return lp;
  }

  function lse(a, b) {
    if (a === -Infinity) return b;
    if (b === -Infinity) return a;
    const m = a > b ? a : b;
    return m + Math.log(Math.exp(a - m) + Math.exp(b - m));
  }

  function checksum(seq) {
    // seq: cadena cuyos códigos son [104, d1..dk]; devuelve (104 + suma i*di) % 103
    let acc = INICIO_B % 103;
    for (let i = 1; i < seq.length; i += 1) {
      acc = (acc + i * seq.charCodeAt(i)) % 103;
    }
    return acc;
  }

  function decodificarBeam(logp, T, opciones) {
    opciones = opciones || {};
    const beam = opciones.beam ?? BEAM;
    const topK = opciones.topK ?? TOP_K;
    const maxLargo = opciones.maxLargo ?? MAX_LARGO;
    const chr = CHR;
    // beams: Map clave (fase + seq) -> [pb, pnb]
    let beams = new Map();
    beams.set("0", [0, -Infinity]);
    const accPorSeq = new Map();
    const checksumDeSeq = (seq) => {
      let valor = accPorSeq.get(seq);
      if (valor === undefined) {
        if (accPorSeq.size > 4096) accPorSeq.clear();
        valor = checksum(seq);
        accPorSeq.set(seq, valor);
      }
      return valor;
    };

    function acumular(mapa, seq, fase, pb, pnb) {
      const clave = chr(48 + fase) + seq;
      let cur = mapa.get(clave);
      if (!cur) {
        cur = [-Infinity, -Infinity];
        mapa.set(clave, cur);
      }
      if (pb !== undefined) cur[0] = lse(cur[0], pb);
      if (pnb !== undefined) cur[1] = lse(cur[1], pnb);
    }

    for (let t = 0; t < T; t += 1) {
      const base = t * CLASES;
      // top-k globales de la fila, como en el evaluador Python (incluye blank
      // en la selección y luego se excluye de `tokens`): lista parcial de
      // tamano topK ordenada de menor a mayor.
      const top = [];
      for (let c = 0; c < CLASES; c += 1) {
        const v = logp[base + c];
        if (top.length < topK) {
          let j = top.length;
          top.push([c, v]);
          while (j > 0 && top[j - 1][1] > top[j][1]) {
            const tmp = top[j - 1];
            top[j - 1] = top[j];
            top[j] = tmp;
            j -= 1;
          }
        } else if (v > top[0][1]) {
          top[0] = [c, v];
          let j = 0;
          while (j + 1 < top.length && top[j][1] > top[j + 1][1]) {
            const tmp = top[j];
            top[j] = top[j + 1];
            top[j + 1] = tmp;
            j += 1;
          }
        }
      }
      const tokens = [];
      for (const [c] of top) if (c !== BLANK) tokens.push(c);
      const nuevo = new Map();
      const blankLp = logp[base + BLANK];
      for (const [clave, estado] of beams) {
        const fase = clave.charCodeAt(0) - 48;
        const seq = clave.slice(1);
        const pb = estado[0];
        const pnb = estado[1];
        const baseLp = lse(pb, pnb);
        if (baseLp > -Infinity) {
          acumular(nuevo, seq, fase, baseLp + blankLp, undefined);
        }
        const ultimo = seq.length ? seq.charCodeAt(seq.length - 1) : -1;
        const acc = fase !== 2 && seq.length ? checksumDeSeq(seq) : 0;
        for (let ti = 0; ti < tokens.length; ti += 1) {
          const c = tokens[ti];
          const lp = logp[base + c];
          if (fase === 2) {
            if (c === PARADA && pnb > -Infinity) {
              acumular(nuevo, seq, fase, undefined, pnb + lp);
            }
            continue;
          }
          if (c === ultimo) {
            if (pnb > -Infinity) {
              acumular(nuevo, seq, fase, undefined, pnb + lp);
            }
            if (pb > -Infinity) {
              extensiones(
                nuevo,
                seq,
                fase,
                acc,
                c,
                maxLargo,
                pb + lp,
                acumular,
              );
            }
            continue;
          }
          if (baseLp > -Infinity) {
            extensiones(
              nuevo,
              seq,
              fase,
              acc,
              c,
              maxLargo,
              baseLp + lp,
              acumular,
            );
          }
        }
      }
      if (!nuevo.size) return null;
      const lista = Array.from(nuevo.entries())
        .map(([clave, v]) => [clave, lse(v[0], v[1])])
        .sort((a, b) => b[1] - a[1])
        .slice(0, beam);
      beams = new Map(lista.map(([clave]) => [clave, nuevo.get(clave)]));
    }

    let mejor = null;
    for (const [clave, estado] of beams) {
      const fase = clave.charCodeAt(0) - 48;
      if (fase !== 2) continue;
      const seq = clave.slice(1);
      const score = lse(estado[0], estado[1]);
      const texto = textoDeSeq(seq);
      if (texto === null) continue;
      if (!mejor || score > mejor.score) {
        mejor = { texto, score, puntaje: score / texto.length };
      }
    }
    return mejor;
  }

  function extensiones(nuevo, seq, fase, acc, c, maxLargo, prob, acumular) {
    if (!seq.length) {
      if (c === INICIO_B) acumular(nuevo, CHR(c), 0, undefined, prob);
      return;
    }
    const nDatos = seq.length - 1;
    if (fase === 1) {
      if (c === PARADA) acumular(nuevo, seq + CHR(c), 2, undefined, prob);
      return;
    }
    if (nDatos >= 1 && c <= 102 && c === acc) {
      acumular(nuevo, seq + CHR(c), 1, undefined, prob);
    }
    if (nDatos < maxLargo && c <= 94) {
      acumular(nuevo, seq + CHR(c), 0, undefined, prob);
    }
  }

  function textoDeSeq(seq) {
    if (seq.length < 4 || seq.length > MAX_LARGO + 3) return null;
    if (seq.charCodeAt(0) !== INICIO_B) return null;
    if (seq.charCodeAt(seq.length - 1) !== PARADA) return null;
    let texto = "";
    for (let i = 1; i < seq.length - 2; i += 1) {
      const v = seq.charCodeAt(i);
      if (v > 94) return null;
      texto += String.fromCharCode(v + 32);
    }
    if (!PATRON_TEXTO.test(texto)) return null;
    return texto;
  }

  function candidatoDeModelo(modelo, perfilNormalizado, opciones) {
    const { logp, T } = inferir(modelo, perfilNormalizado);
    const res = decodificarBeam(logp, T, opciones);
    if (!res) return null;
    if (
      opciones &&
      typeof opciones.validador === "function" &&
      !opciones.validador(res.texto)
    )
      return null;
    return res;
  }

  function politica(lecturaB, lecturaD, umbral) {
    const pb = lecturaB ? lecturaB.texto : null;
    const pd = lecturaD ? lecturaD.texto : null;
    const rb = lecturaB ? lecturaB.puntaje : -Infinity;
    const rd = lecturaD ? lecturaD.puntaje : -Infinity;
    const u = Number.isFinite(umbral) ? umbral : UMBRAL_CONFIANZA;
    if (pb !== null && pb === pd)
      return { texto: pb, puntaje: Math.max(rb, rd), acuerdo: true };
    // En empate exacto de puntaje con textos distintos se elige B de forma
    // determinista, igual que en la calibración de E32; en GPU/CPU los puntajes
    // pueden diferir por redondeo, pero solo elige entre dos lecturas que ya
    // superan el umbral.
    if (pb !== null && rb >= u && rb >= rd)
      return { texto: pb, puntaje: rb, acuerdo: false };
    if (pd !== null && rd >= u && rd > rb)
      return { texto: pd, puntaje: rd, acuerdo: false };
    return null;
  }

  function conTiempo(promesa, ms, respaldo) {
    let temporizador = null;
    const limite = new Promise((resolver) => {
      temporizador = setTimeout(() => resolver(respaldo), ms);
    });
    const segura = Promise.resolve(promesa);
    segura.catch(() => {});
    return Promise.race([segura, limite]).finally(() =>
      clearTimeout(temporizador),
    );
  }

  let promesaPrepararGpu = null;

  async function prepararGpu() {
    if (estadoGpu.disponible) return true;
    if (estadoGpu.sinSoporte) return false;
    if (
      estadoGpu.probado &&
      estadoGpu.roto &&
      Date.now() < estadoGpu.bloqueadoHasta
    )
      return false;
    if (promesaPrepararGpu) return promesaPrepararGpu;
    const promesa = prepararGpuInterno().finally(() => {
      if (promesaPrepararGpu === promesa) promesaPrepararGpu = null;
    });
    promesaPrepararGpu = promesa;
    return promesa;
  }

  async function prepararGpuInterno() {
    const epochPrep = estadoGpu.epoch;
    estadoGpu.probado = true;
    try {
      if (
        typeof navigator === "undefined" ||
        !navigator.gpu ||
        typeof GPUBufferUsage === "undefined" ||
        typeof GPUMapMode === "undefined"
      ) {
        estadoGpu.sinSoporte = true;
        estadoGpu.roto = true;
        return false;
      }
      const adapter = await conTiempo(
        navigator.gpu.requestAdapter(),
        3000,
        null,
      );
      if (estadoGpu.epoch !== epochPrep) return false;
      if (!adapter) {
        estadoGpu.sinSoporte = true;
        estadoGpu.roto = true;
        return false;
      }
      const promesaDevice = adapter.requestDevice();
      const device = await conTiempo(promesaDevice, 3000, null);
      if (!device) {
        promesaDevice
          .then((tardio) => {
            try {
              if (tardio && typeof tardio.destroy === "function")
                tardio.destroy();
            } catch (err) {
              // Dispositivo tardío ya no se usa.
            }
          })
          .catch(() => {});
        marcarFalloGpu(epochPrep);
        return false;
      }
      if (estadoGpu.epoch !== epochPrep) {
        try {
          if (typeof device.destroy === "function") device.destroy();
        } catch (err) {
          /* ya perdido */
        }
        return false;
      }
      const modulo = device.createShaderModule({
        code: WGSL_CTC,
        label: "lector-ctc",
      });
      const promesaPipeline = device.createComputePipelineAsync({
        layout: "auto",
        compute: { module: modulo, entryPoint: "conv" },
      });
      const pipeline = await conTiempo(promesaPipeline, 5000, null);
      if (!pipeline) {
        promesaPipeline.catch(() => {});
        try {
          if (typeof device.destroy === "function") device.destroy();
        } catch (err) {
          /* ya perdido */
        }
        marcarFalloGpu(epochPrep);
        return false;
      }
      if (estadoGpu.epoch !== epochPrep) {
        try {
          if (typeof device.destroy === "function") device.destroy();
        } catch (err) {
          // Dispositivo ya perdido.
        }
        return false;
      }
      if (device.lost && typeof device.lost.then === "function") {
        device.lost
          .then(() => {
            if (estadoGpu.device !== device) return;
            marcarFalloGpu(epochPrep, device);
            estadoGpu.probado = true;
          })
          .catch(() => {});
      }
      estadoGpu.device = device;
      estadoGpu.pipeline = pipeline;
      estadoGpu.layout = pipeline.getBindGroupLayout(0);
      estadoGpu.fallos = 0;
      estadoGpu.roto = false;
      estadoGpu.bloqueadoHasta = 0;
      estadoGpu.disponible = true;
      return true;
    } catch (err) {
      if (estadoGpu.epoch === epochPrep) marcarFalloGpu(epochPrep);
      return false;
    }
  }

  function bufferGpu(device, flotantes, uso) {
    // `flotantes * 4` ya es múltiplo de 4 bytes; el mínimo de 16 evita
    // buffers de tamaño cero.
    return registrarBufferGpu(
      device.createBuffer({
        size: Math.max(16, flotantes * 4),
        usage: uso,
      }),
    );
  }

  function obtenerPesosGpu(device, modelo) {
    let cache = estadoGpu.pesos.get(modelo);
    if (cache) return cache;
    cache = {};
    for (const [nombre, capa] of Object.entries(modelo.capas)) {
      if (!capa.w || !capa.b) continue;
      const wb = bufferGpu(
        device,
        capa.w.length,
        GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_DST,
      );
      const bb = bufferGpu(
        device,
        capa.b.length,
        GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_DST,
      );
      device.queue.writeBuffer(wb, 0, capa.w);
      device.queue.writeBuffer(bb, 0, capa.b);
      cache[nombre] = { w: wb, b: bb };
    }
    estadoGpu.pesos.set(modelo, cache);
    return cache;
  }

  function destruirGrafoGpu(grafo) {
    if (!grafo) return;
    for (const buffer of grafo.buffers || []) destruirBufferGpu(buffer);
  }

  function construirGrafoGpu(device, modelo) {
    const capas = modelo.capas;
    const buffers = new Map();
    const ops = [];
    const propios = [];
    let dummy = null;
    const nuevoBuffer = (flotantes, uso) => {
      const buffer = bufferGpu(device, flotantes, uso);
      propios.push(buffer);
      return buffer;
    };
    const getDummy = () => {
      if (!dummy) {
        // El binding 5 (residual) debe existir aunque la capa no lo use;
        // el shader solo lo lee cuando modo == 3.
        dummy = nuevoBuffer(
          1,
          GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_DST,
        );
        device.queue.writeBuffer(dummy, 0, new Float32Array([0]));
      }
      return dummy;
    };
    const addBuf = (nombre, ch, len) => {
      const buf = nuevoBuffer(
        ch * len,
        GPUBufferUsage.STORAGE |
          GPUBufferUsage.COPY_DST |
          GPUBufferUsage.COPY_SRC,
      );
      buffers.set(nombre, { buf, ch, len });
    };
    addBuf("in", 1, LARGO_PERFIL);
    const pesosGpu = obtenerPesosGpu(device, modelo);
    const addConv = (
      entrada,
      salida,
      capaNombre,
      k,
      dil,
      pad,
      stride,
      modo,
      residual,
    ) => {
      const capa = capas[capaNombre];
      if (!capa || !capa.w || !capa.b)
        throw new Error("Falta capa CTC: " + capaNombre);
      const inInfo = buffers.get(entrada);
      const outC = capa.b.length;
      if (outC <= 0 || k <= 0 || capa.w.length % (outC * k) !== 0) {
        throw new Error(
          "Forma de pesos CTC no concuerda con el grafo: " + capaNombre,
        );
      }
      const inCPeso = capa.w.length / (outC * k);
      if (inCPeso !== inInfo.ch) {
        throw new Error(
          "Canales de entrada CTC no concuerdan con el grafo: " + capaNombre,
        );
      }
      const outLen =
        Math.floor((inInfo.len + 2 * pad - dil * (k - 1) - 1) / stride) + 1;
      if (!(outLen > 0) || !(outC > 0)) {
        throw new Error("Geometría CTC inválida en " + capaNombre);
      }
      if (!buffers.has(salida)) addBuf(salida, outC, outLen);
      const outInfo = buffers.get(salida);
      const uni = nuevoBuffer(
        12,
        GPUBufferUsage.UNIFORM | GPUBufferUsage.COPY_DST,
      );
      // Los tres ultimos u32 (r0..r2) reservan el struct a 48 bytes
      // (alineacion de 16 bytes de los uniformes WebGPU).
      const valores = new Uint32Array(12);
      valores.set([
        inInfo.ch,
        outC,
        outLen,
        inInfo.len,
        k,
        dil,
        pad,
        modo,
        stride,
        0,
        0,
        0,
      ]);
      device.queue.writeBuffer(uni, 0, valores);
      const resBuf = residual ? buffers.get(residual).buf : getDummy();
      const bindGroup = device.createBindGroup({
        layout: estadoGpu.layout,
        entries: [
          { binding: 0, resource: { buffer: inInfo.buf } },
          { binding: 1, resource: { buffer: outInfo.buf } },
          { binding: 2, resource: { buffer: pesosGpu[capaNombre].w } },
          { binding: 3, resource: { buffer: pesosGpu[capaNombre].b } },
          { binding: 4, resource: { buffer: uni } },
          { binding: 5, resource: { buffer: resBuf } },
        ],
      });
      ops.push({ bindGroup, len: outLen, out_c: outC });
      return salida;
    };
    addConv("in", "stem0", "stem.0", 7, 1, 3, 1, 1, null);
    let h = addConv("stem0", "stem2", "stem.2", 5, 1, 2, 1, 1, null);
    for (let i = 0; i < N_BLOQUES; i += 1) {
      const dil = DILATACIONES[i];
      const a = "b" + i + "a";
      const b = "b" + i + "b";
      const previo = h;
      addConv(previo, a, `bloques.${i}.conv1`, 5, dil, 2 * dil, 1, 1, null);
      h = addConv(a, b, `bloques.${i}.conv2`, 3, 1, 1, 1, 3, previo);
    }
    h = addConv(h, "down", "down", 3, 1, 1, 2, 0, null);
    for (let i = 0; i < N_BLOQUES; i += 1) {
      const dil = DILATACIONES[i];
      const a = "c" + i + "a";
      const b = "c" + i + "b";
      const previo = h;
      addConv(previo, a, `bloques2.${i}.conv1`, 5, dil, 2 * dil, 1, 1, null);
      h = addConv(a, b, `bloques2.${i}.conv2`, 3, 1, 1, 1, 3, previo);
    }
    addConv(h, "head", "head", 1, 1, 0, 1, 0, null);
    const outInfo = buffers.get("head");
    if (outInfo.len !== PASOS_CTC) {
      throw new Error(
        "El grafo CTC debe producir T=" +
          PASOS_CTC +
          "; produjo " +
          outInfo.len,
      );
    }
    return {
      ops,
      buffers: propios,
      inBuf: buffers.get("in").buf,
      outBuf: outInfo.buf,
      outSize: outInfo.ch * outInfo.len,
      T: outInfo.len,
    };
  }

  function construirGrafoGpuConLimpieza(device, modelo) {
    const buffersAntes = new Set(estadoGpu.buffers);
    try {
      return construirGrafoGpu(device, modelo);
    } catch (err) {
      // Libera solo los buffers creados en este intento para no invalidar
      // grafos/pesos de otros modelos ya construidos.
      for (const buffer of Array.from(estadoGpu.buffers)) {
        if (!buffersAntes.has(buffer)) destruirBufferGpu(buffer);
      }
      estadoGpu.pesos.delete(modelo);
      throw err;
    }
  }

  function enColaGpu(tarea) {
    const promesa = estadoGpu.cola.catch(() => undefined).then(tarea);
    estadoGpu.cola = promesa.then(
      () => undefined,
      () => undefined,
    );
    return promesa;
  }

  async function inferirGpu(modelo, perfil) {
    const epoch = estadoGpu.epoch;
    if (!(await prepararGpu())) throw new Error("WebGPU no disponible");
    if (epoch !== estadoGpu.epoch) {
      const cancelada = new Error("Inferencia CTC cancelada por liberación");
      cancelada.cancelada = true;
      throw cancelada;
    }
    const device = estadoGpu.device;
    const pipeline = estadoGpu.pipeline;
    if (!device || !pipeline) throw new Error("WebGPU no disponible");
    if (!estadoGpu.grafos.has(modelo)) {
      estadoGpu.grafos.set(
        modelo,
        construirGrafoGpuConLimpieza(device, modelo),
      );
    }
    const grafo = estadoGpu.grafos.get(modelo);
    if (grafo.T !== PASOS_CTC) {
      throw new Error("Longitud T inesperada en el grafo CTC: " + grafo.T);
    }
    const staging = registrarBufferGpu(
      device.createBuffer({
        size: Math.max(16, grafo.outSize * 4),
        usage: GPUBufferUsage.MAP_READ | GPUBufferUsage.COPY_DST,
      }),
    );
    let mapeado = false;
    let copia = null;
    let errorMapa = null;
    let promesaMapa = null;
    let mapeadoOk = null;
    try {
      device.queue.writeBuffer(grafo.inBuf, 0, perfil);
      const encoder = device.createCommandEncoder({ label: "lector-ctc" });
      for (const op of grafo.ops) {
        const pass = encoder.beginComputePass();
        pass.setPipeline(pipeline);
        pass.setBindGroup(0, op.bindGroup);
        pass.dispatchWorkgroups(Math.ceil(op.len / 64), op.out_c, 1);
        pass.end();
      }
      encoder.copyBufferToBuffer(
        grafo.outBuf,
        0,
        staging,
        0,
        grafo.outSize * 4,
      );
      device.queue.submit([encoder.finish()]);
      promesaMapa = staging.mapAsync(GPUMapMode.READ);
      mapeadoOk = await conTiempo(
        promesaMapa.then(() => true),
        5000,
        false,
      );
      if (!mapeadoOk)
        throw new Error("Tiempo agotado al leer el resultado WebGPU");
      mapeado = true;
      const lectura = staging.getMappedRange(0, grafo.outSize * 4).slice(0);
      if (!lectura || lectura.byteLength !== grafo.outSize * 4) {
        throw new Error("Lectura WebGPU CTC incompleta");
      }
      const vista = new Float32Array(lectura);
      for (let i = 0; i < vista.length; i += 1) {
        if (!Number.isFinite(vista[i])) {
          throw new Error("Logits WebGPU CTC no finitos");
        }
      }
      copia = lectura;
    } catch (err) {
      errorMapa = err;
    } finally {
      if (mapeado) {
        try {
          staging.unmap();
        } catch (err) {
          // Ya desmapeado o dispositivo perdido.
        }
        destruirBufferGpu(staging);
      } else if (promesaMapa && mapeadoOk === false) {
        estadoGpu.buffers.delete(staging);
        const destruir = () => {
          try {
            if (typeof staging.destroy === "function") staging.destroy();
          } catch (err) {
            // El dispositivo ya puede estar perdido.
          }
        };
        promesaMapa
          .then(
            () => {
              try {
                staging.unmap();
              } catch (err) {
                /* ya desmapeado */
              }
            },
            () => {},
          )
          .then(destruir, destruir);
      } else {
        if (promesaMapa) promesaMapa.catch(() => {});
        destruirBufferGpu(staging);
      }
    }
    if (errorMapa) {
      estadoGpu.grafos.delete(modelo);
      destruirGrafoGpu(grafo);
      throw errorMapa;
    }
    const logits = new Float32Array(copia);
    return {
      logp: logSoftmaxDesdeLogits(logits, CLASES, PASOS_CTC),
      T: PASOS_CTC,
    };
  }

  async function fetchConTiempo(url, ms) {
    if (typeof AbortController !== "function")
      return fetch(url, { cache: "no-store" });
    const control = new AbortController();
    const temporizador = setTimeout(() => control.abort(), ms);
    try {
      return await fetch(url, { signal: control.signal, cache: "no-store" });
    } finally {
      clearTimeout(temporizador);
    }
  }

  async function cargar() {
    if (modelosCargados) return modelosCargados;
    if (promesaCarga) return promesaCarga;
    const gen = generacion;
    const promesa = Promise.all(
      obtenerUrls().map(async (u) => {
        const [rm, rb] = await Promise.all([
          fetchConTiempo(u.meta, 15000),
          fetchConTiempo(u.bin, 15000),
        ]);
        if (!rm.ok || !rb.ok) {
          const fallida = !rm.ok ? rm : rb;
          try {
            if (
              fallida &&
              fallida.body &&
              typeof fallida.body.cancel === "function"
            ) {
              fallida.body.cancel().catch(() => {});
            }
          } catch (err) {
            // El cuerpo ya se consumió o no se puede cancelar.
          }
          throw new Error(
            "No se pudo cargar el modelo CTC (HTTP " +
              rm.status +
              "/" +
              rb.status +
              "): " +
              u.meta,
          );
        }
        const meta = await rm.json();
        if (!meta || meta.arch !== "LectorCTC1D") {
          throw new Error(
            "Arquitectura CTC desconocida: " + (meta && meta.arch),
          );
        }
        const buffer = await rb.arrayBuffer();
        if (!meta.sha256 || !/^[0-9a-f]{64}$/i.test(String(meta.sha256))) {
          throw new Error(
            "Modelo CTC sin sha256 válido en metadatos: " + u.meta,
          );
        }
        if (
          typeof crypto === "undefined" ||
          !crypto.subtle ||
          typeof crypto.subtle.digest !== "function"
        ) {
          throw new Error(
            "No se puede verificar la integridad del modelo CTC: crypto.subtle no disponible",
          );
        }
        const digerido = await crypto.subtle.digest("SHA-256", buffer);
        const hex = Array.from(new Uint8Array(digerido))
          .map((b) => b.toString(16).padStart(2, "0"))
          .join("");
        if (hex !== String(meta.sha256).toLowerCase()) {
          throw new Error("Hash del modelo CTC no coincide: " + u.meta);
        }
        return [u.clave, leerPesos(meta, buffer)];
      }),
    )
      .then((pares) => {
        if (gen !== generacion) {
          const cancelada = new Error(
            "Carga CTC cancelada por cambio de generación",
          );
          cancelada.cancelada = true;
          throw cancelada;
        }
        const salida = {};
        for (const [clave, modelo] of pares) salida[clave] = modelo;
        modelosCargados = salida;
        return salida;
      })
      .catch((err) => {
        if (promesaCarga === promesa) promesaCarga = null;
        throw err;
      });
    promesaCarga = promesa;
    return promesa;
  }

  function liberar() {
    if (
      !modelosCargados &&
      !promesaCarga &&
      !estadoGpu.device &&
      estadoGpu.buffers.size === 0 &&
      !estadoGpu.probado
    ) {
      return;
    }
    generacion += 1;
    modelosCargados = null;
    promesaCarga = null;
    const buffersViejos = Array.from(estadoGpu.buffers);
    estadoGpu.buffers.clear();
    estadoGpu.grafos = new WeakMap();
    estadoGpu.pesos = new WeakMap();
    estadoGpu.epoch += 1;
    const colaVieja = estadoGpu.cola;
    estadoGpu.cola = Promise.resolve();
    const destruir = () => {
      for (const buffer of buffersViejos) {
        try {
          if (buffer && typeof buffer.destroy === "function") buffer.destroy();
        } catch (err) {
          // El buffer ya puede estar destruido o el dispositivo perdido.
        }
      }
    };
    Promise.resolve(colaVieja).then(destruir, destruir);
    estadoGpu.probado = false;
    estadoGpu.disponible = false;
    estadoGpu.roto = false;
    estadoGpu.fallos = 0;
    estadoGpu.bloqueadoHasta = 0;
    estadoGpu.sinSoporte = false;
    promesaPrepararGpu = null;
    estadoGpu.device = null;
    estadoGpu.pipeline = null;
    estadoGpu.layout = null;
  }

  function leerEnCpu(modelos, normalizado, op) {
    const lecturaB = candidatoDeModelo(modelos.b, normalizado, op);
    const lecturaD = candidatoDeModelo(modelos.d, normalizado, op);
    return politica(lecturaB, lecturaD, op.umbral);
  }

  // Lanza Error si `perfil` no tiene 640 muestras o contiene valores no
  // numéricos; `escaneo_barras.js` captura la excepción por banda.
  function leerPerfil(perfil, opciones) {
    if (!modelosCargados) return null;
    return leerEnCpu(modelosCargados, normalizar(perfil), opciones || {});
  }

  // Serializa todas las lecturas (GPU y CPU) para no solapar inferencias;
  // `estadoGpu.cola` sigue protegiendo llamadas directas a `inferirGpu`.
  let colaLector = Promise.resolve();
  function enColaLector(tarea) {
    const promesa = colaLector.catch(() => undefined).then(tarea);
    colaLector = promesa.then(
      () => undefined,
      () => undefined,
    );
    return promesa;
  }

  async function leerPerfilAsync(perfil, opciones) {
    return enColaLector(() => leerPerfilInternoAsync(perfil, opciones));
  }

  async function leerPerfilInternoAsync(perfil, opciones) {
    const gen = generacion;
    if (!modelosCargados) {
      try {
        await cargar();
      } catch (err) {
        return null;
      }
    }
    if (gen !== generacion || !modelosCargados) return null;
    const modelos = modelosCargados;
    const op = opciones || {};
    const normalizado = normalizar(perfil);
    if (await prepararGpu()) {
      if (gen !== generacion || !modelosCargados) return null;
      const epochGpu = estadoGpu.epoch;
      const deviceGpu = estadoGpu.device;
      let lecturasGpu = null;
      try {
        lecturasGpu = await enColaGpu(async () => {
          const rl = async (clave) => {
            if (gen !== generacion) return null;
            const inf = await inferirGpu(modelos[clave], normalizado);
            try {
              const res = decodificarBeam(inf.logp, inf.T, op);
              if (!res) return null;
              if (
                typeof op.validador === "function" &&
                !op.validador(res.texto)
              )
                return null;
              return res;
            } catch (err) {
              console.warn(
                "Decodificación/validación CTC falló:",
                err && err.message ? err.message : String(err),
              );
              return null;
            }
          };
          return { b: await rl("b"), d: await rl("d") };
        });
      } catch (err) {
        if (gen !== generacion || !modelosCargados || (err && err.cancelada))
          return null;
        console.warn(
          "Inferencia WebGPU del lector CTC falló; se usa CPU:",
          err && err.message ? err.message : String(err),
        );
        marcarFalloGpu(epochGpu, deviceGpu);
      }
      if (lecturasGpu) {
        if (gen !== generacion) return null;
        return politica(lecturasGpu.b, lecturasGpu.d, op.umbral);
      }
    }
    if (gen !== generacion) return null;
    return leerEnCpu(modelos, normalizado, op);
  }

  function informacion() {
    return {
      backend: estadoGpu.disponible ? "webgpu" : "js",
      gpu: estadoGpu.disponible,
      workers: 0,
    };
  }

  // `cargar()` resuelve `{ b, d }` con `{ meta, capas, c }` por modelo (o lanza
  // error con `cancelada=true` si cambió la generación). `leerPerfil()` y
  // `leerPerfilAsync()` resuelven `null` o `{ texto, puntaje, acuerdo }`; si
  // hay modelos cargados, lanzan Error cuando el perfil no tiene 640 muestras,
  // contiene valores no numéricos o es una señal plana (con `abstencion=true`
  // en este último caso), y neutralizan NaN/infinito a 0 antes de calcular
  // percentiles (documentado en `normalizar`). Sin modelos devuelven null.
  // `escaneo_barras.js` captura la excepción por banda. Ese es el contrato.
  const api = {
    UMBRAL_CONFIANZA,
    cargar,
    informacion,
    liberar,
    leerPerfil,
    leerPerfilAsync,
    prepararGpu,
    // API interna para pruebas y utilidades del propio paquete; no es un
    // contrato estable para consumidores externos.
    _privado: {
      leerPesos,
      normalizar,
      inferir,
      inferirGpu,
      decodificarBeam,
      politica,
      candidatoDeModelo,
      textoDeSeq,
      logSoftmaxDesdeLogits,
    },
  };
  if (typeof window !== "undefined") window.LectorCTC = api;
  else if (typeof self !== "undefined") self.LectorCTC = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})();
