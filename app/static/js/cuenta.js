const form = document.getElementById("pw-form");
if (form)
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    ocultarAviso("pw-aviso");
    const data = Object.fromEntries(new FormData(form).entries());
    if (data.nueva !== data.repetir) {
      alert(window.tSeguro("js.cuenta.claves_no_coinciden"));
      return;
    }
    try {
      const r = await fetch("/api/me/password", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ actual: data.actual, nueva: data.nueva }),
      });
      const j = await leerJson(r);
      if (r.ok && j.ok) {
        avisarEnPagina(
          "pw-aviso",
          window.tSeguro("js.cuenta.clave_actualizada"),
        );
        form.reset();
      } else alert(j.detail || window.tSeguro("js.cuenta.error_cambiar_clave"));
    } catch (error) {
      console.error("cambiar clave:", error);
      alert(
        window.tSeguro("js.cuenta.no_cambiar_clave", {
          conexion: AVISO_SIN_CONEXION,
        }),
      );
    }
  });

const ETIQUETAS_FORMATO = {
  qr: window.tSeguro("js.cuenta.fmt_qr"),
  barras: window.tSeguro("js.cuenta.fmt_barras"),
};

async function patchPerfil(payload) {
  const r = await fetch("/api/perfil", {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const j = await leerJson(r);
  return { r, j };
}

const contactoForm = document.getElementById("contacto-form");
if (contactoForm)
  contactoForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    ocultarAviso("contacto-aviso");
    const celular = contactoForm
      .querySelector("input[name=celular]")
      .value.trim();
    const email = contactoForm.querySelector("input[name=email]").value.trim();
    try {
      const { r, j } = await patchPerfil({ celular, email });
      if (r.ok && j.ok) {
        // El backend normaliza el celular (prefijo 57) y el correo (minúsculas).
        contactoForm.querySelector("input[name=celular]").value =
          j.celular ?? "";
        contactoForm.querySelector("input[name=email]").value = j.email ?? "";
        avisarEnPagina(
          "contacto-aviso",
          window.tSeguro("js.cuenta.contacto_guardado"),
        );
      } else
        alert(j.detail || window.tSeguro("js.cuenta.error_guardar_contacto"));
    } catch {
      alert(
        window.tSeguro("js.cuenta.no_guardar_contacto", {
          conexion: AVISO_SIN_CONEXION,
        }),
      );
    }
  });

const formatoForm = document.getElementById("formato-form");
if (formatoForm)
  formatoForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    ocultarAviso("formato-aviso");
    const elegido = formatoForm.querySelector(
      'input[name="formato-codigo"]:checked',
    );
    const formato = elegido ? elegido.value : "";
    if (!Object.prototype.hasOwnProperty.call(ETIQUETAS_FORMATO, formato)) {
      alert(window.tSeguro("js.cuenta.elige_formato"));
      return;
    }
    try {
      const { r, j } = await patchPerfil({ formato_codigo: formato });
      const guardado = String(j.formato_codigo || "").toLowerCase();
      if (
        r.ok &&
        j.ok &&
        Object.prototype.hasOwnProperty.call(ETIQUETAS_FORMATO, guardado)
      ) {
        const radiosFormato = formatoForm.querySelectorAll(
          'input[name="formato-codigo"]',
        );
        radiosFormato.forEach((radio) => {
          radio.checked = radio.value === guardado;
        });
        avisarEnPagina(
          "formato-aviso",
          window.tSeguro("js.cuenta.formato_guardado", {
            formato: ETIQUETAS_FORMATO[guardado],
          }),
        );
      } else {
        alert(j.detail || window.tSeguro("js.cuenta.no_guardar_formato"));
      }
    } catch (error) {
      console.error("guardar formato:", error);
      alert(
        window.tSeguro("js.cuenta.no_guardar_formato_red", {
          conexion: AVISO_SIN_CONEXION,
        }),
      );
    }
  });

