// Lector de códigos de barras para las guías de paquetes.
// Primero intenta BarcodeDetector (si el navegador lo trae); si no lee el
// cuadro crudo, busca un Code128 con umbral adaptativo sobre filas en la
// resolución nativa del video. No sube frames ni usa dependencias externas.
(() => {
  "use strict";

  const MAX_LADO = 1920;
  const FORMATOS_BARRAS = Object.freeze([
    "code_128",
    "code_39",
    "code_93",
    "ean_13",
    "ean_8",
    "upc_a",
    "upc_e",
    "itf",
    "codabar",
  ]);
  const PATRON_TEXTO_GUIA = /^[A-Za-z0-9-]{6,40}$/;
  // Validador para visores que leen tokens o pases firmados (no solo guías):
  // acepta ASCII imprimible de 1 a 400 caracteres. El lector de guías usa por
  // defecto PATRON_TEXTO_GUIA; el servidor valida la firma y la vigencia del pase.
  function textoLibreValido(texto) {
    const valor = typeof texto === "string" ? texto.trim() : "";
    return /^[\x20-\x7e]{6,400}$/.test(valor);
  }
  const RADIO_MINIMO = 2;
  const UMBRAL_EXTREMO = 0.01;
  const UMBRAL_SIMBOLO = 0.025;
  const DELTA_CANDIDATO = 0.002;
  const MODULOS_SILENCIO = 10;
  const RUIDO_SILENCIO = 0.5;
  const MAX_SIMBOLOS = 128;
  const VIGENCIA_CANDIDATO_MS = 2000;
  // El lector tiene que ver el mismo candidato durante 600 ms antes de entregarlo;
  // así el semáforo verde «Mantén quieto» permanece visible en varios cuadros.
  const ESTABILIDAD_CANDIDATO_MS = 600;
  // Realce suave de fila para zoom digital: unsharp 3-tap limitado al rango
  // local para no crear halos que confundan la binarización.
  const MEJORA_ZOOM_FUERZA = 0.35;
  // Validación geométrica Code128: cada símbolo suma 11 módulos y la parada
  // 13. El centinela de entrada inválida es mayor que el máximo para que la
  // comparación contra el umbral lo rechace.
  const DESVIO_MODULO_MAXIMO = 0.3;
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
  const PATRON_PARADA = [
    2 / 13,
    3 / 13,
    3 / 13,
    1 / 13,
    1 / 13,
    1 / 13,
    2 / 13,
  ];
  const PATRONES = new Float32Array(106 * 6);
  for (let i = 0; i < PATRONES.length; i += 1) {
    PATRONES[i] = (PATRONES_TEXTO.charCodeAt(i) - 48) / 11;
  }

  function limitar01(valor) {
    if (!Number.isFinite(valor)) return 0;
    return valor < 0 ? 0 : valor > 1 ? 1 : valor;
  }

  // Calidad de una lectura Code128 a partir del costo del mismo decodificador.
  // `costo` acumula el error al cuadrado de inicio, símbolos, checksum y parada;
  // se normaliza por símbolo para que guías cortas y largas comparen igual.
  function calidadCode128(costo, simbolos) {
    if (!Number.isFinite(costo)) return 0;
    const n = Math.max(1, Number.isFinite(simbolos) ? simbolos : 1) + 1;
    return limitar01(1 - costo / n / UMBRAL_SIMBOLO);
  }

  function umbralesResiduo() {
    const api =
      typeof window !== "undefined" ? window.RestauracionBarras : null;
    const publicados = api && api.umbralesResiduo ? api.umbralesResiduo : null;
    const fuerte =
      publicados && Number.isFinite(publicados.fuerte)
        ? publicados.fuerte
        : RESIDUO_FUERTE;
    const aceptable =
      publicados && Number.isFinite(publicados.aceptable)
        ? publicados.aceptable
        : RESIDUO_ACEPTABLE;
    const objetivoPublicado =
      publicados && Number.isFinite(publicados.objetivo)
        ? publicados.objetivo
        : RESIDUO_OBJETIVO;
    return {
      fuerte,
      aceptable: Math.max(aceptable, fuerte),
      objetivo: Math.min(objetivoPublicado, fuerte),
    };
  }

  // Calidad del restaurador 1D: su decodificador blando devuelve `resid`, el
  // error cuadrático por píxel de la reconstrucción. El umbral fuerte vale
  // 0,5, el objetivo (0,04 o mejor) vale 1 y el aceptable vale 0.
  function calidadResiduo(resid) {
    if (!Number.isFinite(resid)) return 0;
    const umbrales = umbralesResiduo();
    if (resid <= umbrales.fuerte) {
      const rango = Math.max(1e-6, umbrales.fuerte - umbrales.objetivo);
      return limitar01(0.5 + ((umbrales.fuerte - resid) / rango) * 0.5);
    }
    const rango = Math.max(1e-6, umbrales.aceptable - umbrales.fuerte);
    return limitar01(((umbrales.aceptable - resid) / rango) * 0.5);
  }

  // Semáforo de foco del marco de guía. Se calcula sobre la imagen gris, sin
  // esperar a que el decodificador lea: las barras verticales de un código
  // producen transiciones horizontales alternantes repetidas en muchas filas.
  // La compuerta de cobertura vertical separa barras de texto, ruido y paño.
  // Valores calibrados sobre las muestras reales y variantes de
  // docs/qa/indicador-foco-186/simulacion.json.
  const FOCO = Object.freeze({
    anchoCanonico: 640,
    gradienteRacha: 2.5,
    rachaMinima: 40,
    factorContraste: 0.03,
    contrasteMinimo: 25,
    coberturaMinima: 0.18,
    verde: 2.0,
    amarillo: 0.8,
    verdeSostener: 1.4,
    amarilloSostener: 0.6,
    consistencia: 2,
  });
  const FOCO_VACIO = Object.freeze({
    puntaje: 0,
    puerta: false,
    contraste: 0,
    cobertura: 0,
    transiciones: 0,
    gradiente: 0,
  });

  function percentilHistograma(hist, total, fraccion) {
    if (total <= 0) return 0;
    const objetivo = Math.max(1, Math.round(total * fraccion));
    let acumulado = 0;
    for (let i = 0; i < hist.length; i += 1) {
      acumulado += hist[i];
      if (acumulado >= objetivo) return i;
    }
    return hist.length - 1;
  }

  function muestrearRoiFoco(
    gris,
    ancho,
    alto,
    roi,
    hist,
    roiX0,
    roiY0,
    anchoRoi,
    altoRoi,
    rw,
    rh,
  ) {
    hist.fill(0);
    const pasoX = anchoRoi / rw;
    const pasoY = altoRoi / rh;
    if (pasoX === 1 && pasoY === 1) {
      for (let y = 0; y < rh; y += 1) {
        const origen = (roiY0 + y) * ancho + roiX0;
        const destino = y * rw;
        for (let x = 0; x < rw; x += 1) {
          const valor = gris[origen + x];
          roi[destino + x] = valor;
          hist[valor] += 1;
        }
      }
      return;
    }
    for (let y = 0; y < rh; y += 1) {
      const fy = roiY0 + (y + 0.5) * pasoY - 0.5;
      const y0 = Math.max(0, Math.min(alto - 1, Math.floor(fy)));
      const y1 = Math.min(alto - 1, y0 + 1);
      const ty = Math.max(0, Math.min(1, fy - y0));
      const destino = y * rw;
      for (let x = 0; x < rw; x += 1) {
        const fx = roiX0 + (x + 0.5) * pasoX - 0.5;
        const x0 = Math.max(0, Math.min(ancho - 1, Math.floor(fx)));
        const x1 = Math.min(ancho - 1, x0 + 1);
        const tx = Math.max(0, Math.min(1, fx - x0));
        const p00 = gris[y0 * ancho + x0];
        const p10 = gris[y0 * ancho + x1];
        const p01 = gris[y1 * ancho + x0];
        const p11 = gris[y1 * ancho + x1];
        const arriba = p00 + (p10 - p00) * tx;
        const abajo = p01 + (p11 - p01) * tx;
        const valor = Math.round(arriba + (abajo - arriba) * ty);
        roi[destino + x] = valor;
        hist[valor] += 1;
      }
    }
  }

  function transicionesFoco(roi, rw, rh, contraste, histTransiciones) {
    const umbral = Math.max(
      FOCO.gradienteRacha,
      FOCO.factorContraste * contraste,
    );
    histTransiciones.fill(0);
    for (let y = 0; y < rh; y += 1) {
      const base = y * rw;
      let signo = 0;
      let transiciones = 0;
      for (let x = 0; x < rw - 1; x += 1) {
        const g = roi[base + x + 1] - roi[base + x];
        if (g > umbral) {
          if (signo < 0) transiciones += 1;
          signo = 1;
        } else if (g < -umbral) {
          if (signo > 0) transiciones += 1;
          signo = -1;
        }
      }
      histTransiciones[Math.min(transiciones, histTransiciones.length - 1)] +=
        1;
    }
    const objetivoFilas = Math.max(1, Math.floor(rh * 0.75) + 1);
    let acumulado = 0;
    for (let i = 0; i < histTransiciones.length; i += 1) {
      acumulado += histTransiciones[i];
      if (acumulado >= objetivoFilas) return i;
    }
    return histTransiciones.length - 1;
  }

  function rachasFoco(roi, rw, rh, salida) {
    let columnasConRacha = 0;
    let sumaGradiente = 0;
    let cuentaGradiente = 0;
    const columnas = rw - 1;
    for (let x = 0; x < columnas; x += 1) {
      let signo = 0;
      let largo = 0;
      let suma = 0;
      let maximo = 0;
      for (let y = 0; y < rh; y += 1) {
        const idx = y * rw + x;
        const g = roi[idx + 1] - roi[idx];
        const abs = g < 0 ? -g : g;
        if (abs > FOCO.gradienteRacha) {
          const actual = g > 0 ? 1 : -1;
          if (actual === signo) {
            largo += 1;
            suma += abs;
          } else {
            if (largo >= FOCO.rachaMinima) {
              sumaGradiente += suma;
              cuentaGradiente += largo;
            }
            signo = actual;
            largo = 1;
            suma = abs;
          }
        } else {
          if (largo >= FOCO.rachaMinima) {
            sumaGradiente += suma;
            cuentaGradiente += largo;
          }
          signo = 0;
          largo = 0;
          suma = 0;
        }
        if (largo > maximo) maximo = largo;
      }
      if (largo >= FOCO.rachaMinima) {
        sumaGradiente += suma;
        cuentaGradiente += largo;
      }
      if (maximo >= FOCO.rachaMinima) columnasConRacha += 1;
    }
    salida.cobertura = columnas > 0 ? columnasConRacha / columnas : 0;
    salida.gradiente =
      cuentaGradiente > 0 ? sumaGradiente / cuentaGradiente : 0;
  }

  function medirFoco(gris, ancho, alto, memoria = null) {
    if (
      !gris ||
      !Number.isInteger(ancho) ||
      !Number.isInteger(alto) ||
      ancho < 2 ||
      alto < 2
    ) {
      return FOCO_VACIO;
    }
    if (typeof gris.length !== "number" || gris.length < ancho * alto)
      return FOCO_VACIO;
    const roiX0 = Math.max(0, Math.floor(ancho * ROI_MARCO.x));
    const roiY0 = Math.max(0, Math.floor(alto * ROI_MARCO.y));
    const roiX1 = Math.min(
      ancho,
      Math.floor(ancho * (ROI_MARCO.x + ROI_MARCO.ancho)),
    );
    const roiY1 = Math.min(
      alto,
      Math.floor(alto * (ROI_MARCO.y + ROI_MARCO.alto)),
    );
    const anchoRoi = roiX1 - roiX0;
    const altoRoi = roiY1 - roiY0;
    if (anchoRoi < 2 || altoRoi < 2) return FOCO_VACIO;
    const escala = Math.min(1, FOCO.anchoCanonico / ancho);
    const rw = Math.max(2, Math.min(anchoRoi, Math.round(anchoRoi * escala)));
    const rh = Math.max(2, Math.min(altoRoi, Math.round(altoRoi * escala)));
    const memo = memoria || {};
    if (
      !memo.roi ||
      memo.ancho !== ancho ||
      memo.alto !== alto ||
      memo.rw !== rw ||
      memo.rh !== rh
    ) {
      memo.ancho = ancho;
      memo.alto = alto;
      memo.rw = rw;
      memo.rh = rh;
      memo.roi = new Uint8Array(rw * rh);
      memo.hist = new Uint32Array(256);
      // Con rw columnas hay rw - 1 diferencias y la primera no cuenta como
      // transición: máximo rw - 2. Los bins son 0..rw-2 y las rh filas se
      // acumulan como muestras; el clamp defensivo nunca recorta una fila real.
      memo.histTransiciones = new Uint32Array(Math.max(2, rw - 1));
      memo.rachas = { cobertura: 0, gradiente: 0 };
    }
    const roi = memo.roi;
    muestrearRoiFoco(
      gris,
      ancho,
      alto,
      roi,
      memo.hist,
      roiX0,
      roiY0,
      anchoRoi,
      altoRoi,
      rw,
      rh,
    );
    const total = rw * rh;
    const p5 = percentilHistograma(memo.hist, total, 0.05);
    const p95 = percentilHistograma(memo.hist, total, 0.95);
    const contraste = p95 - p5;
    const transiciones = transicionesFoco(
      roi,
      rw,
      rh,
      contraste,
      memo.histTransiciones,
    );
    rachasFoco(roi, rw, rh, memo.rachas);
    const cobertura = memo.rachas.cobertura;
    const gradiente = memo.rachas.gradiente;
    const puerta =
      contraste >= FOCO.contrasteMinimo && cobertura >= FOCO.coberturaMinima;
    const puntaje = puerta
      ? (transiciones * gradiente) / Math.max(contraste, 1)
      : 0;
    return { puntaje, puerta, contraste, cobertura, transiciones, gradiente };
  }

  function clasificarFoco(puntaje, puerta) {
    // Guarda defensiva para llamadores externos de utilidades: un puntaje no
    // finito o una compuerta cerrada nunca salen del rojo.
    if (!puerta || !Number.isFinite(puntaje) || puntaje < FOCO.amarillo)
      return "rojo";
    if (puntaje >= FOCO.verde) return "verde";
    return "amarillo";
  }

  function primerCodigo(resultados) {
    if (!Array.isArray(resultados)) return null;
    for (const resultado of resultados) {
      if (
        resultado &&
        typeof resultado.rawValue === "string" &&
        resultado.rawValue
      ) {
        return resultado.rawValue;
      }
    }
    return null;
  }

  function errorInicio(anchos, inicio, codigo) {
    const suma =
      anchos[inicio] +
      anchos[inicio + 1] +
      anchos[inicio + 2] +
      anchos[inicio + 3] +
      anchos[inicio + 4] +
      anchos[inicio + 5];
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
      segundoValor >= 0 &&
      segundoError <= mejorError + DELTA_CANDIDATO &&
      segundoError <= UMBRAL_SIMBOLO
    ) {
      lista.push([segundoError, segundoValor]);
    }
    return lista;
  }

  function transcribir(valores, validarTexto = null) {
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
          return null; // caracteres de control: no son una guía
        } else if (valor === 98) {
          desplazado = "B";
        } else if (valor === 99) {
          modo = "C";
        } else if (valor === 100) {
          modo = "B";
        } else if (
          valor !== 96 &&
          valor !== 97 &&
          valor !== 101 &&
          valor !== 102
        ) {
          return null;
        }
      } else if (valor < 96) {
        if (valor === 95) return null; // DEL
        texto += String.fromCharCode(valor + 32);
      } else if (valor === 98) {
        desplazado = "A";
      } else if (valor === 99) {
        modo = "C";
      } else if (valor === 101) {
        modo = "A";
      } else if (
        valor !== 96 &&
        valor !== 97 &&
        valor !== 100 &&
        valor !== 102
      ) {
        return null;
      }
    }
    if (validarTexto ? !validarTexto(texto) : !PATRON_TEXTO_GUIA.test(texto))
      return null;
    return texto;
  }

  function silencioNecesario(modulo) {
    // 10 módulos con 1,5 px de tolerancia de redondeo y al menos 9,5 módulos
    // reales; un código sin margen de silencio sigue rechazándose.
    return Math.max(
      MODULOS_SILENCIO * modulo * 0.95,
      MODULOS_SILENCIO * modulo - 1.5,
      1.5,
    );
  }

  function silencioIzquierdo(anchos, oscuros, inicio, modulo) {
    const necesario = silencioNecesario(modulo);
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
    const necesario = silencioNecesario(modulo);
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
    if (!anchos || !Number.isFinite(modulo) || modulo <= 0)
      return DESVIO_MODULO_INVALIDO;
    if (!Number.isInteger(inicio) || !Number.isInteger(parada) || inicio < 0)
      return DESVIO_MODULO_INVALIDO;
    const delta = parada - inicio;
    if (delta <= 0 || delta % 6 !== 0) return DESVIO_MODULO_INVALIDO;
    const simbolos = delta / 6;
    if (simbolos < 1 || parada + 7 > anchos.length)
      return DESVIO_MODULO_INVALIDO;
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

  function decodificarSegmento(
    anchos,
    inicio,
    parada,
    codigoInicio,
    costoInicial,
    validarTexto = null,
    moduloBase = 0,
    validarGeometria = false,
  ) {
    const simbolos = (parada - inicio) / 6;
    if (!Number.isInteger(simbolos) || simbolos < 3 || simbolos > MAX_SIMBOLOS)
      return null;
    if (validarGeometria) {
      const desvio = desvioModulo(anchos, inicio, parada, moduloBase);
      if (desvio === DESVIO_MODULO_INVALIDO || desvio > DESVIO_MODULO_MAXIMO)
        return null;
    }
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
    const texto = transcribir(valores, validarTexto);
    if (!texto) return null;
    return { texto, costo: costoInicial + mejor, simbolos };
  }

  function buscarCode128EnFila(
    anchos,
    oscuros,
    total,
    validarTexto = null,
    validarGeometria = false,
  ) {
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
          validarTexto,
          modulo,
          validarGeometria,
        );
        if (resultado && (!mejor || resultado.costo < mejor.costo))
          mejor = resultado;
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

  function binarizarEnRuns(
    fila,
    largo,
    prefijos,
    radio,
    factor,
    anchos,
    oscuros,
  ) {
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

  // Variante de binarización con bordes interpolados: cada transición se ubica
  // entre los centros de dos píxeles según el margen contra el umbral local.
  // Conserva los anchos fraccionarios de barras y espacios cuando el módulo
  // mide pocos píxeles (cámara web a distancia), en lugar de redondear cada
  // tramo a píxeles enteros.
  function binarizarEnRunsSubpixel(
    fila,
    largo,
    prefijos,
    radio,
    factor,
    anchos,
    oscuros,
  ) {
    if (largo <= 0) return 0;
    function margen(x) {
      const desde = x - radio < 0 ? 0 : x - radio;
      const hasta = x + radio + 1 > largo ? largo : x + radio + 1;
      const media = (prefijos[hasta] - prefijos[desde]) / (hasta - desde);
      return fila[x] - media * factor;
    }
    let total = 0;
    let anterior = margen(0) < 0;
    let inicio = 0;
    let m0 = margen(0);
    for (let x = 0; x < largo - 1; x += 1) {
      const m1 = margen(x + 1);
      const oscuro = m1 < 0;
      if (oscuro !== anterior) {
        if (total + 1 >= anchos.length) return 0;
        const corte = m0 - m1 === 0 ? x + 0.5 : x + m0 / (m0 - m1);
        anchos[total] = corte - inicio;
        oscuros[total] = anterior ? 1 : 0;
        total += 1;
        inicio = corte;
        anterior = oscuro;
      }
      m0 = m1;
    }
    if (total >= anchos.length) return 0;
    anchos[total] = largo - inicio;
    oscuros[total] = anterior ? 1 : 0;
    total += 1;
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
      const copia = new Float32Array(ancho);
      for (let i = 0; i < ancho; i += 1) copia[i] = origen[i];
      realzarFila(copia, ancho, destino, fuerza);
      return;
    }
    if (ancho === 1) {
      const crudo = origen[0];
      const unico = Number.isFinite(crudo) ? Math.round(crudo) : 0;
      destino[0] = unico < 0 ? 0 : unico > 255 ? 255 : unico;
      return;
    }
    const fuerzaSegura =
      Number.isFinite(fuerza) && fuerza >= 0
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
    const subpixel = Boolean(opciones.subpixel);
    const validarTexto = opciones.validarTexto || null;
    const validarGeometria = opciones.validarGeometria === true;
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
    const anchos = new Float32Array(largoDatos);
    const oscuros = new Uint8Array(largoDatos);
    const total = subpixel
      ? binarizarEnRunsSubpixel(
          datos,
          largoDatos,
          prefijos,
          radio,
          factor,
          anchos,
          oscuros,
        )
      : binarizarEnRuns(
          datos,
          largoDatos,
          prefijos,
          radio,
          factor,
          anchos,
          oscuros,
        );
    return buscarCode128EnFila(
      anchos,
      oscuros,
      total,
      validarTexto,
      validarGeometria,
    );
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
    return Array.isArray(cacheNiveles) && cacheNiveles.includes(valor)
      ? valor
      : 1;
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

  // Recorte visible del visor (#reader-guia::after). El lector busca primero
  // ahí y después en el cuadro completo.
  const ROI_MARCO = Object.freeze({
    x: 0.06,
    y: 0.22,
    ancho: 0.88,
    alto: 0.56,
  });
  const ROI_COMPLETO = Object.freeze({ x: 0, y: 0, ancho: 1, alto: 1 });
  const MIN_VOTOS_CANDIDATO = 2;
  const MAX_FILAS_PASADA = 32;
  const AMPLIAR_CAIDA = 4;
  const FACTORES_BINARIZACION = Object.freeze([0.97, 0.94, 0.9, 0.99]);
  const MULTIPLICADORES_RADIO = Object.freeze([
    1, 4, 8, 0.5, 2, 1.5, 1.67, 0.75, 0.67, 0.33, 12,
  ]);
  const ENFOQUE_SUAVE = Object.freeze({ radio: 1, monto: 1.5 });
  const ENFOQUE_MEDIO = Object.freeze({ radio: 2, monto: 1.5 });
  const UMBRAL_GRADIENTE_FILA = 14;
  const TOPE_GRADIENTE_FILA = 64;
  const MAX_CUENTAS_RESTAURACION = 16;
  // Valores de respaldo si `RestauracionBarras` no está cargado (pruebas);
  // la fuente principal es `RestauracionBarras.umbralesResiduo`.
  const RESIDUO_ACEPTABLE = 0.075;
  const RESIDUO_FUERTE = 0.048;
  const RESIDUO_OBJETIVO = 0.04;
  const BLOQUE_ESTABILIDAD = 16;
  const DIFERENCIA_ESTABLE = 3;
  const MAX_CUADROS_PROMEDIO = 8;
  const MAX_CUADROS_RAFAGA = 3;
  // Tope determinista de binarizaciones por pasada: acota el hilo principal sin
  // depender de la velocidad del equipo ni volver intermitente la lectura.
  const MAX_BINARIZACIONES_PASADA = 1400;
  // Restauración 1D como respaldo cuando la binarización normal no lee.
  const INTERVALO_RESTAURACION_MS = 400;
  const BANDAS_POR_RESTAURACION = 4;
  const FRAMES_CONSENSO_RESTAURACION = 2;
  // Recorte horizontal del perfil en la extracción por banda: 0-78 % (E32).
  const FACTOR_RECORTE_RESTAURACION = 0.78;
  const ANCHO_REDUCCION_RESTAURACION = 640;
  const MAX_BANDAS_CTC = 2;
  const MAX_OBSERVACIONES_RESTAURACION = 160;
  const CTC_BACKOFF_BASE_MS = 5000;
  const CTC_BACKOFF_MAX_MS = 60000;
  const CTC_PARCIALES_PARA_BACKOFF = 3;
  const RESUMIR_ERROR_LOG_MAX = 120;
  const CTC_CARGA_TIMEOUT_MS = 20000;
  // Calidad de presentación/orden de los candidatos de la política CTC de E32:
  // acuerdo de ambos modelos o lectura individual sobre el umbral calibrado.
  const CALIDAD_CTC_ACUERDO = 0.9;
  const CALIDAD_CTC_UMBRAL = 0.78;
  // Peso de voto de un candidato blando en el consenso por texto: equivale a
  // 20 lecturas duras, igual que antes de extraer la constante.
  const VOTOS_RESTAURACION_BLANDA = 20;
  const VIGENCIA_RESTAURACION_MS = 8000;
  const VIGENCIA_CONSENSO_MS = 14000;

  function restauracionExperimentalActiva() {
    const api =
      typeof window !== "undefined" ? window.RestauracionBarras : null;
    if (api && typeof api.restauracionIaActiva === "function")
      return api.restauracionIaActiva();
    // Mismo valor por defecto que el módulo (desactivada); si el módulo no existe,
    // intentarRestauracion ya retorna antes de llegar aquí.
    return false;
  }

  function resumirTextoLog(valor) {
    if (valor === null || valor === undefined) return null;
    const texto = typeof valor === "string" ? valor : String(valor);
    // Solo se registra la longitud como metainformación mínima; no se persiste
    // el código ni un hash/derivado del contenido.
    return "len:" + texto.length;
  }

  function sanearError(err) {
    return (
      (err && err.message ? err.message : String(err || ""))
        // eslint-disable-next-line no-control-regex -- sustituye controles por espacio
        .replace(/[\u0000-\u001f\u007f]+/g, " ")
        .replace(/\s+/g, " ")
        .trim()
    );
  }

  function resumirErrorLog(err) {
    const texto = sanearError(err);
    return texto.length > RESUMIR_ERROR_LOG_MAX
      ? texto.slice(0, RESUMIR_ERROR_LOG_MAX) + "…"
      : texto;
  }

  const TIPOS_EVENTO_IA = Object.freeze({
    lectura: "lectura",
    restauracion: "restauracion",
    modelosCargados: "modelos_cargados",
    modeloError: "modelo_error",
  });

  function infoAceleracionSeguro(api) {
    const actual =
      api && typeof api.informacionAceleracion === "function"
        ? api.informacionAceleracion()
        : {};
    return actual && typeof actual === "object" ? actual : {};
  }

  function emitirEventoIA(tipo, datos) {
    try {
      // En /guarda el registro no está activo y estos eventos se descartan sin
      // efecto; modo_developer.js inicia RegistroIA antes de cargar modelos.
      const registro = typeof window !== "undefined" ? window.RegistroIA : null;
      if (
        registro &&
        typeof registro.registrar === "function" &&
        typeof registro.activo === "function" &&
        registro.activo()
      ) {
        registro.registrar(tipo, datos);
      }
    } catch (err) {
      // El registro de developer nunca puede tumbar el lector.
      if (typeof console !== "undefined" && console.debug)
        console.debug("RegistroIA error:", err);
    }
  }

  function apiEstabilizacionImagen() {
    const api =
      typeof window !== "undefined" ? window.EstabilizacionImagen : null;
    if (!api) return null;
    const tieneLectura = typeof api.estabilizacionActiva === "function";
    const tieneRafaga = typeof api.estabilizarRafaga === "function";
    const tieneEspera = typeof api.siguienteFotograma === "function";
    const tieneGris = typeof api.grisDeRgba === "function";
    return tieneLectura && tieneRafaga && tieneEspera && tieneGris ? api : null;
  }

  // Las pasadas verticales (columnas) cubren guías giradas 90°; se intentan
  // después de las horizontales para no gastar el presupuesto en el caso común.
  function crearPasadas() {
    return [
      {
        roi: ROI_MARCO,
        horizontal: true,
        direccion: 1,
        ampliar: 1,
        enfoque: null,
      },
      {
        roi: ROI_MARCO,
        horizontal: true,
        direccion: 1,
        ampliar: 1,
        enfoque: ENFOQUE_SUAVE,
      },
      {
        roi: ROI_MARCO,
        horizontal: true,
        direccion: 1,
        ampliar: 2,
        enfoque: ENFOQUE_SUAVE,
      },
      {
        roi: ROI_COMPLETO,
        horizontal: true,
        direccion: 1,
        ampliar: 1,
        enfoque: null,
      },
      {
        roi: ROI_COMPLETO,
        horizontal: true,
        direccion: 1,
        ampliar: 1,
        enfoque: ENFOQUE_SUAVE,
      },
      {
        roi: ROI_MARCO,
        horizontal: true,
        direccion: 1,
        ampliar: AMPLIAR_CAIDA,
        enfoque: null,
      },
      {
        roi: ROI_MARCO,
        horizontal: true,
        direccion: 1,
        ampliar: AMPLIAR_CAIDA,
        enfoque: ENFOQUE_SUAVE,
      },
      {
        roi: ROI_COMPLETO,
        horizontal: true,
        direccion: 1,
        ampliar: 2,
        enfoque: ENFOQUE_SUAVE,
      },
      {
        roi: ROI_MARCO,
        horizontal: true,
        direccion: 1,
        ampliar: 1,
        enfoque: ENFOQUE_MEDIO,
      },
      {
        roi: ROI_COMPLETO,
        horizontal: true,
        direccion: 1,
        ampliar: AMPLIAR_CAIDA,
        enfoque: null,
      },
      {
        roi: ROI_MARCO,
        horizontal: true,
        direccion: -1,
        ampliar: 1,
        enfoque: null,
      },
      {
        roi: ROI_COMPLETO,
        horizontal: true,
        direccion: -1,
        ampliar: 1,
        enfoque: null,
      },
      {
        roi: ROI_MARCO,
        horizontal: false,
        direccion: 1,
        ampliar: 1,
        enfoque: null,
      },
      {
        roi: ROI_MARCO,
        horizontal: false,
        direccion: -1,
        ampliar: 1,
        enfoque: null,
      },
      {
        roi: ROI_MARCO,
        horizontal: false,
        direccion: 1,
        ampliar: 1,
        enfoque: ENFOQUE_SUAVE,
      },
      {
        roi: ROI_COMPLETO,
        horizontal: false,
        direccion: 1,
        ampliar: 1,
        enfoque: null,
      },
      {
        roi: ROI_COMPLETO,
        horizontal: false,
        direccion: -1,
        ampliar: 1,
        enfoque: ENFOQUE_SUAVE,
      },
    ];
  }

  function crearLector({
    video,
    detector = null,
    maxLado = MAX_LADO,
    validarTexto = null,
    realceFilas = true,
    decodificarQr = null,
  } = {}) {
    if (!video || typeof document === "undefined") {
      throw new Error("Escáner de guías: faltan video o document");
    }
    const estado = {
      video,
      detector,
      maxLado,
      validarTexto,
      realceFilas,
      decodificarQr: typeof decodificarQr === "function" ? decodificarQr : null,
      canvas: null,
      contexto: null,
      recorteCanvas: null,
      recorteContexto: null,
      ancho: 0,
      alto: 0,
      cuadro: null,
      cuadroAnalisis: null,
      cuadroPromedio: null,
      promedioTemporal: null,
      bloquesPrevios: null,
      bloquesActuales: null,
      cuadrosPromedio: 0,
      establePrevio: false,
      ultimoZoom: 0,
      rafagaExtras: null,
      rafagaCuadros: 0,
      rafagaElegida: 0,
      rafagaMetodo: "unico",
      rafagaImagenPintar: null,
      rafagas: 0,
      rafagaActivaPrevia: false,
      ultimaAlertaRafaga: 0,
      linea: null,
      lineaRealce: null,
      lineaEnfocada: null,
      temporal: null,
      ampliada: null,
      prefijos: null,
      anchos: null,
      oscuros: null,
      lineasSeleccionadas: null,
      lineasPuntajes: null,
      pasadas: crearPasadas(),
      indicePasada: 0,
      generacion: 0,
      ocupado: false,
      ultimoError: null,
      ultimaAlertaError: null,
      intentos: 0,
      aciertos: 0,
      llamadasOmitidas: 0,
      candidato: null,
      focoMemo: {},
      foco: {
        estado: "rojo",
        puntaje: 0,
        pendiente: null,
        pendienteCuenta: 0,
      },
    };
    const restauracion = {
      restaurador: null,
      promesaModelo: null,
      modelo: null,
      enCurso: false,
      ultimoIntento: 0,
      indiceBanda: 0,
      indiceLegacy: 0,
      modeloPrincipal: null,
      ctcCargando: null,
      ctcListo: false,
      ctcReservado: false,
      ctcFallos: 0,
      ctcFallidoHasta: 0,
      ctcInferenciaFallos: 0,
      ctcInferenciaFallidoHasta: 0,
      ctcInferenciaParciales: 0,
      ctcEventoEmitido: false,
      cuentas: new Map(),
      observaciones: [],
    };

    function reiniciarFoco() {
      const foco = estado.foco;
      foco.estado = "rojo";
      foco.puntaje = 0;
      foco.pendiente = null;
      foco.pendienteCuenta = 0;
    }

    function calidadCandidatoRestauracion(candidato) {
      if (!candidato || !candidato.texto) return 0;
      if (Number.isFinite(candidato.resid))
        return calidadResiduo(candidato.resid);
      if (
        Number.isFinite(candidato.costo) &&
        Number.isFinite(candidato.simbolos)
      ) {
        return calidadCode128(candidato.costo, candidato.simbolos);
      }
      return 0;
    }

    function resultadoRestauracion({ texto = null, calidad = 0 } = {}) {
      return { texto, calidad };
    }

    function resultadoRestauracionVacio() {
      return resultadoRestauracion();
    }

    function descartarEstadoRestauracion(liberarModelo = false) {
      // Descarta votos, observaciones y restaurador activo; si se desactiva la
      // preferencia, también suelta el modelo y el caché del módulo.
      const habiaRestaurador = restauracion.restaurador !== null;
      const habiaEstado =
        restauracion.cuentas.size > 0 ||
        restauracion.observaciones.length > 0 ||
        restauracion.indiceLegacy !== 0 ||
        restauracion.indiceBanda !== 0 ||
        habiaRestaurador;
      restauracion.enCurso = false;
      if (habiaEstado) {
        restauracion.cuentas.clear();
        restauracion.observaciones = [];
        restauracion.indiceLegacy = 0;
        restauracion.indiceBanda = 0;
        restauracion.restaurador = null;
      }
      const teniaPromesa = restauracion.promesaModelo !== null;
      if (teniaPromesa) restauracion.promesaModelo = null;
      const habiaModelo =
        restauracion.modelo || restauracion.modeloPrincipal || habiaRestaurador;
      if (liberarModelo && (habiaModelo || teniaPromesa)) {
        restauracion.modelo = null;
        restauracion.modeloPrincipal = null;
        restauracion.restaurador = null;
        restauracion.ultimoIntento = Date.now();
        const api =
          typeof window !== "undefined" ? window.RestauracionBarras : null;
        if (api && typeof api.liberarModelosCargados === "function")
          api.liberarModelosCargados();
      }
      restauracion.ctcCargando = null;
      restauracion.ctcListo = false;
      restauracion.ctcReservado = false;
      restauracion.ctcFallos = 0;
      restauracion.ctcFallidoHasta = 0;
      restauracion.ctcInferenciaFallos = 0;
      restauracion.ctcInferenciaFallidoHasta = 0;
      restauracion.ctcInferenciaParciales = 0;
      if (
        typeof window !== "undefined" &&
        window.LectorCTC &&
        typeof window.LectorCTC.liberar === "function"
      ) {
        window.LectorCTC.liberar();
      }
      return resultadoRestauracionVacio();
    }

    function esMejorCandidatoRestauracion(candidato, actual) {
      const calidadCandidato = Number.isFinite(candidato.calidad)
        ? candidato.calidad
        : 0;
      const calidadActual = Number.isFinite(actual.calidad)
        ? actual.calidad
        : 0;
      if (calidadCandidato !== calidadActual)
        return calidadCandidato > calidadActual;
      const costoCandidato = Number.isFinite(candidato.costo)
        ? candidato.costo
        : Infinity;
      const costoActual = Number.isFinite(actual.costo)
        ? actual.costo
        : Infinity;
      if (costoCandidato !== costoActual) return costoCandidato < costoActual;
      return String(candidato.texto) < String(actual.texto);
    }

    function objetivoFoco(puntaje, puerta) {
      const actual = estado.foco.estado;
      const base = clasificarFoco(puntaje, puerta);
      if (base === "rojo") {
        // Una vez amarillo, el código puede seguir a la vista aunque el puntaje
        // baje un poco antes de volver a rojo.
        return actual === "amarillo" &&
          puerta &&
          puntaje >= FOCO.amarilloSostener
          ? "amarillo"
          : "rojo";
      }
      if (base === "verde") return "verde";
      if (actual === "verde" && puntaje >= FOCO.verdeSostener) return "verde";
      return "amarillo";
    }

    function actualizarFoco(medicion) {
      const foco = estado.foco;
      const puerta = Boolean(
        medicion && medicion.puerta && Number.isFinite(medicion.puntaje),
      );
      if (!puerta) {
        // Sin código o sin contraste no hay foco que sostener: apagar en la
        // misma vuelta evita publicar un estado obsoleto.
        foco.puntaje = 0;
        foco.estado = "rojo";
        foco.pendiente = null;
        foco.pendienteCuenta = 0;
        return;
      }
      const valor = Math.max(0, medicion.puntaje);
      foco.puntaje = valor;
      const objetivo = objetivoFoco(valor, puerta);
      if (objetivo === foco.estado) {
        // Incluye la permanencia de amarillo y verde: si el objetivo coincide
        // con el estado actual no se exige otra vuelta de consistencia.
        foco.pendiente = null;
        foco.pendienteCuenta = 0;
        return;
      }
      if (objetivo === foco.pendiente) {
        foco.pendienteCuenta += 1;
        if (foco.pendienteCuenta >= FOCO.consistencia) {
          foco.estado = objetivo;
          foco.pendiente = null;
          foco.pendienteCuenta = 0;
        }
        return;
      }
      foco.pendiente = objetivo;
      foco.pendienteCuenta = 1;
    }

    function publicarFoco(respuesta, medicion) {
      if (medicion) actualizarFoco(medicion);
      respuesta.estadoFoco = estado.foco.estado;
      respuesta.enfoque = estado.foco.puntaje;
    }

    function cargaModelosDesdeApi(api) {
      try {
        if (typeof api.cargarModelos === "function") return api.cargarModelos();
        if (typeof api.cargarModelo === "function") {
          // La rama legada de un solo modelo también se normaliza a arreglo
          // para compartir el mismo contrato con el resto del flujo.
          return api.cargarModelo().then((m) => (m ? [m] : null));
        }
      } catch (err) {
        console.error("cargar modelo de restauración:", err);
        emitirEventoIA(TIPOS_EVENTO_IA.modeloError, {
          error: err && err.message ? err.message : String(err),
        });
        return null;
      }
      return null;
    }

    function cargarModeloRestauracion() {
      if (restauracion.modelo) return Promise.resolve(restauracion.modelo);
      if (restauracion.promesaModelo) return restauracion.promesaModelo;
      const api =
        typeof window !== "undefined" ? window.RestauracionBarras : null;
      if (!api) return Promise.resolve(null);
      const carga = cargaModelosDesdeApi(api);
      if (!carga) return Promise.resolve(null);
      let promesa;
      // La comparación de identidad evita que una promesa obsoleta, tras
      // desactivar la preferencia o liberar el lector, escriba el modelo.
      promesa = carga
        .then((modelos) => {
          const sinModelos =
            !modelos ||
            (Array.isArray(modelos) &&
              (!modelos.length || !modelos[0] || !modelos[0].red));
          if (
            sinModelos ||
            !restauracionExperimentalActiva() ||
            restauracion.promesaModelo !== promesa
          ) {
            if (restauracion.promesaModelo === promesa)
              restauracion.promesaModelo = null;
            return null;
          }
          restauracion.modelo = modelos;
          restauracion.modeloPrincipal = Array.isArray(modelos)
            ? modelos[1] || modelos[0]
            : modelos;
          const lista = Array.isArray(modelos) ? modelos : [modelos];
          const info = infoAceleracionSeguro(api);
          emitirEventoIA(TIPOS_EVENTO_IA.modelosCargados, {
            modelos: lista.map((m) => ({
              arch: (m && m.meta && m.meta.arch) || "",
              c: (m && m.meta && (m.meta.c || m.meta.ch)) || 0,
              total: (m && m.meta && m.meta.total) || 0,
            })),
            backend: (info && info.backend) || "js",
            gpu: Boolean(info && info.gpu),
            workers: (info && info.workers) || 0,
            umbrales:
              api && api.umbralesResiduo ? { ...api.umbralesResiduo } : {},
          });
          return modelos;
        })
        .catch((err) => {
          console.error("cargar modelo de restauración:", err);
          emitirEventoIA(TIPOS_EVENTO_IA.modeloError, {
            error: err && err.message ? err.message : String(err),
          });
          if (restauracion.promesaModelo === promesa)
            restauracion.promesaModelo = null;
          return null;
        });
      restauracion.promesaModelo = promesa;
      return promesa;
    }

    function consensoCaracteres(ahora) {
      const vigencia = VIGENCIA_CONSENSO_MS;
      restauracion.observaciones = restauracion.observaciones.filter(
        (o) => ahora - o.tiempo <= vigencia,
      );
      const porLargo = new Map();
      for (const obs of restauracion.observaciones) {
        const mejores = new Map();
        for (const c of obs.candidatos) {
          if (!/^[A-Za-z0-9-]{6,40}$/.test(c.texto)) continue;
          const largo = c.texto.length;
          const prev = mejores.get(largo);
          if (
            !prev ||
            c.veces > prev.veces ||
            (c.veces === prev.veces && c.costo < prev.costo)
          ) {
            mejores.set(largo, c);
          }
        }
        for (const [largo, c] of mejores) {
          if (!porLargo.has(largo)) porLargo.set(largo, []);
          porLargo.get(largo).push(c);
        }
      }
      let elegido = null;
      for (const [largo, lista] of porLargo) {
        if (lista.length < 3) continue;
        let texto = "";
        let soporte = 0;
        let valido = true;
        for (let pos = 0; pos < largo; pos += 1) {
          const cuenta = new Map();
          for (const c of lista) {
            const ch = c.texto[pos];
            cuenta.set(ch, (cuenta.get(ch) || 0) + 1);
          }
          const orden = Array.from(cuenta.entries()).sort(
            (a, b) => b[1] - a[1],
          );
          if (orden.length > 1 && orden[0][1] <= orden[1][1]) {
            valido = false;
            break;
          }
          if (orden[0][1] < 2) {
            valido = false;
            break;
          }
          texto += orden[0][0];
          soporte += orden[0][1];
        }
        if (!valido || !/^[A-Za-z0-9-]{6,40}$/.test(texto)) continue;
        const ratio = soporte / (largo * lista.length);
        if (ratio < 0.72) continue;
        let calidad = Infinity;
        for (const c of lista) {
          const valor = Number.isFinite(c.calidad) ? c.calidad : 0;
          if (valor < calidad) calidad = valor;
        }
        const candidato = {
          texto,
          ratio,
          n: lista.length,
          calidad: Number.isFinite(calidad) ? calidad : 0,
        };
        if (
          !elegido ||
          candidato.ratio > elegido.ratio ||
          (candidato.ratio === elegido.ratio && candidato.n > elegido.n)
        ) {
          elegido = candidato;
        }
      }
      return elegido;
    }

    // Rama directa (CTC 1D): cuando el módulo LectorCTC está presente, la
    // restauración experimental lee el perfil crudo con el par B+D y la
    // política de acuerdo/umbral calibrada en validación. La cadena anterior
    // queda como código histórico para el flag de reversión.
    function limpiarCargaCTC(promesa) {
      if (!promesa || restauracion.ctcCargando === promesa)
        restauracion.ctcCargando = null;
    }

    function registrarFalloCTC(tipo, promesa) {
      if (tipo === "carga") {
        restauracion.ctcFallos += 1;
        restauracion.ctcFallidoHasta =
          Date.now() +
          Math.min(
            CTC_BACKOFF_MAX_MS,
            CTC_BACKOFF_BASE_MS * Math.pow(2, restauracion.ctcFallos - 1),
          );
        limpiarCargaCTC(promesa);
      } else {
        restauracion.ctcInferenciaFallos += 1;
        restauracion.ctcInferenciaFallidoHasta =
          Date.now() +
          Math.min(
            CTC_BACKOFF_MAX_MS,
            CTC_BACKOFF_BASE_MS *
              Math.pow(2, restauracion.ctcInferenciaFallos - 1),
          );
      }
    }

    function purgarCuentasRestauracion(ahora) {
      for (const [texto, cuenta] of restauracion.cuentas) {
        if (ahora - cuenta.ultimo > VIGENCIA_RESTAURACION_MS) {
          restauracion.cuentas.delete(texto);
        }
      }
    }

    function ordenarCuentasRestauracion() {
      return Array.from(restauracion.cuentas.values()).sort(
        (a, b) => b.frames - a.frames || b.veces - a.veces || a.costo - b.costo,
      );
    }

    function podarCuentasRestauracion(candidatos) {
      const excedente = restauracion.cuentas.size - MAX_CUENTAS_RESTAURACION;
      if (excedente <= 0) return;
      const ordenPoda = Array.from(restauracion.cuentas.values()).sort(
        (a, b) => {
          const aActual = candidatos.has(a.texto) ? 1 : 0;
          const bActual = candidatos.has(b.texto) ? 1 : 0;
          return (
            aActual - bActual || a.ultimo - b.ultimo || a.frames - b.frames
          );
        },
      );
      for (let i = 0; i < excedente && i < ordenPoda.length; i += 1) {
        restauracion.cuentas.delete(ordenPoda[i].texto);
      }
    }

    function normalizarPatronRestauracion(api) {
      const base =
        api.patronGuia instanceof RegExp ? api.patronGuia : PATRON_TEXTO_GUIA;
      let candidato = base;
      if (typeof api.normalizarPatron === "function") {
        try {
          candidato =
            api.normalizarPatron(api.patronGuia || PATRON_TEXTO_GUIA) || base;
        } catch (err) {
          console.warn(
            "normalizarPatron de restauración falló; se usa el patrón base:",
            sanearError(err),
          );
          candidato = base;
        }
      }
      if (!(candidato instanceof RegExp)) candidato = base;
      try {
        return new RegExp(
          candidato.source,
          candidato.flags.replace(/[gy]/g, ""),
        );
      } catch (err) {
        return new RegExp(
          PATRON_TEXTO_GUIA.source,
          PATRON_TEXTO_GUIA.flags.replace(/[gy]/g, ""),
        );
      }
    }

    async function intentarRestauracionCTC(generacion) {
      const api =
        typeof window !== "undefined" ? window.RestauracionBarras : null;
      const lector = typeof window !== "undefined" ? window.LectorCTC : null;
      if (!api || !lector || typeof lector.leerPerfilAsync !== "function")
        return null;
      if (
        restauracion.enCurso ||
        restauracion.ctcReservado ||
        !estado.cuadro ||
        !estado.ancho ||
        !estado.alto
      ) {
        return resultadoRestauracionVacio();
      }
      if (!restauracionExperimentalActiva())
        return descartarEstadoRestauracion(true);
      if (Date.now() - restauracion.ultimoIntento < INTERVALO_RESTAURACION_MS) {
        return resultadoRestauracionVacio();
      }
      restauracion.ctcReservado = true;
      try {
        return await intentarRestauracionCTCCuerpo(generacion, api, lector);
      } finally {
        restauracion.ctcReservado = false;
      }
    }

    async function intentarRestauracionCTCCuerpo(generacion, api, lector) {
      const ahoraPurga = Date.now();
      purgarCuentasRestauracion(ahoraPurga);
      const inicioIntento = Date.now();
      let modelos;
      let promesaUsada = null;
      try {
        if (!restauracion.ctcListo) {
          if (!restauracion.ctcCargando) {
            restauracion.ctcCargando = lector.cargar();
          }
          promesaUsada = restauracion.ctcCargando;
          let temporizador = null;
          promesaUsada.catch(() => {});
          modelos = await Promise.race([
            promesaUsada,
            new Promise((_, rechazar) => {
              temporizador = setTimeout(() => {
                const err = new Error("Tiempo agotado al cargar el lector CTC");
                err.timeoutCarga = true;
                rechazar(err);
              }, CTC_CARGA_TIMEOUT_MS);
            }),
          ]).finally(() => clearTimeout(temporizador));
        } else {
          modelos = { cargado: true };
        }
      } catch (err) {
        if (estado.generacion !== generacion || (err && err.cancelada)) {
          limpiarCargaCTC(promesaUsada);
          return resultadoRestauracionVacio();
        }
        limpiarCargaCTC(promesaUsada);
        if (!restauracionExperimentalActiva())
          return descartarEstadoRestauracion(true);
        registrarFalloCTC("carga", promesaUsada);
        restauracion.ultimoIntento = Date.now() - INTERVALO_RESTAURACION_MS - 1;
        const motivo =
          err && err.timeoutCarga ? "tiempo agotado" : sanearError(err);
        console.warn(
          "No se pudo cargar el lector CTC; se usa la cadena histórica:",
          motivo,
        );
        return null;
      }
      if (!modelos) {
        limpiarCargaCTC(promesaUsada);
        if (estado.generacion !== generacion)
          return resultadoRestauracionVacio();
        if (!restauracionExperimentalActiva())
          return descartarEstadoRestauracion(true);
        registrarFalloCTC("carga", promesaUsada);
        restauracion.ultimoIntento = Date.now() - INTERVALO_RESTAURACION_MS - 1;
        return null;
      }
      if (promesaUsada && restauracion.ctcCargando !== promesaUsada) {
        limpiarCargaCTC(promesaUsada);
      }
      if (estado.generacion !== generacion) return resultadoRestauracionVacio();
      if (!restauracionExperimentalActiva())
        return descartarEstadoRestauracion(true);
      if (!restauracion.ctcListo) {
        limpiarCargaCTC(promesaUsada);
        restauracion.ctcListo = true;
        restauracion.ctcFallos = 0;
        restauracion.ctcFallidoHasta = 0;
        const lista =
          modelos && typeof modelos === "object"
            ? [modelos.b, modelos.d].filter(Boolean)
            : [];
        if (lista.length) {
          const info =
            typeof lector.informacion === "function"
              ? lector.informacion()
              : {};
          emitirEventoIA(TIPOS_EVENTO_IA.modelosCargados, {
            modelos: lista.map((m) => ({
              arch: m.meta.arch,
              c: m.meta.c,
              total: m.meta.total,
            })),
            backend: info.backend || "js",
            gpu: Boolean(info.gpu),
            workers: info.workers || 0,
            umbrales: {},
          });
        }
      }
      if (
        restauracion.enCurso ||
        !estado.cuadro ||
        !estado.ancho ||
        !estado.alto
      ) {
        restauracion.ultimoIntento = Date.now();
        return resultadoRestauracionVacio();
      }
      let reducido;
      let bandas;
      try {
        const cuadroFuente = estado.cuadroAnalisis || estado.cuadro;
        reducido = api.reducirCuadroGris(
          cuadroFuente,
          estado.ancho,
          estado.alto,
          ANCHO_REDUCCION_RESTAURACION,
        );
        if (!reducido || !reducido.datos) {
          restauracion.ultimoIntento = Date.now();
          return resultadoRestauracionVacio();
        }
        bandas = api.puntajeFilas(
          reducido.datos,
          reducido.ancho,
          reducido.alto,
        );
      } catch (err) {
        console.error(
          "lector CTC: no se pudo preparar el cuadro:",
          sanearError(err),
        );
        restauracion.ultimoIntento = Date.now();
        return resultadoRestauracionVacio();
      }
      if (!bandas || !bandas.length) {
        restauracion.ultimoIntento = Date.now();
        return resultadoRestauracionVacio();
      }
      restauracion.enCurso = true;
      let perfilesResumen = 0;
      let candidatosResumen = [];
      let resumenTexto = null;
      let resumenCalidad = 0;
      let errorIntento = null;
      let devolverFallback = false;
      let omitirEvento = false;
      try {
        const maxLote = Math.min(bandas.length, MAX_BANDAS_CTC);
        const inicioBanda = restauracion.indiceBanda % bandas.length;
        const lote = [];
        for (let k = 0; k < maxLote; k += 1) {
          lote.push(bandas[(inicioBanda + k) % bandas.length]);
        }
        restauracion.indiceBanda =
          (restauracion.indiceBanda + maxLote) % bandas.length;
        const patronGuia = normalizarPatronRestauracion(api);
        const validador = (texto) => patronGuia.test(texto);
        const candidatos = new Map();
        let bandasFallidas = 0;
        // Las bandas se leen en serie porque `LectorCTC` serializa las
        // lecturas sobre sus buffers compartidos; paralelizarlas no reduce la
        // latencia y complica el manejo por banda.
        for (const yc of lote) {
          let lectura = null;
          try {
            const perfil = api.perfilDeBanda(
              reducido.datos,
              reducido.ancho,
              reducido.alto,
              yc,
              {
                detX0: 0,
                detX1: Math.min(
                  reducido.ancho,
                  Math.round(reducido.ancho * FACTOR_RECORTE_RESTAURACION),
                ),
              },
            );
            perfilesResumen += 1;
            lectura = await lector.leerPerfilAsync(perfil, { validador });
          } catch (err) {
            if (estado.generacion !== generacion)
              return resultadoRestauracionVacio();
            if (!restauracionExperimentalActiva()) {
              omitirEvento = true;
              return descartarEstadoRestauracion(true);
            }
            if (err && err.abstencion) continue;
            bandasFallidas += 1;
            console.warn("Lectura CTC de una banda falló:", sanearError(err));
            continue;
          }
          if (estado.generacion !== generacion)
            return resultadoRestauracionVacio();
          if (
            !lectura ||
            typeof lectura.texto !== "string" ||
            !validador(lectura.texto)
          )
            continue;
          const calidad = lectura.acuerdo
            ? CALIDAD_CTC_ACUERDO
            : CALIDAD_CTC_UMBRAL;
          const previo = candidatos.get(lectura.texto) || {
            texto: lectura.texto,
            veces: 0,
            costo: Infinity,
            calidad: 0,
          };
          const costo = Number.isFinite(lectura.puntaje)
            ? -lectura.puntaje
            : Infinity;
          previo.veces += VOTOS_RESTAURACION_BLANDA;
          previo.costo = Math.min(previo.costo, costo);
          previo.calidad = Math.max(previo.calidad, calidad);
          candidatos.set(lectura.texto, previo);
        }
        if (lote.length > 0 && bandasFallidas === lote.length) {
          devolverFallback = true;
          errorIntento = "fallo total de bandas CTC";
          restauracion.ctcInferenciaParciales = 0;
          registrarFalloCTC("inferencia");
          return null;
        }
        if (bandasFallidas === 0) {
          restauracion.ctcInferenciaFallos = 0;
          restauracion.ctcInferenciaFallidoHasta = 0;
          restauracion.ctcInferenciaParciales = 0;
        } else {
          restauracion.ctcInferenciaParciales += 1;
          if (
            restauracion.ctcInferenciaParciales >= CTC_PARCIALES_PARA_BACKOFF
          ) {
            restauracion.ctcInferenciaParciales = 0;
            registrarFalloCTC("inferencia");
          }
        }
        const ahora = Date.now();
        if (candidatos.size) {
          for (const c of candidatos.values()) {
            const cuenta = restauracion.cuentas.get(c.texto) || {
              texto: c.texto,
              frames: 0,
              veces: 0,
              costo: Infinity,
              ultimaCalidad: 0,
              inicio: ahora,
              ultimo: ahora,
            };
            if (cuenta.frames === 0) cuenta.inicio = ahora;
            cuenta.ultimo = ahora;
            cuenta.frames += 1;
            cuenta.veces += c.veces;
            if (Number.isFinite(c.costo))
              cuenta.costo = Math.min(cuenta.costo, c.costo);
            cuenta.ultimaCalidad = c.calidad;
            restauracion.cuentas.set(c.texto, cuenta);
          }
          restauracion.observaciones.push({
            tiempo: ahora,
            candidatos: Array.from(candidatos.values()),
          });
          while (
            restauracion.observaciones.length > MAX_OBSERVACIONES_RESTAURACION
          )
            restauracion.observaciones.shift();
          podarCuentasRestauracion(candidatos);
          candidatosResumen = ordenarCuentasRestauracion()
            .slice(0, 3)
            .map((c) => ({
              texto: resumirTextoLog(c.texto),
              veces: c.veces,
              calidad: c.ultimaCalidad,
            }));
        }
        // No se usa consensoCaracteres: la política calibrada (acuerdo o
        // umbral) ya descarta lecturas aproximadas y ese consenso ampliaría
        // los FP fuera de la calibración de validación.
        const ahoraFinal = Date.now();
        purgarCuentasRestauracion(ahoraFinal);
        const orden = ordenarCuentasRestauracion();
        const mejor = orden[0];
        if (
          mejor &&
          mejor.frames >= FRAMES_CONSENSO_RESTAURACION &&
          ahoraFinal - mejor.inicio >= ESTABILIDAD_CANDIDATO_MS
        ) {
          resumenTexto = mejor.texto;
          resumenCalidad = Number.isFinite(mejor.ultimaCalidad)
            ? mejor.ultimaCalidad
            : 0;
          return resultadoRestauracion({
            texto: mejor.texto,
            calidad: resumenCalidad,
          });
        }
        return resultadoRestauracionVacio();
      } catch (err) {
        errorIntento = resumirErrorLog(err);
        registrarFalloCTC("inferencia");
        console.error("lector CTC de códigos:", sanearError(err));
        return resultadoRestauracionVacio();
      } finally {
        limpiarCargaCTC(promesaUsada);
        if (estado.generacion === generacion) {
          restauracion.enCurso = false;
          restauracion.ultimoIntento = devolverFallback
            ? Date.now() - INTERVALO_RESTAURACION_MS - 1
            : Date.now();
        }
        if (estado.generacion === generacion && !omitirEvento) {
          restauracion.ctcEventoEmitido = true;
          const info =
            typeof lector.informacion === "function"
              ? lector.informacion()
              : {};
          emitirEventoIA(TIPOS_EVENTO_IA.restauracion, {
            ok: Boolean(resumenTexto) && !errorIntento,
            ms: Date.now() - inicioIntento,
            perfiles: perfilesResumen,
            candidatos: candidatosResumen,
            sueltos: 0,
            texto: resumirTextoLog(resumenTexto),
            calidad: resumenCalidad,
            error: errorIntento ? resumirTextoLog(errorIntento) : null,
            backend: info.backend || "js",
          });
        }
      }
    }

    async function intentarRestauracion(generacion) {
      const api =
        typeof window !== "undefined" ? window.RestauracionBarras : null;
      if (!api || typeof api.procesarCuadro !== "function")
        return resultadoRestauracionVacio();
      if (
        restauracion.enCurso ||
        restauracion.ctcReservado ||
        !estado.cuadro ||
        !estado.ancho ||
        !estado.alto
      ) {
        return resultadoRestauracionVacio();
      }
      if (!restauracionExperimentalActiva())
        return descartarEstadoRestauracion(true);
      const ahora = Date.now();
      const ctcDisponible =
        typeof window !== "undefined" &&
        window.LectorCTC &&
        typeof window.LectorCTC.leerPerfilAsync === "function" &&
        ahora >= restauracion.ctcFallidoHasta &&
        ahora >= restauracion.ctcInferenciaFallidoHasta;
      let silenciarEventoLegacy = false;
      restauracion.ctcEventoEmitido = false;
      if (ctcDisponible) {
        const lectura = await intentarRestauracionCTC(generacion);
        if (lectura !== null) return lectura;
        silenciarEventoLegacy = restauracion.ctcEventoEmitido;
        restauracion.ctcEventoEmitido = false;
      }
      const ultimoAntes = restauracion.ultimoIntento;
      const resultado = await intentarRestauracionLegacy(generacion, {
        silenciarEvento: silenciarEventoLegacy,
      });
      if (restauracion.ultimoIntento === ultimoAntes) {
        restauracion.ultimoIntento = Date.now();
      }
      return resultado;
    }

    async function intentarRestauracionLegacy(generacion, opciones = {}) {
      const api =
        typeof window !== "undefined" ? window.RestauracionBarras : null;
      if (!api || typeof api.procesarCuadro !== "function")
        return resultadoRestauracionVacio();
      if (
        restauracion.enCurso ||
        restauracion.ctcReservado ||
        !estado.cuadro ||
        !estado.ancho ||
        !estado.alto
      )
        return resultadoRestauracionVacio();
      if (!restauracionExperimentalActiva())
        return descartarEstadoRestauracion(true);
      if (Date.now() - restauracion.ultimoIntento < INTERVALO_RESTAURACION_MS)
        return resultadoRestauracionVacio();
      if (!restauracion.modelo) {
        const modelo = await cargarModeloRestauracion();
        if (estado.generacion !== generacion)
          return resultadoRestauracionVacio();
        if (!modelo) {
          restauracion.ultimoIntento = Date.now();
          return restauracionExperimentalActiva()
            ? descartarEstadoRestauracion()
            : descartarEstadoRestauracion(true);
        }
        if (!restauracionExperimentalActiva())
          return descartarEstadoRestauracion(true);
      }
      const ahora = Date.now();
      purgarCuentasRestauracion(ahora);
      restauracion.enCurso = true;
      const inicioIntento = Date.now();
      let perfilesResumen = 0;
      let candidatosResumen = [];
      let sueltosResumen = 0;
      let resumenTexto = null;
      let resumenCalidad = 0;
      let errorIntento = null;
      let actualizarResumen = null;
      try {
        if (!restauracion.restaurador) {
          if (
            Array.isArray(restauracion.modelo) &&
            typeof api.crearRestauradorMultiple === "function"
          ) {
            restauracion.restaurador = api.crearRestauradorMultiple(
              restauracion.modelo,
            );
          } else {
            const unico = Array.isArray(restauracion.modelo)
              ? restauracion.modelo[0]
              : restauracion.modelo;
            restauracion.restaurador = api.crearRestaurador(unico);
          }
        }
        const cuadroFuente = estado.cuadroAnalisis || estado.cuadro;
        const reducido = api.reducirCuadroGris(
          cuadroFuente,
          estado.ancho,
          estado.alto,
          ANCHO_REDUCCION_RESTAURACION,
        );
        const candidatos = new Map();
        const sueltos = [];
        const perfiles = [];
        actualizarResumen = () => {
          perfilesResumen = perfiles.length;
          candidatosResumen = Array.from(candidatos.values())
            .sort((a, b) => {
              const calidadA = Number.isFinite(a.calidad) ? a.calidad : 0;
              const calidadB = Number.isFinite(b.calidad) ? b.calidad : 0;
              const vecesA = Number.isFinite(a.veces) ? a.veces : 0;
              const vecesB = Number.isFinite(b.veces) ? b.veces : 0;
              const costoA = Number.isFinite(a.costo) ? a.costo : Infinity;
              const costoB = Number.isFinite(b.costo) ? b.costo : Infinity;
              return calidadB - calidadA || vecesB - vecesA || costoA - costoB;
            })
            .slice(0, 3)
            .map((c) => ({
              texto: resumirTextoLog(c.texto),
              veces: c.veces,
              resid: Number.isFinite(c.resid) ? c.resid : null,
              calidad: c.calidad,
            }));
          sueltosResumen = sueltos.length;
        };
        const util =
          typeof window !== "undefined" && window.EscaneoBarras
            ? window.EscaneoBarras.utilidades
            : null;
        const patronGuia = normalizarPatronRestauracion(api);
        const validador = (texto) => patronGuia.test(texto);
        const umbrales = umbralesResiduo();
        const cuadrosBandas = [reducido.datos];
        if (typeof api.mejorarCuadroGris === "function") {
          cuadrosBandas.push(
            api.mejorarCuadroGris(
              reducido.datos,
              reducido.ancho,
              reducido.alto,
            ),
          );
        }
        for (const cuadroBandas of cuadrosBandas) {
          const bandas = api.puntajeFilas(
            cuadroBandas,
            reducido.ancho,
            reducido.alto,
          );
          if (!bandas.length) continue;
          const maxLote = Math.min(bandas.length, BANDAS_POR_RESTAURACION);
          const inicioBanda = maxLote
            ? restauracion.indiceBanda % bandas.length
            : 0;
          const lote = [];
          for (let k = 0; k < maxLote; k += 1)
            lote.push(bandas[(inicioBanda + k) % bandas.length]);
          restauracion.indiceBanda =
            (restauracion.indiceBanda + 2) % bandas.length;
          const inicioPerfiles = perfiles.length;
          for (const yc of lote) {
            const perfil = api.perfilDeBanda(
              reducido.datos,
              reducido.ancho,
              reducido.alto,
              yc,
              {
                detX0: 0,
                detX1: Math.min(
                  reducido.ancho,
                  Math.round(reducido.ancho * FACTOR_RECORTE_RESTAURACION),
                ),
              },
            );
            perfiles.push({ yc, perfil });
          }
          const modeloPrincipal =
            restauracion.modeloPrincipal ||
            (Array.isArray(restauracion.modelo)
              ? restauracion.modelo[1] || restauracion.modelo[0]
              : restauracion.modelo);
          const puedeRestaurar =
            Boolean(modeloPrincipal) &&
            (typeof api.restaurarPerfil === "function" ||
              typeof api.restaurarPerfilesAsync === "function");
          const lotePerfiles = puedeRestaurar
            ? perfiles.slice(inicioPerfiles)
            : [];
          if (lotePerfiles.length) {
            let restaurados = null;
            try {
              restaurados =
                typeof api.restaurarPerfilesAsync === "function"
                  ? await api.restaurarPerfilesAsync(
                      modeloPrincipal,
                      lotePerfiles.map((item) => item.perfil),
                    )
                  : lotePerfiles.map((item) =>
                      api.restaurarPerfil(modeloPrincipal, item.perfil),
                    );
            } catch (err) {
              if (estado.generacion !== generacion)
                return resultadoRestauracionVacio();
              console.warn(
                "La restauración async falló; se omite este lote:",
                err,
              );
              continue;
            }
            if (estado.generacion !== generacion)
              return resultadoRestauracionVacio();
            if (restaurados === null) {
              console.debug(
                "La restauración no devolvió lote (cancelación); se omite este cuadro",
              );
              continue;
            }
            if (
              !Array.isArray(restaurados) ||
              restaurados.length !== lotePerfiles.length
            ) {
              console.warn(
                "La restauración devolvió un lote incompleto; se omite este lote",
              );
              continue;
            }
            let decodificados;
            try {
              decodificados = await Promise.all(
                restaurados.map((restaurado) => {
                  if (typeof api.decodificarBlandoAsync === "function") {
                    return api.decodificarBlandoAsync(restaurado, {
                      umbral: umbrales.aceptable,
                      patron: patronGuia.source,
                      patronFlags: patronGuia.flags,
                      longitudAutomatica: true,
                    });
                  }
                  if (typeof api.decodificarPerfilCompleto === "function") {
                    return Promise.resolve(
                      api.decodificarPerfilCompleto(restaurado, {
                        umbral: umbrales.aceptable,
                        api: util,
                        validador,
                        patron: patronGuia.source,
                        patronFlags: patronGuia.flags,
                        longitudAutomatica: true,
                      }),
                    );
                  }
                  return Promise.resolve(null);
                }),
              );
            } catch (err) {
              if (estado.generacion !== generacion || (err && err.liberada)) {
                return resultadoRestauracionVacio();
              }
              console.warn(
                "La decodificación de la restauración falló; se omite este lote:",
                err,
              );
              continue;
            }
            if (estado.generacion !== generacion)
              return resultadoRestauracionVacio();
            if (
              decodificados.length &&
              decodificados.every((item) => item === null)
            ) {
              console.debug("La restauración no produjo lecturas en este lote");
            }
            for (const blando of decodificados) {
              if (
                !blando ||
                typeof blando !== "object" ||
                typeof blando.texto !== "string" ||
                !validador(blando.texto) ||
                !Number.isFinite(blando.resid)
              )
                continue;
              if (blando.resid <= umbrales.fuerte) {
                const calidad = calidadResiduo(blando.resid);
                const previo = candidatos.get(blando.texto) || {
                  texto: blando.texto,
                  veces: 0,
                  costo: Infinity,
                  resid: Infinity,
                  calidad: 0,
                };
                previo.veces += VOTOS_RESTAURACION_BLANDA;
                if (Number.isFinite(blando.costo)) {
                  previo.costo = Math.min(previo.costo, blando.costo);
                }
                previo.resid = Math.min(previo.resid, blando.resid);
                previo.calidad = Math.max(previo.calidad, calidad);
                candidatos.set(blando.texto, previo);
              } else if (blando.resid <= umbrales.aceptable) {
                sueltos.push({
                  texto: blando.texto,
                  veces: VOTOS_RESTAURACION_BLANDA,
                  costo: blando.costo,
                  resid: blando.resid,
                  calidad: calidadResiduo(blando.resid),
                });
              }
            }
          }
          if (candidatos.size || sueltos.length) break;
        }
        if (!perfiles.length) return resultadoRestauracionVacio();
        if (
          !candidatos.size &&
          !sueltos.length &&
          perfiles.length &&
          restauracion.restaurador
        ) {
          const elegido = perfiles[restauracion.indiceLegacy % perfiles.length];
          restauracion.indiceLegacy += 1;
          let salida;
          if (
            typeof api.restaurarCadenaAsync === "function" &&
            restauracion.modelo
          ) {
            try {
              salida = await api.restaurarCadenaAsync(
                restauracion.modelo,
                elegido.perfil,
                {
                  patron: patronGuia.source,
                  patronFlags: patronGuia.flags,
                },
              );
            } catch (err) {
              if (estado.generacion !== generacion)
                return resultadoRestauracionVacio();
              console.warn(
                "restauración en cadena async falló; se usa el restaurador síncrono:",
                err,
              );
              salida = restauracion.restaurador.cargarPerfil(elegido.perfil);
            }
            if (estado.generacion !== generacion)
              return resultadoRestauracionVacio();
            if (salida === null) return resultadoRestauracionVacio();
          } else {
            salida = restauracion.restaurador.cargarPerfil(elegido.perfil);
          }
          for (const c of (salida && salida.candidatos) || []) {
            if (!c.texto) continue;
            const previo = candidatos.get(c.texto) || {
              texto: c.texto,
              veces: 0,
              costo: Infinity,
              resid: Infinity,
              calidad: 0,
            };
            const calidad = calidadCandidatoRestauracion(c);
            previo.veces += Number.isFinite(c.veces) ? c.veces : 0;
            if (Number.isFinite(c.costo))
              previo.costo = Math.min(previo.costo, c.costo);
            if (Number.isFinite(c.resid))
              previo.resid = Math.min(previo.resid, c.resid);
            previo.calidad = Math.max(previo.calidad, calidad);
            candidatos.set(c.texto, previo);
          }
        }
        if (estado.generacion !== generacion)
          return resultadoRestauracionVacio();
        let mejorActual = null;
        for (const c of candidatos.values()) {
          if (!mejorActual || esMejorCandidatoRestauracion(c, mejorActual))
            mejorActual = c;
        }
        const mejorCalidad = mejorActual ? mejorActual.calidad : 0;
        for (const c of candidatos.values()) {
          const cuenta = restauracion.cuentas.get(c.texto) || {
            texto: c.texto,
            frames: 0,
            veces: 0,
            costo: Infinity,
            ultimaCalidad: 0,
            inicio: ahora,
            ultimo: ahora,
          };
          if (cuenta.frames === 0) cuenta.inicio = ahora;
          cuenta.ultimo = ahora;
          cuenta.frames += 1;
          cuenta.veces += Number.isFinite(c.veces) ? c.veces : 0;
          if (Number.isFinite(c.costo))
            cuenta.costo = Math.min(cuenta.costo, c.costo);
          cuenta.ultimaCalidad = c.calidad;
          restauracion.cuentas.set(c.texto, cuenta);
        }
        podarCuentasRestauracion(candidatos);
        for (const s of sueltos) {
          restauracion.observaciones.push({ tiempo: ahora, candidatos: [s] });
        }
        if (candidatos.size) {
          restauracion.observaciones.push({
            tiempo: ahora,
            candidatos: Array.from(candidatos.values()),
          });
        }
        while (
          restauracion.observaciones.length > MAX_OBSERVACIONES_RESTAURACION
        )
          restauracion.observaciones.shift();
        const orden = ordenarCuentasRestauracion();
        const mejor = orden[0];
        const ahoraFinal = Date.now();
        if (
          mejor &&
          mejor.frames >= FRAMES_CONSENSO_RESTAURACION &&
          ahoraFinal - mejor.inicio >= ESTABILIDAD_CANDIDATO_MS
        ) {
          resumenTexto = mejor.texto;
          resumenCalidad = Number.isFinite(mejor.ultimaCalidad)
            ? mejor.ultimaCalidad
            : mejorCalidad;
          return resultadoRestauracion({
            texto: mejor.texto,
            calidad: resumenCalidad,
          });
        }
        const consenso = consensoCaracteres(ahoraFinal);
        if (consenso) {
          resumenTexto = consenso.texto;
          resumenCalidad = consenso.calidad;
          return resultadoRestauracion({
            texto: consenso.texto,
            calidad: consenso.calidad,
          });
        }
        return resultadoRestauracionVacio();
      } catch (err) {
        errorIntento = err && err.message ? err.message : String(err);
        console.error("restauración de códigos:", err);
        return resultadoRestauracionVacio();
      } finally {
        restauracion.enCurso = false;
        restauracion.ultimoIntento = Date.now();
        try {
          if (actualizarResumen) actualizarResumen();
        } catch (err) {
          console.debug("resumen restauracion IA:", err);
        }
        const abortado = estado.generacion !== generacion;
        if (!abortado && !opciones.silenciarEvento) {
          const info = infoAceleracionSeguro(api);
          emitirEventoIA(TIPOS_EVENTO_IA.restauracion, {
            ok: Boolean(resumenTexto) && !errorIntento,
            ms: Date.now() - inicioIntento,
            perfiles: perfilesResumen,
            candidatos: candidatosResumen,
            sueltos: sueltosResumen,
            texto: resumirTextoLog(resumenTexto),
            calidad: resumenCalidad,
            error: errorIntento,
            backend: (info && info.backend) || "js",
          });
        }
      }
    }

    function soltarCuadro() {
      estado.canvas = null;
      estado.contexto = null;
      estado.recorteCanvas = null;
      estado.recorteContexto = null;
      estado.ancho = 0;
      estado.alto = 0;
      estado.cuadro = null;
      estado.cuadroAnalisis = null;
      estado.cuadroPromedio = null;
      estado.promedioTemporal = null;
      estado.bloquesPrevios = null;
      estado.bloquesActuales = null;
      estado.cuadrosPromedio = 0;
      estado.establePrevio = false;
      estado.ultimoZoom = 0;
      estado.rafagaExtras = null;
      estado.rafagaCuadros = 0;
      estado.rafagaElegida = 0;
      estado.rafagaMetodo = "unico";
      estado.rafagaImagenPintar = null;
      estado.rafagas = 0;
      estado.rafagaActivaPrevia = false;
      estado.linea = null;
      estado.lineaRealce = null;
      estado.lineaEnfocada = null;
      estado.temporal = null;
      estado.ampliada = null;
      estado.prefijos = null;
      estado.anchos = null;
      estado.oscuros = null;
      estado.lineasSeleccionadas = null;
      estado.lineasPuntajes = null;
    }

    function liberar() {
      estado.generacion += 1;
      estado.candidato = null;
      estado.indicePasada = 0;
      if (restauracionExperimentalActiva()) descartarEstadoRestauracion();
      else descartarEstadoRestauracion(true);
      reiniciarFoco();
      soltarCuadro();
    }

    function registrarError(err) {
      estado.ultimoError = err && err.message ? err.message : String(err);
      const ahora = Date.now();
      if (
        estado.ultimaAlertaError !== null &&
        ahora - estado.ultimaAlertaError < 5000
      ) {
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
      if (
        estado.canvas &&
        estado.contexto &&
        estado.ancho === dimensiones.ancho &&
        estado.alto === dimensiones.alto
      ) {
        return true;
      }
      if (!estado.canvas) estado.canvas = document.createElement("canvas");
      estado.canvas.width = dimensiones.ancho;
      estado.canvas.height = dimensiones.alto;
      estado.ancho = dimensiones.ancho;
      estado.alto = dimensiones.alto;
      estado.contexto = estado.canvas.getContext("2d", {
        willReadFrequently: true,
      });
      if (!estado.contexto) {
        soltarCuadro();
        registrarError(new Error("No se pudo crear el contexto 2D del canvas"));
        return false;
      }
      estado.contexto.imageSmoothingEnabled = true;
      estado.contexto.imageSmoothingQuality = "high";
      const largoMayor = Math.max(estado.ancho, estado.alto);
      const largoAmpliado = largoMayor * AMPLIAR_CAIDA;
      estado.cuadro = new Uint8Array(estado.ancho * estado.alto);
      estado.cuadroPromedio = new Uint8Array(estado.ancho * estado.alto);
      estado.promedioTemporal = new Float32Array(estado.ancho * estado.alto);
      estado.rafagaExtras = [];
      for (let i = 1; i < MAX_CUADROS_RAFAGA; i += 1) {
        estado.rafagaExtras.push(new Uint8Array(estado.ancho * estado.alto));
      }
      estado.rafagaCuadros = 0;
      estado.rafagaElegida = 0;
      estado.rafagaMetodo = "unico";
      estado.rafagaImagenPintar = null;
      estado.cuadroAnalisis = estado.cuadro;
      const bloquesX = Math.ceil(estado.ancho / BLOQUE_ESTABILIDAD);
      const bloquesY = Math.ceil(estado.alto / BLOQUE_ESTABILIDAD);
      estado.bloquesPrevios = new Float32Array(bloquesX * bloquesY);
      estado.bloquesActuales = new Float32Array(bloquesX * bloquesY);
      estado.cuadrosPromedio = 0;
      estado.establePrevio = false;
      estado.ultimoZoom = 0;
      reiniciarFoco();
      estado.linea = new Float32Array(largoMayor);
      estado.lineaRealce = new Float32Array(largoMayor);
      estado.lineaEnfocada = new Float32Array(largoMayor);
      estado.temporal = new Float32Array(largoMayor);
      estado.ampliada = new Float32Array(largoAmpliado);
      estado.prefijos = new Float64Array(largoAmpliado + 1);
      estado.anchos = new Float32Array(largoAmpliado);
      estado.oscuros = new Uint8Array(largoAmpliado);
      estado.lineasSeleccionadas = new Int32Array(MAX_FILAS_PASADA);
      estado.lineasPuntajes = new Float64Array(MAX_FILAS_PASADA);
      return true;
    }

    function capturarCuadro(encuadre, destino = estado.cuadro) {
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
      const imagen = estado.contexto.getImageData(
        0,
        0,
        estado.ancho,
        estado.alto,
      );
      const datos = imagen.data;
      const cuadro = destino;
      const total = estado.ancho * estado.alto;
      const apiGris = apiEstabilizacionImagen();
      if (apiGris) {
        const convertidos = apiGris.grisDeRgba(datos, cuadro, total);
        if (convertidos !== total) {
          throw new Error("cuadro RGBA incompleto para escala de grises");
        }
        return;
      }
      // Fallback para pruebas del lector que lo cargan sin el módulo.
      for (let i = 0, j = 0; i < total; i += 1, j += 4) {
        cuadro[i] =
          (datos[j] * 77 + datos[j + 1] * 150 + datos[j + 2] * 29) >> 8;
      }
    }

    function alertarConLimite(campo, fn) {
      const ahora = Date.now();
      if (ahora - (estado[campo] || 0) <= 5000) return;
      estado[campo] = ahora;
      fn();
    }

    // Contrato interno: el canvas del lector contiene el cuadro en grises del
    // análisis cuando el modo ráfaga lo repinta; la previsualización visible es
    // el <video> de la página, no este canvas.
    function pintarCuadroEnCanvas() {
      if (!estado.contexto || !estado.cuadro) return;
      const total = estado.ancho * estado.alto;
      if (estado.cuadro.length !== total) return;
      if (
        !estado.rafagaImagenPintar ||
        estado.rafagaImagenPintar.width !== estado.ancho ||
        estado.rafagaImagenPintar.height !== estado.alto
      ) {
        if (typeof estado.contexto.createImageData !== "function") return;
        estado.rafagaImagenPintar = estado.contexto.createImageData(
          estado.ancho,
          estado.alto,
        );
      }
      const imagen = estado.rafagaImagenPintar;
      if (!imagen || !imagen.data || imagen.data.length < total * 4) return;
      const datos = imagen.data;
      const gris = estado.cuadro;
      for (let i = 0, j = 0; i < total; i += 1, j += 4) {
        const valor = gris[i];
        datos[j] = valor;
        datos[j + 1] = valor;
        datos[j + 2] = valor;
        datos[j + 3] = 255;
      }
      estado.contexto.putImageData(imagen, 0, 0);
    }

    function roiRafaga() {
      return {
        x0: Math.floor(estado.ancho * ROI_MARCO.x),
        y0: Math.floor(estado.alto * ROI_MARCO.y),
        x1: Math.ceil(estado.ancho * (ROI_MARCO.x + ROI_MARCO.ancho)),
        y1: Math.ceil(estado.alto * (ROI_MARCO.y + ROI_MARCO.alto)),
      };
    }

    function necesitaCanvasRafaga() {
      return Boolean(
        estado.decodificarQr ||
        (estado.detector && typeof estado.detector.detect === "function"),
      );
    }

    function registrarRafaga(cuadros, elegida, metodo) {
      estado.rafagaCuadros = cuadros;
      estado.rafagaElegida = elegida;
      estado.rafagaMetodo = metodo;
      estado.rafagas += 1;
    }

    function resultadoRafagaSimple() {
      return {
        cuadro: estado.cuadro,
        indice: 0,
        indiceNitido: 0,
        metodo: "unico",
        puntajes: [],
        desplazamientos: [],
      };
    }

    function resultadoRafagaValido(resultado, total, nVistos) {
      return Boolean(
        resultado &&
        resultado.cuadro &&
        typeof resultado.cuadro.length === "number" &&
        resultado.cuadro.length === total &&
        Number.isInteger(resultado.indice) &&
        resultado.indice >= 0 &&
        resultado.indice < nVistos &&
        typeof resultado.metodo === "string",
      );
    }

    async function capturarRafaga(encuadre, generacion, api) {
      const estabilizador = api || apiEstabilizacionImagen();
      if (!estabilizador) {
        // Rama defensiva: el llamador ya comprobó apiEst y la preferencia; si
        // el módulo desaparece, se captura el cuadro simple sin abortar.
        capturarCuadro(encuadre, estado.cuadro);
        registrarRafaga(1, 0, "unico");
        return resultadoRafagaSimple();
      }
      const extras = estado.rafagaExtras || [];
      const vistos = [estado.cuadro];
      capturarCuadro(encuadre, estado.cuadro);
      for (let i = 0; i < extras.length; i += 1) {
        const hay = await estabilizador.siguienteFotograma(video);
        if (estado.generacion !== generacion) return null;
        if (!hay) break;
        capturarCuadro(encuadre, extras[i]);
        vistos.push(extras[i]);
      }
      let resultado = null;
      try {
        resultado = estabilizador.estabilizarRafaga(
          vistos,
          estado.ancho,
          estado.alto,
          {
            roi: roiRafaga(),
          },
        );
      } catch (err) {
        alertarConLimite("ultimaAlertaRafaga", () =>
          console.error("estabilizar ráfaga de guías:", err),
        );
      }
      const total = estado.ancho * estado.alto;
      if (
        resultado &&
        !resultadoRafagaValido(resultado, total, vistos.length)
      ) {
        alertarConLimite("ultimaAlertaRafaga", () =>
          console.warn("resultado de ráfaga inválido; se usa el cuadro simple"),
        );
        resultado = null;
      }
      if (!resultado) {
        // La ráfaga falló: se usa el primer cuadro capturado y no se aborta la
        // lectura; el canvas se sincroniza con ese cuadro si algún consumidor
        // lo va a leer.
        if (necesitaCanvasRafaga()) pintarCuadroEnCanvas();
        registrarRafaga(1, 0, "unico");
        return resultadoRafagaSimple();
      }
      if (
        resultado.cuadro !== estado.cuadro &&
        resultado.cuadro.length === estado.cuadro.length
      ) {
        estado.cuadro.set(resultado.cuadro);
      }
      const ultimo = vistos.length - 1;
      const indice = resultado.indice;
      const metodo = resultado.metodo;
      // `estado.cuadro` ya contiene el elegido o la fusión; el canvas solo se
      // repinta si algún detector/QR lo va a leer y difiere del cuadro analizado.
      if (
        necesitaCanvasRafaga() &&
        (metodo === "fusion" || indice !== ultimo)
      ) {
        pintarCuadroEnCanvas();
      }
      registrarRafaga(vistos.length, indice, metodo);
      return resultado;
    }

    function bloquesDeCuadro(origen, destino) {
      const ancho = estado.ancho;
      const alto = estado.alto;
      let k = 0;
      for (let by = 0; by < alto; by += BLOQUE_ESTABILIDAD) {
        const yFin = Math.min(alto, by + BLOQUE_ESTABILIDAD);
        for (let bx = 0; bx < ancho; bx += BLOQUE_ESTABILIDAD) {
          const xFin = Math.min(ancho, bx + BLOQUE_ESTABILIDAD);
          let suma = 0;
          let n = 0;
          for (let y = by; y < yFin; y += 2) {
            const base = y * ancho;
            for (let x = bx; x < xFin; x += 2) {
              suma += origen[base + x];
              n += 1;
            }
          }
          if (k >= destino.length) return k;
          destino[k] = n ? suma / n : 0;
          k += 1;
        }
      }
      return k;
    }

    // Promedia cuadros consecutivos solo si la escena está quieta (el guardia
    // sostiene la etiqueta frente a la cámara). Baja el ruido del sensor sin
    // arrastrar movimiento; si algo se mueve, vuelve al cuadro crudo.
    function actualizarPromedio(zoom) {
      const total = estado.ancho * estado.alto;
      const cuadro = estado.cuadro;
      const bloques = estado.bloquesActuales;
      const previos = estado.bloquesPrevios;
      const n = bloquesDeCuadro(cuadro, bloques);
      let estable = false;
      if (estado.ultimoZoom === zoom && estado.cuadrosPromedio > 0) {
        let diferencia = 0;
        for (let i = 0; i < n; i += 1)
          diferencia += Math.abs(bloques[i] - previos[i]);
        estable = n > 0 && diferencia / n <= DIFERENCIA_ESTABLE;
      }
      if (estado.ultimoZoom !== zoom) {
        estado.cuadrosPromedio = 0;
        estado.establePrevio = false;
        reiniciarFoco();
      }
      const copia = previos;
      estado.bloquesPrevios = bloques;
      estado.bloquesActuales = copia;
      estado.ultimoZoom = zoom;
      if (!estable || !estado.establePrevio) {
        // El primer cuadro estable de una racha reinicia la base: así una
        // transición lenta no mezcla posiciones viejas con la nueva.
        estado.promedioTemporal.set(cuadro);
        estado.cuadrosPromedio = 1;
        estado.establePrevio = estable;
        estado.cuadroAnalisis = cuadro;
        return;
      }
      estado.establePrevio = true;
      estado.cuadrosPromedio = Math.min(
        estado.cuadrosPromedio + 1,
        MAX_CUADROS_PROMEDIO,
      );
      const alfa = 1 / estado.cuadrosPromedio;
      const promedio = estado.promedioTemporal;
      const salida = estado.cuadroPromedio;
      for (let i = 0; i < total; i += 1) {
        const actualizado = promedio[i] + (cuadro[i] - promedio[i]) * alfa;
        promedio[i] = actualizado;
        salida[i] = Math.round(actualizado);
      }
      estado.cuadroAnalisis = estado.cuadrosPromedio >= 2 ? salida : cuadro;
    }

    function puntajeDeLinea(cuadro, inicio, largo, paso) {
      if (largo < 3) return 0;
      let suma =
        cuadro[inicio] + cuadro[inicio + paso] + cuadro[inicio + 2 * paso];
      let anterior = suma / 3;
      let puntos = 0;
      for (let i = 1; i < largo - 2; i += 1) {
        suma +=
          cuadro[inicio + (i + 2) * paso] - cuadro[inicio + (i - 1) * paso];
        const actual = suma / 3;
        const diferencia = actual - anterior;
        const absoluta = diferencia < 0 ? -diferencia : diferencia;
        if (absoluta > UMBRAL_GRADIENTE_FILA) {
          puntos +=
            absoluta > TOPE_GRADIENTE_FILA ? TOPE_GRADIENTE_FILA : absoluta;
        }
        anterior = actual;
      }
      return puntos;
    }

    function seleccionarLineas(roi, horizontal) {
      const cuadro = estado.cuadroAnalisis;
      const ancho = estado.ancho;
      const alto = estado.alto;
      const seleccionadas = estado.lineasSeleccionadas;
      const puntajes = estado.lineasPuntajes;
      puntajes.fill(-1);
      let cuenta = 0;
      let desde;
      let hasta;
      let largo;
      let paso;
      let base;
      if (horizontal) {
        desde = Math.max(0, Math.floor(alto * roi.y));
        hasta = Math.min(alto, Math.ceil(alto * (roi.y + roi.alto)));
        largo = ancho;
        paso = 1;
        base = 0;
      } else {
        desde = Math.max(0, Math.floor(ancho * roi.x));
        hasta = Math.min(ancho, Math.ceil(ancho * (roi.x + roi.ancho)));
        largo = alto;
        paso = ancho;
        base = 0;
      }
      for (let indice = desde; indice < hasta; indice += 1) {
        const inicio = horizontal ? indice * ancho : indice;
        const puntos = puntajeDeLinea(cuadro, inicio + base, largo, paso);
        if (puntos <= 0) continue;
        if (
          cuenta < MAX_FILAS_PASADA ||
          puntos > puntajes[MAX_FILAS_PASADA - 1]
        ) {
          let posicion =
            cuenta < MAX_FILAS_PASADA ? cuenta : MAX_FILAS_PASADA - 1;
          while (posicion > 0 && puntos > puntajes[posicion - 1]) {
            puntajes[posicion] = puntajes[posicion - 1];
            seleccionadas[posicion] = seleccionadas[posicion - 1];
            posicion -= 1;
          }
          puntajes[posicion] = puntos;
          seleccionadas[posicion] = indice;
          if (cuenta < MAX_FILAS_PASADA) cuenta += 1;
        }
      }
      return cuenta;
    }

    function extraerLinea(horizontal, indice, direccion) {
      const cuadro = estado.cuadroAnalisis;
      const ancho = estado.ancho;
      const alto = estado.alto;
      const destino = estado.linea;
      if (horizontal) {
        const base = indice * ancho;
        if (direccion > 0) {
          for (let x = 0; x < ancho; x += 1) destino[x] = cuadro[base + x];
        } else {
          for (let x = 0; x < ancho; x += 1)
            destino[x] = cuadro[base + ancho - 1 - x];
        }
        return ancho;
      }
      if (direccion > 0) {
        for (let y = 0; y < alto; y += 1)
          destino[y] = cuadro[y * ancho + indice];
      } else {
        for (let y = 0; y < alto; y += 1)
          destino[y] = cuadro[(alto - 1 - y) * ancho + indice];
      }
      return alto;
    }

    function enfocarLinea(origen, largo, radio, monto, salida) {
      const temporal = estado.temporal;
      const k = 2 * radio + 1;
      let suma = 0;
      for (let i = -radio; i <= radio; i += 1) {
        suma += origen[Math.max(0, Math.min(largo - 1, i))];
      }
      for (let x = 0; x < largo; x += 1) {
        temporal[x] = suma / k;
        const quita = origen[Math.max(0, Math.min(largo - 1, x - radio))];
        const mete = origen[Math.max(0, Math.min(largo - 1, x + radio + 1))];
        suma += mete - quita;
      }
      for (let x = 0; x < largo; x += 1) {
        const valor = origen[x] + monto * (origen[x] - temporal[x]);
        salida[x] = valor < 0 ? 0 : valor > 255 ? 255 : valor;
      }
    }

    function prepararLinea(largoNativo, enfocar) {
      let base = estado.linea;
      if (estado.realceFilas && estado.ultimoZoom > 1) {
        realzarFila(base, largoNativo, estado.lineaRealce, MEJORA_ZOOM_FUERZA);
        base = estado.lineaRealce;
      }
      if (!enfocar) return { datos: base, largo: largoNativo };
      enfocarLinea(
        base,
        largoNativo,
        enfocar.radio,
        enfocar.monto,
        estado.lineaEnfocada,
      );
      return { datos: estado.lineaEnfocada, largo: largoNativo };
    }

    function binarizarYBuscar(datos, largoDatos, radio, factor) {
      const total = binarizarEnRunsSubpixel(
        datos,
        largoDatos,
        estado.prefijos,
        radio,
        factor,
        estado.anchos,
        estado.oscuros,
      );
      return buscarCode128EnFila(
        estado.anchos,
        estado.oscuros,
        total,
        estado.validarTexto,
      );
    }

    function prepararLineaConPrefijos(largoNativo, enfocar, ampliar) {
      const preparada = prepararLinea(largoNativo, enfocar);
      if (ampliar <= 1) {
        prefijosDe(preparada.datos, largoNativo, estado.prefijos);
        return { datos: preparada.datos, largoDatos: largoNativo };
      }
      ampliarFila(preparada.datos, largoNativo, estado.ampliada, ampliar);
      const largoDatos = largoNativo * ampliar;
      prefijosDe(estado.ampliada, largoDatos, estado.prefijos);
      return { datos: estado.ampliada, largoDatos };
    }

    function decodificarLineaConfig(
      largoNativo,
      enfocar,
      ampliar,
      radio,
      factor,
    ) {
      const { datos, largoDatos } = prepararLineaConPrefijos(
        largoNativo,
        enfocar,
        ampliar,
      );
      return binarizarYBuscar(datos, largoDatos, radio, factor);
    }

    function registrarVoto(mapa, resultado, fila, pasada, radio, factor) {
      const calidad = calidadCode128(resultado.costo, resultado.simbolos);
      let registro = mapa.get(resultado.texto);
      const nuevo = !registro;
      if (nuevo) {
        registro = {
          texto: resultado.texto,
          votos: 0,
          filas: new Set(),
          costo: resultado.costo,
          calidad,
          fila,
          horizontal: pasada.horizontal,
          direccion: pasada.direccion,
          ampliar: pasada.ampliar,
          enfoque: pasada.enfoque,
          radio,
          factor,
        };
        mapa.set(resultado.texto, registro);
      }
      if (!registro.filas.has(fila)) {
        registro.filas.add(fila);
        registro.votos = registro.filas.size;
      }
      if (!nuevo) {
        const mejorCalidad = calidad > registro.calidad;
        const mismaCalidadMenorCosto =
          calidad === registro.calidad && resultado.costo < registro.costo;
        if (mejorCalidad || mismaCalidadMenorCosto) {
          registro.costo = resultado.costo;
          registro.calidad = calidad;
          registro.fila = fila;
          registro.horizontal = pasada.horizontal;
          registro.direccion = pasada.direccion;
          registro.ampliar = pasada.ampliar;
          registro.enfoque = pasada.enfoque;
          registro.radio = radio;
          registro.factor = factor;
        }
      }
    }

    function escanearFila(largoNativo, pasada, mapa, fila, presupuesto) {
      const { datos, largoDatos } = prepararLineaConPrefijos(
        largoNativo,
        pasada.enfoque,
        pasada.ampliar,
      );
      // `baseNativo` está en píxeles de la línea sin ampliar. La binarización
      // trabaja sobre `datos` (ya ampliado), así que el radio equivalente se
      // multiplica por la ampliación para conservar la misma ventana física.
      // Se evita que el radio llegue a la mitad del largo, donde la media
      // local se satura en los bordes y las transiciones reales se pierden.
      const baseNativo = Math.max(RADIO_MINIMO, Math.round(largoNativo / 200));
      const maximoRadio = Math.max(RADIO_MINIMO, Math.floor(largoDatos / 3));
      const radios = [];
      for (const multiplicador of MULTIPLICADORES_RADIO) {
        const radio = Math.max(
          RADIO_MINIMO,
          Math.min(
            maximoRadio,
            Math.round(baseNativo * multiplicador * pasada.ampliar),
          ),
        );
        if (!radios.includes(radio)) radios.push(radio);
      }
      for (const radio of radios) {
        for (const factor of FACTORES_BINARIZACION) {
          if (presupuesto.restantes <= 0) return;
          presupuesto.restantes -= 1;
          const resultado = binarizarYBuscar(datos, largoDatos, radio, factor);
          if (resultado) {
            // Se corta en la primera lectura válida de la fila para acotar el
            // costo por vuelta; el consenso entre filas y la verificación de
            // una fila aislada filtran los aciertos espurios.
            registrarVoto(mapa, resultado, fila, pasada, radio, factor);
            return;
          }
        }
      }
    }

    function elegirGanador(mapa) {
      const lista = Array.from(mapa.values()).sort(
        (a, b) => b.votos - a.votos || a.costo - b.costo,
      );
      const primero = lista[0];
      if (!primero) return null;
      // Dos o más filas distintas con el mismo texto ya son consenso suficiente;
      // una lectura aislada exige además una configuración vecina independiente.
      if (primero.votos < MIN_VOTOS_CANDIDATO)
        return verificarRegistroUnico(primero) ? primero : null;
      const segundo = lista[1];
      if (segundo && primero.votos <= segundo.votos) return null;
      return primero;
    }

    // Una guía fotografiada con arrugas puede decodificarse en una sola fila.
    // Antes de aceptarla se pide que la misma fila la lea también con una
    // configuración vecina (otro radio o factor); un falso positivo aislado del
    // azar de centrar un patrón no sobrevive a ese segundo umbral.
    function verificarRegistroUnico(registro) {
      const largoNativo = registro.horizontal ? estado.ancho : estado.alto;
      const totalLineas = registro.horizontal ? estado.alto : estado.ancho;
      if (
        !Number.isInteger(registro.fila) ||
        registro.fila < 0 ||
        registro.fila >= totalLineas
      )
        return false;
      extraerLinea(registro.horizontal, registro.fila, registro.direccion);
      // Se repite deliberadamente la misma fila, dirección y enfoque; solo
      // cambia la binarización (radio o factor) para pedir una lectura
      // independiente sin duplicar el costo de otras pasadas.
      const { datos, largoDatos } = prepararLineaConPrefijos(
        largoNativo,
        registro.enfoque,
        registro.ampliar,
      );
      const maximo = Math.max(RADIO_MINIMO, Math.floor(largoDatos / 3));
      const alternativas = [];
      const agregar = (radio, factor) => {
        if (
          radio < RADIO_MINIMO ||
          radio > maximo ||
          factor < 0.8 ||
          factor > 0.99
        )
          return;
        if (radio === registro.radio && factor === registro.factor) return;
        if (alternativas.some(([r, f]) => r === radio && f === factor)) return;
        alternativas.push([radio, factor]);
      };
      for (const delta of [-2, 2])
        agregar(registro.radio + delta, registro.factor);
      for (const delta of [-0.01, 0.01]) {
        agregar(
          registro.radio,
          Math.round((registro.factor + delta) * 100) / 100,
        );
      }
      if (!alternativas.length) {
        const factorAlterno = registro.factor === 0.97 ? 0.94 : 0.97;
        const radioAlterno =
          registro.radio < maximo
            ? registro.radio + 1
            : Math.max(RADIO_MINIMO, registro.radio - 1);
        agregar(radioAlterno, registro.factor);
        agregar(registro.radio, factorAlterno);
        agregar(radioAlterno, factorAlterno);
      }
      for (const [radio, factor] of alternativas) {
        const resultado = binarizarYBuscar(datos, largoDatos, radio, factor);
        if (resultado && resultado.texto === registro.texto) return true;
      }
      return false;
    }

    function escanearPasada(pasada) {
      const total = seleccionarLineas(pasada.roi, pasada.horizontal);
      const mapa = new Map();
      const presupuesto = { restantes: MAX_BINARIZACIONES_PASADA };
      for (let i = 0; i < total; i += 1) {
        if (presupuesto.restantes <= 0) break;
        const fila = estado.lineasSeleccionadas[i];
        const largoNativo = extraerLinea(
          pasada.horizontal,
          fila,
          pasada.direccion,
        );
        escanearFila(largoNativo, pasada, mapa, fila, presupuesto);
      }
      return elegirGanador(mapa);
    }

    function confirmarCandidato(candidato) {
      const filaCentral = candidato.fila;
      const totalLineas = candidato.horizontal ? estado.alto : estado.ancho;
      if (
        !Number.isInteger(filaCentral) ||
        filaCentral < 0 ||
        filaCentral >= totalLineas
      )
        return null;
      const limite = totalLineas - 1;
      const desde = Math.max(0, filaCentral - 6);
      const hasta = Math.min(limite, filaCentral + 6);
      let mejor = null;
      for (let fila = desde; fila <= hasta; fila += 1) {
        const largoNativo = extraerLinea(
          candidato.horizontal,
          fila,
          candidato.direccion,
        );
        const resultado = decodificarLineaConfig(
          largoNativo,
          candidato.enfoque,
          candidato.ampliar,
          candidato.radio,
          candidato.factor,
        );
        if (!resultado || resultado.texto !== candidato.texto) continue;
        const calidad = calidadCode128(resultado.costo, resultado.simbolos);
        if (!mejor || calidad > mejor.calidad)
          mejor = { ...resultado, calidad };
      }
      return mejor;
    }

    function crearCandidato(registro, ahora, previo, calidad = null) {
      // `inicio` es el comienzo de la ventana de 600 ms y no se refresca;
      // `visto` es la última confirmación y controla la vigencia de 2 s.
      const mismoTexto = Boolean(previo && previo.texto === registro.texto);
      let calidadFinal = registro.calidad;
      if (Number.isFinite(calidad)) calidadFinal = calidad;
      if (!Number.isFinite(calidadFinal)) calidadFinal = 0;
      return {
        texto: registro.texto,
        fila: registro.fila,
        horizontal: registro.horizontal,
        direccion: registro.direccion,
        enfoque: registro.enfoque,
        ampliar: registro.ampliar,
        radio: registro.radio,
        factor: registro.factor,
        calidad: calidadFinal,
        visto: ahora,
        inicio: mismoTexto ? previo.inicio : ahora,
      };
    }

    function crearRespuesta(motivo = "sin-lectura", ejecutado = true) {
      return {
        valor: null,
        ejecutado,
        error: null,
        motivo,
        estadoFoco: estado.foco.estado,
        enfoque: estado.foco.puntaje,
        calidad: 0,
      };
    }

    function entregarLecturaDirecta(crudo, respuesta) {
      // BarcodeDetector entrega la lectura directa, igual antes y después del
      // zoom; no expone un puntaje de calidad, así que `calidad` queda en 0 y
      // la ventana de estabilidad es el lector Code128 de respaldo.
      estado.ultimoError = null;
      estado.candidato = null;
      estado.aciertos += 1;
      respuesta.valor = crudo;
      respuesta.error = null;
      respuesta.motivo = "lectura";
      emitirEventoIA(TIPOS_EVENTO_IA.lectura, {
        origen: "directa",
        texto: resumirTextoLog(crudo),
        calidad: 0,
      });
      // La lectura cierra el visor; reiniciar evita publicar un verde obsoleto
      // si el llamador mantiene la cámara abierta para mostrar un error.
      reiniciarFoco();
      publicarFoco(respuesta);
      return respuesta;
    }

    async function detectarEnRecorte(roi, generacion, respuesta) {
      if (!estado.canvas) return { cancelado: false, crudo: null };
      const sx = Math.round(estado.ancho * roi.x);
      const sy = Math.round(estado.alto * roi.y);
      const sw = Math.max(1, Math.round(estado.ancho * roi.ancho));
      const sh = Math.max(1, Math.round(estado.alto * roi.alto));
      if (!estado.recorteCanvas) {
        estado.recorteCanvas = document.createElement("canvas");
        estado.recorteContexto = null;
      }
      if (
        estado.recorteCanvas.width !== sw ||
        estado.recorteCanvas.height !== sh
      ) {
        estado.recorteCanvas.width = sw;
        estado.recorteCanvas.height = sh;
        estado.recorteContexto = null;
      }
      if (!estado.recorteContexto) {
        estado.recorteContexto = estado.recorteCanvas.getContext("2d", {
          willReadFrequently: false,
        });
      }
      if (!estado.recorteContexto) return { cancelado: false, crudo: null };
      estado.recorteContexto.imageSmoothingEnabled = true;
      estado.recorteContexto.imageSmoothingQuality = "high";
      estado.recorteContexto.drawImage(
        estado.canvas,
        sx,
        sy,
        sw,
        sh,
        0,
        0,
        sw,
        sh,
      );
      return detectarEnFuente(estado.recorteCanvas, generacion, respuesta);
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
      respuesta.calidad = candidato.calidad;
      emitirEventoIA(TIPOS_EVENTO_IA.lectura, {
        origen: "clasica",
        texto: resumirTextoLog(candidato.texto),
        calidad: candidato.calidad,
        fila: candidato.fila,
        ampliar: candidato.ampliar,
        enfoque: candidato.enfoque,
      });
      // La lectura cierra el visor; reiniciar evita publicar un verde obsoleto.
      reiniciarFoco();
      publicarFoco(respuesta);
      return true;
    }

    function videoListo() {
      const anchoVideo = video.videoWidth || video.width || 0;
      const altoVideo = video.videoHeight || video.height || 0;
      if (!anchoVideo || !altoVideo) return false;
      return typeof video.readyState !== "number" || video.readyState >= 2;
    }

    function buscarEnPasadaSiguiente() {
      const pasada = estado.pasadas[estado.indicePasada];
      estado.indicePasada = (estado.indicePasada + 1) % estado.pasadas.length;
      return escanearPasada(pasada);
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
          reiniciarFoco();
          publicarFoco(respuesta);
          return respuesta;
        }
        estado.intentos += 1;
        estado.ultimoError = null;
        const zoomRecorte = zoomDigitalDeVideo(video);
        const tieneDetector = Boolean(
          estado.detector && typeof estado.detector.detect === "function",
        );
        if (tieneDetector && zoomRecorte <= 1) {
          const lectura = await detectarEnFuente(video, generacion, respuesta);
          if (lectura.cancelado) return respuesta;
          if (lectura.crudo)
            return entregarLecturaDirecta(lectura.crudo, respuesta);
        }
        if (estado.generacion !== generacion) {
          respuesta.ejecutado = false;
          respuesta.motivo = "cancelado";
          return respuesta;
        }
        if (!prepararCuadro()) {
          if (tieneDetector && zoomRecorte > 1) {
            const lectura = await detectarEnFuente(
              video,
              generacion,
              respuesta,
            );
            if (lectura.cancelado) return respuesta;
            if (lectura.crudo)
              return entregarLecturaDirecta(lectura.crudo, respuesta);
          }
          if (estado.ultimoError) {
            respuesta.error = estado.ultimoError;
            respuesta.motivo = "error";
          }
          reiniciarFoco();
          publicarFoco(respuesta);
          return respuesta;
        }
        const encuadre = encuadreDigital(video, zoomRecorte);
        const apiEst = apiEstabilizacionImagen();
        const activaEst = Boolean(apiEst && apiEst.estabilizacionActiva());
        if (estado.rafagaActivaPrevia !== activaEst) {
          estado.rafagaActivaPrevia = activaEst;
          estado.ultimoZoom = 0;
          estado.cuadrosPromedio = 0;
          estado.establePrevio = false;
          if (estado.promedioTemporal) estado.promedioTemporal.fill(0);
          if (estado.cuadroPromedio) estado.cuadroPromedio.fill(0);
          if (estado.bloquesPrevios) estado.bloquesPrevios.fill(0);
          if (estado.bloquesActuales) estado.bloquesActuales.fill(0);
          estado.rafagaCuadros = 0;
          estado.rafagaElegida = 0;
          estado.rafagaMetodo = "unico";
        }
        if (activaEst) {
          const rafaga = await capturarRafaga(encuadre, generacion, apiEst);
          if (estado.generacion !== generacion) {
            respuesta.ejecutado = false;
            respuesta.motivo = "cancelado";
            reiniciarFoco();
            publicarFoco(respuesta);
            return respuesta;
          }
          estado.cuadroAnalisis = estado.cuadro;
          estado.ultimoZoom = 0;
          estado.cuadrosPromedio = 0;
          estado.establePrevio = Boolean(
            rafaga.metodo !== "unico" && estado.rafagaCuadros >= 2,
          );
          if (estado.decodificarQr) {
            let textoQr = "";
            try {
              textoQr = await estado.decodificarQr(
                estado.canvas,
                estado.ancho,
                estado.alto,
              );
            } catch (err) {
              console.error("lectura QR estabilizada:", err);
            }
            if (estado.generacion !== generacion) {
              respuesta.ejecutado = false;
              respuesta.motivo = "cancelado";
              reiniciarFoco();
              publicarFoco(respuesta);
              return respuesta;
            }
            if (typeof textoQr === "string" && textoQr.trim()) {
              return entregarLecturaDirecta(textoQr.trim(), respuesta);
            }
          }
        } else {
          capturarCuadro(encuadre);
          actualizarPromedio(zoomRecorte);
        }
        const estableCuadro = estado.establePrevio;
        respuesta.estable = estableCuadro;
        if (tieneDetector) {
          // Con zoom, el canvas ya contiene el recorte escalado; sin zoom, el
          // cuadro preparado evita depender del video crudo. Después se prueba
          // el recorte del marco de guía cuando el navegador trae detector.
          const canvas = estado.canvas;
          const lectura = await detectarEnFuente(canvas, generacion, respuesta);
          if (lectura.cancelado) return respuesta;
          if (lectura.crudo)
            return entregarLecturaDirecta(lectura.crudo, respuesta);
          const recorte = await detectarEnRecorte(
            ROI_MARCO,
            generacion,
            respuesta,
          );
          if (recorte.cancelado) return respuesta;
          if (recorte.crudo)
            return entregarLecturaDirecta(recorte.crudo, respuesta);
        }
        // El detector puede entregar la lectura sin pasar por el semáforo; si
        // no lo hizo, esta vuelta mide el foco una sola vez sobre el cuadro
        // crudo: el promedio temporal de cuadros retrasa la caída al desenfocar.
        const medicion = medirFoco(
          estado.cuadro,
          estado.ancho,
          estado.alto,
          estado.focoMemo,
        );
        const ahora = Date.now();
        const anterior = estado.candidato;
        const vigente = Boolean(
          anterior && ahora - anterior.visto <= VIGENCIA_CANDIDATO_MS,
        );
        const confirmadoLectura = vigente ? confirmarCandidato(anterior) : null;
        if (vigente && confirmadoLectura) {
          const confirmado = crearCandidato(
            anterior,
            ahora,
            anterior,
            confirmadoLectura.calidad,
          );
          estado.candidato = confirmado;
          if (intentarLectura(confirmado, ahora, respuesta)) return respuesta;
          publicarFoco(respuesta, medicion);
          return respuesta;
        }
        const registro = buscarEnPasadaSiguiente();
        if (estado.generacion !== generacion) {
          respuesta.ejecutado = false;
          respuesta.motivo = "cancelado";
          return respuesta;
        }
        if (registro) {
          estado.ultimoError = null;
          const candidato = crearCandidato(
            registro,
            ahora,
            vigente ? anterior : null,
          );
          estado.candidato = candidato;
          if (intentarLectura(candidato, ahora, respuesta)) return respuesta;
          publicarFoco(respuesta, medicion);
          return respuesta;
        }
        // Un cuadro ruidoso no borra el candidato vigente: la vigencia de 2 s
        // decide cuándo soltarlo.
        if (!vigente) estado.candidato = null;
        const restaurado = await intentarRestauracion(generacion);
        if (estado.generacion !== generacion) {
          respuesta.ejecutado = false;
          respuesta.motivo = "cancelado";
          return respuesta;
        }
        if (restaurado.texto) {
          estado.candidato = null;
          estado.aciertos += 1;
          respuesta.valor = restaurado.texto;
          respuesta.motivo = "lectura";
          respuesta.calidad = restaurado.calidad || 0;
          emitirEventoIA(TIPOS_EVENTO_IA.lectura, {
            origen: "restauracion",
            texto: resumirTextoLog(restaurado.texto),
            calidad: restaurado.calidad || 0,
          });
          reiniciarFoco();
          publicarFoco(respuesta);
          return respuesta;
        }
        publicarFoco(respuesta, medicion);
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
        reiniciarFoco();
        publicarFoco(respuesta);
        return respuesta;
      } finally {
        estado.ocupado = false;
      }
    }

    function diagnostico() {
      const apiEst = apiEstabilizacionImagen();
      const estabilizacionActual = Boolean(
        apiEst && apiEst.estabilizacionActiva(),
      );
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
        enfoque: estado.foco.puntaje,
        estadoIndicador: estado.foco.estado,
        estable: estado.establePrevio,
        cuadrosPromediados: estado.cuadrosPromedio,
        estabilizacion: estabilizacionActual,
        rafagas: estado.rafagas,
        cuadrosRafaga: estado.rafagaCuadros,
        rafagaElegida: estado.rafagaElegida,
        rafagaMetodo: estado.rafagaMetodo,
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
      textoLibreValido,
      calidadCode128,
      calidadResiduo,
      medirFoco,
      clasificarFoco,
      parametrosFoco: FOCO,
      patronesCode128: PATRONES_TEXTO,
      paradaCode128: PATRON_PARADA,
      transcribir,
      formatosBarras: FORMATOS_BARRAS,
    }),
  };
  if (typeof window !== "undefined") window.EscaneoBarras = api;
})();
