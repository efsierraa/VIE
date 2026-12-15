// Mejora de imagen para el escáner de guías de paquetes.
// Trabaja encima de BarcodeDetector: primero intenta el cuadro crudo y, si no
// hay lectura, prueba variantes procesadas en un canvas local. No sube frames
// ni usa dependencias externas.
(() => {
  "use strict";

  const MAX_ANCHO = 1280;
  const MAX_ALTO = 960;
  // Un video pequeño se amplía para dar más píxeles al detector; el resultado
  // siempre queda acotado por MAX_ANCHO y MAX_ALTO.
  const ESCALA_MAXIMA = 3;
  const MS_ENTRE_MEJORAS = 250;
  const PRESUPUESTO_MS = 120;
  const RADIO_MINIMO = 7;
  const RADIO_MAXIMO = 25;
  // El 86 % de la media local separa barras oscuras sin borrar fondos con brillo.
  const FACTOR_ADAPTATIVO = 0.86;
  // Percentiles de contraste: recortan sombras y brillos extremos del histograma.
  const CORTE_BAJO = 0.01;
  const CORTE_ALTO = 0.99;

  function aGrises(imagen, salida) {
    const datos = imagen.data;
    const total = Math.min(salida.length, datos.length >> 2);
    for (let i = 0, j = 0; j < total; i += 4, j += 1) {
      // Luminancia Rec. 601 con pesos enteros que suman 256.
      salida[j] = (datos[i] * 77 + datos[i + 1] * 150 + datos[i + 2] * 29) >> 8;
    }
    return salida;
  }

  function estirarContraste(grises, salida) {
    if (!grises.length) return salida;
    const histograma = new Uint32Array(256);
    for (let i = 0; i < grises.length; i += 1) histograma[grises[i]] += 1;
    const total = grises.length;
    let minimo = 0;
    let maximo = 255;
    let acumulado = 0;
    const corteBajo = total * CORTE_BAJO;
    for (let valor = 0; valor < 256; valor += 1) {
      acumulado += histograma[valor];
      if (acumulado >= corteBajo) { minimo = valor; break; }
    }
    acumulado = 0;
    const corteAlto = total * CORTE_ALTO;
    for (let valor = 0; valor < 256; valor += 1) {
      acumulado += histograma[valor];
      if (acumulado >= corteAlto) { maximo = valor; break; }
    }
    if (maximo - minimo < 8) {
      salida.set(grises);
      return salida;
    }
    const pendiente = 255 / (maximo - minimo);
    for (let i = 0; i < grises.length; i += 1) {
      const valor = grises[i];
      if (valor <= minimo) salida[i] = 0;
      else if (valor >= maximo) salida[i] = 255;
      else salida[i] = Math.round((valor - minimo) * pendiente);
    }
    return salida;
  }

  // Kernel 5*centro - vecinos; los bordes repiten el centro. Puede saturar
  // zonas de bajo contraste, por eso cada variante se evalúa por separado.
  function enfocar(grises, ancho, alto, salida) {
    for (let y = 0; y < alto; y += 1) {
      for (let x = 0; x < ancho; x += 1) {
        const idx = y * ancho + x;
        const centro = grises[idx];
        const arriba = y > 0 ? grises[idx - ancho] : centro;
        const abajo = y < alto - 1 ? grises[idx + ancho] : centro;
        const izquierda = x > 0 ? grises[idx - 1] : centro;
        const derecha = x < ancho - 1 ? grises[idx + 1] : centro;
        const valor = 5 * centro - arriba - abajo - izquierda - derecha;
        salida[idx] = valor < 0 ? 0 : valor > 255 ? 255 : valor;
      }
    }
    return salida;
  }

  function suavizarVertical(grises, ancho, alto, salida) {
    if (alto <= 1) {
      salida.set(grises);
      return salida;
    }
    for (let y = 0; y < alto; y += 1) {
      const yArriba = y > 0 ? y - 1 : y;
      const yAbajo = y < alto - 1 ? y + 1 : y;
      for (let x = 0; x < ancho; x += 1) {
        const idx = y * ancho + x;
        salida[idx] = (
          grises[yArriba * ancho + x] + 2 * grises[idx] + grises[yAbajo * ancho + x]
        ) >> 2;
      }
    }
    return salida;
  }

  function umbralAdaptativo(
    grises,
    ancho,
    alto,
    salida,
    integral,
  ) {
    const paso = ancho + 1;
    integral.fill(0);
    for (let y = 0; y < alto; y += 1) {
      let sumaFila = 0;
      for (let x = 0; x < ancho; x += 1) {
        sumaFila += grises[y * ancho + x];
        integral[(y + 1) * paso + (x + 1)] = integral[y * paso + (x + 1)] + sumaFila;
      }
    }
    const radio = Math.min(
      RADIO_MAXIMO,
      Math.max(RADIO_MINIMO, Math.round(Math.min(ancho, alto) / 32)),
    );
    for (let y = 0; y < alto; y += 1) {
      const y0 = Math.max(0, y - radio);
      const y1 = Math.min(alto - 1, y + radio);
      for (let x = 0; x < ancho; x += 1) {
        const x0 = Math.max(0, x - radio);
        const x1 = Math.min(ancho - 1, x + radio);
        const suma = (
          integral[(y1 + 1) * paso + (x1 + 1)]
          - integral[y0 * paso + (x1 + 1)]
          - integral[(y1 + 1) * paso + x0]
          + integral[y0 * paso + x0]
        );
        const area = (y1 - y0 + 1) * (x1 - x0 + 1);
        const media = suma / area;
        const idx = y * ancho + x;
        salida[idx] = grises[idx] < media * FACTOR_ADAPTATIVO ? 0 : 255;
      }
    }
    return salida;
  }

  function umbralOtsu(grises, salida) {
    const histograma = new Uint32Array(256);
    for (let i = 0; i < grises.length; i += 1) histograma[grises[i]] += 1;
    const total = grises.length;
    let sumaTotal = 0;
    for (let valor = 0; valor < 256; valor += 1) sumaTotal += valor * histograma[valor];
    let pesoFondo = 0;
    let sumaFondo = 0;
    let mejorVarianza = -1;
    let mejorUmbral = 127;
    for (let valor = 0; valor < 256; valor += 1) {
      pesoFondo += histograma[valor];
      if (!pesoFondo) continue;
      const pesoFrente = total - pesoFondo;
      if (!pesoFrente) break;
      sumaFondo += valor * histograma[valor];
      const mediaFondo = sumaFondo / pesoFondo;
      const mediaFrente = (sumaTotal - sumaFondo) / pesoFrente;
      const varianza = pesoFondo * pesoFrente * (mediaFondo - mediaFrente) ** 2;
      if (varianza > mejorVarianza) {
        mejorVarianza = varianza;
        mejorUmbral = valor;
      }
    }
    for (let i = 0; i < grises.length; i += 1) {
      salida[i] = grises[i] > mejorUmbral ? 255 : 0;
    }
    return salida;
  }

  function dimensionesCuadro(video, maxAncho, maxAlto) {
    const anchoVideo = video.videoWidth || 0;
    const altoVideo = video.videoHeight || 0;
    if (!anchoVideo || !altoVideo) return null;
    const escala = Math.min(maxAncho / anchoVideo, maxAlto / altoVideo, ESCALA_MAXIMA);
    return {
      ancho: Math.max(1, Math.round(anchoVideo * escala)),
      alto: Math.max(1, Math.round(altoVideo * escala)),
    };
  }

  function canalAImagenData(canal, destino) {
    const total = Math.min(canal.length, destino.length >> 2);
    for (let i = 0, j = 0; i < total; i += 1, j += 4) {
      const valor = canal[i];
      destino[j] = valor;
      destino[j + 1] = valor;
      destino[j + 2] = valor;
      destino[j + 3] = 255;
    }
    return destino;
  }

  function primerCodigo(resultados) {
    if (!Array.isArray(resultados)) return null;
    for (const resultado of resultados) {
      if (resultado && typeof resultado.rawValue === "string" && resultado.rawValue) {
        return resultado.rawValue;
      }
    }
    return null;
  }

  function crearLector({
    video,
    detector,
    maxAncho = MAX_ANCHO,
    maxAlto = MAX_ALTO,
    msEntreMejoras = MS_ENTRE_MEJORAS,
  }) {
    if (!video || !detector || typeof document === "undefined") {
      throw new Error("Escáner de guías: faltan video, detector o document");
    }
    const estado = {
      video,
      detector,
      maxAncho,
      maxAlto,
      msEntreMejoras,
      ancho: 0,
      alto: 0,
      canvas: null,
      contexto: null,
      grises: null,
      contraste: null,
      enfoque: null,
      suavizado: null,
      binaria: null,
      integral: null,
      imagen: null,
      variante: 0,
      generacion: 0,
      ocupado: false,
      ultimaMejora: 0,
      ultimoError: null,
      ultimaAlertaError: null,
      intentosMejorados: 0,
      aciertosMejorados: 0,
      llamadasOmitidas: 0,
    };

    function liberarBuffers() {
      estado.grises = null;
      estado.contraste = null;
      estado.enfoque = null;
      estado.suavizado = null;
      estado.binaria = null;
      estado.integral = null;
      estado.imagen = null;
    }

    function liberar() {
      estado.generacion += 1;
      estado.canvas = null;
      estado.contexto = null;
      estado.ancho = 0;
      estado.alto = 0;
      estado.variante = 0;
      estado.ultimaMejora = 0;
      liberarBuffers();
    }

    function registrarError(err) {
      estado.ultimoError = err && err.message ? err.message : String(err);
      const ahora = Date.now();
      if (estado.ultimaAlertaError !== null && ahora - estado.ultimaAlertaError < 5000) {
        return;
      }
      console.error("escaneo de guías:", err);
      estado.ultimaAlertaError = ahora;
    }

    function prepararCuadro() {
      const dimensiones = dimensionesCuadro(video, estado.maxAncho, estado.maxAlto);
      if (!dimensiones) return false;
      if (
        estado.canvas
        && estado.contexto
        && estado.ancho === dimensiones.ancho
        && estado.alto === dimensiones.alto
      ) {
        return true;
      }
      if (!estado.canvas) estado.canvas = document.createElement("canvas");
      estado.canvas.width = dimensiones.ancho;
      estado.canvas.height = dimensiones.alto;
      estado.ancho = dimensiones.ancho;
      estado.alto = dimensiones.alto;
      estado.contexto = estado.canvas.getContext("2d", {willReadFrequently: true});
      if (!estado.contexto) {
        liberar();
        registrarError(new Error("No se pudo crear el contexto 2D del canvas"));
        return false;
      }
      estado.contexto.imageSmoothingEnabled = true;
      estado.contexto.imageSmoothingQuality = "high";
      const total = estado.ancho * estado.alto;
      estado.grises = new Uint8Array(total);
      estado.contraste = new Uint8Array(total);
      estado.enfoque = new Uint8Array(total);
      estado.suavizado = new Uint8Array(total);
      estado.binaria = new Uint8Array(total);
      estado.integral = new Uint32Array((estado.ancho + 1) * (estado.alto + 1));
      estado.imagen = estado.contexto.createImageData(estado.ancho, estado.alto);
      return true;
    }

    async function probarVariantes(generacion) {
      const inicio = Date.now();
      let capturada;
      try {
        if (estado.generacion !== generacion) return null;
        estado.contexto.drawImage(video, 0, 0, estado.ancho, estado.alto);
        capturada = estado.contexto.getImageData(0, 0, estado.ancho, estado.alto);
        aGrises(capturada, estado.grises);
        estirarContraste(estado.grises, estado.contraste);
      } catch (err) {
        liberar();
        throw err;
      }
      const varianteInicial = estado.variante;
      for (let intento = 0; intento < 4; intento += 1) {
        if (intento > 0 && Date.now() - inicio >= PRESUPUESTO_MS) break;
        if (estado.generacion !== generacion) return null;
        const tipo = (varianteInicial + intento) % 4;
        let canal;
        try {
          if (tipo === 0) {
            enfocar(estado.contraste, estado.ancho, estado.alto, estado.enfoque);
            canal = estado.enfoque;
          } else if (tipo === 1) {
            umbralAdaptativo(
              estado.contraste,
              estado.ancho,
              estado.alto,
              estado.binaria,
              estado.integral,
            );
            canal = estado.binaria;
          } else if (tipo === 2) {
            umbralOtsu(estado.contraste, estado.binaria);
            canal = estado.binaria;
          } else {
            suavizarVertical(estado.contraste, estado.ancho, estado.alto, estado.suavizado);
            umbralAdaptativo(
              estado.suavizado,
              estado.ancho,
              estado.alto,
              estado.binaria,
              estado.integral,
            );
            canal = estado.binaria;
          }
          canalAImagenData(canal, estado.imagen.data);
          estado.contexto.putImageData(estado.imagen, 0, 0);
        } catch (err) {
          liberar();
          throw err;
        }
        // El canvas puede quedar con la última variante; la próxima captura
        // lo sobrescribe con drawImage.
        let valor = null;
        try {
          valor = primerCodigo(await detector.detect(estado.canvas));
        } catch (err) {
          estado.variante = (tipo + 1) % 4;
          throw err;
        }
        if (estado.generacion !== generacion) return null;
        estado.intentosMejorados += 1;
        estado.variante = (tipo + 1) % 4;
        if (valor) {
          estado.aciertosMejorados += 1;
          estado.ultimoError = null;
          return valor;
        }
      }
      return null;
    }

    async function detectar() {
      if (!detector || estado.ocupado) {
        estado.llamadasOmitidas += 1;
        return { valor: null, ejecutado: false, error: null, motivo: "ocupado" };
      }
      estado.ocupado = true;
      const generacion = estado.generacion;
      const respuesta = {
        valor: null,
        ejecutado: true,
        error: null,
        motivo: "sin-lectura",
      };
      try {
        if (!video.videoWidth || !video.videoHeight || video.readyState < 2) {
          respuesta.motivo = "video-no-listo";
          return respuesta;
        }
        let crudo = null;
        try {
          crudo = primerCodigo(await detector.detect(video));
        } catch (err) {
          estado.ultimaMejora = Date.now();
          registrarError(err);
          respuesta.error = estado.ultimoError;
          respuesta.motivo = "error";
          return respuesta;
        }
        if (estado.generacion !== generacion) {
          respuesta.ejecutado = false;
          respuesta.motivo = "cancelado";
          return respuesta;
        }
        if (crudo) {
          estado.ultimoError = null;
          respuesta.valor = crudo;
          respuesta.motivo = "lectura";
          return respuesta;
        }
        const ahora = Date.now();
        if (ahora - estado.ultimaMejora < estado.msEntreMejoras) return respuesta;
        if (!prepararCuadro()) {
          if (estado.ultimoError) {
            respuesta.error = estado.ultimoError;
            respuesta.motivo = "error";
          } else {
            respuesta.motivo = "sin-canvas";
          }
          return respuesta;
        }
        if (estado.generacion !== generacion) {
          respuesta.ejecutado = false;
          respuesta.motivo = "cancelado";
          return respuesta;
        }
        // Cooldown: si la mejora no funciona, no se reprocesa en cada tick.
        estado.ultimaMejora = ahora;
        const valor = await probarVariantes(generacion);
        if (estado.generacion !== generacion) {
          respuesta.ejecutado = false;
          respuesta.motivo = "cancelado";
          return respuesta;
        }
        if (valor) {
          estado.ultimoError = null;
          respuesta.valor = valor;
          respuesta.motivo = "lectura";
        }
        return respuesta;
      } catch (err) {
        estado.ultimaMejora = Date.now();
        registrarError(err);
        respuesta.error = estado.ultimoError;
        respuesta.motivo = "error";
        return respuesta;
      } finally {
        estado.ocupado = false;
      }
    }

    function diagnostico() {
      return Object.freeze({
        ancho: estado.ancho,
        alto: estado.alto,
        canvasListo: Boolean(estado.canvas && estado.contexto),
        variante: estado.variante,
        ocupado: estado.ocupado,
        ultimoError: estado.ultimoError,
        intentosMejorados: estado.intentosMejorados,
        aciertosMejorados: estado.aciertosMejorados,
        llamadasOmitidas: estado.llamadasOmitidas,
      });
    }

    return { detectar, diagnostico, liberar };
  }

  // `crearLector` es la API de la página; `utilidades` existe para las pruebas
  // de píxeles sintéticos de tests/test_escaneo_barras.py.
  const api = {
    crearLector,
    utilidades: Object.freeze({
      aGrises,
      canalAImagenData,
      estirarContraste,
      enfocar,
      primerCodigo,
      suavizarVertical,
      umbralAdaptativo,
      umbralOtsu,
    }),
  };
  if (typeof window !== "undefined") window.EscaneoBarras = api;
})();
