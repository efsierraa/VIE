// Asistente de soporte: se abre desde el botón del menú flotante.
// El estado visible vive en data-* del diálogo y en el DOM; el servidor es la
// única fuente del cupo diario y de las referencias válidas de la wiki.

const dialogoAsistente = document.getElementById("dialogo-asistente");
const URL_ESTADO_ASISTENTE = "/api/asistente/estado";
const URL_PREGUNTA_ASISTENTE = "/api/asistente/pregunta";
const CABECERAS_JSON = { "Content-Type": "application/json" };
function textoSinCobertura() {
  return window.tSeguro("js.asistente.no_cobertura");
}

function textoNoDisponible() {
  return window.tSeguro("js.asistente.no_disponible");
}

function textoDesactivado() {
  return window.tSeguro("js.asistente.desactivado");
}

function textoCupoAgotado() {
  return window.tSeguro("js.asistente.cupo_agotado");
}

function textoAyudaSoporte() {
  return window.tSeguro("js.asistente.ayuda_soporte");
}

function textoPensando() {
  return window.tSeguro("asistente.pensando");
}

function avisoRed() {
  return window.tSeguro("app.sin_conexion");
}

function esPantallaTactil() {
  return Boolean(
    window.matchMedia && window.matchMedia("(pointer: coarse)").matches,
  );
}

function objetoJson(valor) {
  return valor && typeof valor === "object" && !Array.isArray(valor)
    ? valor
    : {};
}

async function leerJsonRespuesta(respuesta) {
  try {
    return await respuesta.json();
  } catch {
    return {};
  }
}

// asistente_markdown.js se carga antes con defer; si el módulo falta, las
// referencias se muestran sin enlace y el texto como párrafo plano.
function urlWikiSegura(valor, base) {
  if (
    !window.VieMarkdown ||
    typeof window.VieMarkdown.urlWikiSegura !== "function"
  )
    return "";
  return window.VieMarkdown.urlWikiSegura(valor, base);
}

function crearMensaje(lista, rol, texto, conMarkdown, baseWiki) {
  const nodo = document.createElement("div");
  nodo.className = `asistente-mensaje asistente-mensaje-${rol}`;
  if (
    conMarkdown &&
    window.VieMarkdown &&
    typeof window.VieMarkdown.renderizar === "function"
  ) {
    nodo.appendChild(window.VieMarkdown.renderizar(texto, baseWiki || ""));
  } else {
    const parrafo = document.createElement("p");
    parrafo.textContent = texto;
    nodo.appendChild(parrafo);
  }
  lista.appendChild(nodo);
  return nodo;
}

function anexarEnlaceSoporte(nodo, texto) {
  nodo.appendChild(document.createTextNode(texto + " "));
  const enlace = document.createElement("a");
  enlace.href = "/soporte";
  enlace.textContent = window.tSeguro("js.asistente.soporte_enlace");
  nodo.appendChild(enlace);
  nodo.appendChild(document.createTextNode("."));
}

function llenarTextoConSoporte(nodo, texto, conEnlace) {
  nodo.textContent = "";
  if (conEnlace) anexarEnlaceSoporte(nodo, texto);
  else nodo.appendChild(document.createTextNode(texto));
}

function crearAvisoSoporte(texto) {
  const aviso = document.createElement("p");
  aviso.className = "asistente-sin-cobertura";
  llenarTextoConSoporte(aviso, texto, true);
  return aviso;
}

function textoEstadoNoDisponible(motivo) {
  if (motivo === "desactivado") return textoDesactivado();
  if (motivo === "cupo_agotado") return textoCupoAgotado();
  return textoNoDisponible();
}

