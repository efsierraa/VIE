// Marca visual: vista previa local de tema y logo antes de guardar.
// La validación del cliente es solo respuesta inmediata; el servidor revalida
// tipo real, píxeles, tamaño y re-codifica a PNG.
(() => {
  const TIPOS = new Set(["image/png", "image/jpeg", "image/webp"]);
  const MAX_BYTES = 2 * 1024 * 1024;
  const MAX_PIXELES = 4_000_000;
  const CLAVE_AVISO_MARCA = "vie_marca_aviso";

  function recordarAvisoMarca(id, texto) {
    if (!texto) return false;
    try {
      sessionStorage.setItem(CLAVE_AVISO_MARCA, JSON.stringify({id, texto}));
      return true;
    } catch (error) {
      return false;
    }
  }

  function mostrarAvisoMarcaPendiente() {
    let dato = null;
    try {
      const crudo = sessionStorage.getItem(CLAVE_AVISO_MARCA);
      if (!crudo) return;
      sessionStorage.removeItem(CLAVE_AVISO_MARCA);
      dato = JSON.parse(crudo);
    } catch (error) {
      return;
    }
    if (!dato || typeof dato.id !== "string" || typeof dato.texto !== "string") return;
    if (!document.getElementById(dato.id)) return;
    if (typeof avisarEnPagina === "function") avisarEnPagina(`${dato.id}-aviso`, dato.texto);
    else mensaje(dato.id, dato.texto);
  }

  function mensaje(id, texto, error = false) {
    const nodo = document.getElementById(`${id}-aviso`);
    if (!nodo) return;
    nodo.className = `alert ${error ? "error" : "ok"}`;
    nodo.textContent = texto;
    nodo.hidden = false;
  }

  function mostrarLogo(previa, src) {
    const img = previa.querySelector("[data-marca-previa-logo]");
    const texto = previa.querySelector("[data-marca-previa-texto]");
    if (!img || !texto) return;
    if (src) {
      img.src = src;
      img.hidden = false;
      texto.classList.add("solo-lector");
    } else {
      img.hidden = true;
      img.removeAttribute("src");
      texto.classList.remove("solo-lector");
    }
  }

  function temaPrevia(previa, select) {
    const elegido = select && select.value && select.value !== "__heredar__" ? select.value : "";
    previa.dataset.tema = elegido || previa.dataset.temaHeredado || "vie";
  }

  function tipoAceptado(archivo) {
    if (TIPOS.has(archivo.type)) return true;
    return /\.(png|jpe?g|webp)$/i.test(archivo.name || "");
  }

  document.querySelectorAll("[data-marca-form]").forEach((form) => {
    const id = form.dataset.id || "";
    const previa = form.querySelector("[data-marca-previa]");
    const select = form.querySelector("select[name=tema]");
    const archivo = form.querySelector("input[name=archivo]");
    const quitar = form.querySelector("input[name=quitar_logo]");
    const boton = form.querySelector("button[type=submit]");
    if (!id || !previa || !select || !archivo) return;

    let urlArchivo = null;
    let enviando = false;

    const liberarArchivo = () => {
      if (urlArchivo) {
        URL.revokeObjectURL(urlArchivo);
        urlArchivo = null;
      }
    };

    const logoInicial = () => previa.dataset.logoUrl || "";

    const restaurarLogo = () => {
      if (quitar && quitar.checked) mostrarLogo(previa, "");
      else mostrarLogo(previa, logoInicial());
    };

    select.addEventListener("change", () => temaPrevia(previa, select));
    temaPrevia(previa, select);

    if (quitar) {
      quitar.addEventListener("change", () => {
        if (quitar.checked) {
          archivo.value = "";
          liberarArchivo();
          mostrarLogo(previa, "");
        } else {
          liberarArchivo();
          restaurarLogo();
        }
        if (typeof ocultarAviso === "function") ocultarAviso(`${id}-aviso`);
      });
    }

    archivo.addEventListener("change", () => {
      if (typeof ocultarAviso === "function") ocultarAviso(`${id}-aviso`);
      liberarArchivo();
      const file = archivo.files && archivo.files[0];
      if (!file) {
        restaurarLogo();
        return;
      }
      if (quitar) quitar.checked = false;
      if (!tipoAceptado(file)) {
        archivo.value = "";
        restaurarLogo();
        mensaje(id, window.t("js.marca.archivo_tipo"), true);
        return;
      }
      if (file.size > MAX_BYTES) {
        archivo.value = "";
        restaurarLogo();
        mensaje(id, window.t("js.marca.archivo_grande"), true);
        return;
      }
      urlArchivo = URL.createObjectURL(file);
      mostrarLogo(previa, urlArchivo);
      const sonda = new Image();
      sonda.onload = () => {
        if (sonda.naturalWidth * sonda.naturalHeight > MAX_PIXELES) {
          archivo.value = "";
          liberarArchivo();
          restaurarLogo();
          mensaje(id, window.t("js.marca.archivo_pixeles"), true);
        }
      };
      sonda.onerror = () => {
        archivo.value = "";
        liberarArchivo();
        restaurarLogo();
        mensaje(id, window.t("js.marca.archivo_tipo"), true);
      };
      sonda.src = urlArchivo;
    });

    form.addEventListener("submit", async (evento) => {
      evento.preventDefault();
      if (enviando) return;
      enviando = true;
      if (typeof ocultarAviso === "function") ocultarAviso(`${id}-aviso`);
      const file = archivo.files && archivo.files[0];
      if (file && (!tipoAceptado(file) || file.size > MAX_BYTES)) {
        const texto = !tipoAceptado(file)
          ? window.t("js.marca.archivo_tipo")
          : window.t("js.marca.archivo_grande");
        mensaje(id, texto, true);
        enviando = false;
        return;
      }
      const datos = new FormData();
      datos.append("tema", select.value);
      if (quitar && quitar.checked) datos.append("quitar_logo", "1");
      if (file && !(quitar && quitar.checked)) datos.append("archivo", file);
      if (boton) {
        boton.disabled = true;
        boton.setAttribute("aria-busy", "true");
      }
      try {
        const r = await fetch(form.dataset.endpoint || "", {
          method: "POST",
          body: datos,
        });
        const j = await leerJson(r);
        if (r.ok && j.ok) {
          const texto = window.t("js.marca.guardada");
          if (typeof recordarDestino === "function") recordarDestino(`#${id}`);
          if (recordarAvisoMarca(id, texto)) {
            location.reload();
            return;
          }
          if (typeof avisarEnPagina === "function") avisarEnPagina(`${id}-aviso`, texto);
          else mensaje(id, texto);
          return;
        }
        const detalle = typeof j.detail === "string" ? j.detail.trim() : "";
        mensaje(
          id,
          detalle || window.t(r.ok ? "js.marca.sin_confirmar" : "js.marca.error_guardar"),
          true
        );
      } catch (error) {
        console.error("guardar marca:", error);
        mensaje(
          id,
          `${window.t("js.marca.error_guardar")} ${typeof AVISO_SIN_CONEXION === "string" ? AVISO_SIN_CONEXION : ""}`.trim(),
          true
        );
      } finally {
        enviando = false;
        if (boton) {
          boton.disabled = false;
          boton.removeAttribute("aria-busy");
        }
      }
    });
  });

  if (document.readyState === "complete") mostrarAvisoMarcaPendiente();
  else window.addEventListener("load", mostrarAvisoMarcaPendiente, {once: true});
})();
