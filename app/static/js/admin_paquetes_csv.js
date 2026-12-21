// Importación de paquetes por CSV durante una contingencia (#244).
// El archivo se valida primero en /preview; solo al confirmar se llama a /importar.
const formCsv = document.getElementById("paquetes-csv-form");
const inputCsv = document.getElementById("paquetes-csv-file");
const btnPreview = document.getElementById("paquetes-csv-previsualizar");
const btnConfirm = document.getElementById("paquetes-csv-confirmar");
const estadoCsv = document.getElementById("paquetes-csv-estado");
const errorCsv = document.getElementById("paquetes-csv-error");
const vistaCsv = document.getElementById("paquetes-csv-vista");
const tituloVistaCsv = document.getElementById("paquetes-csv-vista-titulo");
const resumenCsv = document.getElementById("paquetes-csv-resumen");
const ayudaConfirmar = document.getElementById("paquetes-csv-confirmar-ayuda");
const filasCsv = document.getElementById("paquetes-csv-filas");

if (formCsv && inputCsv && btnPreview && btnConfirm && vistaCsv) {
  const encabezadosCsv = Array.from(
    document.querySelectorAll("#paquetes-csv-tabla thead th")
  ).map(th => th.textContent.trim());
  let enviando = false;
  let confirmarHabilitado = false;

  function bloquearCsv(boton, activo) {
    if (!boton) return;
    if (activo) {
      boton.disabled = true;
      boton.setAttribute("aria-busy", "true");
    } else {
      boton.disabled = false;
      boton.removeAttribute("aria-busy");
    }
  }

  function mostrarErrorCsv(texto) {
    if (!errorCsv) return;
    errorCsv.textContent = texto;
    errorCsv.hidden = false;
  }

  function ocultarErrorCsv() {
    if (!errorCsv) return;
    errorCsv.hidden = true;
    errorCsv.textContent = "";
  }

  function establecerEstadoCsv(texto) {
    if (!estadoCsv) return;
    estadoCsv.textContent = texto || "";
    estadoCsv.hidden = !texto;
  }

  function limpiarVistaCsv() {
    vistaCsv.classList.add("hidden");
    if (filasCsv) filasCsv.replaceChildren();
    if (resumenCsv) resumenCsv.textContent = "";
    confirmarHabilitado = false;
    btnConfirm.disabled = true;
    btnConfirm.hidden = false;
    if (ayudaConfirmar) {
      ayudaConfirmar.hidden = true;
      ayudaConfirmar.textContent = "";
    }
    if (tituloVistaCsv) tituloVistaCsv.textContent = window.t("paquetes_csv.vista_titulo");
  }

  const ETIQUETAS_ESTADO_CSV = {
    crear: "js.paquetes_csv.estado_crear",
    creado: "js.paquetes_csv.estado_creado",
    duplicado: "js.paquetes_csv.estado_duplicado",
    error: "js.paquetes_csv.estado_error",
  };

  function etiquetaEstadoCsv(estado) {
    return window.t(ETIQUETAS_ESTADO_CSV[estado] || "js.paquetes_csv.estado_error");
  }

  function claseEstadoCsv(estado) {
    if (estado === "error") return "chip status-cancelada";
    if (estado === "duplicado") return "chip pendiente";
    return "chip status-confirmado";
  }

  function crearCeldaCsv(indice, texto) {
    const td = document.createElement("td");
    td.dataset.etiqueta = encabezadosCsv[indice] || "";
    td.textContent = texto == null ? "" : String(texto);
    return td;
  }

  function renderFilasCsv(filas) {
    if (!filasCsv) return;
    filasCsv.replaceChildren();
    (Array.isArray(filas) ? filas : []).forEach(fila => {
      const tr = document.createElement("tr");
      tr.dataset.estado = fila.estado || "";
      tr.appendChild(crearCeldaCsv(0, fila.linea));

      const tdEstado = document.createElement("td");
      tdEstado.dataset.etiqueta = encabezadosCsv[1] || "";
      const chip = document.createElement("span");
      chip.className = claseEstadoCsv(fila.estado);
      chip.textContent = etiquetaEstadoCsv(fila.estado);
      tdEstado.appendChild(chip);
      tr.appendChild(tdEstado);

      const tdDatos = document.createElement("td");
      tdDatos.dataset.etiqueta = encabezadosCsv[2] || "";
      let destinatario = fila.destinatario || "";
      if (destinatario === "residente") {
        destinatario = window.t("paquetes_csv.destinatario_residente");
      } else if (destinatario === "tercero") {
        destinatario = window.t("paquetes_csv.destinatario_tercero");
      }
      const nombre = String(fila.nombre || "").trim();
      if (nombre) destinatario = destinatario ? destinatario + " · " + nombre : nombre;
      const lineas = [
        String(fila.fecha_hora || ""),
        destinatario,
        [fila.destino || "", fila.descripcion || ""].filter(Boolean).join(" · "),
        [
          fila.guia ? window.t("js.paquetes_csv.guia_preview", {guia: fila.guia}) : "",
          fila.recibido_por
            ? window.t("js.paquetes_csv.recibido_preview", {nombre: fila.recibido_por})
            : "",
        ].filter(Boolean).join(" · "),
      ].filter(Boolean);
      lineas.forEach(texto => {
        const div = document.createElement("div");
        div.className = "paquetes-csv-dato";
        div.textContent = texto;
        tdDatos.appendChild(div);
      });
      tr.appendChild(tdDatos);
      tr.appendChild(crearCeldaCsv(3, fila.motivo || ""));
      filasCsv.appendChild(tr);
    });
  }

  function datosDeRespuesta(j) {
    const resumen = j && j.resumen ? j.resumen : {};
    return {
      total: Number(resumen.total) || 0,
      creados: Number(resumen.creados) || 0,
      porCrear: Number(resumen.por_crear) || 0,
      duplicados: Number(resumen.duplicados) || 0,
      rechazados: Number(resumen.rechazados) || 0,
    };
  }

  function enviarArchivoCsv(url) {
    const archivo = inputCsv.files && inputCsv.files[0];
    if (!archivo) return Promise.resolve(null);
    const fd = new FormData();
    fd.append("file", archivo, archivo.name);
    return fetch(url, {method: "POST", body: fd});
  }

  formCsv.addEventListener("submit", async e => {
    e.preventDefault();
    if (enviando) return;
    ocultarErrorCsv();
    if (!inputCsv.files || !inputCsv.files[0]) {
      mostrarErrorCsv(window.t("js.paquetes_csv.elige_archivo"));
      return;
    }
    enviando = true;
    bloquearCsv(btnPreview, true);
    bloquearCsv(btnConfirm, true);
    establecerEstadoCsv(window.t("js.paquetes_csv.revisando"));
    try {
      const r = await enviarArchivoCsv("/api/admin/paquetes/csv/preview");
      const j = await leerJson(r);
      if (!r.ok || !j.ok) {
        limpiarVistaCsv();
        mostrarErrorCsv(j.detail || window.t("js.paquetes_csv.error_archivo"));
        return;
      }
      renderFilasCsv(j.filas);
      const d = datosDeRespuesta(j);
      if (resumenCsv) {
        resumenCsv.textContent = window.t("js.paquetes_csv.resumen_preview", {
          total: d.total,
          por_crear: d.porCrear,
          duplicados: d.duplicados,
          rechazados: d.rechazados,
        });
      }
      if (tituloVistaCsv) tituloVistaCsv.textContent = window.t("paquetes_csv.vista_titulo");
      confirmarHabilitado = d.porCrear > 0;
      btnConfirm.hidden = false;
      btnConfirm.disabled = !confirmarHabilitado;
      btnConfirm.removeAttribute("aria-busy");
      if (ayudaConfirmar) {
        ayudaConfirmar.textContent = d.porCrear === 0
          ? window.t("js.paquetes_csv.nada_por_crear")
          : window.t("js.paquetes_csv.confirmar_ayuda");
        ayudaConfirmar.hidden = false;
      }
      vistaCsv.classList.remove("hidden");
      irAlResultado(vistaCsv);
    } catch (error) {
      limpiarVistaCsv();
      mostrarErrorCsv(window.t("js.paquetes_csv.error_red"));
    } finally {
      enviando = false;
      establecerEstadoCsv("");
      bloquearCsv(btnPreview, false);
      btnConfirm.removeAttribute("aria-busy");
      btnConfirm.disabled = !confirmarHabilitado;
    }
  });

  btnConfirm.addEventListener("click", async () => {
    if (enviando) return;
    ocultarErrorCsv();
    if (!inputCsv.files || !inputCsv.files[0]) {
      mostrarErrorCsv(window.t("js.paquetes_csv.elige_archivo"));
      return;
    }
    enviando = true;
    bloquearCsv(btnPreview, true);
    bloquearCsv(btnConfirm, true);
    establecerEstadoCsv(window.t("js.paquetes_csv.importando"));
    try {
      const r = await enviarArchivoCsv("/api/admin/paquetes/csv/importar");
      const j = await leerJson(r);
      if (!r.ok || !j.ok) {
        mostrarErrorCsv(j.detail || window.t("js.paquetes_csv.error_importar"));
        return;
      }
      renderFilasCsv(j.filas);
      const d = datosDeRespuesta(j);
      if (resumenCsv) {
        resumenCsv.textContent = window.t("js.paquetes_csv.resumen_importado", {
          creados: d.creados,
          duplicados: d.duplicados,
          rechazados: d.rechazados,
        });
      }
      if (tituloVistaCsv) tituloVistaCsv.textContent = window.t("paquetes_csv.resultado_titulo");
      btnConfirm.hidden = true;
      btnConfirm.disabled = true;
      if (ayudaConfirmar) {
        ayudaConfirmar.hidden = true;
        ayudaConfirmar.textContent = "";
      }
      irAlResultado(vistaCsv);
    } catch (error) {
      mostrarErrorCsv(window.t("js.paquetes_csv.error_red"));
    } finally {
      enviando = false;
      establecerEstadoCsv("");
      bloquearCsv(btnPreview, false);
      btnConfirm.removeAttribute("aria-busy");
      if (!btnConfirm.hidden) btnConfirm.disabled = !confirmarHabilitado;
    }
  });

  inputCsv.addEventListener("change", () => {
    ocultarErrorCsv();
    establecerEstadoCsv("");
    limpiarVistaCsv();
  });

  if (ayudaConfirmar) ayudaConfirmar.hidden = true;
}
