// Sondea el estado público del pago mientras la suscripción está pendiente.
// Encadena un único timeout y pausa el sondeo cuando la pestaña está oculta;
// si la red falla o se agota el tiempo, avisa y detiene el sondeo.

const MAX_INTENTOS = 75;
const INTERVALO_MS = 4000;
const PRIMER_INTENTO_MS = 1000;
const FALLOS_PERMITIDOS = 3;

const raizEstado = document.querySelector("[data-suscripcion-estado]");
if (raizEstado && raizEstado.dataset.estado === "pendiente") {
  const url = (raizEstado.dataset.estadoUrl || "").trim();
  if (url) {
    const aviso = raizEstado.querySelector("[data-suscripcion-poll]");
    const textoOk = raizEstado.dataset.pollOk || "";
    const textoError = raizEstado.dataset.pollError || "";
    let fallos = 0;
    let intentos = 0;
    let programado = null;
    let detenido = false;
    let revisar = null;
    let navegando = false;
    let recargando = false;

    const mostrarAviso = texto => {
      if (!aviso) return;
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

    revisar = async () => {
      programado = null;
      if (detenido || document.hidden) return;
      if (intentos >= MAX_INTENTOS) {
        detener(textoError);
        return;
      }
      intentos += 1;
      try {
        const respuesta = await fetch(url, {
          headers: {"Accept": "application/json"},
          cache: "no-store"
        });
        if (!respuesta.ok) throw new Error("estado no disponible");
        const datos = await respuesta.json();
        fallos = 0;
        const cambio = Boolean(
          datos && datos.estado && datos.estado !== "pendiente"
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
              document.addEventListener("visibilitychange", () => {
                if (!document.hidden && !navegando) location.reload();
              }, {once: true});
              return;
            }
            location.reload();
          }, 800);
          return;
        }
      } catch (error) {
        fallos += 1;
        if (fallos >= FALLOS_PERMITIDOS) {
          detener(textoError);
          return;
        }
      }
      programar(INTERVALO_MS);
    };

    document.querySelectorAll("form[action^='/suscribirse/']").forEach(form => {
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
