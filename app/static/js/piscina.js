// Requiere app.js (base.html lo carga antes): usa los helpers comunes.
if (
  typeof textoDestino !== "function" ||
  typeof configuracionConjunto !== "function" ||
  typeof consumirAviso !== "function" ||
  typeof recordarAviso !== "function" ||
  typeof recordarDestino !== "function" ||
  typeof ocultarAviso !== "function" ||
  typeof mostrarErrorEnPagina !== "function" ||
  typeof enfocarResultado !== "function"
) {
  throw new Error("piscina.js requiere cargar app.js antes");
}
const AVISO_PISCINA = "piscina-aviso";
const DESTINO_AVISO = "#piscina-aviso";
const DESTINO_TABLA = "#piscina-ahora";
const CLAVE_ERROR_PISCINA = "vie_piscina_error";
const MAX_NINOS = 10;
const ERROR_SALIDA = () => window.tSeguro("js.piscina.error_salida");
const avisoPiscina = document.getElementById(AVISO_PISCINA);

// El mensaje de la API viaja a la recarga y se muestra junto a la tabla.
if (avisoPiscina) {
  const avisoPendiente = consumirAviso();
  if (avisoPendiente) {
    avisoPiscina.textContent = avisoPendiente;
    avisoPiscina.hidden = false;
  }
}

// Error genérico de "ya salió" guardado antes de recargar el listado.
try {
  const errorPendiente = sessionStorage.getItem(CLAVE_ERROR_PISCINA);
  if (errorPendiente) {
    sessionStorage.removeItem(CLAVE_ERROR_PISCINA);
    mostrarErrorEnPagina("piscina-error", errorPendiente);
  }
} catch (error) {
  console.error("piscina: leer error pendiente:", error);
}
window.addEventListener("pageshow", () => {
  try {
    sessionStorage.removeItem(CLAVE_ERROR_PISCINA);
  } catch (error) {
    console.error("piscina: limpiar error pendiente:", error);
  }
});

// Todos los ingresos y salidas terminan igual: aviso, tabla y recarga.
function trasExitoPiscina(mensaje) {
  const guardado = recordarAviso(mensaje);
  recordarDestino(guardado ? DESTINO_AVISO : DESTINO_TABLA);
  // Un filtro activo podría ocultar el registro recién guardado.
  try {
    const actual = new URL(location.href);
    if (actual.searchParams.has("q")) {
      actual.searchParams.delete("q");
      history.replaceState(null, "", actual.href);
    }
  } catch (error) {
    console.error("limpiar filtro de piscina:", error);
  }
  location.reload();
}

const pisInput = document.getElementById("pis-residente");
const pisResultados = document.getElementById("pis-resultados");
const pisResultadosEstado = document.getElementById("pis-resultados-estado");
const pisResidentId = document.getElementById("pis-resident-id");
const pisSeleccion = document.getElementById("pis-seleccion");
const pisSeleccionado = document.getElementById("pis-seleccionado");
const pisSinSeleccion = document.getElementById("pis-sin-seleccion");
const pisPadrinoResumen = document.getElementById("pis-padrino-resumen");
const btnRegistrar = document.getElementById("btn-registrar");
const btnCambiar = document.getElementById("btn-cambiar-residente");
const campoInvitadoNombres = document.getElementById("pis-invitado-nombres");
const campoInvitadoApellidos = document.getElementById(
  "pis-invitado-apellidos",
);

let consulta = 0;
let temporizador = null;
let enviando = false;
let nombreSeleccionado = "";
let secuenciaErrorNino = 0;

function limpiarResultados() {
  pisResultados.replaceChildren();
  pisResultadosEstado.textContent = "";
}

function limpiarSeleccionResidente() {
  nombreSeleccionado = "";
  pisResidentId.value = "";
  pisSeleccionado.textContent = "";
  pisPadrinoResumen.textContent = "";
  pisSeleccion.hidden = true;
  pisSinSeleccion.hidden = false;
  btnRegistrar.disabled = true;
}

function ocultarErrorInvitado() {
  const error = document.getElementById("pis-error-invitado");
  if (!error) return;
  error.hidden = true;
  error.textContent = "";
}

