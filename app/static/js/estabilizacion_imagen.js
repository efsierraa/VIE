// Estabilización de imagen para los lectores de códigos de cámara.
// Preferencia por dispositivo y estabilización por ráfaga: una ráfaga corta de
// cuadros se alinea por traslación y se elige el cuadro más nítido o la fusión
// alineada si queda más nítida (ver docs/escaneo-barras.md).
(function () {
  "use strict";

  if (typeof window === "undefined") return;
  if (window.EstabilizacionImagen) return;

  const CLAVE_ESTABILIZACION = "vie_estabilizacion_imagen";
  const TAMANO_RAFAGA = 3;
  const MAX_LADO_BUSQUEDA = 360;
  const RADIO_RELATIVO = 0.03;
  const MEJORA_MINIMA_FUSION = 1.02;
  const REGISTRO = Object.freeze({
    gradienteMinimo: 9,
    muestrasMinimas: 30,
    determinanteMinimo: 1e-3,
    pasoMaximo: 0.75,
    pasoConvergencia: 0.003,
    iteraciones: 5,
  });

  // Activada por defecto: solo el valor explícito "0" la desactiva.
  function estabilizacionActiva() {
    try {
      if (typeof localStorage === "undefined") return true;
      return localStorage.getItem(CLAVE_ESTABILIZACION) !== "0";
    } catch (err) {
      return true;
    }
  }

  function guardarEstabilizacion(activa) {
    try {
      if (typeof localStorage === "undefined") return false;
      localStorage.setItem(CLAVE_ESTABILIZACION, activa ? "1" : "0");
      return true;
    } catch (err) {
      console.error("guardar preferencia de estabilización:", err);
      return false;
    }
  }

  function limitar(valor, minimo, maximo) {
    return valor < minimo ? minimo : valor > maximo ? maximo : valor;
  }

  // Convierte píxeles RGBA a gris con la luminancia compartida por los lectores.
  // Devuelve el número de píxeles convertidos: si `datos` trae menos de
  // `total * 4` bytes, el llamador debe comprobar el retorno antes de usar
  // `destino` (los píxeles restantes no se tocan).
  function grisDeRgba(datos, destino, total = destino ? destino.length : 0) {
    if (!datos || !destino || !total) return 0;
    const n = Math.min(total, destino.length, Math.floor(datos.length / 4));
    for (let i = 0, j = 0; i < n; i += 1, j += 4) {
      destino[i] =
        (datos[j] * 77 + datos[j + 1] * 150 + datos[j + 2] * 29) >> 8;
    }
    return n;
  }

  function roiEntero(roi, ancho, alto) {
    if (!roi || typeof roi !== "object")
      return { x0: 0, y0: 0, x1: ancho, y1: alto };
    const esNumero = (valor) =>
      typeof valor === "number" && Number.isFinite(valor);
    const x0 = esNumero(roi.x0) ? Math.floor(roi.x0) : 0;
    const y0 = esNumero(roi.y0) ? Math.floor(roi.y0) : 0;
    const x1 = esNumero(roi.x1) ? Math.ceil(roi.x1) : ancho;
    const y1 = esNumero(roi.y1) ? Math.ceil(roi.y1) : alto;
    const izquierda = Math.max(0, Math.min(ancho, x0));
    const derecha = Math.max(0, Math.min(ancho, x1));
    const arriba = Math.max(0, Math.min(alto, y0));
    const abajo = Math.max(0, Math.min(alto, y1));
    if (derecha - izquierda < 4 || abajo - arriba < 4)
      return { x0: 0, y0: 0, x1: ancho, y1: alto };
    return { x0: izquierda, y0: arriba, x1: derecha, y1: abajo };
  }

  // Mide el gradiente medio de la zona (o del cuadro completo). Un cuadro
  // desenfocado o movido tiene menos cambios de intensidad que uno nítido.
  function evaluarNitidez(cuadro, ancho, alto, opciones = {}) {
    if (
      !cuadro ||
      !Number.isInteger(ancho) ||
      !Number.isInteger(alto) ||
      ancho < 4 ||
      alto < 4
    )
      return 0;
    if (typeof cuadro.length !== "number" || cuadro.length < ancho * alto)
      return 0;
    const roi = roiEntero(opciones.roi, ancho, alto);
    const paso =
      Number.isFinite(opciones.paso) && opciones.paso > 0
        ? Math.max(1, Math.round(opciones.paso))
        : Math.max(1, Math.round(Math.max(ancho, alto) / MAX_LADO_BUSQUEDA));
    // `roiEntero` ya recorta al cuadro; se repite el límite para que un ROI
    // externo inválido no produzca índices fuera de rango ni NaN.
    const xIni = Math.max(paso, roi.x0 + paso);
    const yIni = Math.max(paso, roi.y0 + paso);
    const xFin = Math.min(ancho - paso, roi.x1 - paso);
    const yFin = Math.min(alto - paso, roi.y1 - paso);
    if (xFin <= xIni || yFin <= yIni) return 0;
    let suma = 0;
    let n = 0;
    for (let y = yIni; y < yFin; y += paso) {
      const base = y * ancho;
      const arriba = base - paso * ancho;
      const abajo = base + paso * ancho;
      for (let x = xIni; x < xFin; x += paso) {
        const p = base + x;
        suma +=
          Math.abs(cuadro[p + paso] - cuadro[p - paso]) +
          Math.abs(cuadro[arriba + x] - cuadro[abajo + x]);
        n += 1;
      }
    }
    return n > 0 ? suma / n : 0;
  }

  function reducirGris(cuadro, ancho, alto, factor) {
    const w = Math.max(1, Math.floor(ancho / factor));
    const h = Math.max(1, Math.floor(alto / factor));
    const datos = new Float32Array(w * h);
    const norm = 1 / (factor * factor);
    for (let y = 0; y < h; y += 1) {
      const fy = y * factor;
      for (let x = 0; x < w; x += 1) {
        const fx = x * factor;
        let suma = 0;
        for (let dy = 0; dy < factor; dy += 1) {
          const base = (fy + dy) * ancho + fx;
          for (let dx = 0; dx < factor; dx += 1) suma += cuadro[base + dx];
        }
        datos[y * w + x] = suma * norm;
      }
    }
    return { datos, w, h };
  }

  function gradientesReducidos(red, factor = 1) {
    const { datos, w, h } = red;
    const gx = new Float32Array(w * h);
    const gy = new Float32Array(w * h);
    const escala = factor * 0.5;
    for (let y = 1; y < h - 1; y += 1) {
      for (let x = 1; x < w - 1; x += 1) {
        const p = y * w + x;
        // El gradiente se expresa en unidades de píxel original: multiplicar
        // por el factor del nivel mantiene el umbral de muestras entre escalas.
        gx[p] = (datos[p + 1] - datos[p - 1]) * escala;
        gy[p] = (datos[p + w] - datos[p - w]) * escala;
      }
    }
    return { gx, gy };
  }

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
    const { datos: ref, w, h } = refRed;
    const obj = objRed.datos;
    const radio = Math.max(
      1,
      Math.min(radioNivel, Math.floor(Math.min(w, h) / 2)),
    );
    let mejor = Infinity;
    let mejorX = 0;
    let mejorY = 0;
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
        if (n === 0) continue;
        const costo = suma / n;
        if (costo < mejor) {
          mejor = costo;
          mejorX = dx;
          mejorY = dy;
        }
      }
    }
    const encontrado = Number.isFinite(mejor);
    return {
      x: mejorX,
      y: mejorY,
      costo: encontrado ? mejor : Infinity,
      encontrado,
    };
  }

  function refinarLK(
    refRed,
    objRed,
    objGrad,
    inicialX,
    inicialY,
    iteraciones = REGISTRO.iteraciones,
  ) {
    const { datos: ref, w, h } = refRed;
    const obj = objRed.datos;
    const gxMap = objGrad.gx;
    const gyMap = objGrad.gy;
    const mx = Math.floor(w * 0.06);
    const my = Math.floor(h * 0.06);
    const paso = 2;
    let sx = inicialX;
    let sy = inicialY;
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
            ga +
            (gb - ga) * fx +
            (gc - ga) * fy +
            (ga - gb - gc + ge) * fx * fy;
          const ha = gyMap[base];
          const hb = gyMap[base + 1];
          const hc = gyMap[base + w];
          const he = gyMap[base + w + 1];
          const gy =
            ha +
            (hb - ha) * fx +
            (hc - ha) * fy +
            (ha - hb - hc + he) * fx * fy;
          if (gx * gx + gy * gy < REGISTRO.gradienteMinimo) continue;
          const error = ref[y * w + x] - valor;
          gxx += gx * gx;
          gxy += gx * gy;
          gyy += gy * gy;
          gxt += gx * error;
          gyt += gy * error;
          n += 1;
        }
      }
      if (n < REGISTRO.muestrasMinimas) break;
      const det = gxx * gyy - gxy * gxy;
      if (Math.abs(det) < REGISTRO.determinanteMinimo) break;
      const dx = limitar(
        (gyy * gxt - gxy * gyt) / det,
        -REGISTRO.pasoMaximo,
        REGISTRO.pasoMaximo,
      );
      const dy = limitar(
        (gxx * gyt - gxy * gxt) / det,
        -REGISTRO.pasoMaximo,
        REGISTRO.pasoMaximo,
      );
      sx += dx;
      sy += dy;
      if (Math.abs(dx) + Math.abs(dy) < REGISTRO.pasoConvergencia) break;
    }
    return { x: sx, y: sy };
  }

  function crearReducidos(cuadros, ancho, alto) {
    const maxLado = Math.max(ancho, alto);
    const factorGrueso = Math.max(2, Math.round(maxLado / 160));
    const factorFino = Math.max(1, Math.round(factorGrueso / 2));
    const reducidos = cuadros.map((cuadro) => {
      const grueso = reducirGris(cuadro, ancho, alto, factorGrueso);
      const fino = reducirGris(cuadro, ancho, alto, factorFino);
      return {
        grueso,
        fino,
        grad: gradientesReducidos(fino, factorFino),
        rejilla: crearRejilla(grueso.w, grueso.h, 2),
      };
    });
    return { reducidos, factorGrueso, factorFino };
  }

  // Desplazamiento del contenido de `objetivo` respecto de `referencia`:
  // `objetivo(x + dx, y + dy)` se parece a `referencia(x, y)`. El signo es el
  // mismo que usa `componerFusion` al muestrear cada cuadro en la referencia.
  function estimarDesplazamiento(
    refRed,
    objRed,
    radioPx,
    factorGrueso,
    factorFino,
  ) {
    const radioGrueso = Math.max(1, Math.ceil(radioPx / factorGrueso));
    const grueso = bloquesGruesos(
      refRed.grueso,
      objRed.grueso,
      radioGrueso,
      refRed.rejilla,
    );
    const inicialX = (grueso.x * factorGrueso) / factorFino;
    const inicialY = (grueso.y * factorGrueso) / factorFino;
    if (!grueso.encontrado)
      return { dx: 0, dy: 0, costo: Infinity, encontrado: false };
    const fino = refinarLK(
      refRed.fino,
      objRed.fino,
      objRed.grad,
      inicialX,
      inicialY,
    );
    return {
      dx: fino.x * factorFino,
      dy: fino.y * factorFino,
      costo: grueso.costo,
      encontrado: true,
    };
  }

  function pesosDe(puntajes) {
    let maximo = 1e-6;
    for (let i = 0; i < puntajes.length; i += 1) {
      const valor = Number.isFinite(puntajes[i]) ? puntajes[i] : 0;
      if (valor > maximo) maximo = valor;
    }
    // La referencia es el cuadro de mayor puntaje y ya obtiene peso 1; no se
    // añade un trato especial que diverja del banco.
    return puntajes.map((valor) => {
      const s = Number.isFinite(valor) ? valor : 0;
      return Math.pow(Math.max(0.01, s / maximo), 2);
    });
  }

  function componerFusion(
    cuadros,
    referencia,
    desplazamientos,
    pesos,
    ancho,
    alto,
    roi,
  ) {
    const salida = new Uint8Array(referencia);
    const area = roiEntero(roi, ancho, alto);
    const anchoRoi = area.x1 - area.x0;
    const altoRoi = area.y1 - area.y0;
    const acumulado = new Float32Array(anchoRoi * altoRoi);
    const pesoAcumulado = new Float32Array(anchoRoi * altoRoi);
    for (let k = 0; k < cuadros.length; k += 1) {
      const cuadro = cuadros[k];
      const peso = Number.isFinite(pesos[k]) ? pesos[k] : 0;
      if (
        !cuadro ||
        typeof cuadro.length !== "number" ||
        cuadro.length < ancho * alto ||
        !(peso > 0)
      )
        continue;
      const despl = desplazamientos[k] || [0, 0];
      // Se redondea a píxel entero para no introducir el suavizado bilineal
      // que difumina módulos de 1,6–2,4 px; el banco mide que la fusión
      // subpíxel queda por debajo del selector.
      const ix = Math.round(Number.isFinite(despl[0]) ? despl[0] : 0);
      const iy = Math.round(Number.isFinite(despl[1]) ? despl[1] : 0);
      for (let y = area.y0; y < area.y1; y += 1) {
        const yy = y + iy;
        if (yy < 0 || yy >= alto) continue;
        const base = (y - area.y0) * anchoRoi;
        const baseOrigen = yy * ancho;
        for (let x = area.x0; x < area.x1; x += 1) {
          const xx = x + ix;
          if (xx < 0 || xx >= ancho) continue;
          const p = base + (x - area.x0);
          acumulado[p] += cuadro[baseOrigen + xx] * peso;
          pesoAcumulado[p] += peso;
        }
      }
    }
    for (let y = area.y0; y < area.y1; y += 1) {
      const base = (y - area.y0) * anchoRoi;
      const baseSalida = y * ancho;
      for (let x = area.x0; x < area.x1; x += 1) {
        const p = base + (x - area.x0);
        if (pesoAcumulado[p] > 0)
          salida[baseSalida + x] = Math.round(
            limitar(acumulado[p] / pesoAcumulado[p], 0, 255),
          );
      }
    }
    return salida;
  }

  // Recibe cuadros en grises del mismo tamaño. Devuelve el elegido, la fusión
  // alineada si supera en nitidez al más nítido, y los diagnósticos del intento.
  function estabilizarRafaga(cuadros, ancho, alto, opciones = {}) {
    if (!Array.isArray(cuadros) || cuadros.length === 0) {
      throw new Error("estabilizarRafaga: faltan cuadros");
    }
    if (
      !Number.isInteger(ancho) ||
      !Number.isInteger(alto) ||
      ancho < 4 ||
      alto < 4
    ) {
      throw new Error("estabilizarRafaga: dimensiones inválidas");
    }
    const maxCuadros =
      Number.isFinite(opciones.maxCuadros) && opciones.maxCuadros >= 1
        ? Math.floor(opciones.maxCuadros)
        : 4;
    const validos = cuadros
      .filter(
        (c) => c && typeof c.length === "number" && c.length >= ancho * alto,
      )
      .slice(0, maxCuadros);
    if (validos.length === 0)
      throw new Error("estabilizarRafaga: cuadros inválidos");
    const roi = roiEntero(opciones.roi, ancho, alto);
    const puntajes = validos.map((cuadro) => {
      const valor = evaluarNitidez(cuadro, ancho, alto, { ...opciones, roi });
      return Number.isFinite(valor) ? Math.max(0, valor) : 0;
    });
    let indiceNitido = 0;
    for (let i = 1; i < puntajes.length; i += 1) {
      if (puntajes[i] >= puntajes[indiceNitido]) indiceNitido = i;
    }
    const base = {
      // Copia: el llamador puede reutilizar los buffers de la ráfaga en la
      // siguiente pasada sin alterar este resultado.
      cuadro: new Uint8Array(validos[indiceNitido]),
      indice: indiceNitido,
      indiceNitido,
      metodo: "nitido",
      puntajes,
      desplazamientos: validos.map(() => [0, 0]),
      nitidez: puntajes[indiceNitido],
      nitidezFusion: null,
    };
    if (validos.length < 2 || opciones.sinAlineacion) return base;
    const maxLado = Math.max(ancho, alto);
    const radio = Number.isFinite(opciones.radio)
      ? Math.max(1, Math.round(opciones.radio))
      : Math.max(2, Math.round(maxLado * RADIO_RELATIVO));
    const maxDesplazamiento = Number.isFinite(opciones.maxDesplazamiento)
      ? opciones.maxDesplazamiento
      : Math.max(8, maxLado * 0.25);
    const { reducidos, factorGrueso, factorFino } = crearReducidos(
      validos,
      ancho,
      alto,
    );
    const desplazamientos = validos.map((_, i) => {
      if (i === indiceNitido) return [0, 0];
      const est = estimarDesplazamiento(
        reducidos[indiceNitido],
        reducidos[i],
        radio,
        factorGrueso,
        factorFino,
      );
      if (
        !est.encontrado ||
        Math.abs(est.dx) > maxDesplazamiento ||
        Math.abs(est.dy) > maxDesplazamiento
      )
        return [0, 0];
      return [est.dx, est.dy];
    });
    const hayMovimiento = desplazamientos.some(
      ([dx, dy]) => Math.abs(dx) >= 0.5 || Math.abs(dy) >= 0.5,
    );
    if (!hayMovimiento) {
      return { ...base, desplazamientos, nitidezFusion: null };
    }
    const pesos = pesosDe(puntajes);
    // La fusión se limita al interior estable del ROI (sin la banda donde un
    // cuadro desplazado sale del ROI) para no dejar costuras en la imagen final
    // ni medir un gradiente artificial en el borde.
    let margen = 1;
    for (let i = 0; i < desplazamientos.length; i += 1) {
      margen = Math.max(
        margen,
        Math.ceil(Math.abs(desplazamientos[i][0])),
        Math.ceil(Math.abs(desplazamientos[i][1])),
      );
    }
    let roiNitidez = roi;
    if (roi.x1 - roi.x0 > margen * 2 && roi.y1 - roi.y0 > margen * 2) {
      roiNitidez = {
        x0: roi.x0 + margen,
        y0: roi.y0 + margen,
        x1: roi.x1 - margen,
        y1: roi.y1 - margen,
      };
    }
    const fusion = componerFusion(
      validos,
      validos[indiceNitido],
      desplazamientos,
      pesos,
      ancho,
      alto,
      roiNitidez,
    );
    const nitidezRefRoi = evaluarNitidez(validos[indiceNitido], ancho, alto, {
      ...opciones,
      roi: roiNitidez,
    });
    const nitidezFusionRoi = evaluarNitidez(fusion, ancho, alto, {
      ...opciones,
      roi: roiNitidez,
    });
    const nitidezFusion = Number.isFinite(nitidezFusionRoi)
      ? Math.max(0, nitidezFusionRoi)
      : 0;
    // Exigir una mejora relativa evita elegir una fusión con costura por una
    // diferencia marginal de nitidez.
    if (
      nitidezRefRoi > 0 &&
      nitidezFusion >= nitidezRefRoi * MEJORA_MINIMA_FUSION
    ) {
      return {
        cuadro: fusion,
        indice: indiceNitido,
        indiceNitido,
        metodo: "fusion",
        puntajes,
        desplazamientos,
        nitidez: nitidezFusion,
        nitidezFusion,
      };
    }
    return { ...base, desplazamientos, nitidezFusion };
  }

  // Espera al siguiente fotograma del vídeo para armar la ráfaga. Si el vídeo
  // no avanza o no existe la API, resuelve false y el lector sigue con lo que tenga.
  function siguienteFotograma(video, opciones = {}) {
    const timeoutMs = Number.isFinite(opciones.timeoutMs)
      ? opciones.timeoutMs
      : 120;
    return new Promise((resolver) => {
      if (!video || typeof video.requestVideoFrameCallback !== "function") {
        // Sin la API no se puede saber si el vídeo avanzó: es preferible no
        // armar una ráfaga de cuadros repetidos y seguir con el cuadro actual.
        resolver(false);
        return;
      }
      let terminado = false;
      let temporizador = null;
      let id = null;
      const terminar = (ok) => {
        if (terminado) return;
        terminado = true;
        if (temporizador !== null) clearTimeout(temporizador);
        if (
          id !== null &&
          typeof video.cancelVideoFrameCallback === "function"
        ) {
          try {
            video.cancelVideoFrameCallback(id);
          } catch (err) {
            console.error("cancelar espera de cuadro:", err);
          }
        }
        resolver(ok);
      };
      try {
        id = video.requestVideoFrameCallback(() => terminar(true));
      } catch (err) {
        console.warn("esperar fotograma:", err);
        id = null;
      }
      if (!Number.isFinite(id)) {
        terminar(false);
        return;
      }
      temporizador = setTimeout(() => terminar(false), timeoutMs);
    });
  }

  window.EstabilizacionImagen = Object.freeze({
    CLAVE_ESTABILIZACION,
    TAMANO_RAFAGA,
    estabilizacionActiva,
    guardarEstabilizacion,
    evaluarNitidez,
    estabilizarRafaga,
    siguienteFotograma,
    grisDeRgba,
    // Utilidades internas expuestas para diagnóstico y pruebas; su contrato
    // puede cambiar y no forman parte de la API estable de los lectores.
    utilidades: Object.freeze({
      crearReducidos,
      estimarDesplazamiento,
      refinarLK,
      bloquesGruesos,
      componerFusion,
    }),
  });
})();
