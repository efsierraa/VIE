// Lector de códigos de barras para las guías de paquetes.
// Primero intenta BarcodeDetector (si el navegador lo trae); si no lee el
// cuadro crudo, busca un Code128 con umbral adaptativo sobre filas en la
// resolución nativa del video. No sube frames ni usa dependencias externas.
(() => {
  "use strict";

  const MAX_LADO = 1920;
  const AMPLIACION = 4;
  const MAX_FILAS = 24;
  const RADIO_MINIMO = 2;
  const RADIO_MAXIMO = 128;
  const UMBRAL_EXTREMO = 0.01;
  const UMBRAL_SIMBOLO = 0.025;
  const DELTA_CANDIDATO = 0.002;
  const MODULOS_SILENCIO = 10;
  const RUIDO_SILENCIO = 0.5;
  const MAX_SIMBOLOS = 45;
  const VIGENCIA_CANDIDATO_MS = 2000;
  // El lector tiene que ver el mismo candidato durante 600 ms antes de entregarlo;
  // así el indicador verde «Mantén quieto» permanece visible en varios cuadros.
  const ESTABILIDAD_CANDIDATO_MS = 600;
  // Realce suave de la fila en grises cuando hay zoom digital: unsharpen 3-tap
  // con límite local para no crear halos que confundan la binarización.
  const MEJORA_ZOOM_FUERZA = 0.35;
  // Validación geométrica de Code128: cada símbolo suma 11 módulos y la parada
  // 13. Una coincidencia válida por azar sobre barras fundidas reparte los
  // tramos con desviaciones mucho mayores; este límite las descarta sin tocar
  // lecturas reales. El centinela de entrada inválida es mayor que el máximo
  // para que cualquier comparación contra el umbral lo rechace.
  const DESVIO_MODULO_MAXIMO = 0.30;
  const DESVIO_MODULO_INVALIDO = 9;

  // Anchos de barra/espacio (6 dígitos por símbolo, 106 símbolos) de Code128.
  // Cada símbolo suma 11 módulos; el patrón de parada suma 13.
  const PATRONES_TEXTO = [
    "2122222221222222211212231213221312221222131223121322122212132213122312121122321221321222311132221231",
    "2212322122321122113222123121321222311231213131122232112232122131221232211232221121212321232123212111",
    "1323131123131321112313132113132311211313231113231311112133112331132131113123113321133121313121211331",
    "2311312131132133112131313111233113213311213121133123113321113141112214114311111112241114221211241214",
    "2114112214122111221411241212211412241114211214221124121122111441311124111213411111124212114212124111",
    "4212124112124211411212421112421211212141214121412121111143111341131141114113114311411113411311113141",
    "114131311141411131211412211214211232",
  ].join("");
  const PATRON_PARADA = [2 / 13, 3 / 13, 3 / 13, 1 / 13, 1 / 13, 1 / 13, 2 / 13];
  const PATRONES = new Float32Array(106 * 6);
  for (let i = 0; i < PATRONES.length; i += 1) {
    PATRONES[i] = (PATRONES_TEXTO.charCodeAt(i) - 48) / 11;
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

  function errorInicio(anchos, inicio, codigo) {
    const suma = anchos[inicio] + anchos[inicio + 1] + anchos[inicio + 2]
      + anchos[inicio + 3] + anchos[inicio + 4] + anchos[inicio + 5];
    if (suma <= 0) return 9;
    const inv = 1 / suma;
    const base = codigo * 6;
    let error = 0;
    for (let k = 0; k < 6; k += 1) {
      const diferencia = anchos[inicio + k] * inv - PATRONES[base + k];
      error += diferencia * diferencia;
    }
    return error;
  }

  function errorParada(anchos, inicio) {
    let suma = 0;
    for (let k = 0; k < 7; k += 1) suma += anchos[inicio + k];
    if (suma <= 0) return 9;
    const inv = 1 / suma;
    let error = 0;
    for (let k = 0; k < 7; k += 1) {
      const diferencia = anchos[inicio + k] * inv - PATRON_PARADA[k];
      error += diferencia * diferencia;
    }
    return error;
  }

  function candidatosSimbolo(anchos, inicio) {
    let suma = 0;
    for (let k = 0; k < 6; k += 1) suma += anchos[inicio + k];
    if (suma <= 0) return null;
    const inv = 1 / suma;
    let mejorError = 9;
    let mejorValor = -1;
    let segundoError = 9;
    let segundoValor = -1;
    for (let valor = 0; valor < 103; valor += 1) {
      const base = valor * 6;
      let error = 0;
      for (let k = 0; k < 6; k += 1) {
        const diferencia = anchos[inicio + k] * inv - PATRONES[base + k];
        error += diferencia * diferencia;
      }
      if (error < mejorError) {
        segundoError = mejorError;
        segundoValor = mejorValor;
        mejorError = error;
        mejorValor = valor;
      } else if (error < segundoError) {
        segundoError = error;
        segundoValor = valor;
      }
    }
    if (mejorError > UMBRAL_SIMBOLO) return null;
    const lista = [[mejorError, mejorValor]];
    if (
      segundoValor >= 0
      && segundoError <= mejorError + DELTA_CANDIDATO
      && segundoError <= UMBRAL_SIMBOLO
    ) {
      lista.push([segundoError, segundoValor]);
    }
    return lista;
  }

  function transcribir(valores) {
    const inicios = { 103: "A", 104: "B", 105: "C" };
    let modo = inicios[valores[0]];
    if (!modo) return null;
    let desplazado = null;
    let texto = "";
    for (let i = 1; i < valores.length - 1; i += 1) {
      const valor = valores[i];
      const actual = desplazado || modo;
      desplazado = null;
      if (actual === "C") {
        if (valor < 100) {
          texto += valor < 10 ? `0${valor}` : String(valor);
        } else if (valor === 100) {
          modo = "B";
        } else if (valor === 101) {
          modo = "A";
        } else if (valor !== 102) {
          return null;
        }
      } else if (actual === "A") {
        if (valor < 64) {
          texto += String.fromCharCode(valor + 32);
        } else if (valor < 96) {
          return null;  // caracteres de control: no son una guía
        } else if (valor === 98) {
          desplazado = "B";
        } else if (valor === 99) {
          modo = "C";
        } else if (valor === 100) {
          modo = "B";
        } else if (valor !== 96 && valor !== 97 && valor !== 101 && valor !== 102) {
          return null;
        }
      } else if (valor < 96) {
        if (valor === 95) return null;  // DEL
        texto += String.fromCharCode(valor + 32);
      } else if (valor === 98) {
        desplazado = "A";
      } else if (valor === 99) {
        modo = "C";
      } else if (valor === 101) {
        modo = "A";
      } else if (valor !== 96 && valor !== 97 && valor !== 100 && valor !== 102) {
        return null;
      }
    }
    if (!/^[A-Za-z0-9-]{6,40}$/.test(texto)) return null;
    return texto;
  }

  function silencioIzquierdo(anchos, oscuros, inicio, modulo) {
    const necesario = MODULOS_SILENCIO * modulo;
    let acumulado = 0;
    for (let i = inicio - 1; i >= 0 && acumulado < necesario; i -= 1) {
      if (oscuros[i]) {
        if (anchos[i] > RUIDO_SILENCIO * modulo) return false;
      } else {
        acumulado += anchos[i];
      }
    }
    return acumulado >= necesario;
  }

  function silencioDerecho(anchos, oscuros, total, inicioParada, modulo) {
    const necesario = MODULOS_SILENCIO * modulo;
    let acumulado = 0;
    for (let i = inicioParada + 7; i < total && acumulado < necesario; i += 1) {
      if (oscuros[i]) {
        if (anchos[i] > RUIDO_SILENCIO * modulo) return false;
      } else {
        acumulado += anchos[i];
      }
    }
    return acumulado >= necesario;
  }

  // Valida sus propias entradas porque también se expone como utilidad de pruebas;
  // `parada + 7 <= anchos.length` repite el límite del bucle de búsqueda a propósito
  // para que la utilidad siga siendo segura si se llama directamente. Devuelve la
  // desviación máxima o `DESVIO_MODULO_INVALIDO` (9): ambos valores se comparan
  // contra `DESVIO_MODULO_MAXIMO` como cualquier desviación alta.
  function desvioModulo(anchos, inicio, parada, modulo) {
    if (!anchos || !Number.isFinite(modulo) || modulo <= 0) return DESVIO_MODULO_INVALIDO;
    if (!Number.isInteger(inicio) || !Number.isInteger(parada) || inicio < 0) return DESVIO_MODULO_INVALIDO;
    const delta = parada - inicio;
    if (delta <= 0 || delta % 6 !== 0) return DESVIO_MODULO_INVALIDO;
    const simbolos = delta / 6;
    if (simbolos < 1 || parada + 7 > anchos.length) return DESVIO_MODULO_INVALIDO;
    let maximo = 0;
    for (let simbolo = 0; simbolo < simbolos; simbolo += 1) {
      let suma = 0;
      for (let k = 0; k < 6; k += 1) {
        const ancho = anchos[inicio + simbolo * 6 + k];
        if (!Number.isFinite(ancho)) return DESVIO_MODULO_INVALIDO;
        suma += ancho;
      }
      const desvio = Math.abs(suma / (11 * modulo) - 1);
      if (desvio > maximo) maximo = desvio;
    }
    let sumaFin = 0;
    for (let k = 0; k < 7; k += 1) {
      const ancho = anchos[parada + k];
      if (!Number.isFinite(ancho)) return DESVIO_MODULO_INVALIDO;
      sumaFin += ancho;
    }
    const desvioFin = Math.abs(sumaFin / (13 * modulo) - 1);
    if (desvioFin > maximo) maximo = desvioFin;
    return maximo;
  }

  function decodificarSegmento(anchos, inicio, parada, codigoInicio, costoInicial, moduloBase, validarGeometria) {
    const simbolos = (parada - inicio) / 6;
    if (!Number.isInteger(simbolos) || simbolos < 3 || simbolos > MAX_SIMBOLOS) return null;
    if (validarGeometria && desvioModulo(anchos, inicio, parada, moduloBase) > DESVIO_MODULO_MAXIMO) return null;
    const candidatos = new Array(simbolos - 1);
    for (let i = 1; i < simbolos; i += 1) {
      const lista = candidatosSimbolo(anchos, inicio + i * 6);
      if (!lista) return null;
      candidatos[i - 1] = lista;
    }
    const pasos = simbolos - 2;
    const retroMod = new Int16Array(pasos * 103);
    const retroVal = new Int16Array(pasos * 103);
    let dp = new Float64Array(103);
    let siguiente = new Float64Array(103);
    const infinito = 1e9;
    dp.fill(infinito);
    dp[codigoInicio % 103] = 0;
    for (let paso = 0; paso < pasos; paso += 1) {
      siguiente.fill(infinito);
      const posicion = paso + 1;
      const desplazamiento = paso * 103;
      const lista = candidatos[paso];
      for (let modulo = 0; modulo < 103; modulo += 1) {
        const costo = dp[modulo];
        if (costo >= infinito) continue;
        for (const [error, valor] of lista) {
          const nuevoModulo = (modulo + posicion * valor) % 103;
          const nuevoCosto = costo + error;
          if (nuevoCosto < siguiente[nuevoModulo]) {
            siguiente[nuevoModulo] = nuevoCosto;
            retroMod[desplazamiento + nuevoModulo] = modulo;
            retroVal[desplazamiento + nuevoModulo] = valor;
          }
        }
      }
      const cambio = dp;
      dp = siguiente;
      siguiente = cambio;
    }
    const listaChequeo = candidatos[simbolos - 2];
    let mejor = infinito;
    let mejorModulo = -1;
    for (let modulo = 0; modulo < 103; modulo += 1) {
      if (dp[modulo] >= infinito) continue;
      for (const [error, valor] of listaChequeo) {
        if (valor === modulo) {
          const total = dp[modulo] + error;
          if (total < mejor) {
            mejor = total;
            mejorModulo = modulo;
          }
          break;
        }
      }
    }
    if (mejorModulo < 0) return null;
    const datos = new Array(pasos);
    let modulo = mejorModulo;
    for (let paso = pasos - 1; paso >= 0; paso -= 1) {
      const desplazamiento = paso * 103;
      datos[paso] = retroVal[desplazamiento + modulo];
      modulo = retroMod[desplazamiento + modulo];
    }
    const valores = [codigoInicio, ...datos, mejorModulo];
    let suma = valores[0];
    for (let i = 1; i < valores.length - 1; i += 1) suma += i * valores[i];
    if (suma % 103 !== mejorModulo) return null;
    const texto = transcribir(valores);
    if (!texto) return null;
    return { texto, costo: costoInicial + mejor };
  }


  function buscarCode128EnFila(anchos, oscuros, total, validarGeometria = false) {
    let mejor = null;
    for (let inicio = 0; inicio + 6 <= total; inicio += 1) {
      if (!oscuros[inicio]) continue;
      let errorIni = 9;
      let codigoInicio = -1;
      for (const codigo of [103, 104, 105]) {
        const error = errorInicio(anchos, inicio, codigo);
        if (error < errorIni) {
          errorIni = error;
          codigoInicio = codigo;
        }
      }
      if (errorIni > UMBRAL_EXTREMO) continue;
      let sumaInicio = 0;
      for (let k = 0; k < 6; k += 1) sumaInicio += anchos[inicio + k];
      const modulo = sumaInicio / 11;
      if (modulo <= 0) continue;
      if (!silencioIzquierdo(anchos, oscuros, inicio, modulo)) continue;
      for (let parada = inicio + 6; parada + 7 <= total; parada += 6) {
        if (!oscuros[parada]) continue;
        const errorFin = errorParada(anchos, parada);
        if (errorFin > UMBRAL_EXTREMO) continue;
        if (!silencioDerecho(anchos, oscuros, total, parada, modulo)) continue;
        const resultado = decodificarSegmento(
          anchos,
          inicio,
          parada,
          codigoInicio,
          errorIni + errorFin,
          modulo,
          validarGeometria,
        );
        if (resultado && (!mejor || resultado.costo < mejor.costo)) mejor = resultado;
      }
    }
    return mejor;
  }

  function prefijosDe(fila, largo, prefijos) {
    prefijos[0] = 0;
    let suma = 0;
    for (let x = 0; x < largo; x += 1) {
      suma += fila[x];
      prefijos[x + 1] = suma;
    }
  }

  function binarizarEnRuns(fila, largo, prefijos, radio, factor, anchos, oscuros) {
    let total = 0;
    let anterior = false;
    let largoRun = 0;
    for (let x = 0; x < largo; x += 1) {
      const desde = x - radio < 0 ? 0 : x - radio;
      const hasta = x + radio + 1 > largo ? largo : x + radio + 1;
      const media = (prefijos[hasta] - prefijos[desde]) / (hasta - desde);
      const oscuro = fila[x] < media * factor;
      if (x === 0) {
        anterior = oscuro;
        largoRun = 1;
      } else if (oscuro === anterior) {
        largoRun += 1;
      } else {
        anchos[total] = largoRun;
        oscuros[total] = anterior ? 1 : 0;
        total += 1;
        anterior = oscuro;
        largoRun = 1;
      }
    }
    if (largo > 0) {
      anchos[total] = largoRun;
      oscuros[total] = anterior ? 1 : 0;
      total += 1;
    }
    return total;
  }

  function nucleoCubico(t) {
    const x = t < 0 ? -t : t;
    if (x <= 1) return 1.5 * x * x * x - 2.5 * x * x + 1;
    if (x < 2) return -0.5 * x * x * x + 2.5 * x * x - 4 * x + 2;
    return 0;
  }

  function ampliarFila(origen, largo, destino, factor) {
    const salida = largo * factor;
    for (let j = 0; j < salida; j += 1) {
      const sx = (j + 0.5) / factor - 0.5;
      const base = Math.floor(sx);
      const frac = sx - base;
      let valor = 0;
      for (let k = -1; k <= 2; k += 1) {
        const indice = Math.min(largo - 1, Math.max(0, base + k));
        valor += origen[indice] * nucleoCubico(frac - k);
      }
      destino[j] = valor < 0 ? 0 : valor > 255 ? 255 : valor;
    }
  }

  // Realce 1D anti-halo para filas ampliadas por zoom digital. Toma la fila en
  // grises `origen`, escribe el resultado en `destino` y no modifica `origen`.
  // `fuerza` se documenta en [0, 1]; fuera de rango usa el valor por defecto o
  // satura a 1. Si `origen` y `destino` son el mismo buffer, se copia primero.
  function realzarFila(origen, ancho, destino, fuerza = MEJORA_ZOOM_FUERZA) {
    if (!origen || !destino || !Number.isInteger(ancho) || ancho <= 0) return;
    if (origen.length < ancho || destino.length < ancho) return;
    if (origen === destino) {
      const copia = new Uint8Array(ancho);
      for (let i = 0; i < ancho; i += 1) {
        const valor = origen[i];
        copia[i] = Number.isFinite(valor) ? Math.max(0, Math.min(255, Math.round(valor))) : 0;
      }
      realzarFila(copia, ancho, destino, fuerza);
      return;
    }
    if (ancho === 1) {
      const crudo = origen[0];
      const unico = Number.isFinite(crudo) ? Math.round(crudo) : 0;
      destino[0] = unico < 0 ? 0 : unico > 255 ? 255 : unico;
      return;
    }
    const fuerzaSegura = Number.isFinite(fuerza) && fuerza >= 0
      ? Math.min(1, fuerza)
      : MEJORA_ZOOM_FUERZA;
    for (let x = 0; x < ancho; x += 1) {
      const crudo = origen[x];
      const centro = Number.isFinite(crudo) ? crudo : 0;
      const crudoIzq = origen[x > 0 ? x - 1 : 0];
      const crudoDer = origen[x < ancho - 1 ? x + 1 : ancho - 1];
      const izquierda = Number.isFinite(crudoIzq) ? crudoIzq : 0;
      const derecha = Number.isFinite(crudoDer) ? crudoDer : 0;
      const minimo = Math.min(izquierda, centro, derecha);
      const maximo = Math.max(izquierda, centro, derecha);
      const desenfoque = (izquierda + 2 * centro + derecha) / 4;
      let valor = centro + fuerzaSegura * (centro - desenfoque);
      if (valor < minimo) valor = minimo;
      else if (valor > maximo) valor = maximo;
      if (valor < 0) valor = 0;
      else if (valor > 255) valor = 255;
      destino[x] = Math.round(valor);
    }
  }

  // Utilidad para pruebas de píxeles: recibe una fila en grises (0..255) y
  // devuelve la lectura Code128 con menor costo, o null.
  function decodificarCode128(fila, opciones = {}) {
    const radio = opciones.radio ?? 6;
    const factor = opciones.factor ?? 0.94;
    const ampliar = opciones.ampliar ?? 1;
    const largo = fila.length;
    if (!largo) return null;
    let datos = fila;
    let largoDatos = largo;
    if (ampliar > 1) {
      datos = new Float32Array(largo * ampliar);
      ampliarFila(fila, largo, datos, ampliar);
      largoDatos = largo * ampliar;
    }
    const prefijos = new Float64Array(largoDatos + 1);
    prefijosDe(datos, largoDatos, prefijos);
    const anchos = new Int32Array(largoDatos);
    const oscuros = new Uint8Array(largoDatos);
    const total = binarizarEnRuns(datos, largoDatos, prefijos, radio, factor, anchos, oscuros);
    return buscarCode128EnFila(anchos, oscuros, total, opciones.validarGeometria === true);
  }

  // El zoom digital vive en la caja del visor: `data-zoom-niveles` es la lista
  // que publica porteria.js y `data-zoom-nivel` el nivel vigente. Solo se acepta
  // un nivel de esa lista; sin valor o con 1 se decodifica el cuadro completo.
  let cacheNivelesTexto = null;
  let cacheNiveles = null;
  let ultimoTextoNivelesConError = null;
  function zoomDigitalDeVideo(video) {
    if (!video || typeof video.closest !== "function") return 1;
    const caja = video.closest(".camara-contenedor");
    if (!caja || !caja.dataset) return 1;
    const valor = Number(caja.dataset.zoomNivel);
    if (!Number.isFinite(valor) || valor <= 1) return 1;
    const texto = caja.dataset.zoomNiveles || "[]";
    if (texto !== cacheNivelesTexto) {
      try {
        cacheNiveles = JSON.parse(texto);
      } catch (err) {
        cacheNiveles = null;
        if (texto !== ultimoTextoNivelesConError) {
          console.error("niveles de zoom digital:", err);
          ultimoTextoNivelesConError = texto;
        }
      }
      cacheNivelesTexto = texto;
    }
    return Array.isArray(cacheNiveles) && cacheNiveles.includes(valor) ? valor : 1;
  }

  function encuadreDigital(video, zoom) {
    const ancho = video.videoWidth || video.width || 0;
    const alto = video.videoHeight || video.height || 0;
    return {
      zoom: zoom > 1 && ancho > 0 && alto > 0 ? zoom : 1,
      ancho,
      alto,
    };
  }

  // `realceFilas` activa solo el realce 1D de filas del lector; el filtro visual
  // del video lo controla `data-zoom-mejora` desde porteria.js.
  function crearLector({ video, detector = null, maxLado = MAX_LADO, realceFilas = true } = {}) {
    if (!video || typeof document === "undefined") {
      throw new Error("Escáner de guías: faltan video o document");
    }
    const estado = {
      video,
      detector,
      maxLado,
      canvas: null,
      contexto: null,
      ancho: 0,
      alto: 0,
      anchoRoi: 0,
      altoRoi: 0,
      xRoi: 0,
      yRoi: 0,
      imagenRoi: null,
      grises: null,
      grisesRealce: null,
      realceFilas,
      ampliada: null,
      prefijos: null,
      anchos: null,
      oscuros: null,
      topFilas: null,
      topPuntos: null,
      generacion: 0,
      ocupado: false,
      ultimoError: null,
      ultimaAlertaError: null,
      intentos: 0,
      aciertos: 0,
      llamadasOmitidas: 0,
      candidato: null,
    };

    function soltarCuadro() {
      estado.canvas = null;
      estado.contexto = null;
      estado.ancho = 0;
      estado.alto = 0;
      estado.anchoRoi = 0;
      estado.altoRoi = 0;
      estado.imagenRoi = null;
      estado.grises = null;
      estado.grisesRealce = null;
      estado.ampliada = null;
      estado.prefijos = null;
      estado.anchos = null;
      estado.oscuros = null;
      estado.topFilas = null;
      estado.topPuntos = null;
    }

    function liberar() {
      estado.generacion += 1;
      estado.candidato = null;
      soltarCuadro();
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

    function dimensionesVideo() {
      const anchoVideo = video.videoWidth || video.width || 0;
      const altoVideo = video.videoHeight || video.height || 0;
      if (!anchoVideo || !altoVideo) return null;
      const mayor = Math.max(anchoVideo, altoVideo);
      const escala = mayor > estado.maxLado ? estado.maxLado / mayor : 1;
      return {
        ancho: Math.max(1, Math.round(anchoVideo * escala)),
        alto: Math.max(1, Math.round(altoVideo * escala)),
      };
    }

    function prepararCuadro() {
      const dimensiones = dimensionesVideo();
      if (!dimensiones) return false;
      if (estado.canvas && estado.contexto && estado.ancho === dimensiones.ancho && estado.alto === dimensiones.alto) {
        return true;
      }
      if (!estado.canvas) estado.canvas = document.createElement("canvas");
      estado.canvas.width = dimensiones.ancho;
      estado.canvas.height = dimensiones.alto;
      estado.ancho = dimensiones.ancho;
      estado.alto = dimensiones.alto;
      estado.contexto = estado.canvas.getContext("2d", { willReadFrequently: true });
      if (!estado.contexto) {
        soltarCuadro();
        registrarError(new Error("No se pudo crear el contexto 2D del canvas"));
        return false;
      }
      estado.contexto.imageSmoothingEnabled = true;
      estado.contexto.imageSmoothingQuality = "high";
      estado.xRoi = 0;
      estado.yRoi = Math.round(estado.alto * 0.25);
      estado.anchoRoi = estado.ancho;
      estado.altoRoi = Math.max(1, Math.round(estado.alto * 0.5));
      const largoAmpliado = estado.anchoRoi * AMPLIACION;
      estado.grises = new Uint8Array(estado.anchoRoi);
      estado.grisesRealce = estado.realceFilas ? new Uint8Array(estado.anchoRoi) : null;
      estado.ampliada = new Float32Array(largoAmpliado);
      estado.prefijos = new Float64Array(largoAmpliado + 1);
      estado.anchos = new Int32Array(largoAmpliado);
      estado.oscuros = new Uint8Array(largoAmpliado);
      estado.topFilas = new Int32Array(MAX_FILAS);
      estado.topPuntos = new Float32Array(MAX_FILAS);
      return true;
    }

    function capturarRoi(encuadre) {
      if (encuadre.zoom > 1) {
        const anchoRecorte = encuadre.ancho / encuadre.zoom;
        const altoRecorte = encuadre.alto / encuadre.zoom;
        estado.contexto.drawImage(
          video,
          (encuadre.ancho - anchoRecorte) / 2,
          (encuadre.alto - altoRecorte) / 2,
          anchoRecorte,
          altoRecorte,
          0,
          0,
          estado.ancho,
          estado.alto,
        );
      } else {
        estado.contexto.drawImage(video, 0, 0, estado.ancho, estado.alto);
      }
      estado.imagenRoi = estado.contexto.getImageData(
        estado.xRoi,
        estado.yRoi,
        estado.anchoRoi,
        estado.altoRoi,
      );
    }

    function elegirMejoresFilas() {
      const datos = estado.imagenRoi.data;
      const ancho = estado.anchoRoi;
      const alto = estado.altoRoi;
      const topFilas = estado.topFilas;
      const topPuntos = estado.topPuntos;
      topPuntos.fill(-1);
      let cuenta = 0;
      for (let y = 0; y < alto; y += 1) {
        const base = y * ancho * 4;
        let anterior = datos[base + 1];
        let puntos = 0;
        for (let x = 1; x < ancho; x += 1) {
          const verde = datos[base + x * 4 + 1];
          const diferencia = verde - anterior;
          const absoluta = diferencia < 0 ? -diferencia : diferencia;
          if (absoluta > 8) puntos += absoluta;
          anterior = verde;
        }
        if (cuenta < MAX_FILAS || puntos > topPuntos[MAX_FILAS - 1]) {
          let posicion = cuenta < MAX_FILAS ? cuenta : MAX_FILAS - 1;
          while (posicion > 0 && puntos > topPuntos[posicion - 1]) {
            topPuntos[posicion] = topPuntos[posicion - 1];
            topFilas[posicion] = topFilas[posicion - 1];
            posicion -= 1;
          }
          topPuntos[posicion] = puntos;
          topFilas[posicion] = y;
          if (cuenta < MAX_FILAS) cuenta += 1;
        }
      }
      return cuenta;
    }

    function extraerFila(fila) {
      const datos = estado.imagenRoi.data;
      const ancho = estado.anchoRoi;
      const base = fila * ancho * 4;
      const grises = estado.grises;
      for (let x = 0; x < ancho; x += 1) {
        const i = base + x * 4;
        grises[x] = (datos[i] * 77 + datos[i + 1] * 150 + datos[i + 2] * 29) >> 8;
      }
    }

    function configuraciones(modo, zoomRecorte) {
      const base = Math.max(RADIO_MINIMO, Math.min(14, Math.round(estado.ancho / 200)));
      const radios = [];
      const factores = [];
      if (modo === "nativo") {
        for (const radio of [
          base,
          Math.max(RADIO_MINIMO, base - 1),
          Math.round(base * 1.5),
          Math.max(RADIO_MINIMO, Math.round(base * 0.67)),
        ]) {
          const limitado = Math.min(RADIO_MAXIMO, Math.max(RADIO_MINIMO, radio));
          if (!radios.includes(limitado)) radios.push(limitado);
        }
        factores.push(0.92, 0.94, 0.96, 0.90, 0.98);
      } else {
        const radiosAmpliado = [base * 4, base * 3];
        if (zoomRecorte > 1) {
          // El módulo crece con el recorte; los radios ampliados recuperan la
          // lectura a 2× (validado en docs/qa/zoom-digital-162/README.md).
          radiosAmpliado.push(
            Math.round(base * 4 * zoomRecorte),
            Math.round(base * 3 * zoomRecorte),
          );
        }
        for (const radio of radiosAmpliado) {
          const limitado = Math.min(RADIO_MAXIMO, Math.max(RADIO_MINIMO, radio));
          if (!radios.includes(limitado)) radios.push(limitado);
        }
        factores.push(0.94, 0.96, 0.98);
      }
      const combinaciones = [];
      for (const radio of radios) for (const factor of factores) combinaciones.push([radio, factor]);
      if (modo === "ampliado" && zoomRecorte > 2) {
        // A 3× el código ocupa una fracción distinta del recorte; este radio
        // intermedio recupera la lectura sin agregar falsos positivos.
        combinaciones.push([Math.round(base * 4 * 2), 0.97]);
      }
      return combinaciones;
    }

    // Devuelve { perfil, largo } para la configuración actual. `perfil` apunta a
    // un buffer del estado (grises, grisesRealce o ampliada) y solo es válido
    // hasta la siguiente llamada a prepararFilaParaModo; quien llama lo consume
    // de forma síncrona en ejecutarConfiguracion antes de preparar otra fila.
    function prepararFilaParaModo(fila, modo, zoomRecorte) {
      extraerFila(fila);
      let perfil = estado.grises;
      if (estado.realceFilas && estado.grisesRealce && zoomRecorte > 1) {
        realzarFila(estado.grises, estado.anchoRoi, estado.grisesRealce);
        perfil = estado.grisesRealce;
      }
      if (modo === "ampliado") {
        ampliarFila(perfil, estado.anchoRoi, estado.ampliada, AMPLIACION);
        const largo = estado.anchoRoi * AMPLIACION;
        prefijosDe(estado.ampliada, largo, estado.prefijos);
        return { perfil: estado.ampliada, largo };
      }
      prefijosDe(perfil, estado.anchoRoi, estado.prefijos);
      return { perfil, largo: estado.anchoRoi };
    }

    function ejecutarConfiguracion(perfil, largo, radio, factor, validarGeometria) {
      const total = binarizarEnRuns(
        perfil,
        largo,
        estado.prefijos,
        radio,
        factor,
        estado.anchos,
        estado.oscuros,
      );
      return buscarCode128EnFila(estado.anchos, estado.oscuros, total, validarGeometria);
    }

    function registrarVoto(mapa, resultado, fila, modo, radio, factor) {
      let registro = mapa.get(resultado.texto);
      if (!registro) {
        registro = {
          texto: resultado.texto,
          costo: resultado.costo,
          fila,
          modo,
          radio,
          factor,
          filas: new Set(),
        };
        mapa.set(resultado.texto, registro);
      }
      if (!registro.filas.has(fila)) {
        registro.filas.add(fila);
        registro.votos = registro.filas.size;
      }
      if (resultado.costo < registro.costo) {
        registro.costo = resultado.costo;
        registro.fila = fila;
        registro.modo = modo;
        registro.radio = radio;
        registro.factor = factor;
      }
    }

    function escanearFilas(modo, mapa, totalFilas, zoomRecorte) {
      // Puebla `mapa` con todas las lecturas del cuadro; `mejorCandidato`
      // elige la de más votos y menor costo para pasarla por la ventana de
      // estabilidad.
      const combinaciones = configuraciones(modo, zoomRecorte);
      const validarGeometria = zoomRecorte > 1;
      for (let indice = 0; indice < totalFilas; indice += 1) {
        const fila = estado.topFilas[indice];
        const { perfil, largo } = prepararFilaParaModo(fila, modo, zoomRecorte);
        for (const [radio, factor] of combinaciones) {
          const resultado = ejecutarConfiguracion(perfil, largo, radio, factor, validarGeometria);
          if (resultado) {
            registrarVoto(mapa, resultado, fila, modo, radio, factor);
            break;
          }
        }
      }
    }

    function confirmarCandidato(candidato, zoomRecorte) {
      const filaCentral = candidato.fila;
      const desde = Math.max(0, filaCentral - 6);
      const hasta = Math.min(estado.altoRoi - 1, filaCentral + 6);
      const validarGeometria = zoomRecorte > 1;
      for (let fila = desde; fila <= hasta; fila += 1) {
        const { perfil, largo } = prepararFilaParaModo(fila, candidato.modo, zoomRecorte);
        const resultado = ejecutarConfiguracion(perfil, largo, candidato.radio, candidato.factor, validarGeometria);
        if (resultado && resultado.texto === candidato.texto) return true;
      }
      return false;
    }

    function mejorCandidato(mapa) {
      let mejor = null;
      for (const registro of mapa.values()) {
        if (
          !mejor
          || registro.votos > mejor.votos
          || (registro.votos === mejor.votos && registro.costo < mejor.costo)
        ) {
          mejor = registro;
        }
      }
      return mejor;
    }

    function escanear(zoomRecorte) {
      const totalFilas = elegirMejoresFilas();
      const mapa = new Map();
      escanearFilas("nativo", mapa, totalFilas, zoomRecorte);
      if (mapa.size === 0) escanearFilas("ampliado", mapa, totalFilas, zoomRecorte);
      return mejorCandidato(mapa);
    }

    function crearCandidato(registro, ahora, previo) {
      // `inicio` es el comienzo de la ventana de 600 ms y no se refresca;
      // `visto` es la última confirmación y controla la vigencia de 2 s.
      const mismoTexto = Boolean(previo && previo.texto === registro.texto);
      return {
        texto: registro.texto,
        fila: registro.fila,
        modo: registro.modo,
        radio: registro.radio,
        factor: registro.factor,
        visto: ahora,
        inicio: mismoTexto ? previo.inicio : ahora,
      };
    }

    function crearRespuesta(motivo = "sin-lectura", ejecutado = true) {
      return { valor: null, ejecutado, error: null, motivo, confirmando: false };
    }

    function entregarLecturaDirecta(crudo, respuesta) {
      // BarcodeDetector entrega la lectura directa, igual antes y después del
      // zoom; la ventana de estabilidad es el lector Code128 de respaldo.
      estado.ultimoError = null;
      estado.candidato = null;
      estado.aciertos += 1;
      respuesta.valor = crudo;
      respuesta.error = null;
      respuesta.motivo = "lectura";
      respuesta.confirmando = false;
      return respuesta;
    }

    async function detectarEnFuente(fuente, generacion, respuesta) {
      let crudo = null;
      try {
        crudo = primerCodigo(await estado.detector.detect(fuente));
      } catch (err) {
        registrarError(err);
      }
      if (estado.generacion !== generacion) {
        respuesta.ejecutado = false;
        respuesta.motivo = "cancelado";
        return { cancelado: true, crudo: null };
      }
      return { cancelado: false, crudo };
    }

    function intentarLectura(candidato, ahora, respuesta) {
      if (ahora - candidato.inicio < ESTABILIDAD_CANDIDATO_MS) return false;
      estado.candidato = null;
      estado.ultimoError = null;
      estado.aciertos += 1;
      respuesta.valor = candidato.texto;
      respuesta.motivo = "lectura";
      return true;
    }

    function videoListo() {
      const anchoVideo = video.videoWidth || video.width || 0;
      const altoVideo = video.videoHeight || video.height || 0;
      if (!anchoVideo || !altoVideo) return false;
      return typeof video.readyState !== "number" || video.readyState >= 2;
    }

    async function detectar() {
      if (estado.ocupado) {
        estado.llamadasOmitidas += 1;
        return crearRespuesta("ocupado", false);
      }
      estado.ocupado = true;
      const generacion = estado.generacion;
      const respuesta = crearRespuesta();
      try {
        if (!videoListo()) {
          respuesta.motivo = "video-no-listo";
          return respuesta;
        }
        estado.intentos += 1;
        estado.ultimoError = null;
        const zoomRecorte = zoomDigitalDeVideo(video);
        const tieneDetector = Boolean(estado.detector && typeof estado.detector.detect === "function");
        if (tieneDetector && zoomRecorte <= 1) {
          const lectura = await detectarEnFuente(video, generacion, respuesta);
          if (lectura.cancelado) return respuesta;
          if (lectura.crudo) return entregarLecturaDirecta(lectura.crudo, respuesta);
        }
        if (estado.generacion !== generacion) {
          respuesta.ejecutado = false;
          respuesta.motivo = "cancelado";
          return respuesta;
        }
        if (!prepararCuadro()) {
          if (tieneDetector && zoomRecorte > 1) {
            const lectura = await detectarEnFuente(video, generacion, respuesta);
            if (lectura.cancelado) return respuesta;
            if (lectura.crudo) return entregarLecturaDirecta(lectura.crudo, respuesta);
          }
          if (estado.ultimoError) {
            respuesta.error = estado.ultimoError;
            respuesta.motivo = "error";
          }
          return respuesta;
        }
        const encuadre = encuadreDigital(video, zoomRecorte);
        capturarRoi(encuadre);
        if (tieneDetector && zoomRecorte > 1) {
          // capturarRoi() dibuja el recorte escalado sobre todo el canvas
          // (destino 0,0,ancho,alto), por lo que no quedan píxeles del cuadro anterior.
          // El canvas ya está acotado por maxLado; el respaldo Code128 sigue
          // disponible si el detector no encuentra el código.
          const canvas = estado.canvas;
          const lectura = await detectarEnFuente(canvas, generacion, respuesta);
          if (lectura.cancelado) return respuesta;
          if (lectura.crudo) return entregarLecturaDirecta(lectura.crudo, respuesta);
        }
        const ahora = Date.now();
        const anterior = estado.candidato;
        const vigente = Boolean(anterior && ahora - anterior.visto <= VIGENCIA_CANDIDATO_MS);
        if (vigente && confirmarCandidato(anterior, zoomRecorte)) {
          // `confirmarCandidato` revisa las filas del cuadro recién capturado;
          // `inicio` se conserva para medir la ventana completa de sostén.
          const confirmado = crearCandidato(anterior, ahora, anterior);
          estado.candidato = confirmado;
          if (intentarLectura(confirmado, ahora, respuesta)) return respuesta;
          respuesta.confirmando = true;
          return respuesta;
        }
        const registro = escanear(zoomRecorte);
        if (estado.generacion !== generacion) {
          respuesta.ejecutado = false;
          respuesta.motivo = "cancelado";
          return respuesta;
        }
        if (registro) {
          estado.ultimoError = null;
          const candidato = crearCandidato(registro, ahora, vigente ? anterior : null);
          estado.candidato = candidato;
          if (intentarLectura(candidato, ahora, respuesta)) return respuesta;
          respuesta.confirmando = true;
          return respuesta;
        }
        // Un cuadro ruidoso no borra el candidato vigente: esta respuesta queda
        // con confirmando=false (la página lo muestra en rojo) y la vigencia
        // de 2 s desde `visto` decide cuándo descartarlo.
        if (!vigente) estado.candidato = null;
        if (estado.ultimoError && respuesta.motivo === "sin-lectura") {
          respuesta.error = estado.ultimoError;
          respuesta.motivo = "error";
        }
        return respuesta;
      } catch (err) {
        estado.candidato = null;
        soltarCuadro();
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
        ocupado: estado.ocupado,
        ultimoError: estado.ultimoError,
        intentos: estado.intentos,
        aciertos: estado.aciertos,
        llamadasOmitidas: estado.llamadasOmitidas,
        candidato: estado.candidato ? estado.candidato.texto : null,
      });
    }

    return { detectar, diagnostico, liberar };
  }

  const api = {
    crearLector,
    utilidades: Object.freeze({
      buscarCode128EnFila,
      decodificarCode128,
      primerCodigo,
      realzarFila,
      desvioModulo,
    }),
  };
  if (typeof window !== "undefined") window.EscaneoBarras = api;
})();