function limpiarErroresCampos() {
  const tarjeta = document.getElementById("registrar-ingreso");
  if (!tarjeta) return;
  tarjeta.querySelectorAll(".piscina-error-campo").forEach((p) => {
    p.hidden = true;
    p.textContent = "";
  });
  tarjeta
    .querySelectorAll('input[aria-invalid="true"], input[aria-describedby]')
    .forEach((campo) => {
      campo.removeAttribute("aria-invalid");
      const descrito = campo.getAttribute("aria-describedby");
      if (!descrito) return;
      const restantes = descrito.split(/\s+/).filter((id) => {
        const destino = document.getElementById(id);
        return (
          destino &&
          !destino.classList.contains("piscina-error-campo") &&
          id !== "pis-error-invitado"
        );
      });
      if (restantes.length)
        campo.setAttribute("aria-describedby", restantes.join(" "));
      else campo.removeAttribute("aria-describedby");
    });
}

function pintarResultados(residentes) {
  pisResultados.replaceChildren();
  if (!residentes.length) {
    pisResultadosEstado.textContent = window.t("js.piscina.sin_resultados");
    return;
  }
  if (residentes.length === 1) {
    pisResultadosEstado.textContent = window.t("js.piscina.resultados_uno");
  } else {
    pisResultadosEstado.textContent = window.t("js.piscina.resultados_varios", {
      n: residentes.length,
    });
  }
  for (const residente of residentes) {
    const destino =
      textoDestino(residente.tower, residente.apartment, {
        conEtiquetas: true,
      }) || "—";
    const boton = document.createElement("button");
    boton.type = "button";
    boton.className = "piscina-resultado";
    boton.dataset.id = String(residente.id);
    boton.dataset.nombre = residente.nombre;
    boton.dataset.destino = destino;
    boton.textContent =
      residente.nombre + " (" + residente.username + ") · " + destino;
    pisResultados.appendChild(boton);
  }
}

pisInput.addEventListener("input", () => {
  consulta += 1;
  clearTimeout(temporizador);
  limpiarSeleccionResidente();
  limpiarResultados();
  limpiarErroresCampos();
  ocultarAviso("pis-error");
  limpiarErrorInvitado();
  const q = pisInput.value.trim();
  if (q.length < 2) return;
  const id = consulta;
  temporizador = setTimeout(async () => {
    temporizador = null;
    if (id !== consulta) return;
    try {
      const r = await fetch("/api/residentes?q=" + encodeURIComponent(q), {
        cache: "no-store",
      });
      if (!r.ok) throw new Error("HTTP " + r.status);
      const j = await r.json();
      if (id !== consulta) return;
      pintarResultados(Array.isArray(j.residentes) ? j.residentes : []);
    } catch (error) {
      if (id !== consulta) return;
      console.error("piscina: buscar residentes:", error);
      pisResultados.replaceChildren();
      pisResultadosEstado.textContent = window.t("js.piscina.error_busqueda");
    }
  }, 300);
});

pisResultados.addEventListener("click", (e) => {
  const boton = e.target.closest("button[data-id]");
  if (!boton) return;
  const nombre = boton.dataset.nombre || "";
  const destino = boton.dataset.destino || "";
  const texto = nombre + " · " + destino;
  nombreSeleccionado = nombre;
  pisResidentId.value = boton.dataset.id || "";
  pisInput.value = texto;
  pisSeleccionado.textContent = window.t("js.piscina.seleccionado", {
    nombre: texto,
  });
  pisPadrinoResumen.textContent = window.t("piscina.invitado_de", { nombre });
  pisSeleccion.hidden = false;
  pisSinSeleccion.hidden = true;
  limpiarResultados();
  ocultarAviso("pis-error");
  btnRegistrar.disabled = false;
  actualizarBotonRegistrar();
  enfocarResultado(pisSeleccionado);
});

btnCambiar.addEventListener("click", () => {
  consulta += 1;
  clearTimeout(temporizador);
  pisInput.value = "";
  limpiarSeleccionResidente();
  limpiarResultados();
  document
    .querySelectorAll(
      "#pis-ninos input, #pis-inv-ninos input, #pis-bloque-invitado input:not([type='radio'])",
    )
    .forEach((campo) => {
      campo.value = "";
    });
  limpiarErroresCampos();
  ocultarAviso("pis-error");
  pisInput.focus();
});

