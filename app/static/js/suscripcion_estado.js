// Sondea el estado público del pago mientras la suscripción está pendiente.
// Al cambiar el estado recarga la página; si la red falla o se agota el tiempo,
// lo avisa y detiene el sondeo para no ocultar el problema.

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
    let intervalo = null;

    const mostrarAviso = texto => {
      if (!aviso) return;
      aviso.textContent = texto;
      aviso.hidden = false;
    };

    const detener = texto => {
      if (intervalo !== null) clearInterval(intervalo);
      intervalo = null;
      mostrarAviso(texto);
    };

    const revisar = async () => {
      if (intentos >= MAX_INTENTOS) {
        detener(textoError);
        return;
      }
      intentos += 1;
      try {
        const respuesta = await fetch(url, {headers: {"Accept": "application/json"}});
        if (!respuesta.ok) throw new Error("estado no disponible");
        const datos = await respuesta.json();
        fallos = 0;
        mostrarAviso(textoOk);
        if (datos && datos.estado && datos.estado !== "pendiente") {
          location.reload();
        }
      } catch (error) {
        fallos += 1;
        if (fallos >= FALLOS_PERMITIDOS) detener(textoError);
      }
    };

    intervalo = setInterval(revisar, INTERVALO_MS);
    setTimeout(revisar, PRIMER_INTENTO_MS);
  }
}
