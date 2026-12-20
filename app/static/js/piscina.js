// Requiere app.js (base.html lo carga antes): usa esc() y los helpers comunes.
if (
  typeof esc !== "function"
  || typeof textoDestino !== "function"
  || typeof configuracionConjunto !== "function"
  || typeof consumirAviso !== "function"
  || typeof recordarAviso !== "function"
  || typeof recordarDestino !== "function"
  || typeof ocultarAviso !== "function"
) {
  throw new Error("piscina.js requiere cargar app.js antes");
}
const AVISO_PISCINA = "piscina-aviso";
const DESTINO_AVISO = "#piscina-aviso";
const DESTINO_TABLA = "#piscina-ahora";
const avisoPiscina = document.getElementById(AVISO_PISCINA);
const ERROR_SALIDA = () => window.tSeguro("js.piscina.error_salida");

// El mensaje de la API viaja a la recarga y se muestra junto a la tabla.
if (avisoPiscina) {
  const avisoPendiente = consumirAviso();
  if (avisoPendiente) {
    avisoPiscina.textContent = avisoPendiente;
    avisoPiscina.hidden = false;
  }
}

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
const pisResidentId = document.getElementById("pis-resident-id");
const pisSeleccionado = document.getElementById("pis-seleccionado");

let consulta = 0;
pisInput.addEventListener("input", () => {
  const q = pisInput.value.trim();
  pisResidentId.value = "";
  pisSeleccionado.textContent = "";
  if (q.length < 2) { pisResultados.innerHTML = ""; return; }
  const id = ++consulta;
  setTimeout(async () => {
    if (id !== consulta) return;
    const r = await fetch("/api/residentes?q=" + encodeURIComponent(q));
    if (!r.ok || id !== consulta) return;
    const j = await r.json();
    pisResultados.innerHTML = j.residentes.length
      ? j.residentes.map(r => {
        const destino = textoDestino(r.tower, r.apartment, {conEtiquetas: true}) || "—";
        return '<button type="button" class="small" data-id="' + esc(r.id) + '" data-nombre="' + esc(r.nombre) + '" data-destino="' + esc(destino) + '">' + esc(r.nombre) + " (" + esc(r.username) + ") · " + esc(destino) + "</button>";
      }).join("")
      : '<p class="hint">' + esc(window.t("js.piscina.sin_resultados")) + '</p>';
  }, 300);
});

pisResultados.addEventListener("click", e => {
  const btn = e.target.closest("[data-id]");
  if (!btn) return;
  pisResidentId.value = btn.dataset.id;
  pisInput.value = btn.dataset.nombre + " · " + btn.dataset.destino;
  pisSeleccionado.textContent = window.t("js.piscina.seleccionado", {nombre: btn.dataset.nombre + " · " + btn.dataset.destino});
  document.getElementById("pis-padrino-muestra").value = btn.dataset.nombre + " · " + btn.dataset.destino;
  pisResultados.innerHTML = "";
});

function seleccionado() {
  if (!pisResidentId.value) { alert(window.t("js.piscina.busca_selecciona")); return null; }
  return parseInt(pisResidentId.value, 10);
}

function filaNino() {
  const div = document.createElement("div");
  div.className = "row fila-nino";
  div.innerHTML =
    '<label>' + esc(window.t("js.piscina.fila_nombres")) + ' <input class="nino-nombres" maxlength="40" placeholder="' + esc(window.t("js.piscina.fila_nombres_placeholder")) + '"></label>' +
    '<label>' + esc(window.t("js.piscina.fila_apellidos")) + ' <input class="nino-apellidos" maxlength="40" placeholder="' + esc(window.t("js.piscina.fila_apellidos_placeholder")) + '"></label>' +
    '<label>' + esc(window.t("js.piscina.fila_edad")) + ' <input class="nino-edad" inputmode="numeric" size="3"></label>' +
    '<button type="button" class="small quitar-nino" aria-label="' + esc(window.t("js.piscina.quitar")) + '">✕</button>';
  return div;
}