const radiosTipo = [...document.querySelectorAll('input[name="pis-tipo"]')];
const bloqueNinos = document.getElementById("pis-bloque-ninos");
const bloqueInvitado = document.getElementById("pis-bloque-invitado");

function tipoActivo() {
  const marcado = radiosTipo.find((radio) => radio.checked);
  return marcado ? marcado.value : "solo";
}

let ninosResidente = null;
let ninosInvitado = null;

function actualizarBotonRegistrar() {
  const tipo = tipoActivo();
  let texto = window.t("piscina.registrar_entrada");
  if (tipo === "ninos") {
    const cuantas = ninosResidente ? ninosResidente.contarDatos() : 0;
    if (cuantas === 0) texto = window.t("piscina.registrar_con_ninos");
    else if (cuantas === 1) texto = window.t("piscina.registrar_con_uno");
    else texto = window.t("piscina.registrar_con_varios", { ninos: cuantas });
  } else if (tipo === "invitado") {
    texto = window.t("piscina.registrar_invitado");
  }
  btnRegistrar.textContent = texto;
}

function crearCampoNino(etiqueta, clase, extras) {
  const label = document.createElement("label");
  label.textContent = etiqueta;
  const input = document.createElement("input");
  input.type = "text";
  input.className = clase;
  if (extras.maxlength) input.maxLength = extras.maxlength;
  if (extras.inputmode) input.inputMode = extras.inputmode;
  if (extras.autocomplete) input.autocomplete = extras.autocomplete;
  label.appendChild(input);
  return label;
}

function nuevaFilaNino(numero, prefijo) {
  const fila = document.createElement("fieldset");
  fila.className = "piscina-nino";
  const legend = document.createElement("legend");
  legend.className = "solo-lector";
  legend.textContent = window.t("js.piscina.nino_etiqueta", { fila: numero });
  fila.appendChild(legend);

  const campos = document.createElement("div");
  campos.className = "piscina-nino-campos";
  campos.appendChild(
    crearCampoNino(window.t("js.piscina.fila_nombres"), "nino-nombres", {
      maxlength: 40,
    }),
  );
  campos.appendChild(
    crearCampoNino(window.t("js.piscina.fila_apellidos"), "nino-apellidos", {
      maxlength: 40,
    }),
  );
  campos.appendChild(
    crearCampoNino(window.t("js.piscina.fila_edad"), "nino-edad", {
      maxlength: 2,
      inputmode: "numeric",
      autocomplete: "off",
    }),
  );
  const quitar = document.createElement("button");
  quitar.type = "button";
  quitar.className = "quitar-nino";
  quitar.textContent = "✕";
  quitar.setAttribute(
    "aria-label",
    window.t("js.piscina.quitar_nino", { fila: numero }),
  );
  campos.appendChild(quitar);
  fila.appendChild(campos);

  const error = document.createElement("p");
  error.className = "piscina-error-campo";
  const secuencia = ++secuenciaErrorNino;
  error.id = "pis-nino-error-" + prefijo + "-" + secuencia;
  error.setAttribute("role", "alert");
  error.hidden = true;
  fila.appendChild(error);
  return fila;
}

function marcarCampoInvalido(campo, errorP) {
  campo.setAttribute("aria-invalid", "true");
  if (errorP && errorP.id) campo.setAttribute("aria-describedby", errorP.id);
}

function limpiarFilaError(fila) {
  fila
    .querySelectorAll('[aria-invalid="true"], [aria-describedby]')
    .forEach((campo) => {
      campo.removeAttribute("aria-invalid");
      campo.removeAttribute("aria-describedby");
    });
  const error = fila.querySelector(".piscina-error-campo");
  if (error) {
    error.hidden = true;
    error.textContent = "";
  }
}