// 2FA TOTP (SOC2 CC6.1): estado + setup en dos pasos
(async () => {
  const estado = document.getElementById("2fa-estado");
  const btnIniciar = document.getElementById("2fa-iniciar");
  const btnRegen = document.getElementById("2fa-regenerar");
  const box = document.getElementById("2fa-setup");
  if (!estado || !btnIniciar) return;
  let j;
  try {
    const r = await fetch("/api/me/2fa/status");
    j = await leerJson(r);
    if (
      !r.ok ||
      typeof j.enabled !== "boolean" ||
      typeof j.respaldos_restantes !== "number"
    ) {
      estado.textContent = window.tSeguro("js.cuenta.2fa_estado_error");
      return;
    }
  } catch (error) {
    console.error("estado 2FA:", error);
    estado.textContent = window.tSeguro("js.cuenta.2fa_estado_red", {
      conexion: AVISO_SIN_CONEXION,
    });
    return;
  }
  estado.textContent = j.enabled
    ? window.tSeguro("js.cuenta.2fa_activo", { n: j.respaldos_restantes })
    : window.tSeguro("js.cuenta.2fa_inactivo");
  btnRegen.hidden = !j.enabled;
  btnIniciar.textContent = j.enabled
    ? window.tSeguro("js.cuenta.2fa_reconfigurar")
    : window.tSeguro("js.cuenta.2fa_activar");
  btnIniciar.onclick = async () => {
    const actual = prompt(window.tSeguro("js.cuenta.2fa_prompt_iniciar"));
    if (actual === null) return;
    try {
      const rs = await fetch("/api/me/2fa/setup/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ actual }),
      });
      const sj = await leerJson(rs);
      if (!rs.ok || !sj.qr_data_uri || !sj.secreto) {
        alert(sj.detail || window.tSeguro("js.cuenta.2fa_error_iniciar"));
        return;
      }
      box.hidden = false;
      document.getElementById("2fa-qr").src = sj.qr_data_uri;
      document.getElementById("2fa-secreto").textContent = sj.secreto;
    } catch (error) {
      console.error("iniciar 2FA:", error);
      alert(
        window.tSeguro("js.cuenta.2fa_error_iniciar_red", {
          conexion: AVISO_SIN_CONEXION,
        }),
      );
    }
  };
  btnRegen.onclick = async () => {
    if (!confirm(window.tSeguro("js.cuenta.2fa_confirmar_regen"))) return;
    const actual = prompt(window.tSeguro("js.cuenta.2fa_prompt_regen"));
    if (actual === null) return;
    try {
      const rr = await fetch("/api/me/2fa/backup/regenerar", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ actual }),
      });
      const rj = await leerJson(rr);
      if (!rr.ok || !Array.isArray(rj.codigos_respaldo)) {
        alert(rj.detail || window.tSeguro("js.cuenta.2fa_error_regen"));
        return;
      }
      alert(
        window.tSeguro("js.cuenta.2fa_nuevos_codigos") +
          rj.codigos_respaldo.join("\n"),
      );
    } catch (error) {
      console.error("regenerar códigos 2FA:", error);
      alert(
        window.tSeguro("js.cuenta.2fa_error_regen_red", {
          conexion: AVISO_SIN_CONEXION,
        }),
      );
    }
  };
  const form2 = document.getElementById("2fa-form");
  form2.addEventListener("submit", async (e) => {
    e.preventDefault();
    const code = new FormData(form2).get("code");
    try {
      const rv = await fetch("/api/me/2fa/setup/verify", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code }),
      });
      const vj = await leerJson(rv);
      if (!rv.ok) {
        alert(vj.detail || window.tSeguro("login2fa.error_codigo"));
        return;
      }
      if (!Array.isArray(vj.codigos_respaldo)) {
        alert(window.tSeguro("js.cuenta.2fa_error_activar"));
        return;
      }
      alert(
        window.tSeguro("js.cuenta.2fa_activado") +
          vj.codigos_respaldo.join("\n"),
      );
      location.reload();
    } catch (error) {
      console.error("verificar 2FA:", error);
      alert(
        window.tSeguro("js.cuenta.2fa_error_activar_red", {
          conexion: AVISO_SIN_CONEXION,
        }),
      );
    }
  });
})();
