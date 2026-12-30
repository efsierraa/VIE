// Banco de estabilización de imagen para el lector de códigos.
// Simula temblor de mano (tremor fisiológico ~9–11 Hz + deriva lenta), desenfoque
// de movimiento durante la exposición, textura de fondo y ruido de sensor.
// Salida por configuración: `ok` es el número de ráfagas con lectura exacta por
// consenso de >=2 filas; el TOTAL final añade `falso` (Code128 válido con otro
// texto) y `fallo`. El denominador común se imprime en la línea TOTAL.
// Uso: bun scripts/restauracion/bench_estabilizacion.js
"use strict";

const path = require("path");
const RAIZ = path.resolve(__dirname, "../..");
if (!global.window || !global.window.EscaneoBarras) {
  global.window = global.window || {};
  require(path.join(RAIZ, "app/static/js/escaneo_barras.js"));
}
const util = window.EscaneoBarras && window.EscaneoBarras.utilidades;
if (
  !util ||
  typeof util.decodificarCode128 !== "function" ||
  typeof util.calidadCode128 !== "function"
) {
  throw new Error(
    "bench_estabilizacion: EscaneoBarras.utilidades no expone decodificarCode128/calidadCode128",
  );
}
// Patrón Code128 de la guía JTC000282490061 (200 módulos, usado en los
// cuadros sintéticos). Es el mismo que usan las pruebas del lector.
const PATRON =
  "11010000100101101110001101110001010001000110100111011001001110110010011101100110011100101110100110011001110010110010011101110010110010011101100100111011001100111010010011100110110001010001100011101011";
const TEXTO = "JTC000282490061";
const W = 640;
const H = 360;
const BANDA_Y0 = 118;
const BANDA_ALTO = 124;
const ROI = Object.freeze({
  x0: Math.floor(W * 0.06),
  x1: Math.ceil(W * 0.94),
  y0: Math.floor(H * 0.22),
  y1: Math.ceil(H * 0.78),
});
const RADIO_BASE = Math.max(2, Math.round(W / 200));
const OPCIONES_DECODE = Object.freeze([
  { radio: RADIO_BASE, factor: 0.94 },
  { radio: RADIO_BASE, factor: 0.97 },
  { radio: Math.max(2, Math.round(RADIO_BASE * 0.5)), factor: 0.94 },
  { radio: Math.max(2, Math.round(RADIO_BASE * 1.5)), factor: 0.94 },
  { radio: Math.max(2, Math.round(RADIO_BASE * 2)), factor: 0.94 },
  { radio: RADIO_BASE, factor: 0.9 },
]);

function limitar(v, a, b) {
  return v < a ? a : v > b ? b : v;
}