function crearListaNinos(contenedorId, btnMasId, avisoMaxId, prefijo) {
  const contenedor = document.getElementById(contenedorId);
  const btnMas = document.getElementById(btnMasId);
  const avisoMax = document.getElementById(avisoMaxId);

  function filas() {
    return [...contenedor.querySelectorAll(".piscina-nino")];
  }

  function renumerar() {
    filas().forEach((fila, indice) => {
      const numero = indice + 1;
      const legend = fila.querySelector(".solo-lector");
      if (legend)
        legend.textContent = window.t("js.piscina.nino_etiqueta", {
          fila: numero,
        });
      const quitar = fila.querySelector(".quitar-nino");
      if (quitar)
        quitar.setAttribute(
          "aria-label",
          window.t("js.piscina.quitar_nino", { fila: numero }),
        );
    });
  }

  function sincronizarMaximo() {
    const total = filas().length;
    const lleno = total >= MAX_NINOS;
    btnMas.disabled = lleno;
    avisoMax.hidden = !lleno;
    if (lleno) btnMas.setAttribute("aria-describedby", avisoMax.id);
    else btnMas.removeAttribute("aria-describedby");
    actualizarBotonRegistrar();
  }

  function agregar() {
    const total = filas().length;
    if (total >= MAX_NINOS) {
      avisoMax.hidden = false;
      return null;
    }
    const fila = nuevaFilaNino(total + 1, prefijo);
    contenedor.appendChild(fila);
    sincronizarMaximo();
    return fila;
  }

  function limpiarFila(fila) {
    fila.querySelectorAll("input").forEach((campo) => {
      campo.value = "";
    });
    limpiarFilaError(fila);
  }

  btnMas.addEventListener("click", () => {
    agregar();
  });

  contenedor.addEventListener("click", (e) => {
    const boton = e.target.closest(".quitar-nino");
    if (!boton) return;
    const fila = boton.closest(".piscina-nino");
    if (!fila) return;
    if (filas().length <= 1) {
      limpiarFila(fila);
    } else {
      fila.remove();
    }
    renumerar();
    sincronizarMaximo();
    limpiarErroresCampos();
    ocultarAviso("pis-error");
  });

  contenedor.addEventListener("input", (e) => {
    const campo = e.target.closest("input");
    if (!campo) return;
    campo.removeAttribute("aria-invalid");
    campo.removeAttribute("aria-describedby");
    const fila = campo.closest(".piscina-nino");
    if (fila && !fila.querySelector('[aria-invalid="true"]')) {
      const error = fila.querySelector(".piscina-error-campo");
      if (error) {
        error.hidden = true;
        error.textContent = "";
      }
    }
    ocultarAviso("pis-error");
    actualizarBotonRegistrar();
  });

  renumerar();
  sincronizarMaximo();

  function filaConDatos(fila) {
    return [...fila.querySelectorAll("input")].some(
      (campo) => campo.value.trim() !== "",
    );
  }

  return {
    contenedor,
    agregar,
    filas,
    contar: () => filas().length,
    contarDatos: () => filas().filter(filaConDatos).length,
  };
}

ninosResidente = crearListaNinos(
  "pis-ninos",
  "btn-mas-nino",
  "pis-max-nino",
  "res",
);
ninosInvitado = crearListaNinos(
  "pis-inv-ninos",
  "btn-mas-inv-nino",
  "pis-max-inv-nino",
  "inv",
);

function aplicarTipo() {
  const tipo = tipoActivo();
  if (tipo === "ninos") {
    if (ninosResidente.contar() === 0) ninosResidente.agregar();
    bloqueNinos.hidden = false;
    bloqueInvitado.hidden = true;
  } else if (tipo === "invitado") {
    bloqueNinos.hidden = true;
    bloqueInvitado.hidden = false;
    pisPadrinoResumen.textContent = "";
    if (nombreSeleccionado) {
      pisPadrinoResumen.textContent = window.t("piscina.invitado_de", {
        nombre: nombreSeleccionado,
      });
    }
  } else {
    bloqueNinos.hidden = true;
    bloqueInvitado.hidden = true;
  }
  actualizarBotonRegistrar();
}

radiosTipo.forEach((radio) =>
  radio.addEventListener("change", () => {
    ocultarAviso("pis-error");
    limpiarErrorInvitado();
    aplicarTipo();
  }),
);

function limpiarErrorInvitado() {
  [campoInvitadoNombres, campoInvitadoApellidos].forEach((campo) => {
    campo.removeAttribute("aria-invalid");
    campo.removeAttribute("aria-describedby");
  });
  ocultarErrorInvitado();
}

