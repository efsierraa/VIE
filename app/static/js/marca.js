// Marca visual: vista previa local de tema y logo antes de guardar.
// La validación del cliente es solo respuesta inmediata; el servidor revalida
// tipo real, píxeles, tamaño y re-codifica a PNG. Requiere i18n_base.js
// (tSeguro); los helpers de aviso de app.js se usan si están disponibles.
(() => {
  const TIPOS = new Set(["image/png", "image/jpeg", "image/webp"]);
  const MAX_BYTES = 2 * 1024 * 1024;
  const MAX_PIXELES = 4_000_000;
  const VALOR_HEREDAR = "__heredar__";
  const CLAVE_AVISO_MARCA = "vie_marca_aviso";
  const MAX_ANCHO_PREVIA = 256;
  const MAX_ALTO_PREVIA = 64;

  function recordarAvisoMarca(id, texto) {
    if (!texto) return false;
    try {
      sessionStorage.setItem(CLAVE_AVISO_MARCA, JSON.stringify({ id, texto }));
      return true;
    } catch (error) {
      return false;
    }
  }

  function mostrarAvisoMarcaPendiente() {
    let dato;
    try {
      const crudo = sessionStorage.getItem(CLAVE_AVISO_MARCA);
      if (!crudo) return;
      sessionStorage.removeItem(CLAVE_AVISO_MARCA);
      dato = JSON.parse(crudo);
    } catch (error) {
      return;
    }
    if (!dato || typeof dato.id !== "string" || typeof dato.texto !== "string")
      return;
    if (!/^marca-[a-z0-9-]+$/.test(dato.id)) return;
    if (!document.getElementById(`${dato.id}-aviso`)) return;
    if (typeof avisarEnPagina === "function")
      avisarEnPagina(`${dato.id}-aviso`, dato.texto);
    else mensaje(dato.id, dato.texto);
  }

  function mensaje(id, texto, error = false) {
    const nodo = document.getElementById(`${id}-aviso`);
    if (!nodo) return;
    nodo.className = `alert ${error ? "error" : "ok"}`;
    nodo.textContent = texto;
    nodo.hidden = false;
  }

  function logoInicialVisible(previa, quitar) {
    const base = previa.querySelector("[data-marca-previa-logo]");
    const heredado = previa.querySelector("[data-marca-previa-heredado]");
    const nueva = previa.querySelector("[data-marca-previa-nueva]");
    const texto = previa.querySelector("[data-marca-previa-texto]");
    if (!base || !nueva || !texto) return;
    nueva.hidden = true;
    const tiene = previa.dataset.tieneLogo === "1";
    const quitarMarcado = Boolean(quitar && quitar.checked);
    const ocultarBase = quitarMarcado || !tiene;
    base.hidden = ocultarBase;
    const mostrarHeredado = Boolean(quitarMarcado && heredado);
    if (heredado) heredado.hidden = !mostrarHeredado;
    const ocultarTexto = !ocultarBase || mostrarHeredado;
    texto.classList.toggle("solo-lector", ocultarTexto);
  }

  function dibujarLogoArchivo(previa, sonda) {
    const base = previa.querySelector("[data-marca-previa-logo]");
    const heredado = previa.querySelector("[data-marca-previa-heredado]");
    const nueva = previa.querySelector("[data-marca-previa-nueva]");
    const texto = previa.querySelector("[data-marca-previa-texto]");
    if (!base || !nueva || !texto) return false;
    try {
      const escala = Math.min(
        1,
        MAX_ANCHO_PREVIA / sonda.naturalWidth,
        MAX_ALTO_PREVIA / sonda.naturalHeight,
      );
      nueva.width = Math.max(1, Math.round(sonda.naturalWidth * escala));
      nueva.height = Math.max(1, Math.round(sonda.naturalHeight * escala));
      const ctx = nueva.getContext("2d");
      if (!ctx) return false;
      ctx.drawImage(sonda, 0, 0, nueva.width, nueva.height);
      base.hidden = true;
      if (heredado) heredado.hidden = true;
      nueva.hidden = false;
      texto.classList.add("solo-lector");
      return true;
    } catch (error) {
      return false;
    }
  }

  function temaPrevia(previa, select) {
    const elegido =
      select && select.value && select.value !== VALOR_HEREDAR
        ? select.value
        : "";
    previa.dataset.tema = elegido || previa.dataset.temaHeredado || "vie";
  }

  function tipoAceptado(archivo) {
    if (archivo.type) return TIPOS.has(archivo.type);
    return /\.(png|jpe?g|webp)$/i.test(archivo.name || "");
  }

  document.querySelectorAll("[data-marca-form]").forEach((form) => {
    const id = form.dataset.id || "";
    const previa = form.querySelector("[data-marca-previa]");
    const select = form.querySelector("select[name=tema]");
    const archivo = form.querySelector("input[name=archivo]");
    const quitar = form.querySelector("input[name=quitar_logo]");
    const boton = form.querySelector("button[type=submit]");
    if (!id || !previa || !select || !archivo || !form.dataset.endpoint) return;

    let urlArchivo = null;
    let enviando = false;
    let sondaId = 0;
    let archivoValido = true;
    let temporizadorSonda = null;

    const liberarArchivo = () => {
      clearTimeout(temporizadorSonda);
      temporizadorSonda = null;
      if (urlArchivo) {
        URL.revokeObjectURL(urlArchivo);
        urlArchivo = null;
      }
    };

    const restaurarLogo = () => logoInicialVisible(previa, quitar);

    select.addEventListener("change", () => {
      if (enviando) return;
      temaPrevia(previa, select);
    });
    temaPrevia(previa, select);

    if (quitar) {
      quitar.addEventListener("change", () => {
        if (enviando) return;
        sondaId += 1;
        archivoValido = true;
        if (boton) boton.disabled = false;
        if (quitar.checked) {
          archivo.value = "";
          liberarArchivo();
          logoInicialVisible(previa, quitar);
        } else {
          liberarArchivo();
          restaurarLogo();
        }
        if (typeof ocultarAviso === "function") ocultarAviso(`${id}-aviso`);
      });
    }

    archivo.addEventListener("change", () => {
      if (enviando) return;
      if (typeof ocultarAviso === "function") ocultarAviso(`${id}-aviso`);
      sondaId += 1;
      const miSonda = sondaId;
      liberarArchivo();
      archivoValido = true;
      if (boton) boton.disabled = false;
      const file = archivo.files && archivo.files[0];
      if (!file) {
        restaurarLogo();
        return;
      }
      if (!tipoAceptado(file)) {
        archivo.value = "";
        restaurarLogo();
        mensaje(id, window.tSeguro("js.marca.archivo_tipo"), true);
        return;
      }
      if (file.size > MAX_BYTES) {
        archivo.value = "";
        restaurarLogo();
        mensaje(id, window.tSeguro("js.marca.archivo_grande"), true);
        return;
      }
      archivoValido = false;
      urlArchivo = URL.createObjectURL(file);
      const sonda = new Image();
      temporizadorSonda = setTimeout(() => {
        if (miSonda !== sondaId) return;
        sondaId += 1;
        archivo.value = "";
        archivoValido = true;
        liberarArchivo();
        restaurarLogo();
        mensaje(id, window.tSeguro("js.marca.archivo_tipo"), true);
      }, 5000);
      sonda.onload = () => {
        if (miSonda !== sondaId) return;
        clearTimeout(temporizadorSonda);
        temporizadorSonda = null;
        if (sonda.naturalWidth * sonda.naturalHeight > MAX_PIXELES) {
          archivo.value = "";
          archivoValido = true;
          liberarArchivo();
          restaurarLogo();
          mensaje(id, window.tSeguro("js.marca.archivo_pixeles"), true);
          return;
        }
        if (!dibujarLogoArchivo(previa, sonda)) {
          archivo.value = "";
          archivoValido = true;
          liberarArchivo();
          restaurarLogo();
          mensaje(id, window.tSeguro("js.marca.archivo_tipo"), true);
          return;
        }
        if (quitar) quitar.checked = false;
        archivoValido = true;
      };
      sonda.onerror = () => {
        if (miSonda !== sondaId) return;
        clearTimeout(temporizadorSonda);
        temporizadorSonda = null;
        archivo.value = "";
        archivoValido = true;
        liberarArchivo();
        restaurarLogo();
        mensaje(id, window.tSeguro("js.marca.archivo_tipo"), true);
      };
      sonda.src = urlArchivo;
    });

    form.addEventListener("submit", async (evento) => {
      evento.preventDefault();
      if (enviando) return;
      enviando = true;
      if (typeof ocultarAviso === "function") ocultarAviso(`${id}-aviso`);
      const file = archivo.files && archivo.files[0];
      if (file && !archivoValido) {
        mensaje(id, window.tSeguro("js.marca.archivo_procesando"), true);
        enviando = false;
        return;
      }
      if (file && (!tipoAceptado(file) || file.size > MAX_BYTES)) {
        const texto = !tipoAceptado(file)
          ? window.tSeguro("js.marca.archivo_tipo")
          : window.tSeguro("js.marca.archivo_grande");
        mensaje(id, texto, true);
        enviando = false;
        return;
      }
      const datos = new FormData();
      datos.append("tema", select.value);
      if (quitar && quitar.checked) datos.append("quitar_logo", "1");
      if (file && !(quitar && quitar.checked)) datos.append("archivo", file);
      const controles = [select, archivo];
      if (quitar) controles.push(quitar);
      controles.forEach((control) => {
        control.disabled = true;
      });
      if (boton) {
        boton.disabled = true;
        boton.setAttribute("aria-busy", "true");
      }
      try {
        const r = await fetch(form.dataset.endpoint || "", {
          method: "POST",
          body: datos,
        });
        const j = (await leerJson(r)) || {};
        if (r.ok && j.ok) {
          const texto = window.tSeguro("js.marca.guardada");
          archivo.value = "";
          archivoValido = true;
          liberarArchivo();
          if (recordarAvisoMarca(id, texto)) {
            if (typeof recordarDestino === "function")
              recordarDestino(`#${id}`);
            location.reload();
            return;
          }
          if (typeof avisarEnPagina === "function")
            avisarEnPagina(`${id}-aviso`, texto);
          else mensaje(id, texto);
          return;
        }
        const detalle = typeof j.detail === "string" ? j.detail.trim() : "";
        mensaje(
          id,
          detalle ||
            window.tSeguro(
              r.ok ? "js.marca.sin_confirmar" : "js.marca.error_guardar",
            ),
          true,
        );
      } catch (error) {
        console.error("guardar marca:", error);
        const sinConexion =
          typeof AVISO_SIN_CONEXION === "string"
            ? AVISO_SIN_CONEXION
            : window.tSeguro("app.sin_conexion");
        mensaje(
          id,
          `${window.tSeguro("js.marca.error_guardar")} ${sinConexion}`.trim(),
          true,
        );
      } finally {
        enviando = false;
        controles.forEach((control) => {
          control.disabled = false;
        });
        if (boton) {
          boton.disabled = false;
          boton.removeAttribute("aria-busy");
        }
      }
    });
  });

  if (document.readyState === "complete") mostrarAvisoMarcaPendiente();
  else
    window.addEventListener("load", mostrarAvisoMarcaPendiente, { once: true });
})();
