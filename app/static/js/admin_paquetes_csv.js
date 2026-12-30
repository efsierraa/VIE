// Importación de paquetes por CSV durante una contingencia (#244).
// El archivo se valida primero en /preview; solo al confirmar se llama a /importar.
(() => {
  const formCsv = document.getElementById("paquetes-csv-form");
  const inputCsv = document.getElementById("paquetes-csv-file");
  const btnPreview = document.getElementById("paquetes-csv-previsualizar");
  const btnConfirm = document.getElementById("paquetes-csv-confirmar");
  const estadoCsv = document.getElementById("paquetes-csv-estado");
  const errorCsv = document.getElementById("paquetes-csv-error");
  const vistaCsv = document.getElementById("paquetes-csv-vista");
  const tituloVistaCsv = document.getElementById("paquetes-csv-vista-titulo");
  const resumenCsv = document.getElementById("paquetes-csv-resumen");
  const ayudaConfirmar = document.getElementById(
    "paquetes-csv-confirmar-ayuda",
  );
  const filasCsv = document.getElementById("paquetes-csv-filas");

  if (formCsv && inputCsv && btnPreview && btnConfirm && vistaCsv) {
    const urlPreview = formCsv.dataset.previewUrl || "";
    const urlImportar = formCsv.dataset.importUrl || "";
    const maxBytesCsv = Number(formCsv.dataset.maxBytes) || 0;
    const maxMbCsv = formCsv.dataset.maxMb || "";
    const configValida = maxBytesCsv > 0;
    const PREFIJO_API_CSV = "/api/admin/paquetes/csv/";
    if (!configValida) console.warn("paquetes_csv_max_bytes_ausente");
    const irAlResultadoCsv =
      typeof irAlResultado === "function"
        ? irAlResultado
        : (destino) => {
            if (destino && typeof destino.scrollIntoView === "function")
              destino.scrollIntoView();
          };
    const leerJsonCsv =
      typeof leerJson === "function"
        ? leerJson
        : async (r) => {
            try {
              return await r.json();
            } catch {
              return {};
            }
          };
    const columnasCsv = Array.from(
      document.querySelectorAll("#paquetes-csv-tabla thead th"),
    ).map((th) => ({
      clave: th.dataset.columna || "",
      etiqueta: th.textContent.trim(),
    }));
    const CLAVES_COLUMNAS_CSV = ["linea", "estado", "paquete", "motivo"];
    const columnasCompletas = CLAVES_COLUMNAS_CSV.every((clave) =>
      columnasCsv.some((col) => col.clave === clave),
    );
    const ETIQUETAS_ESTADO_CSV = {
      crear: "js.paquetes_csv.estado_crear",
      creado: "js.paquetes_csv.estado_creado",
      duplicado: "js.paquetes_csv.estado_duplicado",
      error: "js.paquetes_csv.estado_error",
    };
    const CLASES_ESTADO_CSV = {
      crear: "chip estado-csv-crear",
      creado: "chip estado-csv-creado",
      duplicado: "chip estado-csv-duplicado",
      error: "chip estado-csv-error",
    };
    const SEPARADOR_CSV = " · ";
    let enviando = false;
    let confirmarHabilitado = false;
    let generacionCsv = 0;
    let controladorCsv = null;
    let archivoPrevisualizado = null;

    function texto(clave, parametros) {
      if (typeof window.tSeguro === "function")
        return window.tSeguro(clave, parametros);
      if (typeof window.t === "function") return window.t(clave, parametros);
      console.warn("tseguro_ausente", clave);
      return clave;
    }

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

    function limpiarControlesCsv() {
      enviando = false;
      controladorCsv = null;
      inputCsv.disabled = false;
      establecerEstadoCsv("");
      if (columnasCompletas) bloquearCsv(btnPreview, false);
      btnConfirm.removeAttribute("aria-busy");
      btnConfirm.disabled = true;
      btnConfirm.hidden = true;
    }

    function mostrarErrorCsv(mensaje) {
      if (!errorCsv) return;
      const textoError = String(mensaje || "")
        .replace(/\s+/g, " ")
        .trim();
      const textoMostrado =
        typeof window.recortarTexto === "function"
          ? window.recortarTexto(textoError, 300)
          : textoError.slice(0, 300);
      errorCsv.textContent =
        textoMostrado.length < textoError.length
          ? `${textoMostrado}…`
          : textoError;
      errorCsv.hidden = false;
    }

    function ocultarErrorCsv() {
      if (!errorCsv) return;
      errorCsv.hidden = true;
      errorCsv.textContent = "";
    }

    function establecerEstadoCsv(mensaje) {
      if (!estadoCsv) return;
      estadoCsv.textContent = mensaje || "";
      estadoCsv.hidden = !mensaje;
    }

    function limpiarVistaCsv() {
      vistaCsv.classList.add("hidden");
      if (filasCsv) filasCsv.replaceChildren();
      if (resumenCsv) resumenCsv.textContent = "";
      archivoPrevisualizado = null;
      confirmarHabilitado = false;
      btnConfirm.disabled = true;
      btnConfirm.hidden = true;
      if (ayudaConfirmar) {
        ayudaConfirmar.hidden = true;
        ayudaConfirmar.textContent = "";
      }
      if (tituloVistaCsv)
        tituloVistaCsv.textContent = texto("paquetes_csv.vista_titulo");
    }

    // Contrato de _publicar_fila: crear/creado/duplicado/error. Cualquier otro
    // valor se trata como error visible en la UI.
    function etiquetaEstadoCsv(estado) {
      return texto(
        ETIQUETAS_ESTADO_CSV[estado] || "js.paquetes_csv.estado_error",
      );
    }

    function claseEstadoCsv(estado) {
      return CLASES_ESTADO_CSV[estado] || CLASES_ESTADO_CSV.error;
    }

    function crearCeldaCsv(columna, contenido) {
      const td = document.createElement("td");
      td.dataset.etiqueta = columna.etiqueta || "";
      td.dataset.columna = columna.clave || "";
      if (contenido !== null && contenido !== undefined) {
        td.textContent = String(contenido);
      }
      return td;
    }

    function crearCeldaEstadoCsv(columna, estado) {
      const td = document.createElement("td");
      td.dataset.etiqueta = columna.etiqueta || "";
      td.dataset.columna = columna.clave || "";
      const chip = document.createElement("span");
      chip.className = claseEstadoCsv(estado);
      chip.textContent = etiquetaEstadoCsv(estado);
      td.appendChild(chip);
      return td;
    }

    function valorScalarCsv(valor) {
      if (typeof valor === "string") return valor.trim();
      if (typeof valor === "number" || typeof valor === "boolean")
        return String(valor);
      return "";
    }

    function lineasPaqueteCsv(fila) {
      let destinatario = valorScalarCsv(fila.destinatario);
      if (destinatario === "residente") {
        destinatario = texto("paquetes_csv.destinatario_residente");
      } else if (destinatario === "tercero") {
        destinatario = texto("paquetes_csv.destinatario_tercero");
      }
      const nombre = valorScalarCsv(fila.nombre);
      if (nombre) {
        destinatario = destinatario
          ? destinatario + SEPARADOR_CSV + nombre
          : nombre;
      }
      const guia = valorScalarCsv(fila.guia);
      const recibidoPor = valorScalarCsv(fila.recibido_por);
      return [
        valorScalarCsv(fila.fecha_hora),
        destinatario,
        [valorScalarCsv(fila.destino), valorScalarCsv(fila.descripcion)]
          .filter(Boolean)
          .join(SEPARADOR_CSV),
        [
          guia ? texto("js.paquetes_csv.guia_preview", { guia }) : "",
          recibidoPor
            ? texto("js.paquetes_csv.recibido_preview", { nombre: recibidoPor })
            : "",
        ]
          .filter(Boolean)
          .join(SEPARADOR_CSV),
      ].filter(Boolean);
    }

    function crearCeldaPaqueteCsv(columna, fila) {
      const td = document.createElement("td");
      td.dataset.etiqueta = columna.etiqueta || "";
      td.dataset.columna = columna.clave || "";
      const lineas = lineasPaqueteCsv(fila);
      if (!lineas.length) {
        td.textContent = texto("comun.sin_dato");
        return td;
      }
      lineas.forEach((linea) => {
        const div = document.createElement("div");
        div.className = "paquetes-csv-dato";
        div.textContent = linea;
        td.appendChild(div);
      });
      return td;
    }

    function renderFilasCsv(filas) {
      if (!filasCsv) return;
      filasCsv.replaceChildren();
      (Array.isArray(filas) ? filas : []).forEach((fila) => {
        if (!fila || typeof fila !== "object" || Array.isArray(fila)) {
          console.warn("paquetes_csv_fila_invalida", fila);
          return;
        }
        const tr = document.createElement("tr");
        const estadoConocido =
          typeof fila.estado === "string" &&
          Object.prototype.hasOwnProperty.call(
            ETIQUETAS_ESTADO_CSV,
            fila.estado,
          );
        if (!estadoConocido)
          console.warn("paquetes_csv_estado_desconocido", fila.estado);
        const estado = estadoConocido ? fila.estado : "error";
        tr.dataset.estado = estado;
        columnasCsv.forEach((columna) => {
          if (columna.clave === "linea") {
            tr.appendChild(crearCeldaCsv(columna, fila.linea));
          } else if (columna.clave === "estado") {
            tr.appendChild(crearCeldaEstadoCsv(columna, estado));
          } else if (columna.clave === "paquete") {
            tr.appendChild(crearCeldaPaqueteCsv(columna, fila));
          } else if (columna.clave === "motivo") {
            tr.appendChild(crearCeldaCsv(columna, fila.motivo || ""));
          }
        });
        filasCsv.appendChild(tr);
      });
    }

    function archivoParaEnviarCsv() {
      if (maxBytesCsv <= 0) {
        mostrarErrorCsv(texto("js.paquetes_csv.config_invalida"));
        return null;
      }
      const archivo = inputCsv.files && inputCsv.files[0];
      if (!archivo) {
        mostrarErrorCsv(texto("js.paquetes_csv.elige_archivo"));
        return null;
      }
      if (archivo.size > maxBytesCsv) {
        mostrarErrorCsv(
          texto("js.paquetes_csv.archivo_grande", { max: maxMbCsv }),
        );
        return null;
      }
      return archivo;
    }

    function coincideArchivoPrevisualizado(archivo) {
      return Boolean(
        archivo &&
        archivoPrevisualizado &&
        archivo.name === archivoPrevisualizado.name &&
        archivo.size === archivoPrevisualizado.size &&
        archivo.lastModified === archivoPrevisualizado.lastModified,
      );
    }

    function normalizarUrlCsv(url) {
      if (!url) {
        mostrarErrorCsv(texto("js.paquetes_csv.config_invalida"));
        return null;
      }
      let destino;
      try {
        destino = new URL(url, window.location.origin);
      } catch {
        destino = null;
      }
      if (
        !destino ||
        destino.origin !== window.location.origin ||
        !destino.pathname.startsWith(PREFIJO_API_CSV)
      ) {
        mostrarErrorCsv(texto("js.paquetes_csv.config_invalida"));
        return null;
      }
      return destino.href;
    }

    function mensajeErrorCsv(r, j, claveBase) {
      if (j && typeof j.detail === "string" && j.detail.trim()) {
        return j.detail.trim();
      }
      if (r && r.ok) return texto("js.paquetes_csv.error_respuesta_invalida");
      const base = texto(claveBase);
      return r
        ? texto("js.paquetes_csv.error_http", {
            mensaje: base,
            status: r.status,
          })
        : base;
    }

    function datosDeRespuesta(j) {
      if (
        !j ||
        !j.resumen ||
        typeof j.resumen !== "object" ||
        Array.isArray(j.resumen)
      ) {
        return null;
      }
      const resumen = j.resumen;
      // Contrato de /preview y /importar: los cinco contadores siempre son
      // números y su coherencia (total = creados + por_crear + duplicados +
      // rechazados) la garantiza el backend en la misma respuesta.
      const numeros = [
        "total",
        "creados",
        "por_crear",
        "duplicados",
        "rechazados",
      ];
      if (!numeros.every((campo) => Number.isFinite(resumen[campo])))
        return null;
      return {
        total: resumen.total,
        creados: resumen.creados,
        porCrear: resumen.por_crear,
        duplicados: resumen.duplicados,
        rechazados: resumen.rechazados,
      };
    }

    function enviarArchivoCsv(url, archivo) {
      const controlador = new AbortController();
      controladorCsv = controlador;
      const fd = new FormData();
      fd.append("file", archivo, archivo.name);
      return fetch(url, {
        method: "POST",
        body: fd,
        credentials: "same-origin",
        signal: controlador.signal,
      });
    }

    formCsv.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (enviando || !columnasCompletas || !configValida) return;
      ocultarErrorCsv();
      const urlPreviewNormalizada = normalizarUrlCsv(urlPreview);
      if (!urlPreviewNormalizada) {
        limpiarVistaCsv();
        inputCsv.value = "";
        limpiarControlesCsv();
        return;
      }
      const archivo = archivoParaEnviarCsv();
      if (!archivo) {
        establecerEstadoCsv("");
        limpiarVistaCsv();
        return;
      }
      enviando = true;
      inputCsv.disabled = true;
      const generacion = ++generacionCsv;
      limpiarVistaCsv();
      bloquearCsv(btnPreview, true);
      bloquearCsv(btnConfirm, true);
      establecerEstadoCsv(texto("js.paquetes_csv.revisando"));
      try {
        const r = await enviarArchivoCsv(urlPreviewNormalizada, archivo);
        const j = await leerJsonCsv(r);
        if (generacion !== generacionCsv) return;
        if (!r.ok || !j.ok) {
          limpiarVistaCsv();
          inputCsv.value = "";
          mostrarErrorCsv(
            mensajeErrorCsv(r, j, "js.paquetes_csv.error_archivo"),
          );
          return;
        }
        const d = datosDeRespuesta(j);
        if (!d || !Array.isArray(j.filas)) {
          limpiarVistaCsv();
          inputCsv.value = "";
          mostrarErrorCsv(texto("js.paquetes_csv.error_respuesta"));
          return;
        }
        archivoPrevisualizado = archivo;
        renderFilasCsv(j.filas);
        if (resumenCsv) {
          resumenCsv.textContent = texto("js.paquetes_csv.resumen_preview", {
            total: d.total,
            por_crear: d.porCrear,
            duplicados: d.duplicados,
            rechazados: d.rechazados,
          });
        }
        if (tituloVistaCsv)
          tituloVistaCsv.textContent = texto("paquetes_csv.vista_titulo");
        confirmarHabilitado = d.porCrear > 0;
        btnConfirm.hidden = !confirmarHabilitado;
        btnConfirm.disabled = !confirmarHabilitado;
        btnConfirm.removeAttribute("aria-busy");
        if (ayudaConfirmar) {
          ayudaConfirmar.textContent =
            d.porCrear === 0
              ? texto("js.paquetes_csv.nada_por_crear")
              : texto("js.paquetes_csv.confirmar_ayuda");
          ayudaConfirmar.hidden = false;
        }
        vistaCsv.classList.remove("hidden");
        irAlResultadoCsv(vistaCsv);
      } catch (error) {
        if (error && error.name === "AbortError") {
          if (generacion === generacionCsv) {
            limpiarVistaCsv();
            confirmarHabilitado = false;
            limpiarControlesCsv();
          }
          return;
        }
        if (generacion !== generacionCsv) return;
        limpiarVistaCsv();
        inputCsv.value = "";
        mostrarErrorCsv(texto("js.paquetes_csv.error_red"));
      } finally {
        if (generacion === generacionCsv) {
          enviando = false;
          controladorCsv = null;
          inputCsv.disabled = false;
          establecerEstadoCsv("");
          if (columnasCompletas) bloquearCsv(btnPreview, false);
          btnConfirm.removeAttribute("aria-busy");
          btnConfirm.disabled = !confirmarHabilitado;
          if (!confirmarHabilitado) btnConfirm.hidden = true;
        }
      }
    });

    btnConfirm.addEventListener("click", async () => {
      if (enviando || !columnasCompletas || !configValida) return;
      ocultarErrorCsv();
      const urlImportarNormalizada = normalizarUrlCsv(urlImportar);
      if (!urlImportarNormalizada) {
        limpiarVistaCsv();
        inputCsv.value = "";
        limpiarControlesCsv();
        return;
      }
      const archivo = archivoParaEnviarCsv();
      if (!archivo) {
        establecerEstadoCsv("");
        limpiarVistaCsv();
        inputCsv.value = "";
        return;
      }
      if (!coincideArchivoPrevisualizado(archivo)) {
        mostrarErrorCsv(texto("js.paquetes_csv.archivo_cambio"));
        limpiarVistaCsv();
        inputCsv.value = "";
        return;
      }
      enviando = true;
      inputCsv.disabled = true;
      const generacion = generacionCsv;
      let conservarArchivo = false;
      bloquearCsv(btnPreview, true);
      bloquearCsv(btnConfirm, true);
      establecerEstadoCsv(texto("js.paquetes_csv.importando"));
      try {
        const r = await enviarArchivoCsv(urlImportarNormalizada, archivo);
        const j = await leerJsonCsv(r);
        if (generacion !== generacionCsv) return;
        if (!r.ok || !j.ok) {
          limpiarVistaCsv();
          conservarArchivo = r.status >= 500;
          const aviso = mensajeErrorCsv(r, j, "js.paquetes_csv.error_importar");
          mostrarErrorCsv(
            r.status >= 500
              ? aviso + " " + texto("js.paquetes_csv.reintento_seguro")
              : aviso,
          );
          return;
        }
        const d = datosDeRespuesta(j);
        if (!d || !Array.isArray(j.filas)) {
          limpiarVistaCsv();
          mostrarErrorCsv(texto("js.paquetes_csv.error_respuesta"));
          return;
        }
        renderFilasCsv(j.filas);
        if (resumenCsv) {
          resumenCsv.textContent = texto("js.paquetes_csv.resumen_importado", {
            creados: d.creados,
            duplicados: d.duplicados,
            rechazados: d.rechazados,
          });
        }
        if (tituloVistaCsv)
          tituloVistaCsv.textContent = texto("paquetes_csv.resultado_titulo");
        archivoPrevisualizado = null;
        confirmarHabilitado = false;
        btnConfirm.hidden = true;
        btnConfirm.disabled = true;
        if (ayudaConfirmar) {
          ayudaConfirmar.hidden = true;
          ayudaConfirmar.textContent = "";
        }
        irAlResultadoCsv(vistaCsv);
      } catch (error) {
        if (error && error.name === "AbortError") {
          if (generacion === generacionCsv) {
            limpiarVistaCsv();
            confirmarHabilitado = false;
            limpiarControlesCsv();
          }
          return;
        }
        if (generacion !== generacionCsv) return;
        limpiarVistaCsv();
        conservarArchivo = true;
        mostrarErrorCsv(
          texto("js.paquetes_csv.error_red") +
            " " +
            texto("js.paquetes_csv.reintento_seguro"),
        );
      } finally {
        if (generacion === generacionCsv) {
          // Cualquier intento de importación termina ocultando el confirmar:
          // éxito, error de servidor o fallo de red. Tras un error se revisa de
          // nuevo el archivo antes de reintentar.
          confirmarHabilitado = false;
          if (!conservarArchivo) inputCsv.value = "";
          limpiarControlesCsv();
        }
      }
    });

    if (!configValida) {
      mostrarErrorCsv(texto("js.paquetes_csv.config_invalida"));
      btnPreview.disabled = true;
      btnConfirm.disabled = true;
      btnConfirm.hidden = true;
    } else if (!columnasCompletas) {
      console.warn("paquetes_csv_columnas_incompletas");
      mostrarErrorCsv(texto("js.paquetes_csv.error_columnas"));
      btnPreview.disabled = true;
      btnConfirm.disabled = true;
      btnConfirm.hidden = true;
    }

    // Cambiar el archivo invalida la petición anterior: este listener deja el
    // estado listo para revisar el archivo nuevo y los finally obsoletos salen.
    inputCsv.addEventListener("change", () => {
      if (!configValida) return;
      // Primero se invalida la generación y luego se aborta; así el catch/finally
      // de la petición anterior ya observa una generación obsoleta.
      generacionCsv += 1;
      if (enviando && controladorCsv) controladorCsv.abort();
      ocultarErrorCsv();
      limpiarVistaCsv();
      limpiarControlesCsv();
    });

    if (ayudaConfirmar) ayudaConfirmar.hidden = true;
  }
})();
