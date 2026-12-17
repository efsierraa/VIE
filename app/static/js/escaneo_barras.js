// Lector de códigos de barras para las guías de paquetes.
// Primero intenta BarcodeDetector (si el navegador lo trae); si no lee el
// cuadro crudo, busca un Code128 con umbral adaptativo sobre filas en la
// resolución nativa del video. No sube frames ni usa dependencias externas.
(() => {
  "use strict";

  const MAX_LADO = 1920;
  const FORMATOS_BARRAS = Object.freeze([
    "code_128", "code_39", "code_93", "ean_13", "ean_8", "upc_a", "upc_e", "itf", "codabar",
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
  // así el indicador verde «Mantén quieto» permanece visible en varios cuadros.
  const ESTABILIDAD_CANDIDATO_MS = 600;
  // Realce suave de fila para zoom digital: unsharp 3-tap limitado al rango
  // local para no crear halos que confundan la binarización.
  const MEJORA_ZOOM_FUERZA = 0.35;
  // Validación geométrica Code128: cada símbolo suma 11 módulos y la parada
  // 13. El centinela de entrada inválida es mayor que el máximo para que la
  // comparación contra el umbral lo rechace.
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
    return limitar01(1 - (costo / n) / UMBRAL_SIMBOLO);
  }

  function umbralesResiduo() {
    const api = typeof window !== "undefined" ? window.RestauracionBarras : null;
    const publicados = api && api.umbralesResiduo ? api.umbralesResiduo : null;
    const fuerte = publicados && Number.isFinite(publicados.fuerte)
      ? publicados.fuerte
      : RESIDUO_FUERTE;
    const aceptable = publicados && Number.isFinite(publicados.aceptable)
      ? publicados.aceptable
      : RESIDUO_ACEPTABLE;
    const objetivoPublicado = publicados && Number.isFinite(publicados.objetivo)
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
    if (validarTexto ? !validarTexto(texto) : !PATRON_TEXTO_GUIA.test(texto)) return null;
    return texto;
  }

  function silencioNecesario(modulo) {
    // 10 módulos con 1,5 px de tolerancia de redondeo y al menos 9,5 módulos
    // reales; un código sin margen de silencio sigue rechazándose.
    return Math.max(MODULOS_SILENCIO * modulo * 0.95, MODULOS_SILENCIO * modulo - 1.5, 1.5);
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

  function decodificarSegmento(anchos, inicio, parada, codigoInicio, costoInicial, validarTexto = null, moduloBase = 0, validarGeometria = false) {
    const simbolos = (parada - inicio) / 6;
    if (!Number.isInteger(simbolos) || simbolos < 3 || simbolos > MAX_SIMBOLOS) return null;
    if (validarGeometria) {
      const desvio = desvioModulo(anchos, inicio, parada, moduloBase);
      if (desvio === DESVIO_MODULO_INVALIDO || desvio > DESVIO_MODULO_MAXIMO) return null;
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


  function buscarCode128EnFila(anchos, oscuros, total, validarTexto = null, validarGeometria = false) {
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

  // Variante de binarización con bordes interpolados: cada transición se ubica
  // entre los centros de dos píxeles según el margen contra el umbral local.
  // Conserva los anchos fraccionarios de barras y espacios cuando el módulo
  // mide pocos píxeles (cámara web a distancia), en lugar de redondear cada
  // tramo a píxeles enteros.
  function binarizarEnRunsSubpixel(fila, largo, prefijos, radio, factor, anchos, oscuros) {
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
      ? binarizarEnRunsSubpixel(datos, largoDatos, prefijos, radio, factor, anchos, oscuros)
      : binarizarEnRuns(datos, largoDatos, prefijos, radio, factor, anchos, oscuros);
    return buscarCode128EnFila(anchos, oscuros, total, validarTexto, validarGeometria);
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

  // Recorte visible del visor (#reader-guia::after). El lector busca primero
  // ahí y después en el cuadro completo.
  const ROI_MARCO = Object.freeze({ x: 0.06, y: 0.22, ancho: 0.88, alto: 0.56 });
  const ROI_COMPLETO = Object.freeze({ x: 0, y: 0, ancho: 1, alto: 1 });
  const MIN_VOTOS_CANDIDATO = 2;
  const MAX_FILAS_PASADA = 32;
  const AMPLIAR_CAIDA = 4;
  const FACTORES_BINARIZACION = Object.freeze([0.97, 0.94, 0.90, 0.99]);
  const MULTIPLICADORES_RADIO = Object.freeze([1, 4, 8, 0.5, 2, 1.5, 1.67, 0.75, 0.67, 0.33, 12]);
  const ENFOQUE_SUAVE = Object.freeze({ radio: 1, monto: 1.5 });
  const ENFOQUE_MEDIO = Object.freeze({ radio: 2, monto: 1.5 });
  const UMBRAL_GRADIENTE_FILA = 14;
  const TOPE_GRADIENTE_FILA = 64;
  // El indicador verde combina la calidad de la lectura con la estabilidad de
  // la escena. Entrar exige una lectura fuerte y quieta; una vez verde, la
  // histéresis tolera cuadros flojos breves sin pedirle al guardia que vuelva a
  // apuntar, y cae si el código cambia, la escena se mueve, la calidad se pierde
  // o el tiempo sin una lectura confiable supera la gracia. Sin estabilidad
  // sostenida el verde tampoco se renueva.
  const CALIDAD_ENTRADA_VERDE = 0.48;
  const CALIDAD_PERMANENCIA_VERDE = 0.25;
  const GRACIA_INDICADOR_MS = 450;
  const GRACIA_MOVIMIENTO_MS = 300;
  // Un intento fallido del restaurador conserva el verde; dos intentos
  // seguidos sin la banda lo sueltan, aunque el candidato siga vigente 2 s.
  const MAX_INTENTOS_FALLIDOS_INDICADOR = 1;
  const MAX_CUENTAS_RESTAURACION = 16;
  // Valores de respaldo si `RestauracionBarras` no está cargado (pruebas);
  // la fuente principal es `RestauracionBarras.umbralesResiduo`.
  const RESIDUO_ACEPTABLE = 0.075;
  const RESIDUO_FUERTE = 0.048;
  const RESIDUO_OBJETIVO = 0.04;
  const BLOQUE_ESTABILIDAD = 16;
  const DIFERENCIA_ESTABLE = 3;
  const MAX_CUADROS_PROMEDIO = 8;
  // Tope determinista de binarizaciones por pasada: acota el hilo principal sin
  // depender de la velocidad del equipo ni volver intermitente la lectura.
  const MAX_BINARIZACIONES_PASADA = 1400;
  // Restauración 1D como respaldo cuando la binarización normal no lee.
  const INTERVALO_RESTAURACION_MS = 400;
  const BANDAS_POR_RESTAURACION = 4;
  const FRAMES_CONSENSO_RESTAURACION = 2;
  const VIGENCIA_RESTAURACION_MS = 8000;
  const VIGENCIA_CONSENSO_MS = 14000;

  function restauracionExperimentalActiva() {
    const api = typeof window !== "undefined" ? window.RestauracionBarras : null;
    if (api && typeof api.restauracionIaActiva === "function") return api.restauracionIaActiva();
    // Mismo valor por defecto que el módulo (desactivada); si el módulo no existe,
    // intentarRestauracion ya retorna antes de llegar aquí.
    return false;
  }

  // Las pasadas verticales (columnas) cubren guías giradas 90°; se intentan
  // después de las horizontales para no gastar el presupuesto en el caso común.
  function crearPasadas() {
    return [
      { roi: ROI_MARCO, horizontal: true, direccion: 1, ampliar: 1, enfoque: null },
      { roi: ROI_MARCO, horizontal: true, direccion: 1, ampliar: 1, enfoque: ENFOQUE_SUAVE },
      { roi: ROI_MARCO, horizontal: true, direccion: 1, ampliar: 2, enfoque: ENFOQUE_SUAVE },
      { roi: ROI_COMPLETO, horizontal: true, direccion: 1, ampliar: 1, enfoque: null },
      { roi: ROI_COMPLETO, horizontal: true, direccion: 1, ampliar: 1, enfoque: ENFOQUE_SUAVE },
      { roi: ROI_MARCO, horizontal: true, direccion: 1, ampliar: AMPLIAR_CAIDA, enfoque: null },
      { roi: ROI_MARCO, horizontal: true, direccion: 1, ampliar: AMPLIAR_CAIDA, enfoque: ENFOQUE_SUAVE },
      { roi: ROI_COMPLETO, horizontal: true, direccion: 1, ampliar: 2, enfoque: ENFOQUE_SUAVE },
      { roi: ROI_MARCO, horizontal: true, direccion: 1, ampliar: 1, enfoque: ENFOQUE_MEDIO },
      { roi: ROI_COMPLETO, horizontal: true, direccion: 1, ampliar: AMPLIAR_CAIDA, enfoque: null },
      { roi: ROI_MARCO, horizontal: true, direccion: -1, ampliar: 1, enfoque: null },
      { roi: ROI_COMPLETO, horizontal: true, direccion: -1, ampliar: 1, enfoque: null },
      { roi: ROI_MARCO, horizontal: false, direccion: 1, ampliar: 1, enfoque: null },
      { roi: ROI_MARCO, horizontal: false, direccion: -1, ampliar: 1, enfoque: null },
      { roi: ROI_MARCO, horizontal: false, direccion: 1, ampliar: 1, enfoque: ENFOQUE_SUAVE },
      { roi: ROI_COMPLETO, horizontal: false, direccion: 1, ampliar: 1, enfoque: null },
      { roi: ROI_COMPLETO, horizontal: false, direccion: -1, ampliar: 1, enfoque: ENFOQUE_SUAVE },
    ];
  }

  function crearLector({ video, detector = null, maxLado = MAX_LADO, validarTexto = null, realceFilas = true } = {}) {
    if (!video || typeof document === "undefined") {
      throw new Error("Escáner de guías: faltan video o document");
    }
    const estado = {
      video,
      detector,
      maxLado,
      validarTexto,
      realceFilas,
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
      indicador: {
        verde: false,
        texto: null,
        calidad: 0,
        ultimoVisto: 0,
        ultimoEstable: 0,
        verdeHasta: 0,
        ultimaSenal: null,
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
      cuentas: new Map(),
      observaciones: [],
    };

    function reiniciarIndicador() {
      const indicador = estado.indicador;
      indicador.verde = false;
      indicador.texto = null;
      indicador.calidad = 0;
      indicador.ultimoVisto = 0;
      indicador.ultimoEstable = 0;
      indicador.verdeHasta = 0;
      indicador.ultimaSenal = null;
    }

    function calidadCandidatoRestauracion(candidato) {
      if (!candidato || !candidato.texto) return 0;
      if (Number.isFinite(candidato.resid)) return calidadResiduo(candidato.resid);
      if (Number.isFinite(candidato.costo) && Number.isFinite(candidato.simbolos)) {
        return calidadCode128(candidato.costo, candidato.simbolos);
      }
      return 0;
    }

    function resultadoRestauracion({
      texto = null,
      calidad = 0,
      calidadCandidato = 0,
      textoCandidato = null,
    } = {}) {
      return { texto, calidad, calidadCandidato, textoCandidato };
    }

    function resultadoRestauracionVacio() {
      return resultadoRestauracion();
    }

    function descartarEstadoRestauracion(liberarModelo = false) {
      // Descarta votos, observaciones y restaurador activo; si se desactiva la
      // preferencia, también suelta el modelo y el caché del módulo.
      const habiaRestaurador = restauracion.restaurador !== null;
      const habiaEstado = restauracion.cuentas.size > 0
        || restauracion.observaciones.length > 0
        || restauracion.indiceLegacy !== 0
        || restauracion.indiceBanda !== 0
        || habiaRestaurador;
      if (habiaEstado) {
        restauracion.cuentas.clear();
        restauracion.observaciones = [];
        restauracion.indiceLegacy = 0;
        restauracion.indiceBanda = 0;
        restauracion.restaurador = null;
      }
      const teniaPromesa = restauracion.promesaModelo !== null;
      if (teniaPromesa) restauracion.promesaModelo = null;
      const habiaModelo = restauracion.modelo
        || restauracion.modeloPrincipal
        || habiaRestaurador;
      if (liberarModelo && (habiaModelo || teniaPromesa)) {
        restauracion.modelo = null;
        restauracion.modeloPrincipal = null;
        restauracion.restaurador = null;
        restauracion.ultimoIntento = Date.now();
        const api = typeof window !== "undefined" ? window.RestauracionBarras : null;
        if (api && typeof api.liberarModelosCargados === "function") api.liberarModelosCargados();
      }
      return resultadoRestauracionVacio();
    }

    function esMejorCandidatoRestauracion(candidato, actual) {
      const calidadCandidato = Number.isFinite(candidato.calidad) ? candidato.calidad : 0;
      const calidadActual = Number.isFinite(actual.calidad) ? actual.calidad : 0;
      if (calidadCandidato !== calidadActual) return calidadCandidato > calidadActual;
      const costoCandidato = Number.isFinite(candidato.costo) ? candidato.costo : Infinity;
      const costoActual = Number.isFinite(actual.costo) ? actual.costo : Infinity;
      if (costoCandidato !== costoActual) return costoCandidato < costoActual;
      return String(candidato.texto) < String(actual.texto);
    }

    function indicadorMovido(indicador, ahora) {
      return indicador.ultimoEstable === 0
        || ahora - indicador.ultimoEstable > GRACIA_MOVIMIENTO_MS;
    }

    function evaluarApagadoIndicador(indicador, ahora) {
      if (!indicador.verde) return;
      if (ahora >= indicador.verdeHasta || indicadorMovido(indicador, ahora)) {
        indicador.verde = false;
        indicador.verdeHasta = 0;
        indicador.ultimaSenal = null;
      }
    }

    function elevarSenalPendiente(indicador, ahora, estable) {
      const senal = indicador.ultimaSenal;
      if (!senal) return false;
      if (ahora - senal.tiempo > GRACIA_INDICADOR_MS) {
        indicador.ultimaSenal = null;
        return false;
      }
      if (
        !estable
        || senal.texto !== indicador.texto
        || senal.calidad < CALIDAD_ENTRADA_VERDE
      ) {
        return false;
      }
      indicador.verde = true;
      indicador.ultimoEstable = ahora;
      indicador.ultimoVisto = ahora;
      indicador.verdeHasta = ahora + GRACIA_INDICADOR_MS;
      indicador.ultimaSenal = null;
      return true;
    }

    function anotarSenalIndicador(ahora, texto, calidad, estable) {
      if (!texto || !Number.isFinite(calidad)) return;
      const indicador = estado.indicador;
      const valor = limitar01(calidad);
      if (indicador.texto !== texto) {
        if (indicador.verde && valor < CALIDAD_ENTRADA_VERDE) {
          indicador.verde = false;
          indicador.verdeHasta = 0;
          indicador.ultimaSenal = null;
          return;
        }
        indicador.texto = texto;
        indicador.calidad = valor;
        indicador.verde = false;
        indicador.ultimoVisto = 0;
        indicador.verdeHasta = 0;
        indicador.ultimaSenal = null;
      } else {
        indicador.calidad = limitar01(indicador.calidad * 0.6 + valor * 0.4);
      }
      indicador.ultimoVisto = ahora;
      if (estable) indicador.ultimoEstable = ahora;
      if (indicador.verde) {
        indicador.ultimaSenal = null;
        if (estable && valor >= CALIDAD_PERMANENCIA_VERDE) {
          indicador.verdeHasta = Math.max(indicador.verdeHasta, ahora + GRACIA_INDICADOR_MS);
        }
        evaluarApagadoIndicador(indicador, ahora);
        return;
      }
      if (elevarSenalPendiente(indicador, ahora, estable)) return;
      if (estable) {
        indicador.ultimaSenal = null;
        if (valor >= CALIDAD_ENTRADA_VERDE) {
          indicador.verde = true;
          indicador.ultimoEstable = ahora;
          indicador.ultimoVisto = ahora;
          indicador.verdeHasta = ahora + GRACIA_INDICADOR_MS;
        }
        return;
      }
      // Lectura fuerte en un cuadro aún inestable: se guarda como señal
      // pendiente; el verde entra cuando la escena se aquieta, sin esperar
      // al siguiente intento del modelo.
      if (valor >= CALIDAD_ENTRADA_VERDE) {
        indicador.ultimaSenal = { texto, calidad: valor, tiempo: ahora };
      }
    }

    function publicarIndicador(ahora, estable, respuesta) {
      const indicador = estado.indicador;
      if (estable) indicador.ultimoEstable = ahora;
      const estabaVerde = indicador.verde;
      evaluarApagadoIndicador(indicador, ahora);
      // Si el verde acaba de caducar en este cuadro, no se reenciende con la
      // misma señal pendiente y se descarta para evitar un rojo→verde dentro
      // del mismo cuadro.
      if (!indicador.verde) {
        if (!estabaVerde) elevarSenalPendiente(indicador, ahora, estable);
        else indicador.ultimaSenal = null;
      }
      if (!indicador.verde && indicador.texto && ahora - indicador.ultimoVisto > VIGENCIA_CANDIDATO_MS) {
        indicador.texto = null;
        indicador.calidad = 0;
        indicador.ultimaSenal = null;
      }
      respuesta.confirmando = indicador.verde;
      respuesta.calidad = indicador.calidad;
    }

    function cargarModeloRestauracion() {
      if (restauracion.modelo) return Promise.resolve(restauracion.modelo);
      if (restauracion.promesaModelo) return restauracion.promesaModelo;
      const api = typeof window !== "undefined" ? window.RestauracionBarras : null;
      if (!api) return Promise.resolve(null);
      let carga = null;
      if (typeof api.cargarModelos === "function") {
        carga = api.cargarModelos();
      } else if (typeof api.cargarModelo === "function") {
        // La rama legada de un solo modelo también se normaliza a arreglo para
        // compartir el mismo contrato con el resto del flujo.
        carga = api.cargarModelo().then((m) => (m ? [m] : null));
      } else {
        return Promise.resolve(null);
      }
      let promesa;
      // La comparación de identidad evita que una promesa obsoleta, tras
      // desactivar la preferencia o liberar el lector, escriba el modelo.
      promesa = carga
        .then((modelos) => {
          const sinModelos = !modelos
            || (Array.isArray(modelos) && (!modelos.length || !modelos[0] || !modelos[0].red));
          if (sinModelos || !restauracionExperimentalActiva() || restauracion.promesaModelo !== promesa) {
            if (restauracion.promesaModelo === promesa) restauracion.promesaModelo = null;
            return null;
          }
          restauracion.modelo = modelos;
          restauracion.modeloPrincipal = Array.isArray(modelos) ? (modelos[1] || modelos[0]) : modelos;
          return modelos;
        })
        .catch((err) => {
          console.error("cargar modelo de restauración:", err);
          if (restauracion.promesaModelo === promesa) restauracion.promesaModelo = null;
          return null;
        });
      restauracion.promesaModelo = promesa;
      return promesa;
    }

    function consensoCaracteres(ahora) {
      const vigencia = VIGENCIA_CONSENSO_MS;
      restauracion.observaciones = restauracion.observaciones.filter((o) => ahora - o.tiempo <= vigencia);
      const porLargo = new Map();
      for (const obs of restauracion.observaciones) {
        const mejores = new Map();
        for (const c of obs.candidatos) {
          if (!/^[A-Za-z0-9-]{6,40}$/.test(c.texto)) continue;
          const largo = c.texto.length;
          const prev = mejores.get(largo);
          if (!prev || c.veces > prev.veces || (c.veces === prev.veces && c.costo < prev.costo)) {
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
          const orden = Array.from(cuenta.entries()).sort((a, b) => b[1] - a[1]);
          if (orden.length > 1 && orden[0][1] <= orden[1][1]) { valido = false; break; }
          if (orden[0][1] < 2) { valido = false; break; }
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
        if (!elegido || candidato.ratio > elegido.ratio || (candidato.ratio === elegido.ratio && candidato.n > elegido.n)) {
          elegido = candidato;
        }
      }
      return elegido;
    }

    async function intentarRestauracion(generacion) {
      const api = typeof window !== "undefined" ? window.RestauracionBarras : null;
      if (!api || typeof api.procesarCuadro !== "function") return resultadoRestauracionVacio();
      if (restauracion.enCurso || !estado.cuadro || !estado.ancho || !estado.alto) return resultadoRestauracionVacio();
      if (!restauracionExperimentalActiva()) return descartarEstadoRestauracion(true);
      if (Date.now() - restauracion.ultimoIntento < INTERVALO_RESTAURACION_MS) return resultadoRestauracionVacio();
      if (!restauracion.modelo) {
        const modelo = await cargarModeloRestauracion();
        if (estado.generacion !== generacion) return resultadoRestauracionVacio();
        if (!modelo) {
          restauracion.ultimoIntento = Date.now();
          return restauracionExperimentalActiva()
            ? descartarEstadoRestauracion()
            : descartarEstadoRestauracion(true);
        }
        if (!restauracionExperimentalActiva()) return descartarEstadoRestauracion(true);
      }
      const ahora = Date.now();
      for (const [texto, cuenta] of restauracion.cuentas) {
        if (ahora - cuenta.ultimo > VIGENCIA_RESTAURACION_MS) {
          restauracion.cuentas.delete(texto);
        }
      }
      restauracion.enCurso = true;
      try {
        if (!restauracion.restaurador) {
          if (Array.isArray(restauracion.modelo) && typeof api.crearRestauradorMultiple === "function") {
            restauracion.restaurador = api.crearRestauradorMultiple(restauracion.modelo);
          } else {
            const unico = Array.isArray(restauracion.modelo) ? restauracion.modelo[0] : restauracion.modelo;
            restauracion.restaurador = api.crearRestaurador(unico);
          }
        }
        const cuadroFuente = estado.cuadroAnalisis || estado.cuadro;
        const reducido = api.reducirCuadroGris(cuadroFuente, estado.ancho, estado.alto, 640);
        const candidatos = new Map();
        const sueltos = [];
        const perfiles = [];
        const util = typeof window !== "undefined" && window.EscaneoBarras ? window.EscaneoBarras.utilidades : null;
        const validador = (texto) => /^[A-Za-z0-9-]{6,40}$/.test(texto);
        const umbrales = umbralesResiduo();
        const cuadrosBandas = [reducido.datos];
        if (typeof api.mejorarCuadroGris === "function") {
          cuadrosBandas.push(api.mejorarCuadroGris(reducido.datos, reducido.ancho, reducido.alto));
        }
        for (const cuadroBandas of cuadrosBandas) {
          const bandas = api.puntajeFilas(cuadroBandas, reducido.ancho, reducido.alto);
          if (!bandas.length) continue;
          const maxLote = Math.min(bandas.length, BANDAS_POR_RESTAURACION);
          const inicioBanda = maxLote ? (restauracion.indiceBanda % bandas.length) : 0;
          const lote = [];
          for (let k = 0; k < maxLote; k += 1) lote.push(bandas[(inicioBanda + k) % bandas.length]);
          restauracion.indiceBanda = (restauracion.indiceBanda + 2) % bandas.length;
          for (const yc of lote) {
            const perfil = api.perfilDeBanda(reducido.datos, reducido.ancho, reducido.alto, yc, { detX0: 0, detX1: Math.min(reducido.ancho, Math.round(reducido.ancho * 0.78)) });
            perfiles.push({ yc, perfil });
            if (restauracion.modeloPrincipal && typeof api.restaurarPerfil === "function") {
              const restaurado = api.restaurarPerfil(restauracion.modeloPrincipal, perfil);
              if (util && typeof api.decodificarPerfilGram === "function") {
                let blando = api.decodificarPerfilGram(restaurado, util, validador, { umbral: umbrales.aceptable });
                if (typeof api.decodificarLongitudAutomatica === "function") {
                  const porLongitud = api.decodificarLongitudAutomatica(restaurado, util, validador, { umbral: umbrales.aceptable });
                  if (porLongitud && (!blando || porLongitud.resid < blando.resid)) blando = porLongitud;
                }
                if (blando && blando.texto && validador(blando.texto) && Number.isFinite(blando.resid)) {
                  const calidad = calidadResiduo(blando.resid);
                  const datos = { texto: blando.texto, veces: 20, costo: blando.costo, resid: blando.resid, calidad };
                  if (blando.resid <= umbrales.fuerte) {
                    const previo = candidatos.get(blando.texto)
                      || { texto: blando.texto, veces: 0, costo: Infinity, resid: Infinity, calidad: 0 };
                    previo.veces += 20;
                    if (Number.isFinite(blando.costo)) {
                      previo.costo = Math.min(previo.costo, blando.costo);
                    }
                    previo.resid = Math.min(previo.resid, blando.resid);
                    previo.calidad = Math.max(previo.calidad, calidad);
                    candidatos.set(blando.texto, previo);
                  } else if (blando.resid <= umbrales.aceptable) {
                    sueltos.push(datos);
                  }
                }
              }
            }
          }
          if (candidatos.size || sueltos.length) break;
        }
        if (!perfiles.length) return resultadoRestauracionVacio();
        if (!candidatos.size && !sueltos.length && perfiles.length && restauracion.restaurador) {
          const elegido = perfiles[restauracion.indiceLegacy % perfiles.length];
          restauracion.indiceLegacy += 1;
          const salida = restauracion.restaurador.cargarPerfil(elegido.perfil);
          for (const c of salida.candidatos) {
            if (!c.texto) continue;
            const previo = candidatos.get(c.texto)
              || { texto: c.texto, veces: 0, costo: Infinity, resid: Infinity, calidad: 0 };
            const calidad = calidadCandidatoRestauracion(c);
            previo.veces += Number.isFinite(c.veces) ? c.veces : 0;
            if (Number.isFinite(c.costo)) previo.costo = Math.min(previo.costo, c.costo);
            if (Number.isFinite(c.resid)) previo.resid = Math.min(previo.resid, c.resid);
            previo.calidad = Math.max(previo.calidad, calidad);
            candidatos.set(c.texto, previo);
          }
        }
        if (estado.generacion !== generacion) return resultadoRestauracionVacio();
        let mejorActual = null;
        for (const c of candidatos.values()) {
          if (!mejorActual || esMejorCandidatoRestauracion(c, mejorActual)) mejorActual = c;
        }
        let mejorCalidad = mejorActual ? mejorActual.calidad : 0;
        let textoCandidato = mejorActual ? mejorActual.texto : null;
        for (const cuenta of restauracion.cuentas.values()) {
          if (!candidatos.has(cuenta.texto)) {
            cuenta.fallos = Math.min((cuenta.fallos || 0) + 1, MAX_INTENTOS_FALLIDOS_INDICADOR + 1);
          }
        }
        for (const c of candidatos.values()) {
          const cuenta = restauracion.cuentas.get(c.texto)
            || { texto: c.texto, frames: 0, veces: 0, costo: Infinity, ultimaCalidad: 0, fallos: 0, inicio: ahora, ultimo: ahora };
          if (cuenta.frames === 0) cuenta.inicio = ahora;
          cuenta.ultimo = ahora;
          cuenta.frames += 1;
          cuenta.veces += Number.isFinite(c.veces) ? c.veces : 0;
          if (Number.isFinite(c.costo)) cuenta.costo = Math.min(cuenta.costo, c.costo);
          cuenta.ultimaCalidad = c.calidad;
          cuenta.fallos = 0;
          restauracion.cuentas.set(c.texto, cuenta);
        }
        const excedente = restauracion.cuentas.size - MAX_CUENTAS_RESTAURACION;
        if (excedente > 0) {
          const viejas = Array.from(restauracion.cuentas.values())
            .filter((cuenta) => !candidatos.has(cuenta.texto))
            .sort((a, b) => a.ultimo - b.ultimo);
          for (let i = 0; i < excedente && i < viejas.length; i += 1) {
            restauracion.cuentas.delete(viejas[i].texto);
          }
        }
        for (const s of sueltos) {
          restauracion.observaciones.push({ tiempo: ahora, candidatos: [s] });
        }
        if (candidatos.size) {
          restauracion.observaciones.push({ tiempo: ahora, candidatos: Array.from(candidatos.values()) });
        }
        while (restauracion.observaciones.length > 160) restauracion.observaciones.shift();
        const orden = Array.from(restauracion.cuentas.values()).sort((a, b) => b.frames - a.frames || b.veces - a.veces || a.costo - b.costo);
        const mejor = orden[0];
        const ahoraFinal = Date.now();
        if (!textoCandidato) {
          // El lote de bandas rota cada intento y la inferencia puede tardar
          // más que el intervalo: si esta vuelta no incluyó la banda del
          // código, el candidato reciente sostiene el verde con su última
          // calidad durante un intento fallido, no por un reloj corto.
          let reciente = null;
          for (const cuenta of restauracion.cuentas.values()) {
            if ((cuenta.fallos || 0) > MAX_INTENTOS_FALLIDOS_INDICADOR) continue;
            const candidatoCuenta = {
              texto: cuenta.texto,
              calidad: cuenta.ultimaCalidad,
              costo: cuenta.costo,
            };
            if (!reciente || esMejorCandidatoRestauracion(candidatoCuenta, reciente)) {
              reciente = candidatoCuenta;
            }
          }
          if (reciente && reciente.calidad >= CALIDAD_PERMANENCIA_VERDE) {
            textoCandidato = reciente.texto;
            mejorCalidad = reciente.calidad;
          }
        }
        if (
          mejor &&
          mejor.frames >= FRAMES_CONSENSO_RESTAURACION &&
          ahoraFinal - mejor.inicio >= ESTABILIDAD_CANDIDATO_MS
        ) {
          return resultadoRestauracion({
            texto: mejor.texto,
            calidad: Number.isFinite(mejor.ultimaCalidad) ? mejor.ultimaCalidad : mejorCalidad,
          });
        }
        const consenso = consensoCaracteres(ahoraFinal);
        if (consenso) {
          return resultadoRestauracion({ texto: consenso.texto, calidad: consenso.calidad });
        }
        return resultadoRestauracion({ calidadCandidato: mejorCalidad, textoCandidato });
      } catch (err) {
        console.error("restauración de códigos:", err);
        return resultadoRestauracionVacio();
      } finally {
        restauracion.enCurso = false;
        restauracion.ultimoIntento = Date.now();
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
      reiniciarIndicador();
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
      reiniciarIndicador();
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
      const largoMayor = Math.max(estado.ancho, estado.alto);
      const largoAmpliado = largoMayor * AMPLIAR_CAIDA;
      estado.cuadro = new Uint8Array(estado.ancho * estado.alto);
      estado.cuadroPromedio = new Uint8Array(estado.ancho * estado.alto);
      estado.promedioTemporal = new Float32Array(estado.ancho * estado.alto);
      estado.cuadroAnalisis = estado.cuadro;
      const bloquesX = Math.ceil(estado.ancho / BLOQUE_ESTABILIDAD);
      const bloquesY = Math.ceil(estado.alto / BLOQUE_ESTABILIDAD);
      estado.bloquesPrevios = new Float32Array(bloquesX * bloquesY);
      estado.bloquesActuales = new Float32Array(bloquesX * bloquesY);
      estado.cuadrosPromedio = 0;
      estado.establePrevio = false;
      estado.ultimoZoom = 0;
      reiniciarIndicador();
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

    function capturarCuadro(encuadre) {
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
      const imagen = estado.contexto.getImageData(0, 0, estado.ancho, estado.alto);
      const datos = imagen.data;
      const cuadro = estado.cuadro;
      const total = estado.ancho * estado.alto;
      for (let i = 0, j = 0; i < total; i += 1, j += 4) {
        cuadro[i] = (datos[j] * 77 + datos[j + 1] * 150 + datos[j + 2] * 29) >> 8;
      }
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
        for (let i = 0; i < n; i += 1) diferencia += Math.abs(bloques[i] - previos[i]);
        estable = n > 0 && diferencia / n <= DIFERENCIA_ESTABLE;
      }
      if (estado.ultimoZoom !== zoom) {
        estado.cuadrosPromedio = 0;
        estado.establePrevio = false;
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
      estado.cuadrosPromedio = Math.min(estado.cuadrosPromedio + 1, MAX_CUADROS_PROMEDIO);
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
      let suma = cuadro[inicio] + cuadro[inicio + paso] + cuadro[inicio + 2 * paso];
      let anterior = suma / 3;
      let puntos = 0;
      for (let i = 1; i < largo - 2; i += 1) {
        suma += cuadro[inicio + (i + 2) * paso] - cuadro[inicio + (i - 1) * paso];
        const actual = suma / 3;
        const diferencia = actual - anterior;
        const absoluta = diferencia < 0 ? -diferencia : diferencia;
        if (absoluta > UMBRAL_GRADIENTE_FILA) {
          puntos += absoluta > TOPE_GRADIENTE_FILA ? TOPE_GRADIENTE_FILA : absoluta;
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
        if (cuenta < MAX_FILAS_PASADA || puntos > puntajes[MAX_FILAS_PASADA - 1]) {
          let posicion = cuenta < MAX_FILAS_PASADA ? cuenta : MAX_FILAS_PASADA - 1;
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
          for (let x = 0; x < ancho; x += 1) destino[x] = cuadro[base + ancho - 1 - x];
        }
        return ancho;
      }
      if (direccion > 0) {
        for (let y = 0; y < alto; y += 1) destino[y] = cuadro[y * ancho + indice];
      } else {
        for (let y = 0; y < alto; y += 1) destino[y] = cuadro[(alto - 1 - y) * ancho + indice];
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
      enfocarLinea(base, largoNativo, enfocar.radio, enfocar.monto, estado.lineaEnfocada);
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
      return buscarCode128EnFila(estado.anchos, estado.oscuros, total, estado.validarTexto);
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

    function decodificarLineaConfig(largoNativo, enfocar, ampliar, radio, factor) {
      const { datos, largoDatos } = prepararLineaConPrefijos(largoNativo, enfocar, ampliar);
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
        const mismaCalidadMenorCosto = calidad === registro.calidad && resultado.costo < registro.costo;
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
      const { datos, largoDatos } = prepararLineaConPrefijos(largoNativo, pasada.enfoque, pasada.ampliar);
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
          Math.min(maximoRadio, Math.round(baseNativo * multiplicador * pasada.ampliar)),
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
      const lista = Array.from(mapa.values()).sort((a, b) => b.votos - a.votos || a.costo - b.costo);
      const primero = lista[0];
      if (!primero) return null;
      // Dos o más filas distintas con el mismo texto ya son consenso suficiente;
      // una lectura aislada exige además una configuración vecina independiente.
      if (primero.votos < MIN_VOTOS_CANDIDATO) return verificarRegistroUnico(primero) ? primero : null;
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
      if (!Number.isInteger(registro.fila) || registro.fila < 0 || registro.fila >= totalLineas) return false;
      extraerLinea(registro.horizontal, registro.fila, registro.direccion);
      // Se repite deliberadamente la misma fila, dirección y enfoque; solo
      // cambia la binarización (radio o factor) para pedir una lectura
      // independiente sin duplicar el costo de otras pasadas.
      const { datos, largoDatos } = prepararLineaConPrefijos(largoNativo, registro.enfoque, registro.ampliar);
      const maximo = Math.max(RADIO_MINIMO, Math.floor(largoDatos / 3));
      const alternativas = [];
      const agregar = (radio, factor) => {
        if (radio < RADIO_MINIMO || radio > maximo || factor < 0.8 || factor > 0.99) return;
        if (radio === registro.radio && factor === registro.factor) return;
        if (alternativas.some(([r, f]) => r === radio && f === factor)) return;
        alternativas.push([radio, factor]);
      };
      for (const delta of [-2, 2]) agregar(registro.radio + delta, registro.factor);
      for (const delta of [-0.01, 0.01]) {
        agregar(registro.radio, Math.round((registro.factor + delta) * 100) / 100);
      }
      if (!alternativas.length) {
        const factorAlterno = registro.factor === 0.97 ? 0.94 : 0.97;
        const radioAlterno = registro.radio < maximo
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
        const largoNativo = extraerLinea(pasada.horizontal, fila, pasada.direccion);
        escanearFila(largoNativo, pasada, mapa, fila, presupuesto);
      }
      return elegirGanador(mapa);
    }

    function confirmarCandidato(candidato) {
      const filaCentral = candidato.fila;
      const totalLineas = candidato.horizontal ? estado.alto : estado.ancho;
      if (!Number.isInteger(filaCentral) || filaCentral < 0 || filaCentral >= totalLineas) return null;
      const limite = totalLineas - 1;
      const desde = Math.max(0, filaCentral - 6);
      const hasta = Math.min(limite, filaCentral + 6);
      let mejor = null;
      for (let fila = desde; fila <= hasta; fila += 1) {
        const largoNativo = extraerLinea(candidato.horizontal, fila, candidato.direccion);
        const resultado = decodificarLineaConfig(
          largoNativo,
          candidato.enfoque,
          candidato.ampliar,
          candidato.radio,
          candidato.factor,
        );
        if (!resultado || resultado.texto !== candidato.texto) continue;
        const calidad = calidadCode128(resultado.costo, resultado.simbolos);
        if (!mejor || calidad > mejor.calidad) mejor = { ...resultado, calidad };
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
      return { valor: null, ejecutado, error: null, motivo, confirmando: false, calidad: 0 };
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
      respuesta.confirmando = false;
      reiniciarIndicador();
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
      if (estado.recorteCanvas.width !== sw || estado.recorteCanvas.height !== sh) {
        estado.recorteCanvas.width = sw;
        estado.recorteCanvas.height = sh;
        estado.recorteContexto = null;
      }
      if (!estado.recorteContexto) {
        estado.recorteContexto = estado.recorteCanvas.getContext("2d", { willReadFrequently: false });
      }
      if (!estado.recorteContexto) return { cancelado: false, crudo: null };
      estado.recorteContexto.imageSmoothingEnabled = true;
      estado.recorteContexto.imageSmoothingQuality = "high";
      estado.recorteContexto.drawImage(estado.canvas, sx, sy, sw, sh, 0, 0, sw, sh);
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
      reiniciarIndicador();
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
          publicarIndicador(Date.now(), false, respuesta);
          respuesta.confirmando = false;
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
          publicarIndicador(Date.now(), false, respuesta);
          respuesta.confirmando = false;
          return respuesta;
        }
        const encuadre = encuadreDigital(video, zoomRecorte);
        capturarCuadro(encuadre);
        actualizarPromedio(zoomRecorte);
        const estableCuadro = estado.establePrevio;
        respuesta.estable = estableCuadro;
        if (tieneDetector) {
          // Con zoom, el canvas ya contiene el recorte escalado; sin zoom, el
          // cuadro preparado evita depender del video crudo. Después se prueba
          // el recorte del marco de guía cuando el navegador trae detector.
          const canvas = estado.canvas;
          const lectura = await detectarEnFuente(canvas, generacion, respuesta);
          if (lectura.cancelado) return respuesta;
          if (lectura.crudo) return entregarLecturaDirecta(lectura.crudo, respuesta);
          const recorte = await detectarEnRecorte(ROI_MARCO, generacion, respuesta);
          if (recorte.cancelado) return respuesta;
          if (recorte.crudo) return entregarLecturaDirecta(recorte.crudo, respuesta);
        }
        const ahora = Date.now();
        const anterior = estado.candidato;
        const vigente = Boolean(anterior && ahora - anterior.visto <= VIGENCIA_CANDIDATO_MS);
        const confirmadoLectura = vigente ? confirmarCandidato(anterior) : null;
        if (vigente && confirmadoLectura) {
          const confirmado = crearCandidato(anterior, ahora, anterior, confirmadoLectura.calidad);
          estado.candidato = confirmado;
          anotarSenalIndicador(ahora, confirmado.texto, confirmado.calidad, estableCuadro);
          if (intentarLectura(confirmado, ahora, respuesta)) return respuesta;
          publicarIndicador(ahora, estableCuadro, respuesta);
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
          const candidato = crearCandidato(registro, ahora, vigente ? anterior : null);
          estado.candidato = candidato;
          anotarSenalIndicador(ahora, candidato.texto, candidato.calidad, estableCuadro);
          if (intentarLectura(candidato, ahora, respuesta)) return respuesta;
          publicarIndicador(ahora, estableCuadro, respuesta);
          return respuesta;
        }
        // Un cuadro ruidoso no borra el candidato vigente: la vigencia de 2 s
        // decide cuándo soltarlo y la histéresis del indicador conserva el
        // verde solo mientras la última lectura siga siendo confiable. La
        // confirmación fallida no renueva la señal ni el verde.
        if (!vigente) estado.candidato = null;
        const restaurado = await intentarRestauracion(generacion);
        if (estado.generacion !== generacion) {
          respuesta.ejecutado = false;
          respuesta.motivo = "cancelado";
          return respuesta;
        }
        const ahoraRestauracion = Date.now();
        if (restaurado.texto) {
          estado.candidato = null;
          estado.aciertos += 1;
          respuesta.valor = restaurado.texto;
          respuesta.motivo = "lectura";
          respuesta.calidad = restaurado.calidad || 0;
          reiniciarIndicador();
          return respuesta;
        }
        if (restaurado.textoCandidato && restaurado.calidadCandidato >= CALIDAD_PERMANENCIA_VERDE) {
          anotarSenalIndicador(
            ahoraRestauracion,
            restaurado.textoCandidato,
            restaurado.calidadCandidato,
            estableCuadro,
          );
        }
        publicarIndicador(ahoraRestauracion, estableCuadro, respuesta);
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
        calidad: estado.indicador.calidad,
        estadoIndicador: estado.indicador.verde ? "verde" : "rojo",
        estable: estado.establePrevio,
        cuadrosPromediados: estado.cuadrosPromedio,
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
      patronesCode128: PATRONES_TEXTO,
      paradaCode128: PATRON_PARADA,
      transcribir,
      formatosBarras: FORMATOS_BARRAS,
    }),
  };
  if (typeof window !== "undefined") window.EscaneoBarras = api;
})();