function listaNinos(contenedorId, btnMasId) {
  const cont = document.getElementById(contenedorId);
  const sincronizar = () => {
    const filas = cont.querySelectorAll(".fila-nino");
    filas.forEach(f => (f.querySelector(".quitar-nino").style.visibility = filas.length > 1 ? "visible" : "hidden"));
  };
  document.getElementById(btnMasId).addEventListener("click", () => {
    cont.appendChild(filaNino());
    sincronizar();
  });
  cont.addEventListener("click", e => {
    const btn = e.target.closest(".quitar-nino");
    if (!btn) return;
    btn.closest(".fila-nino").remove();
    sincronizar();
  });
  cont.appendChild(filaNino());
  sincronizar();
  return () =>
    [...cont.querySelectorAll(".fila-nino")].map(f => ({
      nombres: f.querySelector(".nino-nombres").value.trim(),
      apellidos: f.querySelector(".nino-apellidos").value.trim(),
      edad: f.querySelector(".nino-edad").value.trim(),
    }));
}

const ninosResidente = listaNinos("pis-ninos", "btn-mas-nino");
const ninosInvitado = listaNinos("pis-inv-ninos", "btn-mas-inv-nino");

function ninosValidados(valores) {
  const ninos = [];
  for (let i = 0; i < valores.length; i++) {
    const v = valores[i];
    if (!v.nombres && !v.apellidos && !v.edad) continue;
    if (!v.nombres || !v.apellidos) {
      alert(window.t("js.piscina.completa_nino", {fila: i + 1}));
      return null;
    }
    ninos.push({nombres: v.nombres, apellidos: v.apellidos, edad: v.edad === "" ? null : parseInt(v.edad, 10)});
  }
  if (ninos.length > 10) { alert(window.t("js.piscina.max_ninos")); return null; }
  return ninos;
}

async function enviar(url, cuerpo, btn, errorPorDefecto) {
  if (btn.disabled) return;  // un solo envío por toque: sin dobles registros
  btn.disabled = true;
  ocultarAviso(AVISO_PISCINA);
  try {
    const r = await fetch(url, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(cuerpo)});
    const j = await r.json().catch(() => ({}));
    if (r.ok && j.ok) {
      trasExitoPiscina(j.message || window.t("js.piscina.ingreso_registrado"));
      return;
    }
    alert(j.detail || errorPorDefecto);
  } catch (error) {
    console.error("piscina:", error);
    alert(errorPorDefecto);
  } finally {
    btn.disabled = false;
  }
}

document.getElementById("btn-ingreso-nino").addEventListener("click", async e => {
  const rid = seleccionado();
  if (rid === null) return;
  const ninos = ninosValidados(ninosResidente());
  if (ninos === null) return;
  if (!ninos.length) { alert(window.t("js.piscina.agrega_nino")); return; }
  await enviar("/api/piscina/ingreso-nino", {acompanante_id: rid, ninos}, e.currentTarget, window.t("js.piscina.error_nino"));
});

document.getElementById("btn-ingreso-invitado").addEventListener("click", async e => {
  const rid = seleccionado();
  if (rid === null) return;
  const nombres = document.getElementById("pis-invitado-nombres").value.trim();
  const apellidos = document.getElementById("pis-invitado-apellidos").value.trim();
  if (!nombres || !apellidos) { alert(window.t("js.piscina.digita_invitado")); return; }
  const ninos = ninosValidados(ninosInvitado());
  if (ninos === null) return;
  await enviar("/api/piscina/ingreso-invitado", {nombres, apellidos, padrino_id: rid, ninos}, e.currentTarget, window.t("js.piscina.error_invitado"));
});

document.getElementById("btn-ingreso-adulto").addEventListener("click", async e => {
  const rid = seleccionado();
  if (rid === null) return;
  await enviar("/api/piscina/ingreso", {resident_id: rid}, e.currentTarget, window.t("js.piscina.error_entrada"));
});

// Salida: el niño nunca sale solo — el botón del acompañante cierra al grupo
document.querySelectorAll("[data-salir]").forEach(btn => btn.addEventListener("click", async () => {
  const ninos = btn.dataset.ninos || "";
  const mensaje = ninos
    ? window.t("js.piscina.confirmar_sale_con", {persona: btn.dataset.persona, ninos})
    : window.t("js.piscina.confirmar_salida", {persona: btn.dataset.persona});
  if (!confirm(mensaje)) return;
  if (btn.disabled) return;
  btn.disabled = true;
  ocultarAviso(AVISO_PISCINA);
  try {
    const r = await fetch("/api/piscina/salida/" + btn.dataset.salir, {method: "POST"});
    const j = await r.json().catch(() => ({}));
    if (r.ok && j.ok) {
      trasExitoPiscina(j.message || window.t("js.piscina.salida_registrada"));
    } else alert(j.detail || ERROR_SALIDA());
  } catch (error) {
    console.error("piscina:", error);
    alert(ERROR_SALIDA());
  } finally {
    btn.disabled = false;
  }
}));