function azar32(semilla) {
  let s = semilla >>> 0;
  return () => {
    s += 0x6d2b79f5;
    let t = s;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function gaussiana(rng) {
  let u = 0;
  let v = 0;
  while (u === 0) u = rng();
  while (v === 0) v = rng();
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
}

function crearFondo(rng, texturado) {
  const base = new Float32Array(W * H);
  const faseA = rng() * 10;
  const faseB = rng() * 10;
  for (let y = 0; y < H; y += 1) {
    for (let x = 0; x < W; x += 1) {
      let v = 168 + 9 * Math.sin(x / 90 + faseA) + 7 * Math.cos(y / 70 + faseB);
      if (texturado) {
        v +=
          22 * Math.sin(x / 17 + y / 23 + faseA * 2) * Math.cos(y / 29 - faseB);
        v += 14 * Math.sin(x / 7 - y / 11 + faseB * 3);
        const tileX = (x * 7 + y * 3) % 97;
        const tileY = (x * 3 + y * 5) % 83;
        if (tileX < 14 && tileY < 19) v -= 38;
        if (tileX > 70 && tileY > 55 && tileY < 70) v += 34;
      }
      base[y * W + x] = v + (rng() - 0.5) * 6;
    }
  }
  return base;
}

function crearCuadroLimpio(modulo, fase, texturado = true) {
  const semilla = 0x51a7 + Math.round(modulo * 100) + Math.round(fase * 1000);
  // Semillas separadas para fondo y código: cambiar el orden del dibujo no
  // altera el ruido de ninguna de las dos capas.
  const base = crearFondo(azar32(semilla), texturado);
  const rng = azar32(semilla + 0x9e3779b9);
  const anchoCodigo = PATRON.length * modulo;
  const x0 = Math.round((W - anchoCodigo) / 2);
  const margenX = 22;
  const margenY = 34;
  for (
    let y = BANDA_Y0 - margenY;
    y < BANDA_Y0 + BANDA_ALTO + margenY;
    y += 1
  ) {
    if (y < 0 || y >= H) continue;
    const desde = Math.max(0, x0 - margenX - 20);
    const hasta = Math.min(W, x0 + Math.ceil(anchoCodigo) + margenX + 20);
    for (let x = desde; x < hasta; x += 1) {
      base[y * W + x] = 236 + (rng() - 0.5) * 4;
    }
  }
  for (let i = 0; i < PATRON.length; i += 1) {
    if (PATRON[i] !== "1") continue;
    const desde = x0 + Math.round(i * modulo);
    const hasta = x0 + Math.round((i + 1) * modulo);
    for (let y = BANDA_Y0; y < BANDA_Y0 + BANDA_ALTO; y += 1) {
      for (let x = desde; x < hasta; x += 1) {
        if (x < 0 || x >= W || y < 0 || y >= H) continue;
        base[y * W + x] = 18 + (rng() - 0.5) * 4;
      }
    }
  }
  return base;
}

function muestrearBilineal(base, x, y) {
  if (x < 0 || y < 0 || x > W - 1 || y > H - 1) return 180;
  const x0 = Math.floor(x);
  const y0 = Math.floor(y);
  const x1 = Math.min(W - 1, x0 + 1);
  const y1 = Math.min(H - 1, y0 + 1);
  const fx = x - x0;
  const fy = y - y0;
  const a = base[y0 * W + x0];
  const b = base[y0 * W + x1];
  const c = base[y1 * W + x0];
  const d = base[y1 * W + x1];
  return a + (b - a) * fx + (c - a) * fy + (a - b - c + d) * fx * fy;
}

// Temblor sintético: componente fisiológico de ~9.4/11.3 Hz, deriva lenta de
// 0.45 Hz y un componente vertical menor. Las amplitudes son fracciones de
// `amplitud` (px) para que la rejilla de configuraciones se lea como severidad.
function posicion(t, amplitud, fase) {
  const tremor =
    0.72 * Math.sin(2 * Math.PI * 9.4 * t + fase) +
    0.28 * Math.sin(2 * Math.PI * 11.3 * t + fase * 1.7 + 0.8);
  const lento = 0.35 * Math.sin(2 * Math.PI * 0.45 * t + fase * 0.6);
  const dx = amplitud * (tremor + lento);
  const dy =
    amplitud *
    (0.55 * Math.sin(2 * Math.PI * 10.1 * t + fase * 2.1) +
      0.25 * Math.sin(2 * Math.PI * 0.8 * t + fase * 0.4));
  return { dx, dy };
}

function capturar(base, t, cfg, rng) {
  const sub = 5;
  const exp = cfg.exposicionMs / 1000;
  const salida = new Float32Array(W * H);
  for (let k = 0; k < sub; k += 1) {
    const tt = t + ((k + 0.5) / sub - 0.5) * exp;
    const { dx, dy } = posicion(tt, cfg.amplitud, cfg.fase);
    for (let y = 0; y < H; y += 1) {
      const fila = y * W;
      for (let x = 0; x < W; x += 1) {
        salida[fila + x] += muestrearBilineal(base, x - dx, y - dy);
      }
    }
  }
  const cuadro = new Uint8Array(W * H);
  const sigma = cfg.ruido || 0;
  for (let i = 0; i < cuadro.length; i += 1) {
    const valor = salida[i] / sub + (sigma ? gaussiana(rng) * sigma : 0);
    cuadro[i] = Math.round(limitar(valor, 0, 255));
  }
  return cuadro;
}

// --- Estabilización -----------------------------------------------------

function nitidez(cuadro, roi = ROI) {
  if (!roi || typeof roi !== "object") roi = ROI;
  let suma = 0;
  let n = 0;
  for (let y = roi.y0; y < roi.y1; y += 3) {
    const base = y * W;
    for (let x = roi.x0 + 2; x < roi.x1 - 2; x += 3) {
      suma +=
        Math.abs(cuadro[base + x + 1] - cuadro[base + x - 1]) +
        Math.abs(cuadro[base + x + W] - cuadro[base + x - W]);
      n += 1;
    }
  }
  return n ? suma / n : 0;
}

function promedioSimple(cuadros) {
  const salida = new Uint8Array(W * H);
  const n = cuadros.length;
  for (let i = 0; i < salida.length; i += 1) {
    let s = 0;
    for (let k = 0; k < n; k += 1) s += cuadros[k][i];
    salida[i] = Math.round(s / n);
  }
  return salida;
}

function reducir(cuadro, factor) {
  const w = Math.floor(W / factor);
  const h = Math.floor(H / factor);
  const salida = new Float32Array(w * h);
  const inv = 1 / (factor * factor);
  for (let y = 0; y < h; y += 1) {
    const fy = y * factor;
    for (let x = 0; x < w; x += 1) {
      const fx = x * factor;
      let s = 0;
      for (let dy = 0; dy < factor; dy += 1) {
        const base = (fy + dy) * W + fx;
        for (let dx = 0; dx < factor; dx += 1) s += cuadro[base + dx];
      }
      salida[y * w + x] = s * inv;
    }
  }
  return { datos: salida, w, h };
}

// Nivel grueso para SAD: rejilla dispersa sobre el marco.
function crearRejilla(w, h, paso) {
  const puntos = [];
  const mx = Math.floor(w * 0.08);
  const my = Math.floor(h * 0.08);
  for (let y = my; y < h - my; y += paso) {
    for (let x = mx; x < w - mx; x += paso) puntos.push(y * w + x);
  }
  return puntos;
}

function bloquesGruesos(refRed, objRed, radioNivel, rejilla) {
  const w = refRed.w;
  const h = refRed.h;
  const ref = refRed.datos;
  const obj = objRed.datos;
  const radio = Math.max(
    1,
    Math.min(radioNivel, Math.floor(Math.min(w, h) / 2)),
  );
  let mejor = Infinity;
  let bx = 0;
  let by = 0;
  for (let dy = -radio; dy <= radio; dy += 1) {
    for (let dx = -radio; dx <= radio; dx += 1) {
      let suma = 0;
      let n = 0;
      for (let i = 0; i < rejilla.length; i += 1) {
        const p = rejilla[i];
        const x = p % w;
        const y = (p - x) / w;
        const xx = x + dx;
        const yy = y + dy;
        if (xx < 0 || xx >= w || yy < 0 || yy >= h) continue;
        const d = ref[p] - obj[yy * w + xx];
        suma += d < 0 ? -d : d;
        n += 1;
      }
      if (!n) continue;
      const costo = suma / n;
      if (costo < mejor) {
        mejor = costo;
        bx = dx;
        by = dy;
      }
    }
  }
  const encontrado = Number.isFinite(mejor);
  return { x: bx, y: by, costo: encontrado ? mejor : Infinity, encontrado };
}

function gradientesReducidos(red, factor = 1) {
  const w = red.w;
  const h = red.h;
  const datos = red.datos;
  const gx = new Float32Array(w * h);
  const gy = new Float32Array(w * h);
  const escala = factor * 0.5;
  for (let y = 1; y < h - 1; y += 1) {
    for (let x = 1; x < w - 1; x += 1) {
      const p = y * w + x;
      gx[p] = (datos[p + 1] - datos[p - 1]) * escala;
      gy[p] = (datos[p + w] - datos[p - w]) * escala;
    }
  }
  return { gx, gy };
}

function refinarLK(
  refRed,
  objRed,
  objGrad,
  inicialX,
  inicialY,
  iteraciones = 5,
) {
  const w = refRed.w;
  const h = refRed.h;
  const ref = refRed.datos;
  const obj = objRed.datos;
  const gxMap = objGrad.gx;
  const gyMap = objGrad.gy;
  const mx = Math.floor(w * 0.06);
  const my = Math.floor(h * 0.06);
  let sx = inicialX;
  let sy = inicialY;
  const paso = 2;
  for (let iter = 0; iter < iteraciones; iter += 1) {
    let gxx = 0;
    let gxy = 0;
    let gyy = 0;
    let gxt = 0;
    let gyt = 0;
    let n = 0;
    for (let y = my; y < h - my; y += paso) {
      for (let x = mx; x < w - mx; x += paso) {
        const ox = x + sx;
        const oy = y + sy;
        if (ox < 1 || oy < 1 || ox > w - 2 || oy > h - 2) continue;
        const x0 = Math.floor(ox);
        const y0 = Math.floor(oy);
        const fx = ox - x0;
        const fy = oy - y0;
        const base = y0 * w + x0;
        const a = obj[base];
        const b = obj[base + 1];
        const c = obj[base + w];
        const e = obj[base + w + 1];
        const valor =
          a + (b - a) * fx + (c - a) * fy + (a - b - c + e) * fx * fy;
        const ga = gxMap[base];
        const gb = gxMap[base + 1];
        const gc = gxMap[base + w];
        const ge = gxMap[base + w + 1];
        const gx =
          ga + (gb - ga) * fx + (gc - ga) * fy + (ga - gb - gc + ge) * fx * fy;
        const ha = gyMap[base];
        const hb = gyMap[base + 1];
        const hc = gyMap[base + w];
        const he = gyMap[base + w + 1];
        const gy =
          ha + (hb - ha) * fx + (hc - ha) * fy + (ha - hb - hc + he) * fx * fy;
        if (gx * gx + gy * gy < 9) continue;
        const error = ref[y * w + x] - valor;
        gxx += gx * gx;
        gxy += gx * gy;
        gyy += gy * gy;
        gxt += gx * error;
        gyt += gy * error;
        n += 1;
      }
    }
    if (n < 30) break;
    const det = gxx * gyy - gxy * gxy;
    if (Math.abs(det) < 1e-3) break;
    const dx = limitar((gyy * gxt - gxy * gyt) / det, -0.75, 0.75);
    const dy = limitar((gxx * gyt - gxy * gxt) / det, -0.75, 0.75);
    sx += dx;
    sy += dy;
    if (Math.abs(dx) + Math.abs(dy) < 0.003) break;
  }
  return { x: sx, y: sy };
}

// Pirámide fija del banco (640×360): el módulo de producción elige factores
// según el tamaño del cuadro; aquí se fijan para que el experimento y sus
// tiempos sigan siendo comparables entre ejecuciones.
const PIRAMIDE = Object.freeze({ grueso: 4, fino: 2 });
const REJILLA_GRUESA = { clave: "", valor: null };
function prepararPiramide() {
  const w = Math.floor(W / PIRAMIDE.grueso);
  const h = Math.floor(H / PIRAMIDE.grueso);
  const clave = `${w}x${h}`;
  if (REJILLA_GRUESA.valor && REJILLA_GRUESA.clave === clave) return;
  REJILLA_GRUESA.valor = crearRejilla(w, h, 2);
  REJILLA_GRUESA.clave = clave;
}

function prepararReducidos(cuadros) {
  return cuadros.map((c) => {
    const grueso = reducir(c, PIRAMIDE.grueso);
    const fino = reducir(c, PIRAMIDE.fino);
    return { grueso, fino, grad: gradientesReducidos(fino, PIRAMIDE.fino) };
  });
}

// Devuelve el desplazamiento del contenido de `objetivo` respecto de
// `referencia`: `objetivo(x + dx, y + dy)` se parece a `referencia(x, y)`. El
// signo es el mismo que usa `promediar` al muestrear cada cuadro en la referencia.
function estimarDesplazamiento(refRed, objRed, radioPx) {
  prepararPiramide();
  const radioGrueso = Math.max(1, Math.ceil(radioPx / PIRAMIDE.grueso));
  const grueso = bloquesGruesos(
    refRed.grueso,
    objRed.grueso,
    radioGrueso,
    REJILLA_GRUESA.valor,
  );
  if (!grueso.encontrado)
    return { dx: 0, dy: 0, costo: Infinity, encontrado: false };
  const inicialX = (grueso.x * PIRAMIDE.grueso) / PIRAMIDE.fino;
  const inicialY = (grueso.y * PIRAMIDE.grueso) / PIRAMIDE.fino;
  const fino = refinarLK(
    refRed.fino,
    objRed.fino,
    objRed.grad,
    inicialX,
    inicialY,
    5,
  );
  return {
    dx: fino.x * PIRAMIDE.fino,
    dy: fino.y * PIRAMIDE.fino,
    costo: grueso.costo,
    encontrado: true,
  };
}

function promediar(
  cuadros,
  referencia,
  desplazamientos,
  pesos,
  subpixel = false,
) {
  const n = cuadros.length;
  const acum = new Float32Array(W * H);
  const pesosAcum = new Float32Array(W * H);
  for (let k = 0; k < n; k += 1) {
    const peso = pesos[k];
    if (peso <= 0) continue;
    const sx = desplazamientos[k][0];
    const sy = desplazamientos[k][1];
    const cuadro = cuadros[k];
    if (!subpixel) {
      const ix = Math.round(sx);
      const iy = Math.round(sy);
      for (let y = ROI.y0; y < ROI.y1; y += 1) {
        const yy = y + iy;
        if (yy < 0 || yy >= H) continue;
        const base = y * W;
        const baseO = yy * W;
        for (let x = ROI.x0; x < ROI.x1; x += 1) {
          const xx = x + ix;
          if (xx < 0 || xx >= W) continue;
          const p = base + x;
          acum[p] += cuadro[baseO + xx] * peso;
          pesosAcum[p] += peso;
        }
      }
      continue;
    }
    for (let y = ROI.y0; y < ROI.y1; y += 1) {
      for (let x = ROI.x0; x < ROI.x1; x += 1) {
        const px = x + sx;
        const py = y + sy;
        let valor;
        if (px >= 0 && py >= 0 && px <= W - 1 && py <= H - 1) {
          const x0 = Math.floor(px);
          const y0 = Math.floor(py);
          const x1 = Math.min(W - 1, x0 + 1);
          const y1 = Math.min(H - 1, y0 + 1);
          const fx = px - x0;
          const fy = py - y0;
          const a = cuadro[y0 * W + x0];
          const b = cuadro[y0 * W + x1];
          const c = cuadro[y1 * W + x0];
          const d = cuadro[y1 * W + x1];
          valor = a + (b - a) * fx + (c - a) * fy + (a - b - c + d) * fx * fy;
        } else {
          valor = referencia[y * W + x];
        }
        const p = y * W + x;
        acum[p] += valor * peso;
        pesosAcum[p] += peso;
      }
    }
  }
  const salida = new Uint8Array(referencia);
  for (let y = ROI.y0; y < ROI.y1; y += 1) {
    for (let x = ROI.x0; x < ROI.x1; x += 1) {
      const p = y * W + x;
      if (pesosAcum[p] > 0)
        salida[p] = Math.round(limitar(acum[p] / pesosAcum[p], 0, 255));
    }
  }
  return salida;
}

function pesosDe(puntajes, modo) {
  const max = Math.max(...puntajes);
  if (modo === "igual") return puntajes.map(() => 1);
  if (modo === "cuadratico")
    return puntajes.map((s) => Math.pow(Math.max(0.01, s / max), 2));
  const nombreModo = typeof modo === "string" ? modo : "";
  if (nombreModo.startsWith("top")) {
    const k = Number(nombreModo.slice(3)) || 1;
    const orden = puntajes
      .map((s, i) => [s, i])
      .sort((a, b) => b[0] - a[0])
      .slice(0, k)
      .map(([, i]) => i);
    return puntajes.map((_, i) => (orden.includes(i) ? 1 : 0));
  }
  return puntajes.map(() => 1);
}

const TIEMPOS = {};

function medir(nombre, fn) {
  const inicio = process.hrtime.bigint();
  const valor = fn();
  const ms = Number(process.hrtime.bigint() - inicio) / 1e6;
  if (!TIEMPOS[nombre]) TIEMPOS[nombre] = { ms: 0, n: 0 };
  TIEMPOS[nombre].ms += ms;
  TIEMPOS[nombre].n += 1;
  return valor;
}

function crearCandidatos(cuadros, opciones = {}) {
  if (!Array.isArray(cuadros) || cuadros.length === 0) {
    throw new Error("crearCandidatos: sin cuadros");
  }
  const puntajes = medir("evaluar_nitidez", () =>
    cuadros.map((c) => nitidez(c)),
  );
  const refIdx = puntajes.indexOf(Math.max(...puntajes));
  const ref = cuadros[refIdx];
  const radio = Number.isFinite(opciones.radio)
    ? Math.max(1, Math.round(opciones.radio))
    : Math.round(W * 0.03);
  const reducidos = medir("reduccion", () => prepararReducidos(cuadros));
  const desplazamientos = [];
  for (let k = 0; k < cuadros.length; k += 1) {
    if (k === refIdx) {
      desplazamientos.push([0, 0]);
      continue;
    }
    const est = medir("registro_par", () =>
      estimarDesplazamiento(reducidos[refIdx], reducidos[k], radio),
    );
    desplazamientos.push(est.encontrado ? [est.dx, est.dy] : [0, 0]);
  }
  // Los desplazamientos se miden respecto de la referencia y se aplican tal
  // cual: `cuadro(x + dx, y + dy)` se muestrea en las coordenadas de la referencia.
  const armar = (pesos, subpixel = false) =>
    promediar(cuadros, ref, desplazamientos, pesos, subpixel);
  const igual = medir("alineado_medio", () =>
    armar(pesosDe(puntajes, "igual")),
  );
  const cuadratico = medir("alineado_ponderado", () =>
    armar(pesosDe(puntajes, "cuadratico")),
  );
  const top2 = medir("alineado_top2", () => armar(pesosDe(puntajes, "top2")));
  const alineadoSubpixel = medir("alineado_subpixel", () =>
    armar(pesosDe(puntajes, "cuadratico"), true),
  );
  // Se compara la nitidez en el interior del ROI, lejos de la costura entre la
  // fusión y la referencia, igual que hace el módulo de producción.
  let margen = 1;
  for (let k = 0; k < desplazamientos.length; k += 1) {
    margen = Math.max(
      margen,
      Math.ceil(Math.abs(desplazamientos[k][0])),
      Math.ceil(Math.abs(desplazamientos[k][1])),
    );
  }
  let roiNitidez = ROI;
  if (ROI.x1 - ROI.x0 > margen * 2 && ROI.y1 - ROI.y0 > margen * 2) {
    roiNitidez = {
      x0: ROI.x0 + margen,
      y0: ROI.y0 + margen,
      x1: ROI.x1 - margen,
      y1: ROI.y1 - margen,
    };
  }
  const elegido = medir("alineado_selector", () =>
    nitidez(cuadratico, roiNitidez) >= nitidez(ref, roiNitidez) * 1.02
      ? cuadratico
      : ref,
  );
  return {
    crudo: cuadros[cuadros.length - 1],
    promedio: medir("promedio", () => promedioSimple(cuadros)),
    nitido: ref,
    alineado_medio: igual,
    alineado_ponderado: cuadratico,
    alineado_top2: top2,
    alineado_subpixel: alineadoSubpixel,
    alineado_selector: elegido,
    _desplazamientos: desplazamientos,
    _puntajes: puntajes,
  };
}

// --- FBA 1D por fila (candidato de comparación) -------------------------

function fft(re, im, inverso) {
  const n = re.length;
  let j = 0;
  for (let i = 1; i < n; i += 1) {
    let bit = n >> 1;
    for (; j & bit; bit >>= 1) j ^= bit;
    j ^= bit;
    if (i < j) {
      let t = re[i];
      re[i] = re[j];
      re[j] = t;
      t = im[i];
      im[i] = im[j];
      im[j] = t;
    }
  }
  for (let len = 2; len <= n; len <<= 1) {
    const ang = ((2 * Math.PI) / len) * (inverso ? 1 : -1);
    const wr = Math.cos(ang);
    const wi = Math.sin(ang);
    for (let i = 0; i < n; i += len) {
      let cr = 1;
      let ci = 0;
      for (let k = 0; k < len / 2; k += 1) {
        const ur = re[i + k];
        const ui = im[i + k];
        const vr = re[i + k + len / 2] * cr - im[i + k + len / 2] * ci;
        const vi = re[i + k + len / 2] * ci + im[i + k + len / 2] * cr;
        re[i + k] = ur + vr;
        im[i + k] = ui + vi;
        re[i + k + len / 2] = ur - vr;
        im[i + k + len / 2] = ui - vi;
        const ncr = cr * wr - ci * wi;
        ci = cr * wi + ci * wr;
        cr = ncr;
      }
    }
  }
  if (inverso) {
    for (let i = 0; i < n; i += 1) {
      re[i] /= n;
      im[i] /= n;
    }
  }
}

function filaFba(cuadros, y, potencia) {
  const N = 1 << Math.ceil(Math.log2(Math.max(2, W)));
  const sumR = new Float64Array(N);
  const sumI = new Float64Array(N);
  const sumW = new Float64Array(N);
  for (const cuadro of cuadros) {
    const re = new Float64Array(N);
    const im = new Float64Array(N);
    const base = y * W;
    let media = 0;
    for (let x = 0; x < W; x += 1) media += cuadro[base + x];
    media /= W;
    for (let x = 0; x < W; x += 1) re[x] = cuadro[base + x] - media;
    fft(re, im, false);
    for (let k = 0; k < N; k += 1) {
      const mag = Math.sqrt(re[k] * re[k] + im[k] * im[k]);
      const peso = Math.pow(mag + 1e-9, potencia);
      sumR[k] += re[k] * peso;
      sumI[k] += im[k] * peso;
      sumW[k] += peso;
    }
  }
  const re = new Float64Array(N);
  const im = new Float64Array(N);
  for (let k = 0; k < N; k += 1) {
    re[k] = sumR[k] / sumW[k];
    im[k] = sumI[k] / sumW[k];
  }
  fft(re, im, true);
  let media = 0;
  for (let x = 0; x < W; x += 1) media += re[x];
  media /= W;
  const fila = new Float32Array(W);
  for (let x = 0; x < W; x += 1) fila[x] = re[x] + media;
  return fila;
}

// Decodifica cinco filas del código con la misma familia de configuraciones
// del lector y exige consenso de al menos dos filas. Cada fila se queda con
// su lectura de mejor calidad (menor costo normalizado), como en el lector.
function leerMejorFila(fila) {
  let mejor = null;
  let mejorCalidad = -1;
  for (const opciones of OPCIONES_DECODE) {
    const r = util.decodificarCode128(fila, opciones);
    if (!r || !r.texto) continue;
    const calidad = util.calidadCode128(r.costo, r.simbolos);
    if (calidad > mejorCalidad) {
      mejorCalidad = calidad;
      mejor = r;
    }
  }
  return mejor ? mejor.texto : null;
}

function evaluarConsenso(textos) {
  const cuentas = new Map();
  for (const texto of textos) {
    if (!texto) continue;
    cuentas.set(texto, (cuentas.get(texto) || 0) + 1);
  }
  let exacto = 0;
  let peor = 0;
  // Solo se usan los conteos; un empate con texto incorrecto se clasifica como
  // falso sin depender del orden de inserción del Map.
  for (const [texto, n] of cuentas) {
    if (texto === TEXTO) exacto = n;
    else if (n > peor) peor = n;
  }
  if (exacto >= 2 && exacto > peor) return "ok";
  // El empate exacto/incorrecto se clasifica como fallo (el lector real
  // descarta la lectura en elegirGanador); solo un texto incorrecto con más
  // filas que el exacto y al menos dos filas cuenta como falso.
  if (peor >= 2 && peor > exacto) return "falso";
  return "fallo";
}

function posicionesFilas() {
  const ys = [];
  for (let f = 0; f < 5; f += 1) {
    ys.push(BANDA_Y0 + Math.round(BANDA_ALTO * (0.2 + 0.15 * f)));
  }
  return ys;
}

function filasDeCuadro(cuadro) {
  const filas = [];
  for (const y of posicionesFilas()) {
    const fila = new Float32Array(W);
    const base = y * W;
    for (let x = 0; x < W; x += 1) fila[x] = cuadro[base + x];
    filas.push(fila);
  }
  return filas;
}

function decodificarCuadro(cuadro) {
  return evaluarConsenso(filasDeCuadro(cuadro).map(leerMejorFila));
}

function decodificarCuadroFba(cuadros, potencia = 2) {
  const textos = posicionesFilas().map((y) =>
    leerMejorFila(filaFba(cuadros, y, potencia)),
  );
  return evaluarConsenso(textos);
}

function simular(cfg, opciones = {}) {
  for (const campo of ["modulo", "amplitud", "exposicionMs"]) {
    if (!Number.isFinite(cfg && cfg[campo])) {
      throw new Error(`simular: falta ${campo} numérico en la configuración`);
    }
  }
  const rng = azar32(cfg.semilla || 12345);
  const base = crearCuadroLimpio(
    cfg.modulo,
    cfg.fase || 0.3,
    cfg.texturado !== false,
  );
  const intentos = Math.max(
    1,
    Math.floor(Number.isFinite(opciones.intentos) ? opciones.intentos : 25),
  );
  const ventana = Math.max(
    1,
    Math.min(
      intentos,
      Math.floor(Number.isFinite(opciones.ventana) ? opciones.ventana : 3),
    ),
  );
  if (intentos <= ventana)
    throw new Error("simular: intentos debe ser mayor que ventana");
  const fps = Math.max(
    1,
    Math.floor(Number.isFinite(opciones.fps) ? opciones.fps : 30),
  );
  const inicial = Math.max(
    ventana,
    Math.min(
      intentos - 1,
      Math.floor(Number.isFinite(opciones.inicial) ? opciones.inicial : 4),
    ),
  );
  const intervaloIntento = 0.15;
  const cuadrosTotales =
    Math.ceil(intentos * intervaloIntento * fps) + ventana + 1;
  const fotogramas = [];
  for (let i = 0; i < cuadrosTotales; i += 1) {
    fotogramas.push(capturar(base, i / fps, cfg, rng));
  }
  const conteo = {};
  const nombres = opciones.nombres || [
    "crudo",
    "promedio",
    "nitido",
    "alineado_medio",
    "alineado_ponderado",
    "alineado_top2",
    "alineado_subpixel",
    "alineado_selector",
  ];
  if (nombres.includes("fba") && !opciones.conFba) {
    throw new Error('simular: "fba" en nombres requiere conFba: true');
  }
  const nombresCandidatos = nombres.filter((nombre) => nombre !== "fba");
  const anotar = (nombre, lectura) => {
    if (!conteo[nombre]) conteo[nombre] = { ok: 0, falso: 0, fallo: 0 };
    conteo[nombre][lectura] += 1;
  };
  // `cuadrosTotales` incluye `ventana + 1` de margen: el índice de cada intento
  // siempre deja una ventana completa de `ventana` fotogramas.
  for (let k = inicial; k < intentos; k += 1) {
    const indice = Math.max(
      ventana - 1,
      Math.min(cuadrosTotales - 1, Math.round(k * intervaloIntento * fps)),
    );
    const ring = fotogramas.slice(indice - ventana + 1, indice + 1);
    const salidas = crearCandidatos(ring, { radio: opciones.radio });
    for (const nombre of nombresCandidatos)
      anotar(nombre, decodificarCuadro(salidas[nombre]));
    if (opciones.conFba) anotar("fba", decodificarCuadroFba(ring, 2));
  }
  return conteo;
}

function tiemposPorRafaga() {
  const linea = {};
  for (const [nombre, dato] of Object.entries(TIEMPOS)) {
    if (dato.n > 0) linea[nombre] = Number((dato.ms / dato.n).toFixed(3));
  }
  return linea;
}

if (require.main === module) {
  const configuraciones = [];
  for (const texturado of [true, false]) {
    for (const modulo of [1.6, 2.0, 2.4]) {
      for (const amplitud of [2, 4, 6]) {
        for (const exposicionMs of [8, 24]) {
          configuraciones.push({
            modulo,
            amplitud,
            exposicionMs,
            ruido: 4,
            fase: 0.3,
            texturado,
          });
        }
      }
    }
  }
  const total = {};
  const nombres = [
    "crudo",
    "promedio",
    "nitido",
    "alineado_medio",
    "alineado_ponderado",
    "alineado_top2",
    "alineado_subpixel",
    "alineado_selector",
    "fba",
  ];
  const t0 = Date.now();
  for (const cfg of configuraciones) {
    const r = simular(cfg, {
      intentos: 25,
      inicial: 4,
      ventana: 3,
      fps: 30,
      conFba: true,
      nombres,
    });
    for (const nombre of Object.keys(r)) {
      if (!total[nombre]) total[nombre] = { ok: 0, falso: 0, fallo: 0 };
      for (const k of ["ok", "falso", "fallo"])
        total[nombre][k] += r[nombre][k];
    }
    const resumen = Object.fromEntries(Object.keys(r).map((n) => [n, r[n].ok]));
    console.log(
      JSON.stringify({
        modulo: cfg.modulo,
        amplitud: cfg.amplitud,
        exposicion_ms: cfg.exposicionMs,
        texturado: cfg.texturado,
        ok: resumen,
      }),
    );
  }
  const totales = Object.values(total).map((t) => t.ok + t.falso + t.fallo);
  if (new Set(totales).size > 1)
    throw new Error(
      "bench_estabilizacion: candidatos con distinto número de casos",
    );
  const nTotal = Object.values(total)[0] || { ok: 0, falso: 0, fallo: 0 };
  // Cada línea de salida es un objeto JSON: las de configuración por candidato
  // y esta final con el total (ok/falso/fallo), los tiempos orientativos y `ms`.
  console.log(
    JSON.stringify({
      total,
      casos_por_candidato: nTotal.ok + nTotal.falso + nTotal.fallo,
      tiempos_ms_por_rafaga: tiemposPorRafaga(),
      ms: Date.now() - t0,
    }),
  );
}

module.exports = {
  crearCuadroLimpio,
  capturar,
  nitidez,
  crearCandidatos,
  decodificarCuadro,
  simular,
  posicion,
  estimarDesplazamiento,
  prepararReducidos,
};
