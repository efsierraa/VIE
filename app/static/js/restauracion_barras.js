// Framework de restauración de perfiles Code128 borrosos (1D U-Net pequeña).
// Carga los pesos del modelo desde /static/modelo_restauracion.{json,bin} y aplica
// la red en JS puro para no depender de GPU ni de bibliotecas externas.
(() => {
  "use strict";

  // Umbrales del decodificador blando. Contrato que consume el indicador:
  // `aceptable` (límite de consenso), `fuerte` (puntaje 0,5) y `objetivo`
  // (puntaje 1). `segundaPasada` es el corte interno de la pasada baja, que
  // también bloquea el respaldo cuando el residuo es menor.
  const UMBRALES_RESIDUO = Object.freeze({
    aceptable: 0.075,
    fuerte: 0.048,
    segundaPasada: 0.03,
    objetivo: 0.04,
  });

  const PATRON_GUIA = /^[A-Za-z0-9-]{6,40}$/;
  const DILATACIONES_TCN = [1, 2, 4, 8, 16, 32, 64, 1];
  // Ventana de 17 px (radio 8), contrato compartido con
  // modelos_candidatos.alta_frecuencia; si se cambia, actualizar ambos. Para
  // perfiles de 640 px coincide con el entrenamiento; si L no es múltiplo de 8,
  // el relleno a Lp se hace después de calcular el canal de alta frecuencia.
  const RADIO_ALTA_FRECUENCIA = 8;

  let modeloCargado = null;
  let promesaCarga = null;
  let modelosCargados = null;
  let promesaModelos = null;
  let generacionModelos = 0;

  // Preferencia del dispositivo/navegador: la restauración experimental con IA
  // está desactivada por defecto y solo se activa con el valor explícito "1".
  const CLAVE_RESTAURACION_IA = "vie_restauracion_ia";

  function textoRestauracionDesactivada() {
    if (typeof window !== "undefined" && typeof window.tSeguro === "function") {
      return window.tSeguro("guarda.estado_restauracion");
    }
    if (typeof document !== "undefined" && typeof document.getElementById === "function") {
      const estado = document.getElementById("estado-restauracion");
      return estado ? estado.textContent.trim() : "";
    }
    return "";
  }

  function restauracionIaActiva() {
    try {
      if (typeof localStorage === "undefined") return false;
      return localStorage.getItem(CLAVE_RESTAURACION_IA) === "1";
    } catch (err) {
      return false;
    }
  }

  function guardarRestauracionIa(activa) {
    try {
      // Sin localStorage no hay persistencia entre sesiones; se devuelve false
      // para que el diálogo avise y no cierre como si se hubiera guardado.
      if (typeof localStorage === "undefined") return false;
      localStorage.setItem(CLAVE_RESTAURACION_IA, activa ? "1" : "0");
      return true;
    } catch (err) {
      console.error("guardar preferencia de restauración:", err);
      return false;
    }
  }

  function liberarModelosCargados() {
    // Suelta los cachés y desreferencia promesas en vuelo: si la preferencia
    // sigue apagada no se guardan y, al reactivarla, se recarga desde cero.
    generacionModelos += 1;
    modeloCargado = null;
    modelosCargados = null;
    promesaCarga = null;
    promesaModelos = null;
  }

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
    if (!meta || !Array.isArray(meta.layers)
      || meta.layers.some((l) => !l || !Array.isArray(l.shape))) {
      throw new Error("Modelo inválido: falta meta.layers o shape");
    }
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
    const arch = meta.arch || "Restaurador1D";
    meta.arch = arch;
    if (arch === "TCN1D") {
      const ent = meta.layers.find((l) => l.name === "ent.weight");
      const sal = meta.layers.find((l) => l.name === "sal.weight");
      if (!ent || !sal || ent.shape.length !== 3 || sal.shape.length !== 3
        || !red["ent"] || !red["sal"]) throw new Error("Modelo TCN1D incompleto");
      const ch = ent.shape[0]; const inCh = ent.shape[1];
      if (inCh !== 1 && inCh !== 2) throw new Error("in_ch no soportado: " + inCh);
      if (meta.ch && meta.ch !== ch) throw new Error("meta.ch no coincide con ent.weight");
      if (meta.in_ch && meta.in_ch !== inCh) throw new Error("meta.in_ch no coincide con ent.weight");
      if (sal.shape[1] !== ch || sal.shape[2] !== 3) throw new Error("sal.weight no coincide con ent.weight");
      const k = meta.k || ent.shape[2] || 5;
      if (ent.shape[2] !== k) throw new Error("meta.k no coincide con ent.weight");
      const bloquesConClave = Object.keys(red).filter((clave) => /^bloques\.\d+\.conv1$/.test(clave));
      const bloques = bloquesConClave
        .map((clave) => Number(clave.split(".")[1]))
        .sort((a, b) => a - b);
      if (!bloques.length) throw new Error("Modelo TCN1D sin bloques");
      if (bloques.some((indice, i) => indice !== i)) {
        throw new Error("Modelo TCN inconsistente: índices de bloques no contiguos");
      }
      for (const indice of bloques) {
        if (!red["bloques." + indice + ".conv1"] || !red["bloques." + indice + ".conv2"]) {
          throw new Error(`Modelo TCN inconsistente: bloque ${indice} incompleto`);
        }
      }
      if (!Array.isArray(meta.dilations) || meta.dilations.length !== bloques.length) {
        throw new Error("meta.dilations no coincide con los bloques exportados");
      }
      const biasEnt = meta.layers.find((l) => l.name === "ent.bias");
      const biasSal = meta.layers.find((l) => l.name === "sal.bias");
      if (!biasEnt || biasEnt.shape[0] !== ch || !biasSal || biasSal.shape[0] !== 1) {
        throw new Error("Sesgos de ent/sal inesperados en TCN1D");
      }
      for (const indice of bloques) {
        const c1 = meta.layers.find((l) => l.name === `bloques.${indice}.conv1.weight`);
        const c2 = meta.layers.find((l) => l.name === `bloques.${indice}.conv2.weight`);
        const b1 = meta.layers.find((l) => l.name === `bloques.${indice}.conv1.bias`);
        const b2 = meta.layers.find((l) => l.name === `bloques.${indice}.conv2.bias`);
        if (!c1 || !c2 || !b1 || !b2 || c1.shape[0] !== ch || c1.shape[1] !== ch || c1.shape[2] !== k
          || c2.shape[0] !== ch || c2.shape[1] !== ch || c2.shape[2] !== 3
          || b1.shape[0] !== ch || b2.shape[0] !== ch) {
          throw new Error(`Forma inesperada en bloques.${indice}`);
        }
      }
      meta.ch = ch; meta.in_ch = inCh; meta.k = k;
    } else if (arch === "Restaurador1D") {
      const e1 = meta.layers.find((l) => l.name === "e1.conv1.weight");
      const out = meta.layers.find((l) => l.name === "out.weight");
      if (!e1 || !out || e1.shape.length !== 3 || out.shape.length !== 3
        || !red["e1.conv1"] || !red["out"]) throw new Error("Modelo Restaurador1D incompleto");
      const c = e1.shape[0]; const inCh = e1.shape[1];
      if (inCh !== 1 && inCh !== 2) throw new Error("in_ch no soportado: " + inCh);
      if (meta.c && meta.c !== c) throw new Error("meta.c no coincide con e1.conv1.weight");
      if (meta.in_ch && meta.in_ch !== inCh) throw new Error("meta.in_ch no coincide con e1.conv1.weight");
      if (out.shape[1] !== c) throw new Error("out.weight no coincide con e1.conv1.weight");
      const esperadas = [
        ["e1.conv1.weight", [c, inCh, 7]],
        ["e2.conv1.weight", [2 * c, c, 5]],
        ["e3.conv1.weight", [4 * c, 2 * c, 5]],
        ["e4.conv1.weight", [6 * c, 4 * c, 5]],
        ["bot.conv1.weight", [6 * c, 6 * c, 3]],
        ["d3.conv1.weight", [4 * c, 10 * c, 5]],
        ["d2.conv1.weight", [2 * c, 6 * c, 5]],
        ["d1.conv1.weight", [c, 3 * c, 5]],
        ["out.weight", [1, c, 3]],
      ];
      for (const [nombre, salida] of [["e1", c], ["e2", 2 * c], ["e3", 4 * c], ["e4", 6 * c],
        ["bot", 6 * c], ["d3", 4 * c], ["d2", 2 * c], ["d1", c]]) {
        esperadas.push([nombre + ".conv2.weight", [salida, salida, 3]]);
        esperadas.push([nombre + ".conv1.bias", [salida]]);
        esperadas.push([nombre + ".conv2.bias", [salida]]);
      }
      esperadas.push(["out.bias", [1]]);
      for (const [nombre, forma] of esperadas) {
        const capa = meta.layers.find((l) => l.name === nombre);
        if (!capa || JSON.stringify(capa.shape) !== JSON.stringify(forma)) {
          throw new Error("Forma inesperada en " + nombre);
        }
      }
      if (meta.dil_bot !== undefined && (!Number.isInteger(meta.dil_bot) || meta.dil_bot < 1)) {
        throw new Error("meta.dil_bot inválido: " + meta.dil_bot);
      }
      meta.c = c; meta.in_ch = inCh; meta.dil_bot = meta.dil_bot || 2;
    } else {
      throw new Error("Arquitectura desconocida en el modelo: " + arch);
    }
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

  function altaFrecuencia(entrada) {
    // Mismo canal auxiliar que el entrenamiento: x menos su media móvil de 17 px
    // con replicación en los bordes.
    const L = entrada.length;
    const out = new Float32Array(L);
    const radio = RADIO_ALTA_FRECUENCIA;
    const ancho = 2 * radio + 1;
    for (let i = 0; i < L; i += 1) {
      let suma = 0;
      for (let k = -radio; k <= radio; k += 1) {
        const j = Math.max(0, Math.min(L - 1, i + k));
        suma += entrada[j];
      }
      out[i] = entrada[i] - suma / ancho;
    }
    return out;
  }

  function inferir(red, perfilNormalizado, opciones = {}) {
    const L = perfilNormalizado.length;
    const Lp = Math.ceil(L / 8) * 8;
    const c = opciones.c || 24;
    const inCh = opciones.in_ch || 1;
    const dilBot = opciones.dil_bot || 2;
    const entrada = new Float32Array(Lp);
    entrada.set(perfilNormalizado);
    let t = { datos: entrada, canales: 1, largo: Lp };
    if (inCh === 2) {
      const hp = altaFrecuencia(perfilNormalizado);
      const datos = new Float32Array(2 * Lp);
      datos.set(entrada, 0);
      datos.set(hp, Lp);
      t = { datos, canales: 2, largo: Lp };
    }
    const e1 = bloque(red, "e1", t, c, 7);
    const e2 = bloque(red, "e2", maxPool2(e1), c * 2, 5);
    const e3 = bloque(red, "e3", maxPool2(e2), c * 4, 5);
    const e4 = bloque(red, "e4", maxPool2(e3), c * 6, 5);
    const b = bloque(red, "bot", e4, c * 6, 3, dilBot);
    const d3 = bloque(red, "d3", concatenar(up2(b), e3), c * 4, 5);
    const d2 = bloque(red, "d2", concatenar(up2(d3), e2), c * 2, 5);
    const d1 = bloque(red, "d1", concatenar(up2(d2), e1), c, 5);
    const salida = conv1d(d1, red["out"].peso, red["out"].sesgo, 1, 3, 1);
    const out = new Float32Array(L);
    for (let i = 0; i < L; i += 1) {
      const x = salida.datos[i];
      out[i] = 1 / (1 + Math.exp(-Math.max(-40, Math.min(40, x))));
    }
    return out;
  }

  function sumarResidual(a, b) {
    const datos = new Float32Array(a.datos.length);
    for (let i = 0; i < datos.length; i += 1) datos[i] = a.datos[i] + b.datos[i];
    return { datos, canales: a.canales, largo: a.largo };
  }

  function inferirTCN(red, perfilNormalizado, opciones = {}) {
    const L = perfilNormalizado.length;
    const Lp = Math.ceil(L / 8) * 8;
    const ch = opciones.ch || 64;
    const inCh = opciones.in_ch || 1;
    const k = opciones.k || 5;
    const dilaciones = opciones.dilations || DILATACIONES_TCN;
    const bloques = Object.keys(red)
      .filter((clave) => /^bloques\.\d+\.conv1$/.test(clave))
      .map((clave) => Number(clave.split(".")[1]))
      .sort((a, b) => a - b);
    if (bloques.length !== dilaciones.length) {
      throw new Error("Modelo TCN inconsistente: bloques y dilations no coinciden");
    }
    if (bloques.some((indice, i) => indice !== i)) {
      throw new Error("Modelo TCN inconsistente: índices de bloques no contiguos");
    }
    for (const indice of bloques) {
      if (!red["bloques." + indice + ".conv1"] || !red["bloques." + indice + ".conv2"]) {
        throw new Error(`Modelo TCN inconsistente: bloque ${indice} incompleto`);
      }
    }
    const entrada = new Float32Array(Lp);
    entrada.set(perfilNormalizado);
    let t = { datos: entrada, canales: 1, largo: Lp };
    if (inCh === 2) {
      const hp = altaFrecuencia(perfilNormalizado);
      const datos = new Float32Array(2 * Lp);
      datos.set(entrada, 0);
      datos.set(hp, Lp);
      t = { datos, canales: 2, largo: Lp };
    }
    const ent = red["ent"];
    const h = conv1d(t, ent.peso, ent.sesgo, ch, k, 1);
    geluEnSitio(h.datos);
    let actual = h;
    for (let i = 0; i < bloques.length; i += 1) {
      const nombre = "bloques." + bloques[i];
      const c1 = red[nombre + ".conv1"];
      const c2 = red[nombre + ".conv2"];
      const a = conv1d(actual, c1.peso, c1.sesgo, ch, k, dilaciones[i]);
      geluEnSitio(a.datos);
      const b = conv1d(a, c2.peso, c2.sesgo, ch, 3, 1);
      geluEnSitio(b.datos);
      actual = sumarResidual(actual, b);
    }
    const sal = red["sal"];
    const salida = conv1d(actual, sal.peso, sal.sesgo, 1, 3, 1);
    const out = new Float32Array(L);
    for (let i = 0; i < L; i += 1) {
      const x = salida.datos[i];
      out[i] = 1 / (1 + Math.exp(-Math.max(-40, Math.min(40, x))));
    }
    return out;
  }

  async function cargarModelo(opciones = {}) {
    if (!restauracionIaActiva()) {
      modeloCargado = null;
      promesaCarga = null;
      return null;
    }
    if (modeloCargado) return modeloCargado;
    if (promesaCarga) return promesaCarga;
    const generacion = generacionModelos;
    let promesa;
    promesa = (async () => {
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
      if (!restauracionIaActiva() || generacion !== generacionModelos) return null;
      return { meta, red };
    })().then((modelo) => {
      if (!modelo || !restauracionIaActiva() || generacion !== generacionModelos) {
        if (promesaCarga === promesa) promesaCarga = null;
        return null;
      }
      modeloCargado = modelo;
      return modelo;
    }).catch((err) => {
      if (promesaCarga === promesa) promesaCarga = null;
      throw err;
    });
    promesaCarga = promesa;
    return promesa;
  }

  async function cargarModelos(opciones = {}) {
    if (!restauracionIaActiva()) {
      modelosCargados = null;
      promesaModelos = null;
      return null;
    }
    if (modelosCargados) return modelosCargados;
    if (promesaModelos) return promesaModelos;
    const generacion = generacionModelos;
    const urls = opciones.urls || [
      { urlMeta: "/static/modelo_restauracion_v22.json", urlBin: "/static/modelo_restauracion_v22.bin" },
      { urlMeta: "/static/modelo_restauracion_v21.json", urlBin: "/static/modelo_restauracion_v21.bin" },
      { urlMeta: "/static/modelo_restauracion.json", urlBin: "/static/modelo_restauracion.bin" },
      { urlMeta: "/static/modelo_restauracion_v19.json", urlBin: "/static/modelo_restauracion_v19.bin" },
      { urlMeta: "/static/modelo_restauracion_v17.json", urlBin: "/static/modelo_restauracion_v17.bin" },
      { urlMeta: "/static/modelo_restauracion_v12.json", urlBin: "/static/modelo_restauracion_v12.bin" },
      { urlMeta: "/static/modelo_restauracion_v11.json", urlBin: "/static/modelo_restauracion_v11.bin" },
      { urlMeta: "/static/modelo_restauracion_v9.json", urlBin: "/static/modelo_restauracion_v9.bin" },
    ];
    let promesa;
    promesa = Promise.all(urls.map(async (u) => {
      if (!restauracionIaActiva() || generacion !== generacionModelos) return null;
      const r = await Promise.all([fetch(u.urlMeta), fetch(u.urlBin)]);
      if (!r[0].ok || !r[1].ok) throw new Error("No se pudo cargar el modelo de restauración: " + u.urlMeta);
      const meta = await r[0].json();
      const buffer = await r[1].arrayBuffer();
      if (!restauracionIaActiva() || generacion !== generacionModelos) return null;
      return { meta, red: leerPesos(meta, buffer) };
    })).then((modelos) => {
      if (!restauracionIaActiva() || generacion !== generacionModelos
        || !modelos || modelos.some((m) => !m || !m.red)) {
        if (promesaModelos === promesa) {
          promesaModelos = null;
          modelosCargados = null;
        }
        return null;
      }
      modelosCargados = modelos;
      return modelos;
    }).catch((err) => {
      if (promesaModelos === promesa) promesaModelos = null;
      throw err;
    });
    promesaModelos = promesa;
    return promesa;
  }

  function crearRestauradorMultiple(modelos) {
    const lista = Array.isArray(modelos) ? modelos : [modelos];
    const restauradores = lista.map((m) => crearRestaurador(m));
    function esFuerte(c) {
      return c && (c.veces >= 20 || (c.resid !== undefined && c.resid < UMBRALES_RESIDUO.segundaPasada));
    }
    return {
      cargarPerfil(perfil) {
        let primero = null;
        let respaldo = null;
        let restauradoAcumulador = null;
        for (let i = 0; i < restauradores.length; i += 1) {
          const out = restauradores[i].cargarPerfil(perfil);
          if (i === 1) restauradoAcumulador = out.restaurado;
          if (!primero) primero = out;
          if (out.candidatos.some(esFuerte)) return { ...out, restauradoAcumulador };
          if (!respaldo && out.candidatos.length) respaldo = out;
        }
        if (respaldo) return { ...respaldo, restauradoAcumulador };
        const base = primero || { restaurado: new Float32Array(perfil.length), candidatos: [], ranking: [] };
        return { ...base, restauradoAcumulador };
      },
      reiniciar() { for (const r of restauradores) r.reiniciar(); },
    };
  }

  function restaurarPerfil(modelo, perfil) {
    const normalizado = normalizar(perfil);
    const meta = modelo && modelo.meta ? modelo.meta : {};
    if (meta.arch === "TCN1D") {
      return inferirTCN(modelo.red, normalizado, {
        ch: meta.ch || 64,
        in_ch: meta.in_ch || 1,
        k: meta.k || 5,
        dilations: meta.dilations || DILATACIONES_TCN,
      });
    }
    if (meta.arch !== "Restaurador1D" || !meta.c) {
      throw new Error("Modelo sin arquitectura/canales normalizados: " + meta.arch);
    }
    return inferir(modelo.red, normalizado, {
      c: meta.c,
      in_ch: meta.in_ch || 1,
      dil_bot: meta.dil_bot || 2,
    });
  }


  // --- Decodificación soft por máxima verosimilitud (Code128) ---
  // Trata la salida restaurada como probabilidad de barra por píxel, ajusta la
  // rejilla de módulos y decodifica con DP sobre el checksum módulo 103.
  let bitsCode128Cache = null;
  function bitsCode128(api) {
    if (bitsCode128Cache) return bitsCode128Cache;
    const texto = api.patronesCode128;
    if (typeof texto !== "string" || texto.length < 106 * 6) return null;
    const simbolos = [];
    for (let v = 0; v < 106; v += 1) {
      const bits = new Uint8Array(11);
      let pos = 0;
      for (let k = 0; k < 6; k += 1) {
        const ancho = texto.charCodeAt(v * 6 + k) - 48;
        if (k % 2 === 0) for (let j = 0; j < ancho; j += 1) bits[pos + j] = 1;
        pos += ancho;
      }
      simbolos.push(bits);
    }
    const parada = new Uint8Array(13);
    const anchosParada = [2, 3, 3, 1, 1, 1, 2];
    let pos = 0;
    for (let k = 0; k < 7; k += 1) {
      if (k % 2 === 0) for (let j = 0; j < anchosParada[k]; j += 1) parada[pos + j] = 1;
      pos += anchosParada[k];
    }
    const guia = [];
    for (const ch of "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-") guia.push(ch.charCodeAt(0) - 32);
    guia.sort((a, b) => a - b);
    bitsCode128Cache = { simbolos, parada, guia };
    return bitsCode128Cache;
  }

  const SIGMA_BASE_LECTURA = 0.8;
  function tablaCostesSimbolo(r, xst, w, L, bitsLista, sigma = SIGMA_BASE_LECTURA) {
    const i0 = Math.max(0, Math.floor(xst));
    const i1 = Math.min(r.length, Math.ceil(xst + L * w));
    const pLen = i1 - i0;
    if (pLen < Math.max(4, Math.floor(w))) return null;
    const obs = new Float32Array(pLen);
    let obs2 = 0;
    for (let p = 0; p < pLen; p += 1) {
      const v = r[i0 + p];
      obs[p] = v;
      obs2 += v * v;
    }
    const mods = new Float32Array(L * pLen);
    const dots = new Float32Array(L);
    const gram = new Float32Array(L * L);
    const invRaiz = 1 / (Math.SQRT2 * sigma);
    for (let m = 0; m < L; m += 1) {
      const l = xst + m * w;
      const rr = l + w;
      let dot = 0;
      for (let p = 0; p < pLen; p += 1) {
        const x = i0 + p + 0.5;
        const v = 0.5 * (erf((rr - x) * invRaiz) - erf((l - x) * invRaiz));
        mods[m * pLen + p] = v;
        dot += v * obs[p];
      }
      dots[m] = dot;
      for (let k = 0; k <= m; k += 1) {
        let g = 0;
        const offM = m * pLen;
        const offK = k * pLen;
        for (let p = 0; p < pLen; p += 1) g += mods[offM + p] * mods[offK + p];
        gram[m * L + k] = g;
        gram[k * L + m] = g;
      }
    }
    if (!bitsLista || !bitsLista.length) return { obs2, dots, gram, L };
    const costes = new Float32Array(bitsLista.length);
    for (let v = 0; v < bitsLista.length; v += 1) {
      const bits = bitsLista[v];
      let lineal = 0;
      let cuadratico = 0;
      for (let m = 0; m < L; m += 1) {
        if (!bits[m]) continue;
        lineal += dots[m];
        for (let k = 0; k < L; k += 1) {
          if (bits[k]) cuadratico += gram[m * L + k];
        }
      }
      costes[v] = obs2 - 2 * lineal + cuadratico;
    }
    return { costes };
  }

  function costoParada(r, xst, w, bitsParada, sigma = SIGMA_BASE_LECTURA) {
    const L = 13;
    const base = tablaCostesSimbolo(r, xst, w, L, null, sigma);
    if (!base) return Infinity;
    let lineal = 0;
    let cuadratico = 0;
    for (let m = 0; m < L; m += 1) {
      if (!bitsParada[m]) continue;
      lineal += base.dots[m];
      for (let k = 0; k < L; k += 1) if (bitsParada[k]) cuadratico += base.gram[m * L + k];
    }
    return base.obs2 - 2 * lineal + cuadratico;
  }

  function costoSlot(r, xst, w, bitsLista, sigma = SIGMA_BASE_LECTURA) {
    const tabla = tablaCostesSimbolo(r, xst, w, 11, bitsLista, sigma);
    return tabla ? tabla.costes : null;
  }

  function transcribirYValidar(api, vals, validador) {
    try {
      const texto = api.transcribir(vals, validador);
      return texto || null;
    } catch (err) {
      return null;
    }
  }

  function decodificarConGeometria(r, x0, w, nData, bits, api, validador, opciones = {}) {
    const wMin = opciones.wMin ?? 0.5;
    if (!(w >= wMin) || !(nData >= 1)) return null;
    const totalMods = 11 * (nData + 2) + 13;
    if (x0 < -1 || x0 + totalMods * w > r.length + 3) return null;
    const sigma = opciones.sigma ?? SIGMA_BASE_LECTURA;
    const tablas = [];
    for (let j = 0; j < nData + 2; j += 1) {
      const xst = x0 + j * 11 * w;
      const t = costoSlot(r, xst, w, bits.simbolos, sigma);
      if (!t) return null;
      tablas.push(t);
    }
    const stopCost = costoParada(r, x0 + (nData + 2) * 11 * w, w, bits.parada, sigma);
    if (!isFinite(stopCost)) return null;
    const simbolos = opciones.simbolos || null;
    const inicios = opciones.inicios || [103, 104, 105];
    let mejor = null;
    for (const inicio of inicios) {
      let coste = new Float64Array(103).fill(Infinity);
      const parentV = new Int16Array(nData * 103).fill(-1);
      const parentA = new Int16Array(nData * 103).fill(-1);
      coste[inicio % 103] = tablas[0][inicio];
      for (let i = 0; i < nData; i += 1) {
        const cs = tablas[1 + i];
        const siguiente = new Float64Array(103).fill(Infinity);
        const base = i * 103;
        for (let acc = 0; acc < 103; acc += 1) {
          const c = coste[acc];
          if (!isFinite(c)) continue;
          if (simbolos) {
            for (let k = 0; k < simbolos.length; k += 1) {
              const v = simbolos[k];
              const na = (acc + (i + 1) * v) % 103;
              const nc = c + cs[v];
              if (nc < siguiente[na]) {
                siguiente[na] = nc;
                parentV[base + na] = v;
                parentA[base + na] = acc;
              }
            }
          } else {
            for (let v = 0; v < 103; v += 1) {
              const na = (acc + (i + 1) * v) % 103;
              const nc = c + cs[v];
              if (nc < siguiente[na]) {
                siguiente[na] = nc;
                parentV[base + na] = v;
                parentA[base + na] = acc;
              }
            }
          }
        }
        coste = siguiente;
      }
      const check = tablas[nData + 1];
      for (let acc = 0; acc < 103; acc += 1) {
        const c = coste[acc];
        if (!isFinite(c)) continue;
        const total = c + check[acc] + stopCost;
        if (mejor && total >= mejor.costo) continue;
        const hist = new Array(nData);
        let actual = acc;
        let completo = true;
        for (let i = nData - 1; i >= 0; i -= 1) {
          const v = parentV[i * 103 + actual];
          if (v < 0) { completo = false; break; }
          hist[i] = v;
          actual = parentA[i * 103 + actual];
        }
        if (!completo) continue;
        const vals = [inicio, ...hist, acc];
        const texto = transcribirYValidar(api, vals, validador);
        if (texto && (!mejor || total < mejor.costo)) mejor = { texto, costo: total };
      }
    }
    return mejor;
  }

  function bordesPerfil(r) {
    const e = [];
    for (let x = 1; x < r.length; x += 1) {
      const a = r[x - 1];
      const b = r[x];
      if ((a >= 0.5) !== (b >= 0.5)) {
        const den = b - a;
        const t = Math.abs(den) > 1e-6 ? (0.5 - a) / den : 0.5;
        e.push(x - 1 + t);
      }
    }
    return e;
  }

  function costeInicio(r, x0, w, bits) {
    let mejor = Infinity;
    const L = 11;
    const i0 = Math.max(0, Math.floor(x0 - 2));
    const i1 = Math.min(r.length, Math.ceil(x0 + L * w + 2));
    const pLen = i1 - i0;
    if (pLen < 5) return Infinity;
    const obs = new Float32Array(pLen);
    let obs2 = 0;
    for (let p = 0; p < pLen; p += 1) { obs[p] = r[i0 + p]; obs2 += obs[p] * obs[p]; }
    let base = null;
    for (const v of [103, 104, 105]) {
      const t = tablaCostesSimbolo(r, x0, w, L, null);
      if (!t) return Infinity;
      base = t;
      // evaluar solo este patrón con la base ya calculada
      let lineal = 0, cuadratico = 0;
      const pattern = bits.simbolos[v];
      for (let m = 0; m < L; m += 1) {
        if (!pattern[m]) continue;
        lineal += base.dots[m];
        for (let k = 0; k < L; k += 1) if (pattern[k]) cuadratico += base.gram[m * L + k];
      }
      const c = Math.max(0, base.obs2 - 2 * lineal + cuadratico);
      if (c < mejor) mejor = c;
    }
    return mejor;
  }

  function estimarGeometrias(r, bits, nCandidatos = 2, opciones = {}) {
    if (!r || r.length < 80) return null;
    const wMin = opciones.wMin ?? 1.15;
    const wMax = opciones.wMax ?? 3.2;
    const altos = [];
    for (let i = 0; i < r.length; i += 1) if (r[i] > 0.25) altos.push(i);
    if (altos.length < 10) return null;
    const clusters = [];
    let ini = altos[0];
    let prev = altos[0];
    for (let k = 1; k < altos.length; k += 1) {
      const x = altos[k];
      if (x - prev > 24) { clusters.push([ini, prev]); ini = x; }
      prev = x;
    }
    clusters.push([ini, prev]);
    let cluster = clusters[0];
    let mejorConteo = -1;
    for (const cl of clusters) {
      let n = 0;
      for (let x = cl[0]; x <= cl[1]; x += 1) if (r[x] > 0.4) n += 1;
      if (n > mejorConteo) { mejorConteo = n; cluster = cl; }
    }
    const a = cluster[0];
    const b = cluster[1];
    const edges = bordesPerfil(r).filter((x) => x >= a - 2 && x <= b + 3);
    if (edges.length < 10) return null;
    const concentracion = (w) => {
      let c = 0, s = 0;
      const k = 2 * Math.PI / w;
      for (const e of edges) { c += Math.cos(k * e); s += Math.sin(k * e); }
      return { rho: Math.hypot(c, s) / edges.length, ang: Math.atan2(s, c) };
    };
    let mejorW = 1.8;
    let mejorRho = -1;
    for (let w = wMin; w <= wMax; w += 0.004) {
      const { rho } = concentracion(w);
      if (rho > mejorRho) { mejorRho = rho; mejorW = w; }
    }
    const centro = mejorW;
    const wFin = Math.min(wMax, centro + 0.01);
    for (let w = Math.max(wMin, centro - 0.01); w <= wFin; w += 0.00025) {
      const { rho } = concentracion(w);
      if (rho > mejorRho) { mejorRho = rho; mejorW = w; }
    }
    const { ang } = concentracion(mejorW);
    let frac = ang / (2 * Math.PI);
    frac -= Math.floor(frac);
    let fase = frac * mejorW;
    let k0 = Math.round((edges[0] - fase) / mejorW);
    let xFase = fase + k0 * mejorW;
    // Refinar x0 con el patrón de inicio, dentro de ±1.8 px del primer borde.
    let x0 = xFase;
    let mejorInicio = Infinity;
    for (let dx = -1.8; dx <= 1.8 + 1e-9; dx += 0.06) {
      const cand = edges[0] + dx;
      if (cand < -1 || cand >= r.length) continue;
      const c = costeInicio(r, cand, mejorW, bits);
      if (c < mejorInicio) { mejorInicio = c; x0 = cand; }
    }
    const ultimo = edges[edges.length - 1];
    const nEst = (ultimo - x0) / mejorW;
    const candidatosN = [];
    for (let nData = 1; nData <= 45; nData += 1) {
      const N = 11 * (nData + 2) + 13;
      candidatosN.push({ nData, N, dist: Math.abs(N - nEst) });
    }
    candidatosN.sort((p, q) => p.dist - q.dist);
    return { x0, w: mejorW, rho: mejorRho, candidatos: candidatosN.slice(0, nCandidatos), a, b, edges };
  }

  function afinarYDecodificar(r, geom, bits, api, validador, opciones = {}) {
    const nData = geom.nData;
    const evaluar = (xx, ww) => {
      const res = decodificarConGeometria(r, xx, ww, nData, bits, api, validador, opciones);
      if (!res) return null;
      return { ...res, x0: xx, w: ww, nData };
    };
    let actual = evaluar(geom.x0, geom.w);
    if (!actual) return null;
    // Búsqueda gruesa de x0: el primer borde restaurado puede estar corrido
    // varios píxeles si la red no reconstruyó bien la primera barra.
    let mejorX = actual;
    for (let dx = -2.5; dx <= 2.51; dx += 0.5) {
      if (Math.abs(dx) < 1e-6) continue;
      const cand = evaluar(geom.x0 + dx, geom.w);
      if (cand && cand.costo < mejorX.costo - 1e-6) mejorX = cand;
    }
    actual = mejorX;
    // Búsqueda de anchura de módulo alrededor de la estimación por fases.
    let mejorW = actual;
    for (const dw of [-0.006, -0.003, 0.003, 0.006]) {
      const cand = evaluar(actual.x0, geom.w + dw);
      if (cand && cand.costo < mejorW.costo - 1e-6) mejorW = cand;
    }
    actual = mejorW;
    let x0 = actual.x0;
    let w = actual.w;
    let pasoX = 0.34;
    let pasoW = 0.0025;
    for (let ronda = 0; ronda < 3; ronda += 1) {
      let mejorVecino = actual;
      const vecinos = [
        [x0 + pasoX, w], [x0 - pasoX, w], [x0, w + pasoW], [x0, w - pasoW],
      ];
      for (const [xx, ww] of vecinos) {
        const cand = evaluar(xx, ww);
        if (cand && cand.costo < mejorVecino.costo - 1e-6) mejorVecino = cand;
      }
      if (mejorVecino.costo < actual.costo - 1e-6) {
        actual = mejorVecino;
        x0 = actual.x0; w = actual.w;
      } else {
        pasoX /= 2;
        pasoW /= 2;
      }
    }
    return actual;
  }

  function aplicarMejorDuro(destino, costo, simbolos) {
    if (!Number.isFinite(costo)) return;
    const mejoraCosto = !Number.isFinite(destino.costo) || costo < destino.costo;
    const mismaCostoMasSimbolos = costo === destino.costo
      && Number.isFinite(simbolos)
      && simbolos > (Number.isFinite(destino.simbolos) ? destino.simbolos : 0);
    if (!mejoraCosto && !mismaCostoMasSimbolos) return;
    destino.costo = costo;
    destino.simbolos = Number.isFinite(simbolos) ? simbolos : 0;
  }

  function decodificarPerfilGram(restaurado, api, validador, opciones = {}) {
    if (!api || typeof api.transcribir !== "function") return null;
    const bits = bitsCode128(api);
    if (!bits) return null;
    const geom = estimarGeometrias(restaurado, bits, opciones.candidatosN || 2, opciones);
    if (!geom) return null;
    const candidatos = opciones.largo ? [{ nData: opciones.largo }] : geom.candidatos;
    if (!candidatos.length) return null;
    // `umbral` es el corte de aceptación tras el DP; no se propaga a
    // decodificarConGeometria, que solo recibe `wMin`/`sigma`/`simbolos`/`inicios`.
    const umbral = opciones.umbral ?? UMBRALES_RESIDUO.fuerte;
    const intentar = (opcionesDp) => {
      let encontrado = null;
      for (const c of candidatos) {
        const res = afinarYDecodificar(restaurado, {
          x0: geom.x0, w: geom.w, nData: c.nData,
        }, bits, api, validador, opcionesDp);
        if (!res) continue;
        const N = 11 * (c.nData + 2) + 13;
        const resid = res.costo / (N * res.w);
        if (!encontrado || resid < encontrado.resid) {
          encontrado = { ...res, resid, N };
        }
        if (resid <= UMBRALES_RESIDUO.objetivo) break;
      }
      return encontrado;
    };
    const extraDp = { wMin: opciones.wMin ?? 0.5 };
    if (opciones.sigma) extraDp.sigma = opciones.sigma;
    let mejor = intentar({ simbolos: bits.guia, inicios: [104], ...extraDp });
    if (!mejor || mejor.resid > umbral) {
      const general = intentar({ ...extraDp });
      if (general && (!mejor || general.resid < mejor.resid)) mejor = general;
    }
    if (!mejor) return null;
    // Un texto soft solo se acepta si la reconstrucción es muy buena.
    if (mejor.resid > umbral) return null;
    return mejor;
  }

  // Estima la longitud probable del código usando los patrones de inicio y
  // parada, y decodifica el perfil con la geometría ya estimada. Sirve para
  // etiquetas muy borrosas donde el estimador de fases confunde la longitud.
  function decodificarLongitudAutomatica(restaurado, api, validador, opciones = {}) {
    const bits = bitsCode128(api);
    if (!bits) return null;
    const geom = estimarGeometrias(restaurado, bits, opciones.candidatosN || 2, opciones);
    if (!geom) return null;
    const x0 = geom.x0, w = geom.w;
    const ci = costeInicio(restaurado, x0, w, bits);
    if (!isFinite(ci)) return null;
    const maxN = opciones.maxLargo || 45;
    let mejorLargo = 0;
    let mejorCoste = Infinity;
    for (let nData = 3; nData <= maxN; nData += 1) {
      const xstop = x0 + 11 * (nData + 2) * w;
      const N = 11 * (nData + 2) + 13;
      if (x0 + N * w > restaurado.length + 3) break;
      const cp = costoParada(restaurado, xstop, w, bits.parada);
      if (!isFinite(cp)) continue;
      const coste = ci / (11 * w) + cp / (13 * w);
      if (coste < mejorCoste) { mejorCoste = coste; mejorLargo = nData; }
    }
    if (!mejorLargo) return null;
    const res = decodificarPerfilGram(restaurado, api, validador, {
      ...opciones, largo: mejorLargo,
    });
    if (!res) return null;
    return { ...res, largo: mejorLargo };
  }

  function crearRestaurador(modelo) {
    const votos = new Map();
    const utils = () => window.EscaneoBarras && window.EscaneoBarras.utilidades;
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
                validarTexto: (texto) => PATRON_GUIA.test(texto),
              });
              if (r && r.texto && PATRON_GUIA.test(r.texto)) {
                const previo = encontrados.get(r.texto)
                  || { texto: r.texto, veces: 0, costo: Infinity, simbolos: 0 };
                previo.veces += 1;
                aplicarMejorDuro(previo, r.costo, r.simbolos);
                encontrados.set(r.texto, previo);
              }
            }
          }
        }
      }
      let blando = decodificarPerfilGram(restaurado, api, (texto) => PATRON_GUIA.test(texto));
      if (!blando || (Number.isFinite(blando.resid) && blando.resid > UMBRALES_RESIDUO.segundaPasada)) {
        // Segunda pasada solo para la zona no explorada de módulos < 1,15 px,
        // con umbral de residuo estricto para no introducir falsos positivos.
        const bajo = decodificarPerfilGram(restaurado, api, (texto) => PATRON_GUIA.test(texto),
          { wMin: 0.7, wMax: 1.15, umbral: UMBRALES_RESIDUO.segundaPasada });
        if (bajo && (!blando || !Number.isFinite(blando.resid) || bajo.resid < blando.resid)) {
          blando = bajo;
        }
      }
      if (blando && blando.texto && PATRON_GUIA.test(blando.texto)) {
        const previo = encontrados.get(blando.texto)
          || { texto: blando.texto, veces: 0, costo: Infinity, simbolos: 0 };
        previo.veces = Math.max(previo.veces, 6);
        if (Number.isFinite(blando.resid)) {
          previo.resid = Math.min(Number.isFinite(previo.resid) ? previo.resid : Infinity, blando.resid);
        }
        encontrados.set(blando.texto, previo);
      }
      return Array.from(encontrados.values());
    }
    function registrar(candidatos) {
      for (const c of candidatos) {
        const actual = votos.get(c.texto)
          || { texto: c.texto, veces: 0, costo: Infinity, simbolos: 0 };
        actual.veces += 1;
        aplicarMejorDuro(actual, c.costo, c.simbolos);
        if (Number.isFinite(c.resid)) {
          actual.resid = Math.min(Number.isFinite(actual.resid) ? actual.resid : Infinity, c.resid);
        }
        votos.set(c.texto, actual);
      }
      const ordenCosto = (c) => (Number.isFinite(c.costo) ? c.costo : (Number.isFinite(c.resid) ? c.resid : Infinity));
      return Array.from(votos.values()).sort(
        (a, b) => b.veces - a.veces || ordenCosto(a) - ordenCosto(b) || String(a.texto).localeCompare(String(b.texto))
      );
    }
    return {
      cargarPerfil(perfil) {
        const restaurado = restaurarPerfil(modelo, perfil);
        const candidatos = decodificarPerfilRestaurado(restaurado);
        return { restaurado, candidatos, ranking: registrar(candidatos) };
      },
      decodificarRestaurado(restaurado) { return decodificarPerfilRestaurado(restaurado); },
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
    const x1 = W;
    const y0 = Math.max(0, Math.floor(H * 70 / 480));
    const y1 = Math.min(H, Math.floor(H * 420 / 480));
    const radio = Math.max(4, Math.round(20 * W / 640));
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
        const oscuro = suaveFila[x] < base[x] * 0.985;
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
    const elegidos = [];
    for (const y of candidatos) {
      if (elegidos.every((e) => Math.abs(e - y) >= separacion)) elegidos.push(y);
      if (elegidos.length >= 6) break;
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
    const roiX0 = Math.max(0, opciones.roiX0 ?? 0);
    const roiX1 = Math.min(W - 1, opciones.roiX1 ?? (W - 1));
    const anchoRoi = Math.max(1, roiX1 - roiX0);
    const acumulado = new Float64Array(640);
    let usados = 0;
    const maxShift = Math.max(4, Math.round(24 * W / 640));
    const indice = (x) => Math.max(0, Math.min(W - 1, x));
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
      // Muestrear la ROI (o el ancho completo) a 640 con la fila desplazada.
      for (let x = 0; x < 640; x += 1) {
        const mx = roiX0 + (x * anchoRoi) / 639 + shift;
        const i0 = Math.floor(mx);
        const frac = mx - i0;
        const v0 = gris[off + indice(i0)];
        const v1 = gris[off + indice(i0 + 1)];
        acumulado[x] += 255 - (v0 * (1 - frac) + v1 * frac);
      }
      usados += 1;
    }
    const perfil = new Float32Array(640);
    if (!usados) {
      for (let x = 0; x < 640; x += 1) {
        const mx = roiX0 + (x * anchoRoi) / 639;
        const i0 = Math.floor(mx), frac = mx - i0;
        const v0 = 255 - gris[offRef + indice(i0)];
        const v1 = 255 - gris[offRef + indice(i0 + 1)];
        perfil[x] = v0 * (1 - frac) + v1 * frac;
      }
      return perfil;
    }
    for (let x = 0; x < 640; x += 1) perfil[x] = acumulado[x] / usados;
    return perfil;
  }


  // Mejora de cuadro en tiempo real para cámara: normaliza iluminación local
  // (Retinex-lite), adapta el contraste por varianza local y aplica unsharp
  // suave. Trabaja sobre el recorte reducido (640 px) para no cargar el video.
  function mejorarCuadroGris(gris, W, H, opciones = {}) {
    const L = W * H;
    if (!L) return gris;
    const S = W + 1;
    const I = new Float64Array((H + 1) * S);
    const I2 = new Float64Array((H + 1) * S);
    for (let y = 0; y < H; y += 1) {
      let rs = 0, rq = 0;
      const off = y * W;
      const prev = y * S;
      const cur = (y + 1) * S;
      for (let x = 0; x < W; x += 1) {
        const v = gris[off + x];
        rs += v; rq += v * v;
        I[cur + x + 1] = I[prev + x + 1] + rs;
        I2[cur + x + 1] = I2[prev + x + 1] + rq;
      }
    }
    const radio = Math.max(6, Math.round((opciones.radio ?? 18) * W / 640));
    const objetivo = opciones.objetivo ?? 22;
    const fuerza = opciones.fuerza ?? 0.9;
    const tmp = new Float32Array(L);
    for (let y = 0; y < H; y += 1) {
      const y0 = Math.max(0, y - radio), y1 = Math.min(H - 1, y + radio);
      const r0 = y0 * S, r1 = (y1 + 1) * S;
      for (let x = 0; x < W; x += 1) {
        const x0 = Math.max(0, x - radio), x1 = Math.min(W - 1, x + radio);
        const n = (x1 - x0 + 1) * (y1 - y0 + 1);
        const suma = I[r1 + x1 + 1] - I[r0 + x1 + 1] - I[r1 + x0] + I[r0 + x0];
        const suma2 = I2[r1 + x1 + 1] - I2[r0 + x1 + 1] - I2[r1 + x0] + I2[r0 + x0];
        const media = suma / n;
        const varianza = Math.max(0, suma2 / n - media * media);
        const desvio = Math.sqrt(varianza);
        const ganancia = Math.max(1, Math.min(2.4, objetivo / (desvio + 6)));
        const diff = gris[y * W + x] - media;
        tmp[y * W + x] = 128 + diff * ganancia * fuerza;
      }
    }
    // Unsharp suave con núcleo 3x3 (caja) y estirado global por percentiles.
    const hist = new Uint32Array(256);
    const out = new Uint8Array(L);
    for (let y = 0; y < H; y += 1) {
      const yu = Math.max(0, y - 1) * W, yd = Math.min(H - 1, y + 1) * W, yc = y * W;
      for (let x = 0; x < W; x += 1) {
        const xl = Math.max(0, x - 1), xr = Math.min(W - 1, x + 1);
        const media = (tmp[yu + xl] + tmp[yu + x] + tmp[yu + xr]
          + tmp[yc + xl] + tmp[yc + x] + tmp[yc + xr]
          + tmp[yd + xl] + tmp[yd + x] + tmp[yd + xr]) / 9;
        const v = Math.max(0, Math.min(255, tmp[yc + x] + 0.45 * (tmp[yc + x] - media)));
        out[yc + x] = Math.round(v);
        hist[out[yc + x]] += 1;
      }
    }
    const p2 = Math.floor(L * 0.02), p98 = Math.floor(L * 0.98);
    let acc = 0, lo = 0, hi = 255;
    for (let i = 0; i < 256; i += 1) { acc += hist[i]; if (acc >= p2) { lo = i; break; } }
    acc = 0;
    for (let i = 0; i < 256; i += 1) { acc += hist[i]; if (acc >= p98) { hi = i; break; } }
    if (hi - lo > 24) {
      const factor = 244 / (hi - lo);
      for (let i = 0; i < L; i += 1) {
        out[i] = Math.max(0, Math.min(255, Math.round((out[i] - lo) * factor + 6)));
      }
    }
    return out;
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
    const offsets = opciones.desplazamientos ?? [0, -6, 6, -12, 12];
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
    CLAVE_RESTAURACION_IA,
    textoRestauracionDesactivada,
    restauracionIaActiva,
    guardarRestauracionIa,
    liberarModelosCargados,
    cargarModelo,
    cargarModelos,
    restaurarPerfil,
    crearRestaurador,
    crearRestauradorMultiple,
    inferir,
    inferirTCN,
    normalizar,
    puntajeFilas,
    perfilDeBanda,
    procesarCuadro,
    patronGuia: PATRON_GUIA,
    umbralesResiduo: UMBRALES_RESIDUO,
    reducirCuadroGris,
    mejorarCuadroGris,
    bandasConDesplazamiento,
    decodificarPerfilGram,
    decodificarLongitudAutomatica,
    estimarGeometrias,
    _privado: { leerPesos, erf, geluEnSitio, conv1d, maxPool2, up2, concatenar, bitsCode128, decodificarConGeometria, costeInicio, costoParada },
  };
  if (typeof window !== "undefined") window.RestauracionBarras = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})();
