// Framework de restauración de perfiles Code128 borrosos (1D U-Net pequeña).
// Carga los pesos del modelo desde /static/modelo_restauracion.{json,bin} y aplica
// la red en JS puro para no depender de GPU ni de bibliotecas externas.
(() => {
  "use strict";

  let modeloCargado = null;
  let promesaCarga = null;

  function erf(x) {
    const signo = x < 0 ? -1 : 1;
    const ax = Math.abs(x);
    const t = 1 / (1 + 0.3275911 * ax);
    const y = 1 - (((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t) * Math.exp(-ax * ax);
    return signo * y;
  }

  function geluEnSitio(a) {
    for (let i = 0; i < a.length; i += 1) {
      const x = a[i];
      a[i] = 0.5 * x * (1 + erf(x * 0.7071067811865475));
    }
  }

  function conv1d(t, pesos, sesgo, salidaCanales, k, dilatacion) {
    const inCanales = t.canales;
    const L = t.largo;
    const out = new Float32Array(salidaCanales * L);
    const pad = dilatacion * ((k - 1) >> 1);
    for (let oc = 0; oc < salidaCanales; oc += 1) {
      const offOut = oc * L;
      const b = sesgo[oc];
      for (let x = 0; x < L; x += 1) out[offOut + x] = b;
      for (let ic = 0; ic < inCanales; ic += 1) {
        const offIn = ic * L;
        const baseW = (oc * inCanales + ic) * k;
        for (let kk = 0; kk < k; kk += 1) {
          const w = pesos[baseW + kk];
          if (w === 0) continue;
          const desplazamiento = kk * dilatacion - pad;
          const inicio = Math.max(0, -desplazamiento);
          const fin = Math.min(L, L - desplazamiento);
          for (let x = inicio; x < fin; x += 1) {
            out[offOut + x] += w * t.datos[offIn + x + desplazamiento];
          }
        }
      }
    }
    return { datos: out, canales: salidaCanales, largo: L };
  }

  function bloque(red, nombre, t, salidaCanales, k, dilatacion = 1) {
    const c1 = red[nombre + ".conv1"];
    const c2 = red[nombre + ".conv2"];
    const a = conv1d(t, c1.peso, c1.sesgo, salidaCanales, k, dilatacion);
    geluEnSitio(a.datos);
    const b = conv1d(a, c2.peso, c2.sesgo, salidaCanales, 3, 1);
    geluEnSitio(b.datos);
    return b;
  }

  function maxPool2(t) {
    const L = t.largo >> 1;
    const out = new Float32Array(t.canales * L);
    for (let c = 0; c < t.canales; c += 1) {
      const oi = c * t.largo;
      const oo = c * L;
      for (let x = 0; x < L; x += 1) {
        const a = t.datos[oi + 2 * x];
        const b = t.datos[oi + 2 * x + 1];
        out[oo + x] = a > b ? a : b;
      }
    }
    return { datos: out, canales: t.canales, largo: L };
  }

  function up2(t) {
    const L = t.largo * 2;
    const out = new Float32Array(t.canales * L);
    for (let c = 0; c < t.canales; c += 1) {
      const oi = c * t.largo;
      const oo = c * L;
      for (let x = 0; x < t.largo; x += 1) {
        out[oo + 2 * x] = t.datos[oi + x];
        out[oo + 2 * x + 1] = t.datos[oi + x];
      }
    }
    return { datos: out, canales: t.canales, largo: L };
  }

  function concatenar(a, b) {
    const out = new Float32Array((a.canales + b.canales) * a.largo);
    out.set(a.datos, 0);
    out.set(b.datos, a.datos.length);
    return { datos: out, canales: a.canales + b.canales, largo: a.largo };
  }

  function leerPesos(meta, buffer) {
    const esperados = meta.layers.reduce(
      (suma, capa) => suma + capa.shape.reduce((a, b) => a * b, 1),
      0,
    );
    if (buffer.byteLength !== esperados * 4) {
      throw new Error("Tamaño de pesos no coincide con el modelo");
    }
    const flotantes = new Float32Array(buffer);
    let pos = 0;
    const red = {};
    for (const capa of meta.layers) {
      const total = capa.shape.reduce((a, b) => a * b, 1);
      const datos = flotantes.slice(pos, pos + total);
      pos += total;
      const coincide = /\.(weight|bias)$/.exec(capa.name);
      if (!coincide) throw new Error("Capa desconocida en el modelo: " + capa.name);
      const nombre = capa.name.slice(0, -coincide[0].length);
      if (!red[nombre]) red[nombre] = {};
      if (coincide[1] === "weight") red[nombre].peso = datos;
      else red[nombre].sesgo = datos;
    }
    if (pos !== flotantes.length) throw new Error("Tamaño de pesos no coincide con el modelo");
    return red;
  }

  function percentiles(valores) {
    const copia = Array.from(valores).sort((a, b) => a - b);
    const p2 = copia[Math.max(0, Math.floor(copia.length * 0.02))];
    const p98 = copia[Math.min(copia.length - 1, Math.floor(copia.length * 0.98))];
    return [p2, p98];
  }

  function normalizar(perfil) {
    const [lo, hi] = percentiles(perfil);
    const rango = hi - lo + 1e-6;
    const out = new Float32Array(perfil.length);
    for (let i = 0; i < perfil.length; i += 1) {
      out[i] = Math.max(0, Math.min(1.3, (perfil[i] - lo) / rango));
    }
    return out;
  }

  function inferir(red, perfilNormalizado) {
    const L = perfilNormalizado.length;
    const Lp = Math.ceil(L / 8) * 8;
    const entrada = new Float32Array(Lp);
    entrada.set(perfilNormalizado);
    let t = { datos: entrada, canales: 1, largo: Lp };
    const e1 = bloque(red, "e1", t, 24, 7);
    const e2 = bloque(red, "e2", maxPool2(e1), 48, 5);
    const e3 = bloque(red, "e3", maxPool2(e2), 96, 5);
    const e4 = bloque(red, "e4", maxPool2(e3), 144, 5);
    const b = bloque(red, "bot", e4, 144, 3, 2);
    const d3 = bloque(red, "d3", concatenar(up2(b), e3), 96, 5);
    const d2 = bloque(red, "d2", concatenar(up2(d3), e2), 48, 5);
    const d1 = bloque(red, "d1", concatenar(up2(d2), e1), 24, 5);
    const salida = conv1d(d1, red["out"].peso, red["out"].sesgo, 1, 3, 1);
    const out = new Float32Array(L);
    for (let i = 0; i < L; i += 1) {
      const x = salida.datos[i];
      out[i] = 1 / (1 + Math.exp(-Math.max(-40, Math.min(40, x))));
    }
    return out;
  }

  async function cargarModelo(opciones = {}) {
    if (modeloCargado) return modeloCargado;
    if (promesaCarga) return promesaCarga;
    promesaCarga = (async () => {
      let meta = opciones.meta;
      let buffer = opciones.buffer;
      if (!meta || !buffer) {
        const urlMeta = opciones.urlMeta || "/static/modelo_restauracion.json";
        const urlBin = opciones.urlBin || "/static/modelo_restauracion.bin";
        const [rm, rb] = await Promise.all([fetch(urlMeta), fetch(urlBin)]);
        if (!rm.ok || !rb.ok) throw new Error("No se pudo cargar el modelo de restauración");
        meta = await rm.json();
        buffer = await rb.arrayBuffer();
      }
      const red = leerPesos(meta, buffer);
      modeloCargado = { meta, red };
      return modeloCargado;
    })().catch((err) => {
      promesaCarga = null;
      throw err;
    });
    return promesaCarga;
  }

  function restaurarPerfil(modelo, perfil) {
    const normalizado = normalizar(perfil);
    return inferir(modelo.red, normalizado);
  }

  function crearRestaurador(modelo) {
    const votos = new Map();
    const utils = () => window.EscaneoBarras && window.EscaneoBarras.utilidades;
    const patronGuia = /^[A-Za-z0-9-]{6,40}$/;
    const radios = [2, 3, 4, 6, 8, 10, 12, 16, 20, 24, 30];
    const factores = [0.85, 0.90, 0.94, 0.97, 0.99];
    const ampliaciones = [1, 2, 4];
    function decodificarPerfilRestaurado(restaurado) {
      const api = utils();
      if (!api || typeof api.decodificarCode128 !== "function") return [];
      const gris = new Float64Array(restaurado.length);
      for (let i = 0; i < restaurado.length; i += 1) {
        gris[i] = 255 * (1 - Math.max(0, Math.min(1, restaurado[i])));
      }
      const encontrados = new Map();
      for (const ampliar of ampliaciones) {
        for (const subpixel of [true, false]) {
          for (const radio of radios) {
            for (const factor of factores) {
              const r = api.decodificarCode128(gris, {
                radio, factor, ampliar, subpixel,
                validarTexto: (texto) => patronGuia.test(texto),
              });
              if (r && r.texto && patronGuia.test(r.texto)) {
                const previo = encontrados.get(r.texto) || { texto: r.texto, veces: 0, costo: Infinity };
                previo.veces += 1;
                previo.costo = Math.min(previo.costo, r.costo || 0);
                encontrados.set(r.texto, previo);
              }
            }
          }
        }
      }
      return Array.from(encontrados.values());
    }
    function registrar(candidatos) {
      for (const c of candidatos) {
        const actual = votos.get(c.texto) || { texto: c.texto, veces: 0, costo: Infinity };
        actual.veces += 1;
        actual.costo = Math.min(actual.costo, c.costo);
        votos.set(c.texto, actual);
      }
      return Array.from(votos.values()).sort((a, b) => b.veces - a.veces || a.costo - b.costo);
    }
    return {
      cargarPerfil(perfil) {
        const restaurado = restaurarPerfil(modelo, perfil);
        const candidatos = decodificarPerfilRestaurado(restaurado);
        return { restaurado, candidatos, ranking: registrar(candidatos) };
      },
      votos,
      reiniciar() { votos.clear(); },
    };
  }


  // --- Extracción de perfil desde un cuadro gris (W x H) ---
  function suavizarBox(fila, L, radio) {
    const out = new Float32Array(L);
    const pref = new Float64Array(L + 1);
    for (let i = 0; i < L; i += 1) pref[i + 1] = pref[i] + fila[i];
    for (let x = 0; x < L; x += 1) {
      const a = Math.max(0, x - radio);
      const b = Math.min(L, x + radio + 1);
      out[x] = (pref[b] - pref[a]) / (b - a);
    }
    return out;
  }

  function gaussKernel(sigma) {
    const radio = Math.max(1, Math.ceil(4 * sigma));
    const k = new Float32Array(2 * radio + 1);
    let suma = 0;
    for (let i = -radio; i <= radio; i += 1) {
      const v = Math.exp(-0.5 * (i / sigma) * (i / sigma));
      k[i + radio] = v; suma += v;
    }
    for (let i = 0; i < k.length; i += 1) k[i] /= suma;
    return { k, radio };
  }

  function indiceReflect(j, L) {
    if (L <= 1) return 0;
    while (j < 0 || j >= L) {
      if (j < 0) j = -j - 1;
      if (j >= L) j = 2 * L - j - 1;
    }
    return j;
  }

  function suavizarGauss(fila, L, g) {
    const out = new Float32Array(L);
    const { k, radio } = g;
    for (let x = 0; x < L; x += 1) {
      let suma = 0;
      for (let i = -radio; i <= radio; i += 1) suma += fila[indiceReflect(x + i, L)] * k[i + radio];
      out[x] = suma;
    }
    return out;
  }

  function puntajeFilas(gris, W, H) {
    const x1 = Math.floor(W * 0.75);
    const y0 = Math.floor(H * 0.22);
    const y1 = Math.floor(H * 0.78);
    const radio = Math.max(6, Math.round(35 * W / 640));
    const fila = new Float32Array(x1);
    const suaveFila = new Float32Array(x1);
    const puntajes = new Float32Array(H);
    const g = gaussKernel(1.2 * W / 640);
    for (let y = y0; y < y1; y += 1) {
      const off = y * W;
      for (let x = 0; x < x1; x += 1) fila[x] = gris[off + x];
      const s = suavizarGauss(fila, x1, g);
      suaveFila.set(s);
      const base = suavizarBox(suaveFila, x1, radio);
      let anterior = false, tr = 0;
      for (let x = 0; x < x1; x += 1) {
        const oscuro = suaveFila[x] < base[x] * 0.98;
        if (x > 0 && oscuro !== anterior) tr += 1;
        anterior = oscuro;
      }
      puntajes[y] = tr;
    }
    const ventana = Math.max(5, Math.round(15 * H / 480));
    const sum = new Float64Array(H + 1);
    for (let y = 0; y < H; y += 1) sum[y + 1] = sum[y] + puntajes[y];
    const suave = new Float32Array(H);
    for (let y = y0; y < y1; y += 1) {
      const a = Math.max(y0, y - (ventana >> 1));
      const b = Math.min(y1, y + (ventana >> 1) + 1);
      suave[y] = (sum[b] - sum[a]) / (b - a);
    }
    const separacion = Math.max(8, Math.round(25 * H / 480));
    const candidatos = [];
    for (let y = y0 + 1; y < y1 - 1; y += 1) {
      if (suave[y] >= suave[y - 1] && suave[y] >= suave[y + 1] && suave[y] > 0) candidatos.push(y);
    }
    candidatos.sort((a, b) => suave[b] - suave[a]);
    // incluir el máximo de transiciones por fila (donde suele caer el centro del código)
    let yMax = y0;
    for (let y = y0 + 1; y < y1; y += 1) if (puntajes[y] > puntajes[yMax]) yMax = y;
    const ordenados = [yMax, ...candidatos];
    const elegidos = [];
    for (const y of ordenados) {
      if (elegidos.every((e) => Math.abs(e - y) >= separacion)) elegidos.push(y);
      if (elegidos.length >= 5) break;
    }
    return elegidos;
  }

  function perfilDeBanda(gris, W, H, yc, opciones = {}) {
    const detX0 = opciones.detX0 ?? 0;
    const detX1 = opciones.detX1 ?? W;
    const detW = detX1 - detX0;
    const rf = Math.max(4, Math.round(16 * H / 480));
    const gauss = gaussKernel(Math.max(2, 30 * W / 640));
    const filaRef = new Float32Array(detW);
    const offRef = yc * W;
    for (let x = 0; x < detW; x += 1) filaRef[x] = gris[offRef + detX0 + x];
    const mediaRef = suavizarGauss(filaRef, detW, gauss);
    const refHP = new Float32Array(detW);
    let mediaRefSum = 0;
    for (let x = 0; x < detW; x += 1) { refHP[x] = filaRef[x] - mediaRef[x]; mediaRefSum += refHP[x]; }
    mediaRefSum /= detW;
    let normaRef = 0;
    for (let x = 0; x < detW; x += 1) { refHP[x] -= mediaRefSum; normaRef += refHP[x] * refHP[x]; }
    normaRef = Math.sqrt(normaRef) + 1e-9;
    const acumulado = new Float64Array(W);
    let usados = 0;
    const maxShift = Math.max(2, Math.round(4 * W / 640));
    for (let y = Math.max(0, yc - rf); y <= Math.min(H - 1, yc + rf); y += 1) {
      const off = y * W;
      const fila = new Float32Array(detW);
      for (let x = 0; x < detW; x += 1) fila[x] = gris[off + detX0 + x];
      const media = suavizarGauss(fila, detW, gauss);
      const hp = new Float32Array(detW);
      let suma = 0;
      for (let x = 0; x < detW; x += 1) { hp[x] = fila[x] - media[x]; suma += hp[x]; }
      suma /= detW;
      let norma = 0;
      for (let x = 0; x < detW; x += 1) { hp[x] -= suma; norma += hp[x] * hp[x]; }
      norma = Math.sqrt(norma) + 1e-9;
      let mejor = -9, mejorShift = 0;
      const correlaciones = new Float32Array(2 * maxShift + 1);
      for (let sh = -maxShift; sh <= maxShift; sh += 1) {
        let dot = 0;
        for (let x = Math.max(0, -sh); x < Math.min(detW, detW - sh); x += 1) dot += hp[x + sh] * refHP[x];
        const corr = dot / (norma * normaRef);
        correlaciones[sh + maxShift] = corr;
        if (corr > mejor) { mejor = corr; mejorShift = sh; }
      }
      if (mejor < 0.8) continue;
      let shift = mejorShift;
      if (mejorShift > -maxShift && mejorShift < maxShift) {
        const a = correlaciones[mejorShift - 1 + maxShift];
        const b = correlaciones[mejorShift + maxShift];
        const c = correlaciones[mejorShift + 1 + maxShift];
        const den = a - 2 * b + c;
        if (Math.abs(den) > 1e-9) shift += 0.5 * (a - c) / den;
      }
      // Tomar la fila desplazada respecto de la referencia: 255 - gris (barras claras)
      for (let x = 0; x < W; x += 1) {
        const mx = x + shift;
        const i0 = Math.floor(mx);
        const frac = mx - i0;
        const v0 = gris[off + Math.max(0, Math.min(W - 1, i0))];
        const v1 = gris[off + Math.max(0, Math.min(W - 1, i0 + 1))];
        acumulado[x] += 255 - (v0 * (1 - frac) + v1 * frac);
      }
      usados += 1;
    }
    if (!usados) {
      for (let x = 0; x < W; x += 1) acumulado[x] = 255 - gris[offRef + x];
      usados = 1;
    }
    const perfil = new Float32Array(640);
    if (W === 640) {
      for (let x = 0; x < 640; x += 1) perfil[x] = acumulado[x] / usados;
    } else {
      for (let x = 0; x < 640; x += 1) {
        const mx = x * (W - 1) / 639;
        const i0 = Math.floor(mx), frac = mx - i0;
        const v0 = acumulado[i0] / usados, v1 = acumulado[Math.min(W - 1, i0 + 1)] / usados;
        perfil[x] = v0 * (1 - frac) + v1 * frac;
      }
    }
    return perfil;
  }


  function reducirCuadroGris(gris, W, H, anchoObjetivo = 640) {
    if (W <= anchoObjetivo) return { datos: gris, ancho: W, alto: H };
    const H2 = Math.max(1, Math.round(H * anchoObjetivo / W));
    const out = new Uint8Array(anchoObjetivo * H2);
    for (let y = 0; y < H2; y += 1) {
      const sy = (y + 0.5) * H / H2 - 0.5;
      const y0 = Math.max(0, Math.min(H - 1, Math.floor(sy)));
      const y1 = Math.min(H - 1, y0 + 1);
      const fy = Math.max(0, Math.min(1, sy - y0));
      for (let x = 0; x < anchoObjetivo; x += 1) {
        const sx = (x + 0.5) * W / anchoObjetivo - 0.5;
        const x0 = Math.max(0, Math.min(W - 1, Math.floor(sx)));
        const x1 = Math.min(W - 1, x0 + 1);
        const fx = Math.max(0, Math.min(1, sx - x0));
        const a = gris[y0 * W + x0] * (1 - fx) + gris[y0 * W + x1] * fx;
        const b = gris[y1 * W + x0] * (1 - fx) + gris[y1 * W + x1] * fx;
        out[y * anchoObjetivo + x] = Math.round(a * (1 - fy) + b * fy);
      }
    }
    return { datos: out, ancho: anchoObjetivo, alto: H2 };
  }

  function bandasConDesplazamiento(gris, W, H, opciones = {}) {
    const top = opciones.maxBandas ?? 2;
    const offsets = opciones.desplazamientos ?? [0, -12, 12, -6, 6];
    const bandas = puntajeFilas(gris, W, H).slice(0, top);
    const out = [];
    for (const b of bandas) {
      for (const off of offsets) {
        const y = Math.max(0, Math.min(H - 1, b + off));
        if (!out.includes(y)) out.push(y);
      }
    }
    return out;
  }

  function procesarCuadro(modelo, gris, W, H, opciones = {}) {
    const restaurador = opciones.restaurador || crearRestaurador(modelo);
    const maxBandas = opciones.maxBandas || 3;
    const detX1 = opciones.detX1 ?? Math.min(W, Math.round(W * 0.78));
    const bandas = opciones.bandas || (opciones.conDesplazamiento
      ? bandasConDesplazamiento(gris, W, H, { maxBandas, desplazamientos: opciones.desplazamientos })
      : puntajeFilas(gris, W, H).slice(0, maxBandas));
    const salidas = [];
    for (const yc of bandas) {
      const perfil = perfilDeBanda(gris, W, H, yc, { detX0: 0, detX1 });
      const res = restaurador.cargarPerfil(perfil);
      salidas.push({ yc, ...res });
    }
    const ranking = Array.from(restaurador.votos.values()).sort((a, b) => b.veces - a.veces || a.costo - b.costo);
    return { bandas, salidas, ranking };
  }

  const api = {
    cargarModelo,
    restaurarPerfil,
    crearRestaurador,
    inferir,
    normalizar,
    puntajeFilas,
    perfilDeBanda,
    procesarCuadro,
    reducirCuadroGris,
    bandasConDesplazamiento,
    _privado: { leerPesos, erf, geluEnSitio, conv1d, maxPool2, up2, concatenar },
  };
  if (typeof window !== "undefined") window.RestauracionBarras = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})();
