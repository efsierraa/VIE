// Demostración ilustrativa del hero de la landing (#349).
// Presentacional: no pide cámara, no hace fetch, no guarda estado ni toca
// innerHTML. La primera escena y los pasos están en el HTML del servidor; este
// script sólo avanza las escenas y ofrece pausa cuando el movimiento es
// aceptado por la preferencia del usuario.
(() => {
  "use strict";
  const demo = document.querySelector("[data-demo]");
  if (!demo) return;
  if (demo.dataset.iniciado === "1") return;
  demo.dataset.iniciado = "1";
  const escenas = Array.from(demo.querySelectorAll("[data-escena]"));
  const pasos = Array.from(demo.querySelectorAll("[data-paso]"));
  const control = demo.querySelector("[data-demo-control]");
  const estado = demo.querySelector("[data-demo-estado]");
  if (escenas.length < 2 || !control) return;
  demo.classList.add("landing-demo-dinamico");

  const mediaReduce =
    typeof window.matchMedia === "function"
      ? window.matchMedia("(prefers-reduced-motion: reduce)")
      : null;
  const reduce = mediaReduce || { matches: false };
  const intervalo = 6500;
  let indice = 0;
  let temporizador = null;
  let pausaUsuario = false;
  let enPantalla = false;
  let observador = null;
  let respaldoObservador = null;
  let observadorReporto = false;
  const RESPALDO_OBSERVADOR_MS = 600;
  const precargas = [];

  function mostrar(i) {
    indice = ((i % escenas.length) + escenas.length) % escenas.length;
    const escenaActiva = escenas[indice];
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
      const siguiente = (indice + 1) % escenas.length;
      precargarEscena((siguiente + 1) % escenas.length);
      mostrar(siguiente);
    }, intervalo);
  }

  function pintarControl() {
    const etiqueta = pausaUsuario ? demo.dataset.reanudar : demo.dataset.pausar;
    control.hidden = reduce.matches;
    demo.classList.toggle("pausada", pausaUsuario || reduce.matches);
    if (etiqueta) {
      control.textContent = etiqueta;
      control.setAttribute("aria-label", etiqueta);
    }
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

  function alCambiarVisible() {
    if (document.hidden) {
      detener();
      return;
    }
    pintarControl();
    mostrar(indice);
    programar();
  }

  function conectarEventos() {
    document.addEventListener("visibilitychange", alCambiarVisible);
    window.addEventListener("pagehide", alSalirPagina);
    if (mediaReduce) {
      if (typeof mediaReduce.addEventListener === "function") {
        mediaReduce.addEventListener("change", alCambiarReduce);
      } else if (typeof mediaReduce.addListener === "function") {
        mediaReduce.addListener(alCambiarReduce);
      }
    }
  }

  function desconectarEventos() {
    document.removeEventListener("visibilitychange", alCambiarVisible);
    window.removeEventListener("pagehide", alSalirPagina);
    if (mediaReduce) {
      if (typeof mediaReduce.removeEventListener === "function") {
        mediaReduce.removeEventListener("change", alCambiarReduce);
      } else if (typeof mediaReduce.removeListener === "function") {
        mediaReduce.removeListener(alCambiarReduce);
      }
    }
  }

  function iniciarObservador() {
    if (observador) {
      observador.disconnect();
      observador = null;
    }
    if ("IntersectionObserver" in window) {
      try {
        observador = new IntersectionObserver(
          (entradas) => {
            if (respaldoObservador !== null) {
              window.clearTimeout(respaldoObservador);
              respaldoObservador = null;
            }
            observadorReporto = true;
            enPantalla = entradas.some((entrada) => entrada.isIntersecting);
            if (enPantalla) programar();
            else detener();
          },
          { threshold: 0.15 },
        );
        observador.observe(demo);
        respaldoObservador = window.setTimeout(() => {
          if (!observadorReporto) {
            enPantalla = true;
            if (!document.hidden) programar();
          }
        }, RESPALDO_OBSERVADOR_MS);
        return;
      } catch (error) {
        if (respaldoObservador !== null) {
          window.clearTimeout(respaldoObservador);
          respaldoObservador = null;
        }
        observador = null;
      }
    }
    enPantalla = true;
    programar();
  }

  function precargarEscena(i) {
    const escena = escenas[i];
    if (!escena || escena === escenas[indice]) return;
    escena.querySelectorAll("img[src]").forEach((img) => {
      const precarga = new Image();
      precarga.src = img.currentSrc || img.src;
      precargas.push(precarga);
    });
  }

  function alCambiarReduce() {
    pintarControl();
    mostrar(indice);
    if (reduce.matches) detener();
    else programar();
  }

  function alSalirPagina() {
    detener();
    if (respaldoObservador !== null) {
      window.clearTimeout(respaldoObservador);
      respaldoObservador = null;
    }
    if (observador) {
      observador.disconnect();
      observador = null;
    }
    desconectarEventos();
  }

  function alRestaurarPagina(evento) {
    if (!evento.persisted) return;
    observadorReporto = false;
    enPantalla = false;
    pintarControl();
    mostrar(indice);
    desconectarEventos();
    conectarEventos();
    iniciarObservador();
  }

  window.addEventListener("pageshow", alRestaurarPagina);
  if (document.readyState === "complete") precargarEscena(1);
  else
    window.addEventListener("load", () => precargarEscena(1), { once: true });
  conectarEventos();
  pintarControl();
  mostrar(0);
  iniciarObservador();
})();