function configurarAsistente(dialogo) {
  if (!dialogo || dialogo.dataset.asistenteConfigurado === "1") return;
  const botonAbrir = document.querySelector(
    'button[aria-controls="dialogo-asistente"]',
  );
  const cerrarX = dialogo.querySelector("#asistente-cerrar-x");
  const cerrarPie = dialogo.querySelector("#asistente-cerrar");
  const form = dialogo.querySelector("#asistente-form");
  const campo = dialogo.querySelector("#asistente-pregunta");
  const enviar = dialogo.querySelector("#asistente-enviar");
  const lista = dialogo.querySelector("#asistente-mensajes");
  const estado = dialogo.querySelector("#asistente-estado");
  const error = dialogo.querySelector("#asistente-error");
  const botonVoz = dialogo.querySelector("#asistente-voz");
  const estadoVoz = dialogo.querySelector("#asistente-voz-estado");
  const entradaFotos = dialogo.querySelector("#asistente-fotos");
  const estadoFotos = dialogo.querySelector("#asistente-fotos-estado");
  const listaFotos = dialogo.querySelector("#asistente-fotos-lista");
  const ayudaFotos = dialogo.querySelector("#asistente-fotos-ayuda");
  const avisoFotos = dialogo.querySelector("#asistente-fotos-aviso");
  const asa = dialogo.querySelector("#asistente-redimensionar");
  if (!botonAbrir || !form || !campo || !enviar || !lista || !estado || !error)
    return;
  dialogo.dataset.asistenteConfigurado = "1";

  let maxFotos = 0;
  let maxBytesFoto = 0;
  let maxBytesFotos = 0;
  let visionDisponible = false;
  let generacionEstado = 0;
  let agregandoFotos = false;
  let fotosSeleccionadas = [];
  let ultimasFotos = [];
  let ultimaPregunta = "";
  let ultimaRespuesta = "";
  let ultimoAviso = "";
  let ultimasReferencias = [];
  let reconocimiento = null;
  let dictando = false;
  let textoBaseVoz = "";
  let ayudaFotosVisible = false;
  let tamanoGuardado = null;
  let tamanoIniciado = false;
  let finArrastre = null;
  let puedeEnviar = true;

  function enfocarCierre() {
    const objetivo = cerrarX || cerrarPie;
    if (objetivo) objetivo.focus({ preventScroll: true });
  }

  function mostrarEstado(texto, conEnlace) {
    llenarTextoConSoporte(estado, texto, conEnlace);
    estado.hidden = false;
  }

  function ocultarEstado() {
    estado.textContent = "";
    estado.hidden = true;
  }

  function mostrarError(texto) {
    ultimoAviso = texto;
    error.textContent = texto;
    error.hidden = false;
  }

  function ocultarError() {
    error.textContent = "";
    error.hidden = true;
  }

  function mensajeDeRespuesta(datos, respaldo) {
    if (typeof datos.mensaje === "string" && datos.mensaje.trim())
      return datos.mensaje.trim();
    if (typeof datos.detail === "string" && datos.detail.trim())
      return datos.detail.trim();
    return respaldo;
  }

  function aplicarCompositor(visible, readOnly, habilitarEnvio) {
    form.hidden = !visible;
    campo.disabled = !visible;
    campo.readOnly = Boolean(readOnly);
    puedeEnviar = Boolean(visible && habilitarEnvio);
    enviar.disabled = !puedeEnviar;
  }

  function bloquearSesionVencida(enfocar, mensaje) {
    dialogo.dataset.estado = "error";
    aplicarCompositor(false, true, false);
    mostrarError(mensaje || window.tSeguro("js.asistente.sesion_expirada"));
    if (enfocar) enfocarCierre();
  }

  function mostrarErrorTemporal(mensaje) {
    dialogo.dataset.estado = "listo";
    aplicarCompositor(true, false, true);
    mostrarError(mensaje);
  }

  function mostrarPensando() {
    const nodo = document.createElement("div");
    nodo.className = "asistente-pensando";
    nodo.setAttribute("role", "status");
    nodo.setAttribute("aria-live", "polite");
    const puntos = document.createElement("span");
    puntos.className = "asistente-puntos";
    puntos.setAttribute("aria-hidden", "true");
    for (let i = 0; i < 3; i += 1)
      puntos.appendChild(document.createElement("span"));
    const texto = document.createElement("span");
    texto.textContent = textoPensando();
    nodo.append(puntos, texto);
    const contenedor = lista.parentNode;
    if (contenedor) {
      const referencia =
        error && error.parentNode === contenedor ? error : null;
      contenedor.insertBefore(nodo, referencia);
    } else {
      lista.appendChild(nodo);
    }
    return nodo;
  }

  function quitarPensando(nodo) {
    if (nodo && nodo.parentNode) nodo.parentNode.removeChild(nodo);
  }

  // --- Fotos adjuntas -----------------------------------------------------

  function formatoMb(bytes) {
    const mb = bytes / (1024 * 1024);
    if (Number.isInteger(mb)) return String(mb);
    const locale =
      typeof window.localeDeIdioma === "function"
        ? window.localeDeIdioma()
        : "es-CO";
    try {
      return new Intl.NumberFormat(locale, {
        minimumFractionDigits: 1,
        maximumFractionDigits: 1,
      }).format(mb);
    } catch {
      const separador = locale.startsWith("en") ? "." : ",";
      return mb.toFixed(1).replace(".", separador);
    }
  }

  function actualizarAyudaFotos() {
    if (!ayudaFotos) return;
    if (!maxFotos || !maxBytesFoto) {
      ayudaFotos.textContent = "";
      ayudaFotos.hidden = true;
      ayudaFotosVisible = false;
      return;
    }
    ayudaFotos.textContent = window.tSeguro("asistente.fotos_ayuda", {
      max: maxFotos,
      max_mb: formatoMb(maxBytesFoto),
    });
    ayudaFotos.hidden = !ayudaFotosVisible;
    if (avisoFotos) avisoFotos.hidden = visionDisponible;
    sincronizarDescripcionFotos();
  }

  function sincronizarDescripcionFotos() {
    if (!entradaFotos) return;
    const ids = [];
    if (ayudaFotos && !ayudaFotos.hidden) ids.push("asistente-fotos-ayuda");
    if (avisoFotos && !avisoFotos.hidden) ids.push("asistente-fotos-aviso");
    if (ids.length)
      entradaFotos.setAttribute("aria-describedby", ids.join(" "));
    else entradaFotos.removeAttribute("aria-describedby");
  }

  function mostrarAyudaFotos() {
    if (!ayudaFotos) return;
    if (!maxFotos || !maxBytesFoto) return;
    ayudaFotosVisible = true;
    ayudaFotos.hidden = false;
    sincronizarDescripcionFotos();
  }

  function ocultarAyudaFotos() {
    if (!ayudaFotos) return;
    ayudaFotosVisible = false;
    ayudaFotos.hidden = true;
    sincronizarDescripcionFotos();
  }

  function mostrarEstadoFotos(texto) {
    if (!estadoFotos) return;
    estadoFotos.textContent = texto || "";
    estadoFotos.hidden = !texto;
  }

  function mostrarEstadoFotosError(texto) {
    mostrarEstadoFotos(texto);
    mostrarAyudaFotos();
  }

  function renderFotos() {
    if (!listaFotos) return;
    listaFotos.textContent = "";
    listaFotos.hidden = !fotosSeleccionadas.length;
    if (fotosSeleccionadas.length) mostrarAyudaFotos();
    else ocultarAyudaFotos();
    fotosSeleccionadas.forEach((foto, indice) => {
      const item = document.createElement("li");
      item.className = "asistente-foto";
      const imagen = document.createElement("img");
      imagen.src = foto.data_url;
      imagen.alt = window.tSeguro("asistente.fotos_vista_previa", {
        nombre: foto.nombre,
      });
      imagen.loading = "lazy";
      const nombre = document.createElement("span");
      nombre.className = "asistente-foto-nombre";
      nombre.textContent = foto.nombre;
      const quitar = document.createElement("button");
      quitar.type = "button";
      quitar.className = "small danger";
      quitar.textContent = window.tSeguro("asistente.fotos_quitar");
      quitar.setAttribute(
        "aria-label",
        window.tSeguro("asistente.fotos_quitar_aria", { nombre: foto.nombre }),
      );
      quitar.addEventListener("click", () => {
        fotosSeleccionadas.splice(indice, 1);
        mostrarEstadoFotos("");
        if (!fotosSeleccionadas.length) ocultarAyudaFotos();
        renderFotos();
      });
      item.append(imagen, nombre, quitar);
      listaFotos.appendChild(item);
    });
  }

  function limpiarFotosSeleccionadas() {
    fotosSeleccionadas = [];
    mostrarEstadoFotos("");
    ocultarAyudaFotos();
    renderFotos();
  }

  function leerDataUrl(archivo) {
    return new Promise((resolve, reject) => {
      const lector = new FileReader();
      lector.onload = () => resolve(String(lector.result || ""));
      lector.onerror = () => reject(new Error("lectura"));
      lector.readAsDataURL(archivo);
    });
  }

  async function agregarFotos(archivos) {
    if (!archivos || !archivos.length) return;
    if (agregandoFotos) {
      mostrarEstadoFotosError(window.tSeguro("asistente.fotos_espera"));
      return;
    }
    if (!maxFotos || !maxBytesFoto) {
      mostrarEstadoFotosError(window.tSeguro("asistente.fotos_invalida"));
      return;
    }
    agregandoFotos = true;
    mostrarEstadoFotos("");
    const tipos = new Set(["image/jpeg", "image/png", "image/webp"]);
    try {
      const candidatos = [];
      let totalCandidatos = fotosSeleccionadas.reduce(
        (suma, foto) => suma + (Number(foto.size) || 0),
        0,
      );
      for (const archivo of archivos) {
        if (fotosSeleccionadas.length + candidatos.length >= maxFotos) {
          mostrarEstadoFotosError(
            window.tSeguro("asistente.fotos_maximo", { max: maxFotos }),
          );
          break;
        }
        if (!tipos.has(archivo.type)) {
          mostrarEstadoFotosError(window.tSeguro("asistente.fotos_tipo"));
          continue;
        }
        if (archivo.size > maxBytesFoto) {
          mostrarEstadoFotosError(
            window.tSeguro("asistente.fotos_tamano", {
              max_mb: formatoMb(maxBytesFoto),
            }),
          );
          continue;
        }
        if (
          maxBytesFotos > 0 &&
          totalCandidatos + archivo.size > maxBytesFotos
        ) {
          mostrarEstadoFotosError(
            window.tSeguro("asistente.fotos_total", {
              max_mb: formatoMb(maxBytesFotos),
            }),
          );
          break;
        }
        candidatos.push(archivo);
        totalCandidatos += archivo.size;
      }
      const lecturas = await Promise.all(
        candidatos.map(async (archivo) => {
          try {
            return {
              archivo,
              dataUrl: await leerDataUrl(archivo),
              error: false,
            };
          } catch {
            return { archivo, dataUrl: "", error: true };
          }
        }),
      );
      for (const lectura of lecturas) {
        const { archivo, dataUrl, error } = lectura;
        if (error || !/^data:image\/(?:jpeg|png|webp);base64,/i.test(dataUrl)) {
          mostrarEstadoFotosError(window.tSeguro("asistente.fotos_invalida"));
          continue;
        }
        fotosSeleccionadas.push({
          nombre: archivo.name || `foto-${fotosSeleccionadas.length + 1}`,
          mime: archivo.type,
          size: archivo.size,
          data_url: dataUrl,
        });
        renderFotos();
      }
    } finally {
      agregandoFotos = false;
    }
  }

  // --- Entrada por voz (Web Speech API) ----------------------------------

  function mostrarEstadoVoz(texto) {
    if (!estadoVoz) return;
    estadoVoz.textContent = texto || "";
    estadoVoz.hidden = !texto;
  }

  function idiomaReconocimiento() {
    if (typeof window.localeDeIdioma === "function")
      return window.localeDeIdioma();
    return "es-CO";
  }

  function actualizarBotonVoz(activo) {
    if (!botonVoz) return;
    const etiqueta = window.tSeguro(
      activo ? "asistente.voz_detener" : "asistente.voz_activar",
    );
    botonVoz.setAttribute("aria-label", etiqueta);
    botonVoz.title = etiqueta;
    botonVoz.setAttribute("aria-pressed", activo ? "true" : "false");
    botonVoz.dataset.dictando = activo ? "true" : "false";
  }

  function detenerDictado(mostrarMensaje) {
    if (reconocimiento && dictando) {
      try {
        reconocimiento.stop();
      } catch {
        // El navegador puede haber terminado el reconocimiento por su cuenta.
      }
    }
    dictando = false;
    actualizarBotonVoz(false);
    if (mostrarMensaje)
      mostrarEstadoVoz(window.tSeguro("asistente.voz_detenido"));
  }

  function configurarVoz() {
    if (!botonVoz) return;
    const Reconocimiento =
      window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Reconocimiento) {
      botonVoz.disabled = true;
      botonVoz.dataset.dictando = "false";
      const mensaje = window.tSeguro("asistente.voz_no_disponible");
      botonVoz.setAttribute("aria-label", mensaje);
      botonVoz.title = mensaje;
      mostrarEstadoVoz(mensaje);
      return;
    }
    botonVoz.addEventListener("click", () => {
      if (dictando) {
        detenerDictado(true);
        return;
      }
      if (!reconocimiento) {
        reconocimiento = new Reconocimiento();
        reconocimiento.continuous = true;
        reconocimiento.interimResults = false;
        reconocimiento.onstart = () => {
          dictando = true;
          actualizarBotonVoz(true);
          mostrarEstadoVoz(window.tSeguro("asistente.voz_escuchando"));
        };
        reconocimiento.onresult = (evento) => {
          let dictado = "";
          for (let i = 0; i < evento.results.length; i += 1) {
            if (evento.results[i].isFinal)
              dictado += evento.results[i][0].transcript;
          }
          dictado = dictado.trim();
          if (!dictado) return;
          const base = textoBaseVoz;
          const unido = [base, dictado].filter(Boolean).join(" ");
          campo.value =
            campo.maxLength > 0
              ? window.recortarTexto(unido, campo.maxLength)
              : unido;
          mostrarEstadoVoz(window.tSeguro("asistente.voz_listo"));
        };
        reconocimiento.onerror = (evento) => {
          dictando = false;
          actualizarBotonVoz(false);
          const codigo =
            evento && typeof evento.error === "string" ? evento.error : "";
          if (codigo === "not-allowed" || codigo === "service-not-allowed") {
            mostrarEstadoVoz(window.tSeguro("asistente.voz_denegado"));
          } else {
            mostrarEstadoVoz(window.tSeguro("asistente.voz_error"));
          }
        };
        reconocimiento.onend = () => {
          dictando = false;
          actualizarBotonVoz(false);
        };
      }
      textoBaseVoz = campo.value.trim();
      // El locale de voz coincide hoy con LOCALES; si cambia la variante
      // regional de la interfaz, ajustar este mapeo junto con i18n_base.js.
      reconocimiento.lang = idiomaReconocimiento();
      try {
        reconocimiento.start();
      } catch {
        dictando = false;
        actualizarBotonVoz(false);
        mostrarEstadoVoz(window.tSeguro("asistente.voz_error"));
      }
    });
  }

  // --- Redimensionado en escritorio ---------------------------------------

  // Mantener en sincronía con `dialog.dialogo-asistente` en style.css
  // (width min(34rem), height min(40rem), max alto/áncho del viewport).
  const CLAVE_TAMANO_ASISTENTE = "vie-asistente-tamano";
  const MIN_ANCHO_ASISTENTE = 320;
  const MIN_ALTO_ASISTENTE = 360;
  const MAX_ANCHO_ASISTENTE = 960;
  const PASO_TAMANO = 16;
  const PASO_TAMANO_GRANDE = 48;

  function esRedimensionable() {
    return !esPantallaTactil() && window.innerWidth > 560;
  }

  function limitesTamano() {
    const maxAncho = Math.max(
      0,
      Math.min(MAX_ANCHO_ASISTENTE, window.innerWidth - 32),
    );
    const maxAlto = Math.max(0, window.innerHeight - 32);
    return {
      minAncho: Math.min(MIN_ANCHO_ASISTENTE, maxAncho),
      maxAncho,
      minAlto: Math.min(MIN_ALTO_ASISTENTE, maxAlto),
      maxAlto,
    };
  }

  function limitarValor(valor, minimo, maximo) {
    return Math.min(Math.max(valor, minimo), maximo);
  }

  function leerTamanoGuardado() {
    try {
      const bruto = window.localStorage.getItem(CLAVE_TAMANO_ASISTENTE);
      if (!bruto) return null;
      const datos = JSON.parse(bruto);
      if (
        !datos ||
        !Number.isFinite(datos.ancho) ||
        !Number.isFinite(datos.alto)
      )
        return null;
      return { ancho: datos.ancho, alto: datos.alto };
    } catch {
      return null;
    }
  }

  function guardarTamano(ancho, alto) {
    try {
      window.localStorage.setItem(
        CLAVE_TAMANO_ASISTENTE,
        JSON.stringify({ ancho: Math.round(ancho), alto: Math.round(alto) }),
      );
    } catch {
      // El navegador puede bloquear localStorage; el tamaño sigue en memoria.
    }
  }

  function borrarTamanoGuardado() {
    try {
      window.localStorage.removeItem(CLAVE_TAMANO_ASISTENTE);
    } catch {
      // Sin almacenamiento disponible, el tamaño se restablece en esta sesión.
    }
  }

  function aplicarTamano(ancho, alto, persistir) {
    const limites = limitesTamano();
    const anchoFinal = Math.round(
      limitarValor(ancho, limites.minAncho, limites.maxAncho),
    );
    const altoFinal = Math.round(
      limitarValor(alto, limites.minAlto, limites.maxAlto),
    );
    tamanoGuardado = { ancho: anchoFinal, alto: altoFinal };
    dialogo.style.width = `${anchoFinal}px`;
    dialogo.style.height = `${altoFinal}px`;
    if (persistir) guardarTamano(anchoFinal, altoFinal);
  }

  function restablecerTamano() {
    tamanoGuardado = null;
    tamanoIniciado = true;
    dialogo.style.width = "";
    dialogo.style.height = "";
    borrarTamanoGuardado();
  }

  function sincronizarTamano() {
    if (!tamanoIniciado) {
      tamanoGuardado = leerTamanoGuardado();
      tamanoIniciado = true;
    }
    if (!esRedimensionable()) {
      dialogo.style.width = "";
      dialogo.style.height = "";
      return;
    }
    if (tamanoGuardado)
      aplicarTamano(tamanoGuardado.ancho, tamanoGuardado.alto, false);
  }

  function configurarAsa() {
    if (!asa) return;
    asa.addEventListener("pointerdown", (evento) => {
      if (
        evento.button !== 0 ||
        evento.pointerType === "touch" ||
        !esRedimensionable()
      )
        return;
      evento.preventDefault();
      const rect = dialogo.getBoundingClientRect();
      const inicio = {
        id: evento.pointerId,
        x: evento.clientX,
        y: evento.clientY,
        ancho: rect.width,
        alto: rect.height,
      };
      const mover = (movimiento) => {
        if (movimiento.pointerId !== inicio.id) return;
        if (!esRedimensionable()) {
          terminar(false);
          return;
        }
        movimiento.preventDefault();
        aplicarTamano(
          inicio.ancho + (movimiento.clientX - inicio.x),
          inicio.alto + (movimiento.clientY - inicio.y),
          false,
        );
      };
      const terminar = (persistir) => {
        window.removeEventListener("pointermove", mover);
        window.removeEventListener("pointerup", soltar);
        window.removeEventListener("pointercancel", soltar);
        try {
          asa.releasePointerCapture(inicio.id);
        } catch {
          // La captura pudo no haberse concedido o ya estar liberada.
        }
        finArrastre = null;
        if (persistir && esRedimensionable() && tamanoGuardado) {
          const limites = limitesTamano();
          const ancho = Math.round(
            limitarValor(
              tamanoGuardado.ancho,
              limites.minAncho,
              limites.maxAncho,
            ),
          );
          const alto = Math.round(
            limitarValor(tamanoGuardado.alto, limites.minAlto, limites.maxAlto),
          );
          tamanoGuardado = { ancho, alto };
          guardarTamano(ancho, alto);
        }
      };
      const soltar = (fin) => {
        if (fin.pointerId !== inicio.id) return;
        terminar(true);
      };
      if (finArrastre) finArrastre(false);
      finArrastre = terminar;
      window.addEventListener("pointermove", mover);
      window.addEventListener("pointerup", soltar);
      window.addEventListener("pointercancel", soltar);
      try {
        asa.setPointerCapture(evento.pointerId);
      } catch {
        // La captura es opcional; los listeners de window siguen recibiendo el arrastre.
      }
    });
    dialogo.addEventListener("close", () => {
      if (finArrastre) finArrastre(true);
    });
    asa.addEventListener("keydown", (evento) => {
      const claves = [
        "ArrowLeft",
        "ArrowRight",
        "ArrowUp",
        "ArrowDown",
        "Home",
      ];
      if (!claves.includes(evento.key) || !esRedimensionable()) return;
      evento.preventDefault();
      if (evento.key === "Home") {
        restablecerTamano();
        return;
      }
      const rect = dialogo.getBoundingClientRect();
      const paso = evento.shiftKey ? PASO_TAMANO_GRANDE : PASO_TAMANO;
      let ancho = rect.width;
      let alto = rect.height;
      if (evento.key === "ArrowRight") ancho += paso;
      if (evento.key === "ArrowLeft") ancho -= paso;
      if (evento.key === "ArrowDown") alto += paso;
      if (evento.key === "ArrowUp") alto -= paso;
      aplicarTamano(ancho, alto, true);
    });
  }

  // --- Estado y respuestas ------------------------------------------------

  function aplicarEstado(datos, opciones = {}) {
    ocultarError();
    const motivo = typeof datos.motivo === "string" ? datos.motivo : "";
    const disponible = Boolean(datos.disponible);
    if (typeof datos.wiki_url_base === "string" && datos.wiki_url_base.trim()) {
      dialogo.dataset.wikiUrlBase = datos.wiki_url_base.trim();
    }
    if (Number.isInteger(datos.max_pregunta) && datos.max_pregunta > 0) {
      campo.maxLength = datos.max_pregunta;
    }
    if (Number.isInteger(datos.max_fotos) && datos.max_fotos > 0) {
      maxFotos = datos.max_fotos;
    }
    if (Number.isInteger(datos.max_bytes_foto) && datos.max_bytes_foto > 0) {
      maxBytesFoto = datos.max_bytes_foto;
    }
    if (Number.isInteger(datos.max_bytes_fotos) && datos.max_bytes_fotos > 0) {
      maxBytesFotos = datos.max_bytes_fotos;
    }
    visionDisponible = Boolean(datos.vision_disponible);
    actualizarAyudaFotos();
    dialogo.dataset.estado = disponible ? "listo" : motivo || "no_disponible";
    const enfocar = opciones.enfocar !== false;
    if (!disponible) {
      const texto = textoEstadoNoDisponible(motivo);
      ultimoAviso = texto;
      const conservar =
        opciones.conservarCompositor === true || motivo === "cupo_agotado";
      aplicarCompositor(conservar, true, false);
      mostrarEstado(texto, true);
      if (enfocar) enfocarCierre();
      return;
    }
    ultimoAviso = "";
    aplicarCompositor(true, false, true);
    ocultarEstado();
    if (enfocar) {
      if (esPantallaTactil()) enfocarCierre();
      else campo.focus({ preventScroll: true });
    }
  }

  async function cargarEstado() {
    const generacion = ++generacionEstado;
    dialogo.dataset.estado = "cargando";
    ocultarEstado();
    ocultarError();
    let respuesta;
    try {
      respuesta = await fetch(URL_ESTADO_ASISTENTE);
    } catch {
      if (generacion !== generacionEstado) return;
      dialogo.dataset.estado = "error";
      aplicarCompositor(false, true, false);
      mostrarError(avisoRed());
      enfocarCierre();
      return;
    }
    const datos = objetoJson(await leerJsonRespuesta(respuesta));
    if (generacion !== generacionEstado) return;
    if (respuesta.status === 401) {
      bloquearSesionVencida(
        true,
        mensajeSesionReemplazada(
          respuesta,
          datos,
          "js.asistente.sesion_expirada",
        ),
      );
      return;
    }
    if (!respuesta.ok) {
      dialogo.dataset.estado = "error";
      aplicarCompositor(false, true, false);
      mostrarError(
        mensajeDeRespuesta(datos, window.tSeguro("js.asistente.estado_error")),
      );
      enfocarCierre();
      return;
    }
    aplicarEstado(datos);
  }

  function agregarImagenesRespuesta(nodo, datos) {
    const imagenes = Array.isArray(datos.imagenes) ? datos.imagenes : [];
    const validas = [];
    const patronImagen =
      /^\/api\/asistente\/imagen\/[A-Za-z0-9][A-Za-z0-9._-]{0,80}\.(png|jpe?g|webp)$/i;
    imagenes.forEach((imagen) => {
      if (!imagen || typeof imagen !== "object") return;
      const url = typeof imagen.url === "string" ? imagen.url.trim() : "";
      if (!patronImagen.test(url)) {
        console.warn("asistente_imagen_url_invalida", url);
        return;
      }
      const alt =
        typeof imagen.alt === "string" && imagen.alt.trim()
          ? imagen.alt.trim()
          : window.tSeguro("base.imagen_ampliada");
      validas.push({ url, alt });
    });
    if (!validas.length) return;
    const galeria = document.createElement("div");
    galeria.className = "asistente-imagenes";
    validas.forEach(({ url, alt }) => {
      const boton = document.createElement("button");
      boton.type = "button";
      boton.className = "asistente-imagen-ampliar";
      boton.dataset.ampliarImagen = "";
      boton.dataset.imagenAlt = alt;
      boton.dataset.imagenZoom = "1";
      boton.setAttribute(
        "aria-label",
        window.tSeguro("js.asistente.ampliar_imagen", { alt }),
      );
      const imagen = document.createElement("img");
      imagen.src = url;
      imagen.alt = alt;
      imagen.loading = "lazy";
      boton.appendChild(imagen);
      const pista = document.createElement("span");
      pista.className = "asistente-imagen-ampliar-texto";
      pista.setAttribute("aria-hidden", "true");
      pista.textContent = `⤢ ${window.tSeguro("base.ampliar_imagen")}`;
      boton.appendChild(pista);
      galeria.appendChild(boton);
    });
    nodo.appendChild(galeria);
  }

  function agregarAvisoFotos(nodo, datos) {
    if (typeof datos.aviso_fotos !== "string" || !datos.aviso_fotos.trim())
      return;
    const aviso = document.createElement("p");
    aviso.className = "hint";
    aviso.textContent = datos.aviso_fotos.trim();
    nodo.appendChild(aviso);
  }

  function agregarRespuesta(respuesta) {
    const datos = objetoJson(respuesta);
    const referencias = Array.isArray(datos.referencias)
      ? datos.referencias
      : [];
    const baseWiki = dialogo.dataset.wikiUrlBase || "";
    const validas = [];
    referencias.forEach((referencia) => {
      if (!referencia || typeof referencia !== "object") return;
      const titulo =
        typeof referencia.titulo === "string" && referencia.titulo.trim()
          ? referencia.titulo.trim()
          : typeof referencia.slug === "string"
            ? referencia.slug.trim()
            : "";
      if (!titulo) return;
      if (
        !baseWiki ||
        !window.VieMarkdown ||
        typeof window.VieMarkdown.urlWikiSegura !== "function"
      ) {
        validas.push({ url: "", titulo });
        return;
      }
      const url = urlWikiSegura(referencia.url, baseWiki);
      if (url) validas.push({ url, titulo });
    });
    const sinCobertura = Boolean(datos.sin_cobertura);
    const texto =
      typeof datos.texto === "string" && datos.texto.trim()
        ? datos.texto.trim()
        : "";
    const textoFinal = sinCobertura
      ? textoSinCobertura()
      : texto || textoSinCobertura();
    const nodo = crearMensaje(
      lista,
      "asistente",
      textoFinal,
      !sinCobertura && Boolean(texto),
      dialogo.dataset.wikiUrlBase || "",
    );
    if (sinCobertura) {
      nodo.appendChild(crearAvisoSoporte(textoAyudaSoporte()));
      agregarAvisoFotos(nodo, datos);
      return nodo;
    }
    agregarAvisoFotos(nodo, datos);
    agregarImagenesRespuesta(nodo, datos);
    if (!validas.length) return nodo;
    const ul = document.createElement("ul");
    ul.className = "asistente-referencias";
    ul.setAttribute(
      "aria-label",
      window.tSeguro("js.asistente.referencias_aria"),
    );
    validas.forEach((referencia) => {
      const item = document.createElement("li");
      if (referencia.url) {
        const enlace = document.createElement("a");
        enlace.href = referencia.url;
        enlace.target = "_blank";
        enlace.rel = "noopener noreferrer";
        enlace.textContent = referencia.titulo;
        item.appendChild(enlace);
      } else {
        item.textContent = referencia.titulo;
      }
      ul.appendChild(item);
    });
    nodo.appendChild(ul);
    return nodo;
  }

  function llevarRespuestaAVista(nodo) {
    if (!nodo) return;
    const destino = Math.max(
      lista.scrollTop +
        nodo.getBoundingClientRect().top -
        lista.getBoundingClientRect().top,
      0,
    );
    const reducido =
      window.matchMedia &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (typeof lista.scrollTo === "function") {
      lista.scrollTo({ top: destino, behavior: reducido ? "auto" : "smooth" });
    } else {
      lista.scrollTop = destino;
    }
  }

  function terminarEnvio() {
    dialogo.dataset.enviando = "0";
    form.removeAttribute("aria-busy");
    enviar.disabled = !puedeEnviar;
  }

  function bloquearPorCupo() {
    aplicarEstado(
      { disponible: false, motivo: "cupo_agotado" },
      { conservarCompositor: true, enfocar: false },
    );
  }

  function prepararHandoff(payload) {
    const pregunta = campo.value.trim() || ultimaPregunta;
    const errorVisible = !error.hidden ? error.textContent.trim() : "";
    const estadoVisible = !estado.hidden ? estado.textContent.trim() : "";
    const respuesta =
      errorVisible || ultimoAviso || estadoVisible || ultimaRespuesta;
    const fotos = fotosSeleccionadas.length ? fotosSeleccionadas : ultimasFotos;
    if (!window.VieHandoff) return null;
    return window.VieHandoff.construirPayload({
      idioma: window.VIE_IDIOMA || document.documentElement.lang || "es",
      pregunta: payload && payload.pregunta ? payload.pregunta : pregunta,
      respuesta: payload && payload.respuesta ? payload.respuesta : respuesta,
      referencias:
        payload && payload.referencias
          ? payload.referencias
          : ultimasReferencias,
      fotos,
    });
  }

  function abrir() {
    if (typeof cerrarMenuFlotante === "function") cerrarMenuFlotante();
    if (!dialogo.open) dialogo.showModal();
    sincronizarTamano();
    enfocarCierre();
    cargarEstado();
  }

  botonAbrir.addEventListener("click", abrir);
  if (cerrarX) cerrarX.addEventListener("click", () => dialogo.close());
  if (cerrarPie) cerrarPie.addEventListener("click", () => dialogo.close());
  dialogo.addEventListener("close", () => {
    detenerDictado(false);
    const toggle = document.getElementById("menu-toggle");
    const destino = toggle && toggle.isConnected ? toggle : botonAbrir;
    if (destino && destino.isConnected) destino.focus({ preventScroll: true });
  });
  dialogo.addEventListener("click", (evento) => {
    if (!evento.target || typeof evento.target.closest !== "function") return;
    const enlace = evento.target.closest('a[href="/soporte"]');
    if (!enlace || !dialogo.contains(enlace)) return;
    if (
      evento.defaultPrevented ||
      evento.button !== 0 ||
      evento.metaKey ||
      evento.ctrlKey ||
      evento.shiftKey ||
      evento.altKey
    )
      return;
    if (!window.VieHandoff) return;
    const payload = prepararHandoff(null);
    if (!payload) return;
    const resultado = window.VieHandoff.guardar(payload);
    if (resultado === "error") {
      mostrarError(window.tSeguro("js.asistente.handoff_error"));
    }
  });

  if (entradaFotos) {
    entradaFotos.addEventListener("change", async (evento) => {
      const archivos = Array.from(evento.target.files || []);
      evento.target.value = "";
      await agregarFotos(archivos);
    });
  }
  configurarVoz();
  configurarAsa();
  sincronizarTamano();
  sincronizarDescripcionFotos();
  function manejarResize() {
    if (!dialogo.isConnected) {
      window.removeEventListener("resize", manejarResize);
      return;
    }
    if (dialogo.open) sincronizarTamano();
  }
  window.addEventListener("resize", manejarResize);
  window.addEventListener(
    "pagehide",
    () => {
      window.removeEventListener("resize", manejarResize);
    },
    { once: true },
  );

  campo.addEventListener("keydown", (evento) => {
    if (
      evento.key !== "Enter" ||
      evento.shiftKey ||
      evento.isComposing ||
      evento.keyCode === 229
    ) {
      return;
    }
    evento.preventDefault();
    if (typeof form.requestSubmit === "function") form.requestSubmit();
    else
      form.dispatchEvent(
        new Event("submit", { cancelable: true, bubbles: true }),
      );
  });

  form.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    if (dialogo.dataset.enviando === "1") return;
    if (dialogo.dataset.estado !== "listo") {
      if (
        [
          "error",
          "cargando",
          "cupo_agotado",
          "desactivado",
          "no_disponible",
        ].includes(dialogo.dataset.estado)
      ) {
        await cargarEstado();
      }
      return;
    }
    const pregunta = campo.value.trim();
    if (!pregunta) {
      campo.focus();
      return;
    }
    if (campo.maxLength > 0 && pregunta.length > campo.maxLength) {
      mostrarError(
        window.tSeguro("js.asistente.pregunta_larga", { max: campo.maxLength }),
      );
      return;
    }
    ocultarError();
    const fotosEnviadas = fotosSeleccionadas.slice();
    ultimaPregunta = pregunta;
    ultimaRespuesta = "";
    ultimasReferencias = [];
    ultimasFotos = fotosEnviadas.slice();
    ultimoAviso = "";
    dialogo.dataset.enviando = "1";
    form.setAttribute("aria-busy", "true");
    enviar.disabled = true;
    let pensando = null;
    try {
      crearMensaje(lista, "usuario", pregunta, false);
      pensando = mostrarPensando();
      let respuesta;
      try {
        respuesta = await fetch(URL_PREGUNTA_ASISTENTE, {
          method: "POST",
          headers: CABECERAS_JSON,
          body: JSON.stringify({
            pregunta,
            fotos: fotosEnviadas.map((foto) => ({
              data_url: foto.data_url,
              nombre: foto.nombre,
            })),
          }),
        });
      } catch {
        mostrarErrorTemporal(avisoRed());
        return;
      }
      const datos = objetoJson(await leerJsonRespuesta(respuesta));
      if (respuesta.status === 401) {
        bloquearSesionVencida(
          false,
          mensajeSesionReemplazada(
            respuesta,
            datos,
            "js.asistente.sesion_expirada",
          ),
        );
        return;
      }
      if (!respuesta.ok) {
        const motivo = typeof datos.motivo === "string" ? datos.motivo : "";
        const mensaje = mensajeDeRespuesta(
          datos,
          window.tSeguro("js.asistente.envio_error"),
        );
        if (
          motivo === "cupo_agotado" ||
          (respuesta.status === 429 && !motivo)
        ) {
          bloquearPorCupo();
          return;
        }
        if (motivo === "desactivado" || motivo === "sin_api_key") {
          const actual = objetoJson(datos.estado);
          aplicarEstado(
            Object.keys(actual).length ? actual : { disponible: false, motivo },
            { enfocar: false },
          );
          return;
        }
        mostrarErrorTemporal(mensaje);
        return;
      }
      const respuestaObj = objetoJson(datos.respuesta);
      if (
        typeof respuestaObj.texto !== "string" &&
        typeof respuestaObj.sin_cobertura !== "boolean"
      ) {
        mostrarErrorTemporal(
          window.tSeguro("js.asistente.respuesta_incompleta"),
        );
        return;
      }
      ultimaRespuesta =
        typeof respuestaObj.texto === "string" ? respuestaObj.texto.trim() : "";
      ultimasReferencias = Array.isArray(respuestaObj.referencias)
        ? respuestaObj.referencias
        : [];
      ultimoAviso = "";
      const respuestaNueva = agregarRespuesta(respuestaObj);
      campo.value = "";
      limpiarFotosSeleccionadas();
      const estadoNuevo = objetoJson(datos.estado);
      if (estadoNuevo.disponible === false) {
        aplicarEstado(estadoNuevo, { enfocar: false });
        if (typeof datos.mensaje === "string" && datos.mensaje.trim()) {
          mostrarError(datos.mensaje.trim());
        }
      } else {
        dialogo.dataset.estado = "listo";
        aplicarCompositor(true, false, true);
      }
      llevarRespuestaAVista(respuestaNueva);
    } catch {
      mostrarErrorTemporal(window.tSeguro("js.asistente.envio_error"));
    } finally {
      if (pensando) quitarPensando(pensando);
      terminarEnvio();
    }
  });
}

if (dialogoAsistente) configurarAsistente(dialogoAsistente);
