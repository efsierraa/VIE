// Sondea el estado público del pago mientras la suscripción está pendiente.
// Encadena un único timeout y pausa el sondeo cuando la pestaña está oculta;
// si la red falla o se agota el tiempo, avisa y detiene el sondeo.

// 75 intentos × 4 s ≈ 5 min de ventana de espera.
const MAX_INTENTOS = 75;
const INTERVALO_MS = 4000;
const PRIMER_INTENTO_MS = 1000;
const DEMORA_RECARGA_MS = 800;
const FETCH_TIMEOUT_MS = 10000;
const FALLOS_PERMITIDOS = 3;

const raizEstado = document.querySelector("[data-suscripcion-estado]");
if (raizEstado && raizEstado.dataset.estado === "pendiente") {
  const url = (raizEstado.dataset.estadoUrl || "").trim();
  if (url) {
    const estadosTerminales = new Set(
      (raizEstado.dataset.estadosTerminales || "")
        .split(",")
        .map(estado => estado.trim())
        .filter(Boolean)
    );
    const aviso = raizEstado.querySelector("[data-suscripcion-poll]");
    const textoOk = raizEstado.dataset.pollOk || "";
    const textoError = raizEstado.dataset.pollError || "";
    let fallos = 0;
    let intentos = 0;
    let programado = null;
    let detenido = false;
    let navegando = false;
    let recargando = false;
    let enCurso = false;

    const mostrarAviso = texto => {
      if (!aviso || !texto) return;
      if (!aviso.hidden && aviso.textContent === texto) return;
      aviso.textContent = texto;
      aviso.hidden = false;
    };

    const cancelarProgramado = () => {
      if (programado !== null) clearTimeout(programado);
      programado = null;
    };

    const detener = texto => {
      detenido = true;
      cancelarProgramado();
      mostrarAviso(texto);
    };

    const programar = ms => {
      if (detenido || document.hidden) return;
      cancelarProgramado();
      programado = setTimeout(revisar, ms);
    };

    const recargarSiVisible = () => {
      if (!document.hidden && !navegando) {
        document.removeEventListener("visibilitychange", recargarSiVisible);
        location.reload();
      }
    };

    const revisar = async () => {
      programado = null;
      if (detenido || document.hidden || enCurso) return;
      if (intentos >= MAX_INTENTOS) {
        detener(textoError);
        return;
      }
      enCurso = true;
      intentos += 1;
      const controlador =
        typeof AbortController === "function" ? new AbortController() : null;
      const temporizador = controlador
        ? setTimeout(() => controlador.abort(), FETCH_TIMEOUT_MS)
        : null;
      try {
        const opciones = {
          headers: {"Accept": "application/json"},
          cache: "no-store"
        };
        if (controlador) opciones.signal = controlador.signal;
        const respuesta = await fetch(url, opciones);
        if (!respuesta.ok) throw new Error("estado no disponible");
        const datos = await respuesta.json();
        fallos = 0;
        const cambio = Boolean(
          datos && typeof datos.estado === "string" &&
          estadosTerminales.has(datos.estado)
        );
        if (!cambio) mostrarAviso(textoOk);
        if (cambio) {
          if (recargando) return;
          recargando = true;
          detenido = true;
          cancelarProgramado();
          setTimeout(() => {
            if (navegando) return;
            if (document.hidden) {
              document.removeEventListener("visibilitychange", recargarSiVisible);
              document.addEventListener("visibilitychange", recargarSiVisible);
              return;
            }
            document.removeEventListener("visibilitychange", recargarSiVisible);
            location.reload();
          }, DEMORA_RECARGA_MS);
          return;
        }
      } catch (error) {
        fallos += 1;
        if (fallos >= FALLOS_PERMITIDOS) {
          detener(textoError);
          return;
        }
      } finally {
        clearTimeout(temporizador);
        enCurso = false;
      }
      programar(INTERVALO_MS);
    };

    document.querySelectorAll("form[data-suscripcion-form]").forEach(form => {
      form.addEventListener("submit", () => {
        navegando = true;
        detenido = true;
        cancelarProgramado();
      });
    });

    document.addEventListener("visibilitychange", () => {
      if (document.hidden) {
        cancelarProgramado();
      } else if (!detenido && programado === null) {
        programar(0);
      }
    });

    programar(PRIMER_INTENTO_MS);
  }
}