function validarInvitado() {
  const errorP = document.getElementById("pis-error-invitado");
  const nombres = campoInvitadoNombres.value.trim();
  const apellidos = campoInvitadoApellidos.value.trim();
  limpiarErrorInvitado();
  const errores = [];
  if (!nombres || nombres.length > 40) {
    marcarCampoInvalido(campoInvitadoNombres, errorP);
    errores.push(window.t("js.piscina.error_nombre_invitado"));
  }
  if (
    !apellidos ||
    apellidos.length > 40 ||
    (nombres && apellidos && nombres.length + 1 + apellidos.length > 80)
  ) {
    marcarCampoInvalido(campoInvitadoApellidos, errorP);
    errores.push(window.t("js.piscina.error_apellido_invitado"));
  }
  if (errores.length) {
    if (errorP) {
      errorP.textContent = errores[0];
      errorP.hidden = false;
    }
    return { error: errores[0] };
  }
  return { nombres, apellidos };
}

[campoInvitadoNombres, campoInvitadoApellidos].forEach((campo) => {
  campo.addEventListener("input", () => {
    campo.removeAttribute("aria-invalid");
    campo.removeAttribute("aria-describedby");
    const errorP = document.getElementById("pis-error-invitado");
    const nombresInvalido = campoInvitadoNombres.hasAttribute("aria-invalid");
    const apellidosInvalido =
      campoInvitadoApellidos.hasAttribute("aria-invalid");
    if (nombresInvalido || apellidosInvalido) {
      if (errorP) {
        errorP.textContent = window.t(
          nombresInvalido
            ? "js.piscina.error_nombre_invitado"
            : "js.piscina.error_apellido_invitado",
        );
        errorP.hidden = false;
      }
    } else {
      ocultarErrorInvitado();
    }
    ocultarAviso("pis-error");
  });
});

function validarFilaNino(fila, numero) {
  const campoNombres = fila.querySelector(".nino-nombres");
  const campoApellidos = fila.querySelector(".nino-apellidos");
  const campoEdad = fila.querySelector(".nino-edad");
  const errorP = fila.querySelector(".piscina-error-campo");
  limpiarFilaError(fila);
  const nombres = campoNombres.value.trim();
  const apellidos = campoApellidos.value.trim();
  const edadTexto = campoEdad.value.trim();
  if (!nombres && !apellidos && !edadTexto) return { vacio: true };

  const errores = [];
  let nombreInvalido = false;
  let apellidoInvalido = false;
  let edadInvalida = false;
  const msgNombre = window.t("js.piscina.error_nombre_nino", { fila: numero });
  const msgApellido = window.t("js.piscina.error_apellido_nino", {
    fila: numero,
  });
  const msgEdad = window.t("js.piscina.error_edad_nino", { fila: numero });

  if (!nombres && !apellidos) {
    errores.push(window.t("js.piscina.completa_nino", { fila: numero }));
    nombreInvalido = true;
    apellidoInvalido = true;
  } else if (!nombres) {
    errores.push(msgNombre);
    nombreInvalido = true;
  } else if (!apellidos) {
    errores.push(msgApellido);
    apellidoInvalido = true;
  }
  if (nombres && nombres.length > 40) {
    if (!errores.includes(msgNombre)) errores.push(msgNombre);
    nombreInvalido = true;
  }
  if (apellidos && apellidos.length > 40) {
    if (!errores.includes(msgApellido)) errores.push(msgApellido);
    apellidoInvalido = true;
  }
  if (nombres && apellidos && nombres.length + 1 + apellidos.length > 80) {
    if (!errores.includes(msgNombre)) errores.push(msgNombre);
    if (!errores.includes(msgApellido)) errores.push(msgApellido);
    nombreInvalido = true;
    apellidoInvalido = true;
  }

  let edad = null;
  if (edadTexto !== "") {
    if (!/^\d{1,2}$/.test(edadTexto)) {
      edadInvalida = true;
      errores.push(msgEdad);
    } else {
      const valor = Number(edadTexto);
      if (valor < 0 || valor > 17) {
        edadInvalida = true;
        errores.push(msgEdad);
      } else {
        edad = valor;
      }
    }
  }

  if (nombreInvalido) marcarCampoInvalido(campoNombres, errorP);
  if (apellidoInvalido) marcarCampoInvalido(campoApellidos, errorP);
  if (edadInvalida) marcarCampoInvalido(campoEdad, errorP);
  if (errores.length) {
    const texto = errores.join(" ");
    if (errorP) {
      errorP.textContent = texto;
      errorP.hidden = false;
    }
    return { error: texto };
  }
  return { nino: { nombres, apellidos, edad } };
}

