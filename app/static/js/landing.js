// Demostración ilustrativa del hero de la landing (#349).
// Presentacional: no pide cámara, no hace fetch, no guarda estado ni toca
// innerHTML. La primera escena y los pasos están en el HTML del servidor; este
// script sólo avanza las escenas y ofrece pausa cuando el movimiento es
// aceptado por la preferencia del usuario.
(() => {
  "use strict";
  const demo = document.querySelector("[data-demo]");
  if (!demo) return;
  const escenas = Array.from(demo.querySelectorAll("[data-escena]"));
  const pasos = Array.from(demo.querySelectorAll("[data-paso]"));
  const control = demo.querySelector("[data-demo-control]");
  const estado = demo.querySelector("[data-demo-estado]");
  if (escenas.length < 2 || !control) return;
  demo.classList.add("landing-demo-dinamico");

  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)");
  const intervalo = Number(demo.dataset.intervalo) || 6500;
  let indice = 0;
  let temporizador = null;
  let pausaUsuario = false;
  let enPantalla = false;
  let observador = null;

  function mostrar(i) {
    indice = i;
    const escenaActiva = escenas[i];
    const pasoActivo = escenaActiva ? escenaActiva.dataset.escena : null;
    escenas.forEach((escena) => {
      const esActiva = escena === escenaActiva;
      escena.hidden = !esActiva;
      escena.classList.toggle("activa", esActiva);
    });
    pasos.forEach((paso) => {
      const esActivo = paso.dataset.paso === pasoActivo;
      paso.classList.toggle("activo", esActivo);
      if (esActivo) paso.setAttribute("aria-current", "step");
      else paso.removeAttribute("aria-current");
    });
  }

  function detener() {
    if (temporizador !== null) {
      window.clearInterval(temporizador);
      temporizador = null;
    }
  }

  function detenida() {
    return reduce.matches || pausaUsuario || document.hidden || !enPantalla;
  }

  function programar() {
    detener();
    if (detenida()) return;
    temporizador = window.setInterval(() => {
      mostrar((indice + 1) % escenas.length);
    }, intervalo);
  }

  function pintarControl() {
    const etiqueta = pausaUsuario ? demo.dataset.reanudar : demo.dataset.pausar;
    control.hidden = reduce.matches;
    demo.classList.toggle("pausada", pausaUsuario || reduce.matches);
    control.textContent = etiqueta || "";
    if (etiqueta) control.setAttribute("aria-label", etiqueta);
    else control.removeAttribute("aria-label");
  }

  function anunciar(texto) {
    if (estado) estado.textContent = texto || "";
  }

  control.addEventListener("click", () => {
    pausaUsuario = !pausaUsuario;
    pintarControl();
    if (pausaUsuario) {
      detener();
      anunciar(demo.dataset.estadoPausada);
    } else {
      programar();
      anunciar(demo.dataset.estadoReanudada);
    }
  });

  document.addEventListener("visibilitychange", () => {
    if (document.hidden) detener();
    else programar();
  });

  if ("IntersectionObserver" in window) {
    observador = new IntersectionObserver((entradas) => {
      enPantalla = entradas.some((entrada) => entrada.isIntersecting);
      if (enPantalla) programar();
      else detener();
    }, { threshold: 0.4 });
    try {
      observador.observe(demo);
    } catch (error) {
      enPantalla = true;
    }
  } else {
    enPantalla = true;
  }

  window.addEventListener("pagehide", () => {
    detener();
    if (observador) observador.disconnect();
  });

  function alCambiarReduce() {
    pintarControl();
    if (reduce.matches) {
      detener();
      anunciar(demo.dataset.estadoPausada);
    } else {
      programar();
      anunciar(pausaUsuario ? demo.dataset.estadoPausada : demo.dataset.estadoReanudada);
    }
  }
  if (typeof reduce.addEventListener === "function") {
    reduce.addEventListener("change", alCambiarReduce);
  } else if (typeof reduce.addListener === "function") {
    reduce.addListener(alCambiarReduce);
  }

  pintarControl();
  mostrar(0);
  programar();
})();
