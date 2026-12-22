// Sondea el estado público del pago mientras la suscripción está pendiente.
// Al cambiar el estado recarga la página; si la red falla, lo avisa y detiene
// el sondeo para no ocultar el problema.

const raizEstado = document.querySelector("[data-suscripcion-estado]");
if (raizEstado && raizEstado.dataset.estado === "pendiente") {
  const url = raizEstado.dataset.estadoUrl || "";
  const aviso = raizEstado.querySelector("[data-suscripcion-poll]");
  const textoOk = raizEstado.dataset.pollOk || "";
  const textoError = raizEstado.dataset.pollError || "";
  let fallos = 0;
  let intentos = 0;

  const mostrarAviso = texto => {
    if (!aviso) return;
    aviso.textContent = texto;
    aviso.hidden = false;
  };

  const fin = () => {
    if (aviso) aviso.hidden = true;
  };

  const revisar = async () => {
    intentos += 1;
    if (intentos > 75) {
      clearInterval(intervalo);
      fin();
      return;
    }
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
      if (fallos >= 3) {
        mostrarAviso(textoError);
        clearInterval(intervalo);
      }
    }
  };

  const intervalo = setInterval(revisar, 4000);
  setTimeout(revisar, 1000);
}