function validarListaNinos(gestor) {
  const ninos = [];
  let primerError = null;
  gestor.filas().forEach((fila, indice) => {
    const resultado = validarFilaNino(fila, indice + 1);
    if (resultado.vacio) return;
    if (resultado.error) {
      if (primerError === null) primerError = resultado.error;
      return;
    }
    ninos.push(resultado.nino);
  });
  return { ninos, error: primerError };
}

function residenteSeleccionado() {
  const valor = pisResidentId.value.trim();
  if (!valor) return null;
  const id = Number(valor);
  return Number.isInteger(id) ? id : null;
}

async function enviarRegistro(url, cuerpo, errorPorDefecto) {
  if (enviando) return;
  enviando = true;
  btnRegistrar.disabled = true;
  let exito = false;
  try {
    const r = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(cuerpo),
    });
    const j = await r.json().catch(() => ({}));
    if (r.ok && j.ok) {
      trasExitoPiscina(j.message || window.t("js.piscina.ingreso_registrado"));
      exito = true;
      return;
    }
    mostrarErrorEnPagina("pis-error", j.detail || errorPorDefecto);
  } catch (error) {
    console.error("piscina:", error);
    mostrarErrorEnPagina("pis-error", errorPorDefecto);
  } finally {
    enviando = false;
    if (!exito) btnRegistrar.disabled = false;
  }
}

btnRegistrar.addEventListener("click", async () => {
  if (enviando) return;
  ocultarAviso("pis-error");
  limpiarErroresCampos();
  const rid = residenteSeleccionado();
  if (rid === null) {
    mostrarErrorEnPagina("pis-error", window.t("piscina.selecciona_residente"));
    return;
  }
  const tipo = tipoActivo();
  if (tipo === "solo") {
    await enviarRegistro(
      "/api/piscina/ingreso",
      { resident_id: rid },
      window.t("js.piscina.error_entrada"),
    );
    return;
  }
  if (tipo === "ninos") {
    const { ninos, error } = validarListaNinos(ninosResidente);
    if (error) {
      return;
    }
    if (!ninos.length) {
      mostrarErrorEnPagina("pis-error", window.t("js.piscina.agrega_nino"));
      return;
    }
    await enviarRegistro(
      "/api/piscina/ingreso-nino",
      { acompanante_id: rid, ninos },
      window.t("js.piscina.error_nino"),
    );
    return;
  }
  const invitado = validarInvitado();
  if (invitado.error) {
    return;
  }
  const { ninos, error } = validarListaNinos(ninosInvitado);
  if (error) {
    return;
  }
  await enviarRegistro(
    "/api/piscina/ingreso-invitado",
    {
      nombres: invitado.nombres,
      apellidos: invitado.apellidos,
      padrino_id: rid,
      ninos,
    },
    window.t("js.piscina.error_invitado"),
  );
});

// Salida: el botón de un grupo cierra la cabecera y todos sus niños abiertos.
const seccionAhora = document.getElementById("piscina-ahora");
const dialogoSalida = document.getElementById("dialogo-salida");
const salidaTexto = document.getElementById("salida-texto");
const salidaLista = document.getElementById("salida-lista");
const salidaCancelar = document.getElementById("salida-cancelar");
const salidaAceptar = document.getElementById("salida-aceptar");
let salidaPendiente = null;
let saliendo = false;

function cerrarDialogoSalida(restaurarFoco) {
  if (dialogoSalida.open) {
    if (typeof dialogoSalida.close === "function") dialogoSalida.close();
    else dialogoSalida.removeAttribute("open");
  }
  const pendiente = salidaPendiente;
  salidaPendiente = null;
  if (restaurarFoco && pendiente && pendiente.boton) {
    try {
      pendiente.boton.focus({ preventScroll: true });
    } catch (error) {
      console.error("piscina: foco de salida:", error);
    }
  }
}

