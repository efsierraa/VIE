// Uso y costos del asistente y configuración por conjunto (#282).
// Las acciones de clave, configuración, exportación y token usan la API
// /api/admin/asistente; el conjunto se deriva de la sesión en el servidor.
// Ningún valor de clave se guarda en el DOM, sessionStorage ni logs: el campo
// se vacía tras enviar y nunca se precarga.

(function () {
  const API_ADMIN_ASISTENTE = "/api/admin/asistente";

  function t(clave, parametros) {
    return typeof window.tSeguro === "function"
      ? window.tSeguro(clave, parametros)
      : clave;
  }

  function bloquearBoton(boton) {
    if (!boton) return;
    boton.disabled = true;
    boton.setAttribute("aria-busy", "true");
  }

  function liberarBoton(boton) {
    if (!boton) return;
    boton.disabled = false;
    boton.removeAttribute("aria-busy");
  }

  function mostrarError(nodo, texto) {
    const mensaje = texto || t("js.admin_asistente.error_generico");
    if (!nodo) {
      if (typeof window.alert === "function") window.alert(mensaje);
      return;
    }
    nodo.textContent = mensaje;
    nodo.hidden = false;
  }

  function ocultarError(nodo) {
    if (!nodo) return;
    nodo.textContent = "";
    nodo.hidden = true;
  }

  function mensajeRespuesta(datos, respaldo) {
    if (datos && typeof datos.detail === "string" && datos.detail.trim())
      return datos.detail;
    if (datos && typeof datos.mensaje === "string" && datos.mensaje.trim())
      return datos.mensaje;
    return respaldo;
  }

  async function pedirJson(ruta, opciones = {}) {
    const config = { credentials: "same-origin", ...opciones };
    if (config.body !== undefined && typeof config.body !== "string") {
      config.headers = {
        ...(config.headers || {}),
        "Content-Type": "application/json",
      };
      config.body = JSON.stringify(config.body);
    }
    const respuesta = await fetch(`${API_ADMIN_ASISTENTE}${ruta}`, config);
    let datos = null;
    const texto = await respuesta.text();
    if (texto) {
      try {
        datos = JSON.parse(texto);
      } catch (error) {
        datos = null;
      }
    }
    return { ok: respuesta.ok, status: respuesta.status, datos };
  }

  function valorCampo(input) {
    return input ? String(input.value || "").trim() : "";
  }

  function mostrarAvisoPendiente() {
    const aviso = document.getElementById("admin-asistente-aviso");
    if (!aviso || typeof consumirAviso !== "function") return;
    const texto = consumirAviso();
    if (!texto) return;
    aviso.textContent = texto;
    aviso.className = "alert ok";
    aviso.hidden = false;
  }

  function confirmarRecargaDestino(selector, respaldo) {
    if (typeof recordarDestino === "function")
      recordarDestino(selector, respaldo || null);
    location.reload();
  }

  function recordarAvisoSiExiste(texto) {
    if (typeof recordarAviso === "function") recordarAviso(texto);
  }

  async function guardarClave(evento) {
    evento.preventDefault();
    const form = evento.currentTarget;
    if (form.dataset.enviando === "1") return;
    const input = form.querySelector('input[name="api_key"]');
    const boton = form.querySelector('button[type="submit"]');
    const nodoError = form.querySelector("[data-error-clave]");
    ocultarError(nodoError);
    if (input && input.disabled) {
      mostrarError(nodoError, t("js.admin_asistente.clave_no_disponible"));
      return;
    }
    const valor = valorCampo(input);
    if (!valor) {
      mostrarError(nodoError, t("js.admin_asistente.clave_requerida"));
      if (input) input.focus();
      return;
    }
    form.dataset.enviando = "1";
    bloquearBoton(boton);
    try {
      const resultado = await pedirJson("/clave", {
        method: "POST",
        body: { api_key: valor },
      });
      if (!resultado.ok || !resultado.datos || resultado.datos.ok !== true) {
        mostrarError(
          nodoError,
          mensajeRespuesta(
            resultado.datos,
            t("js.admin_asistente.clave_error_guardar"),
          ),
        );
        return;
      }
      recordarAvisoSiExiste(t("js.admin_asistente.clave_guardada"));
      confirmarRecargaDestino("#clave-api", "#resumen");
    } catch {
      mostrarError(nodoError, t("js.admin_asistente.error_red"));
    } finally {
      if (input) input.value = "";
      delete form.dataset.enviando;
      liberarBoton(boton);
    }
  }

  function iniciarFormularioClave() {
    document
      .querySelectorAll('form[data-accion="guardar-clave"]')
      .forEach((form) => {
        form.addEventListener("submit", guardarClave);
      });
    const botonReemplazar = document.getElementById("btn-reemplazar-clave");
    const formReemplazar = document.getElementById("form-clave-reemplazar");
    const botonCancelar = document.getElementById("btn-cancelar-reemplazo");
    if (botonReemplazar && formReemplazar) {
      botonReemplazar.addEventListener("click", () => {
        ocultarError(formReemplazar.querySelector("[data-error-clave]"));
        const input = formReemplazar.querySelector('input[name="api_key"]');
        if (input) {
          input.value = "";
          input.focus();
        }
        formReemplazar.hidden = false;
        botonReemplazar.hidden = true;
      });
    }
    if (botonCancelar && formReemplazar) {
      botonCancelar.addEventListener("click", () => {
        const input = formReemplazar.querySelector('input[name="api_key"]');
        if (input) input.value = "";
        formReemplazar.hidden = true;
        const boton = document.getElementById("btn-reemplazar-clave");
        if (boton) {
          boton.hidden = false;
          boton.focus();
        }
      });
    }
  }

  function iniciarDialogoEliminar() {
    const dialogo = document.getElementById("dialogo-eliminar-clave");
    const nodoError = document.getElementById("eliminar-clave-error");
    const botonConfirmar = document.getElementById(
      "btn-confirmar-eliminar-clave",
    );
    const botonCancelar = document.getElementById(
      "dialogo-eliminar-clave-cancelar",
    );
    if (!dialogo) return;
    let disparador = null;

    const abrir = (boton) => {
      if (dialogo.open) return;
      disparador = boton || null;
      ocultarError(nodoError);
      if (typeof dialogo.showModal === "function") dialogo.showModal();
      else dialogo.setAttribute("open", "");
      if (botonCancelar) botonCancelar.focus();
    };
    const cerrar = () => {
      if (!dialogo.open) return;
      if (typeof dialogo.close === "function") {
        dialogo.close();
        return;
      }
      dialogo.removeAttribute("open");
      if (disparador && typeof disparador.focus === "function") {
        disparador.focus();
        disparador = null;
      }
    };
    document
      .querySelectorAll('[data-accion="abrir-eliminar-clave"]')
      .forEach((boton) => {
        boton.addEventListener("click", () => abrir(boton));
      });
    document
      .querySelectorAll("[data-cerrar-eliminar-clave]")
      .forEach((boton) => {
        boton.addEventListener("click", cerrar);
      });
    if (botonCancelar) botonCancelar.addEventListener("click", cerrar);
    dialogo.addEventListener("close", () => {
      if (disparador && typeof disparador.focus === "function")
        disparador.focus();
      disparador = null;
    });
    if (!botonConfirmar) return;
    botonConfirmar.addEventListener("click", async () => {
      if (botonConfirmar.dataset.enviando === "1") return;
      botonConfirmar.dataset.enviando = "1";
      ocultarError(nodoError);
      bloquearBoton(botonConfirmar);
      try {
        const resultado = await pedirJson("/clave", { method: "DELETE" });
        if (!resultado.ok || !resultado.datos || resultado.datos.ok !== true) {
          mostrarError(
            nodoError,
            mensajeRespuesta(
              resultado.datos,
              t("js.admin_asistente.clave_error_eliminar"),
            ),
          );
          return;
        }
        recordarAvisoSiExiste(t("js.admin_asistente.clave_eliminada"));
        confirmarRecargaDestino("#centro-costos", "#asistente-onboarding");
      } catch {
        mostrarError(nodoError, t("js.admin_asistente.error_red"));
      } finally {
        delete botonConfirmar.dataset.enviando;
        liberarBoton(botonConfirmar);
      }
    });
  }

  function crearCeldaPrecio(etiqueta) {
    const celda = document.createElement("td");
    celda.dataset.etiqueta = etiqueta;
    return celda;
  }

  function crearInputPrecio(tipo, campo, etiqueta, valor) {
    const input = document.createElement("input");
    input.type = tipo;
    input.dataset.campo = campo;
    input.setAttribute("aria-label", etiqueta);
    if (tipo === "text") {
      input.maxLength = 120;
      input.autocomplete = "off";
      input.spellcheck = false;
    } else {
      input.min = "0";
      input.step = "0.000001";
      input.inputMode = "decimal";
    }
    input.value = valor || "";
    return input;
  }

  function crearFilaPrecio() {
    const fila = document.createElement("tr");
    fila.dataset.precioFila = "";
    fila.dataset.origen = "propio";
    fila.dataset.nuevo = "1";
    fila.dataset.modelo = "";

    const celdaModelo = document.createElement("th");
    celdaModelo.scope = "row";
    const inputModelo = crearInputPrecio(
      "text",
      "modelo",
      t("admin.asistente.precio_modelo"),
      "",
    );
    celdaModelo.appendChild(inputModelo);
    fila.appendChild(celdaModelo);

    const celdaEntrada = crearCeldaPrecio(t("admin.asistente.precio_entrada"));
    celdaEntrada.appendChild(
      crearInputPrecio(
        "number",
        "entrada",
        t("admin.asistente.precio_entrada"),
        "",
      ),
    );
    fila.appendChild(celdaEntrada);

    const celdaSalida = crearCeldaPrecio(t("admin.asistente.precio_salida"));
    celdaSalida.appendChild(
      crearInputPrecio(
        "number",
        "salida",
        t("admin.asistente.precio_salida"),
        "",
      ),
    );
    fila.appendChild(celdaSalida);

    const celdaOrigen = crearCeldaPrecio(t("admin.asistente.precio_origen"));
    const chip = document.createElement("span");
    chip.className = "chip estado-activo";
    chip.dataset.origenChip = "";
    chip.textContent = t("admin.asistente.origen_propio");
    celdaOrigen.appendChild(chip);
    fila.appendChild(celdaOrigen);

    const celdaAccion = crearCeldaPrecio(t("admin.asistente.precio_accion"));
    const boton = document.createElement("button");
    boton.type = "button";
    boton.className = "small";
    boton.dataset.accion = "restablecer-precio";
    boton.textContent = t("admin.asistente.precio_quitar");
    celdaAccion.appendChild(boton);
    fila.appendChild(celdaAccion);
    return fila;
  }

  function restablecerPrecioFila(boton) {
    const fila = boton.closest("tr[data-precio-fila]");
    if (!fila) return;
    if (fila.dataset.origen === "propio") {
      fila.remove();
      return;
    }
    const entrada = fila.querySelector('[data-campo="entrada"]');
    const salida = fila.querySelector('[data-campo="salida"]');
    const valorOriginal = (valor) => {
      if (valor === undefined || valor === null || valor === "") return "";
      const numero = Number(valor);
      return Number.isFinite(numero) && numero === 0 ? "" : String(valor);
    };
    if (entrada) entrada.value = valorOriginal(fila.dataset.originalEntrada);
    if (salida) salida.value = valorOriginal(fila.dataset.originalSalida);
  }

  function recogerPrecios() {
    const filas = document.querySelectorAll(
      "#precios-cuerpo tr[data-precio-fila]",
    );
    const precios = [];
    const numero = (valor) => {
      if (valor === "") return 0;
      const numero = Number(valor);
      if (!Number.isFinite(numero)) {
        throw new Error(t("js.admin_asistente.config_error_precio"));
      }
      return numero;
    };
    for (const fila of filas) {
      const modelo = valorCampo(fila.querySelector('[data-campo="modelo"]'));
      const entrada = valorCampo(fila.querySelector('[data-campo="entrada"]'));
      const salida = valorCampo(fila.querySelector('[data-campo="salida"]'));
      const origen = fila.dataset.origen;
      const modeloOriginal = String(fila.dataset.modelo || "");
      const entradaNum = numero(entrada);
      const salidaNum = numero(salida);
      if (origen === "propio") {
        // El PATCH reemplaza la lista completa de overrides propios: todas las
        // filas propias se envían y una renombrada elimina el modelo anterior.
        if (!modelo)
          throw new Error(t("js.admin_asistente.config_error_modelo"));
        precios.push({
          modelo,
          entrada_usd_millon: entrada || "0",
          salida_usd_millon: salida || "0",
        });
        continue;
      }
      if (modelo !== modeloOriginal) {
        throw new Error(t("js.admin_asistente.config_error_modelo"));
      }
      const originalEntrada = Number(fila.dataset.originalEntrada || 0);
      const originalSalida = Number(fila.dataset.originalSalida || 0);
      if (entradaNum !== originalEntrada || salidaNum !== originalSalida) {
        precios.push({
          modelo,
          entrada_usd_millon: entrada || "0",
          salida_usd_millon: salida || "0",
        });
      }
    }
    return precios;
  }

  function iniciarConfiguracion() {
    const form = document.getElementById("configuracion-costos-form");
    if (!form) return;
    const tbody = document.getElementById("precios-cuerpo");
    const botonAnadir = document.getElementById("btn-anadir-precio");
    const nodoError = document.getElementById("configuracion-costos-error");
    const estado = document.getElementById("configuracion-costos-estado");
    if (botonAnadir && tbody) {
      botonAnadir.addEventListener("click", () => {
        const fila = crearFilaPrecio();
        tbody.appendChild(fila);
        const input = fila.querySelector('[data-campo="modelo"]');
        if (input) input.focus();
      });
    }
    if (tbody) {
      tbody.addEventListener("click", (evento) => {
        const boton = evento.target.closest(
          '[data-accion="restablecer-precio"]',
        );
        if (!boton) return;
        restablecerPrecioFila(boton);
      });
    }
    form.addEventListener("submit", async (evento) => {
      evento.preventDefault();
      if (form.dataset.enviando === "1") return;
      const boton = document.getElementById("configuracion-costos-guardar");
      ocultarError(nodoError);
      if (estado) {
        estado.textContent = "";
        estado.hidden = true;
      }
      let precios;
      try {
        precios = recogerPrecios();
      } catch (errorPrecio) {
        mostrarError(nodoError, errorPrecio.message);
        return;
      }
      const campo = (nombre) => {
        const nodo = form.elements.namedItem(nombre);
        return nodo ? String(nodo.value || "").trim() : "";
      };
      const marcado = (nombre) => {
        const nodo = form.elements.namedItem(nombre);
        return Boolean(nodo && nodo.checked);
      };
      const cuerpo = {
        presupuesto_mensual_tokens: campo("presupuesto_mensual_tokens"),
        presupuesto_mensual_usd: campo("presupuesto_mensual_usd"),
        allowance_dinamica: marcado("allowance_dinamica"),
        margen_dinamico_pct: campo("margen_dinamico_pct"),
        delay_umbral_solicitudes: campo("delay_umbral_solicitudes"),
        delay_segundos: campo("delay_segundos"),
        presupuesto_duro: marcado("presupuesto_duro"),
        precios,
      };
      form.dataset.enviando = "1";
      bloquearBoton(boton);
      if (estado) {
        estado.textContent = t("js.admin_asistente.config_guardando");
        estado.hidden = false;
      }
      try {
        const resultado = await pedirJson("/presupuesto", {
          method: "PATCH",
          body: cuerpo,
        });
        if (!resultado.ok || !resultado.datos || resultado.datos.ok !== true) {
          mostrarError(
            nodoError,
            mensajeRespuesta(
              resultado.datos,
              t("js.admin_asistente.config_error_guardar"),
            ),
          );
          if (estado) estado.hidden = true;
          return;
        }
        recordarAvisoSiExiste(t("js.admin_asistente.config_guardada"));
        confirmarRecargaDestino("#configuracion-costos");
      } catch {
        mostrarError(nodoError, t("js.admin_asistente.error_red"));
        if (estado) estado.hidden = true;
      } finally {
        delete form.dataset.enviando;
        liberarBoton(boton);
      }
    });
  }

  function nombreArchivoDeRespuesta(disposicion, formato) {
    const coincidencia = /filename="?([^";]+)"?/i.exec(disposicion || "");
    if (coincidencia && coincidencia[1]) {
      const base = coincidencia[1]
        .split(/[\\/]/)
        .pop()
        .replace(/[^A-Za-z0-9._-]+/g, "-")
        .trim();
      const extension = formato === "csv" ? ".csv" : ".json";
      if (base && base !== "." && base !== "..") {
        return base.endsWith(extension) ? base : `${base}${extension}`;
      }
    }
    return `asistente-uso.${formato === "csv" ? "csv" : "json"}`;
  }

  function iniciarExportacion() {
    const form = document.getElementById("form-exportar");
    if (!form) return;
    const nodoError = document.getElementById("exportar-error");
    const estado = document.getElementById("exportar-estado");
    const boton = document.getElementById("btn-exportar-descargar");
    form.addEventListener("submit", async (evento) => {
      evento.preventDefault();
      if (form.dataset.enviando === "1") return;
      ocultarError(nodoError);
      if (estado) {
        estado.textContent = "";
        estado.hidden = true;
      }
      const parametros = new URLSearchParams();
      const datosForm = new FormData(form);
      for (const [clave, valor] of datosForm.entries()) {
        const texto = String(valor || "").trim();
        if (texto) parametros.set(clave, texto);
      }
      const filtrosPeriodo = document.getElementById("filtro-periodo-form");
      const desde = filtrosPeriodo
        ? filtrosPeriodo.querySelector('input[name="desde"]')
        : null;
      const hasta = filtrosPeriodo
        ? filtrosPeriodo.querySelector('input[name="hasta"]')
        : null;
      if (desde && desde.value) parametros.set("desde", desde.value);
      if (hasta && hasta.value) parametros.set("hasta", hasta.value);
      const formato = parametros.get("formato") || "csv";
      form.dataset.enviando = "1";
      bloquearBoton(boton);
      try {
        const respuesta = await fetch(
          `${API_ADMIN_ASISTENTE}/exportar?${parametros.toString()}`,
          { credentials: "same-origin" },
        );
        if (!respuesta.ok) {
          let mensaje = t("js.admin_asistente.exportar_error");
          try {
            const datos = await respuesta.json();
            mensaje = mensajeRespuesta(datos, mensaje);
          } catch {
            mensaje = t("js.admin_asistente.exportar_error");
          }
          mostrarError(nodoError, mensaje);
          return;
        }
        const blob = await respuesta.blob();
        const nombre = nombreArchivoDeRespuesta(
          respuesta.headers.get("content-disposition"),
          formato,
        );
        const url = URL.createObjectURL(blob);
        const enlace = document.createElement("a");
        enlace.href = url;
        enlace.download = nombre;
        document.body.appendChild(enlace);
        enlace.click();
        enlace.remove();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
        if (estado) {
          estado.textContent = t("js.admin_asistente.exportar_listo");
          estado.hidden = false;
        }
      } catch {
        mostrarError(nodoError, t("js.admin_asistente.error_red"));
      } finally {
        delete form.dataset.enviando;
        liberarBoton(boton);
      }
    });
  }

  function iniciarToken() {
    const estado = document.getElementById("token-estado");
    const nodoError = document.getElementById("token-error");
    const aviso = document.getElementById("token-aviso");
    const botonGenerar = document.getElementById("btn-generar-token");
    const botonRevocar = document.getElementById("btn-revocar-token");
    const bloqueNuevo = document.getElementById("token-nuevo");
    const valorToken = document.getElementById("token-valor");
    const botonCopiar = document.getElementById("btn-copiar-token");
    const botonOcultar = document.getElementById("btn-ocultar-token");
    if (!botonGenerar && !botonRevocar) return;

    const mostrarAviso = (texto) => {
      if (!aviso) return;
      aviso.textContent = texto;
      aviso.hidden = false;
    };
    const ocultarAviso = () => {
      if (!aviso) return;
      aviso.textContent = "";
      aviso.hidden = true;
    };
    const cerrarTokenVisible = () => {
      if (valorToken) valorToken.textContent = "";
      if (bloqueNuevo) bloqueNuevo.hidden = true;
    };
    if (botonGenerar) {
      botonGenerar.addEventListener("click", async () => {
        if (botonGenerar.dataset.enviando === "1") return;
        ocultarError(nodoError);
        ocultarAviso();
        botonGenerar.dataset.enviando = "1";
        bloquearBoton(botonGenerar);
        try {
          const resultado = await pedirJson("/export-token", {
            method: "POST",
          });
          if (
            !resultado.ok ||
            !resultado.datos ||
            resultado.datos.ok !== true
          ) {
            mostrarError(
              nodoError,
              mensajeRespuesta(
                resultado.datos,
                t("js.admin_asistente.token_error_generar"),
              ),
            );
            return;
          }
          const token = String(resultado.datos.token || "");
          if (!token) {
            mostrarError(
              nodoError,
              t("js.admin_asistente.token_error_generar"),
            );
            return;
          }
          if (valorToken) valorToken.textContent = token;
          if (bloqueNuevo) bloqueNuevo.hidden = false;
          if (botonGenerar) botonGenerar.hidden = true;
          if (botonRevocar) botonRevocar.hidden = false;
          if (estado) {
            estado.textContent = t("admin.asistente.token_estado_activo", {
              creado: resultado.datos.creado_at || t("comun.sin_dato"),
              ultimo: t("comun.sin_dato"),
            });
          }
        } catch {
          mostrarError(nodoError, t("js.admin_asistente.error_red"));
        } finally {
          delete botonGenerar.dataset.enviando;
          liberarBoton(botonGenerar);
        }
      });
    }
    if (botonRevocar) {
      botonRevocar.addEventListener("click", async () => {
        if (botonRevocar.dataset.enviando === "1") return;
        if (!window.confirm(t("js.admin_asistente.token_revocar_confirmar")))
          return;
        ocultarError(nodoError);
        ocultarAviso();
        botonRevocar.dataset.enviando = "1";
        bloquearBoton(botonRevocar);
        try {
          const resultado = await pedirJson("/export-token", {
            method: "DELETE",
          });
          if (
            !resultado.ok ||
            !resultado.datos ||
            resultado.datos.ok !== true
          ) {
            mostrarError(
              nodoError,
              mensajeRespuesta(
                resultado.datos,
                t("js.admin_asistente.token_error_revocar"),
              ),
            );
            return;
          }
          cerrarTokenVisible();
          botonRevocar.hidden = true;
          if (botonGenerar) botonGenerar.hidden = false;
          if (estado)
            estado.textContent = t("admin.asistente.token_estado_inactivo");
        } catch {
          mostrarError(nodoError, t("js.admin_asistente.error_red"));
        } finally {
          delete botonRevocar.dataset.enviando;
          liberarBoton(botonRevocar);
        }
      });
    }
    if (botonCopiar) {
      botonCopiar.addEventListener("click", async () => {
        const token = valorToken ? valorToken.textContent : "";
        if (!token) return;
        try {
          await navigator.clipboard.writeText(token);
          mostrarAviso(t("js.admin_asistente.token_copiado"));
        } catch {
          mostrarError(nodoError, t("js.admin_asistente.token_copiar_error"));
        }
      });
    }
    if (botonOcultar) {
      botonOcultar.addEventListener("click", () => {
        cerrarTokenVisible();
        ocultarAviso();
      });
    }
  }

  function iniciar() {
    mostrarAvisoPendiente();
    iniciarFormularioClave();
    iniciarDialogoEliminar();
    iniciarConfiguracion();
    iniciarExportacion();
    iniciarToken();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", iniciar);
  } else {
    iniciar();
  }
})();
