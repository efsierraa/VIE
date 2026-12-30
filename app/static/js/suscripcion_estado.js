// Sondea el estado público del pago mientras la suscripción está pendiente.
// Asume un único bloque `[data-suscripcion-estado]` por página. Encadena un
// único timeout, pausa el sondeo cuando la pestaña está oculta y permite hasta
// cinco minutos de tiempo activo; los fallos transitorios no detienen el sondeo.

const DURACION_ESPERA_MS = 5 * 60 * 1000;
const INTERVALO_MS = 4000;
const PRIMER_INTENTO_MS = 1000;
const DEMORA_RECARGA_MS = 800;
const FETCH_TIMEOUT_MS = 10000;

const mismaOrigen = (valor) => {
  try {
    const destino = new URL(valor, window.location.origin);
    return destino.origin === window.location.origin;
  } catch (error) {
    return false;
  }
};

const raizEstado = document.querySelector("[data-suscripcion-estado]");
if (raizEstado && raizEstado.dataset.estado === "pendiente") {
  const url = (raizEstado.dataset.estadoUrl || "").trim();
  if (url && mismaOrigen(url)) {
    const listaTerminales = (raizEstado.dataset.estadosTerminales || "")
      .split(",")
      .map((estado) => estado.trim())
      .filter(Boolean);
    const estadosTerminales = new Set(
      listaTerminales.length
        ? listaTerminales
        : ["activa", "gracia", "vencida", "cancelada", "cancelada_al_final"],
    );
    const aviso = raizEstado.querySelector("[data-suscripcion-poll]");
    const textoOk = raizEstado.dataset.pollOk || "";
    const textoError = raizEstado.dataset.pollError || textoOk;
    let limiteEspera = Date.now() + DURACION_ESPERA_MS;
    let ocultoDesde = document.hidden ? Date.now() : null;
    let recargarPendiente = false;
    let programado = null;
    let detenido = false;
    let navegando = false;
    let recargando = false;
    let enCurso = false;

    const mostrarAviso = (texto) => {
      if (!aviso || !texto) return;
      if (!aviso.hidden && aviso.textContent === texto) return;
      aviso.textContent = texto;
      aviso.hidden = false;
    };

    const cancelarProgramado = () => {
      if (programado !== null) clearTimeout(programado);
      programado = null;
    };

    const detener = (texto) => {
      detenido = true;
      cancelarProgramado();
      mostrarAviso(texto);
    };

    const programar = (ms) => {
      cancelarProgramado();
      if (detenido || document.hidden) return;
      if (Date.now() >= limiteEspera) {
        detener(textoError);
        return;
      }
      programado = setTimeout(revisar, ms);
    };

    const revisar = async () => {
      programado = null;
      if (detenido || document.hidden || enCurso) return;
      if (Date.now() >= limiteEspera) {
        detener(textoError);
        return;
      }
      enCurso = true;
      const controlador =
        typeof AbortController === "function" ? new AbortController() : null;
      let temporizador = null;
      try {
        const opciones = {
          headers: { Accept: "application/json" },
          cache: "no-store",
        };
        let peticion;
        if (controlador) {
          opciones.signal = controlador.signal;
          temporizador = setTimeout(
            () => controlador.abort(),
            FETCH_TIMEOUT_MS,
          );
          peticion = fetch(url, opciones);
        } else {
          // Sin AbortController (navegadores antiguos) el fetch no se cancela
          // al vencer el plazo; el sondeo espera el rechazo antes de reintentar.
          const tiempoAgotado = new Promise((_, rechazar) => {
            temporizador = setTimeout(
              () => rechazar(new Error("tiempo agotado")),
              FETCH_TIMEOUT_MS,
            );
          });
          tiempoAgotado.catch(() => {});
          peticion = Promise.race([fetch(url, opciones), tiempoAgotado]);
        }
        const respuesta = await peticion;
        if (!respuesta.ok) throw new Error("estado no disponible");
        const datos = await respuesta.json();
        const cambio = Boolean(
          datos &&
          typeof datos.estado === "string" &&
          estadosTerminales.has(datos.estado),
        );
        mostrarAviso(textoOk);
        if (cambio) {
          if (recargando) return;
          recargando = true;
          detenido = true;
          cancelarProgramado();
          programado = null;
          setTimeout(() => {
            if (navegando) {
              recargando = false;
              return;
            }
            if (document.hidden) {
              recargarPendiente = true;
              return;
            }
            location.reload();
          }, DEMORA_RECARGA_MS);
          return;
        }
      } catch (error) {
        mostrarAviso(textoError);
      } finally {
        clearTimeout(temporizador);
        enCurso = false;
      }
      programar(INTERVALO_MS);
    };

    document.querySelectorAll("form[data-suscripcion-form]").forEach((form) => {
      form.addEventListener("submit", () => {
        navegando = true;
        detenido = true;
        recargarPendiente = false;
        recargando = false;
        cancelarProgramado();
        setTimeout(() => {
          if (!navegando) return;
          navegando = false;
          if (recargarPendiente) {
            if (!document.hidden) {
              recargarPendiente = false;
              recargando = false;
              location.reload();
            }
            return;
          }
          if (recargando) {
            recargando = false;
            if (!document.hidden) {
              location.reload();
              return;
            }
          }
          detenido = false;
          if (programado === null) programar(0);
        }, 5000);
      });
    });

    document.addEventListener("visibilitychange", () => {
      if (document.hidden) {
        if (ocultoDesde === null) ocultoDesde = Date.now();
        cancelarProgramado();
        return;
      }
      if (recargarPendiente) {
        if (!navegando) {
          recargarPendiente = false;
          location.reload();
          return;
        }
        // El envío sigue en curso: se conserva el aviso para que el timeout
        // del submit o el próximo cambio de visibilidad recargue al terminar.
        return;
      }
      if (ocultoDesde !== null) {
        limiteEspera += Date.now() - ocultoDesde;
        ocultoDesde = null;
      }
      if (!detenido && programado === null) programar(0);
    });

    programar(PRIMER_INTENTO_MS);
  }
}