seccionAhora.addEventListener("click", (e) => {
  if (saliendo) return;
  const boton = e.target.closest("[data-salir]");
  if (!boton) return;
  const grupo = boton.closest(".piscina-grupo");
  if (!grupo) return;
  const nombres = [];
  const nombreCabecera = grupo.querySelector(".piscina-grupo-nombre");
  if (nombreCabecera) {
    const texto = nombreCabecera.textContent.trim();
    if (texto) nombres.push(texto);
  }
  grupo.querySelectorAll(".piscina-nino-nombre").forEach((el) => {
    const texto = el.textContent.trim();
    if (texto) nombres.push(texto);
  });
  salidaLista.replaceChildren();
  nombres.forEach((nombre) => {
    const item = document.createElement("li");
    item.textContent = nombre;
    salidaLista.appendChild(item);
  });
  salidaTexto.textContent = window.t(
    nombres.length === 1
      ? "piscina.confirmar_salida_texto_uno"
      : "piscina.confirmar_salida_texto_varios",
  );
  salidaPendiente = { id: boton.dataset.salir, boton, nombres };
  salidaAceptar.disabled = false;
  ocultarAviso(AVISO_PISCINA);
  if (typeof dialogoSalida.showModal === "function") dialogoSalida.showModal();
  else if (typeof dialogoSalida.show === "function") dialogoSalida.show();
  else dialogoSalida.setAttribute("open", "");
  requestAnimationFrame(() => {
    try {
      salidaCancelar.focus({ preventScroll: true });
    } catch (error) {
      console.error("piscina: foco al cancelar:", error);
    }
  });
});

salidaCancelar.addEventListener("click", () => {
  if (saliendo) return;
  cerrarDialogoSalida(true);
});

document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape" || !dialogoSalida.open || saliendo) return;
  e.preventDefault();
  cerrarDialogoSalida(true);
});

dialogoSalida.addEventListener("cancel", (e) => {
  e.preventDefault();
  if (saliendo) return;
  cerrarDialogoSalida(true);
});

dialogoSalida.addEventListener("click", (e) => {
  if (e.target !== dialogoSalida || saliendo) return;
  cerrarDialogoSalida(true);
});

salidaAceptar.addEventListener("click", async () => {
  if (!salidaPendiente || salidaAceptar.disabled || saliendo) return;
  const pendiente = salidaPendiente;
  saliendo = true;
  salidaAceptar.disabled = true;
  salidaCancelar.disabled = true;
  if (pendiente.boton) pendiente.boton.disabled = true;
  ocultarAviso(AVISO_PISCINA);
  try {
    const r = await fetch(
      "/api/piscina/salida/" + encodeURIComponent(pendiente.id),
      { method: "POST" },
    );
    const j = await r.json().catch(() => ({}));
    if (r.ok && j.ok) {
      salidaPendiente = null;
      if (dialogoSalida.open) dialogoSalida.close();
      trasExitoPiscina(j.message || window.t("js.piscina.salida_registrada"));
      return;
    }
    if (r.status === 404) {
      try {
        sessionStorage.setItem(
          CLAVE_ERROR_PISCINA,
          window.t("js.piscina.error_ya_fuera"),
        );
      } catch (error) {
        console.error("piscina: guardar error pendiente:", error);
      }
      cerrarDialogoSalida(false);
      location.reload();
      return;
    }
    if (pendiente.boton) pendiente.boton.disabled = false;
    cerrarDialogoSalida(true);
    mostrarErrorEnPagina("piscina-error", j.detail || ERROR_SALIDA());
  } catch (error) {
    console.error("piscina:", error);
    if (pendiente.boton) pendiente.boton.disabled = false;
    cerrarDialogoSalida(true);
    mostrarErrorEnPagina("piscina-error", ERROR_SALIDA());
  } finally {
    saliendo = false;
    salidaCancelar.disabled = false;
    salidaAceptar.disabled = false;
  }
});

aplicarTipo();
