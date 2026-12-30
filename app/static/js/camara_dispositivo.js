// Preferencia de cámara del dispositivo: leer, guardar y traducir a
// restricciones de getUserMedia la clave vie_camara_id. La comparten los
// visores de portería, la cámara de documentos y el diálogo de foto de
// escritorio. Solo se guarda el deviceId; nunca sale del navegador.
// Los consumidores (porteria.js, identificacion.js y foto_camara.js) delegan
// en este módulo; si el script no cargó (HTML/asset cacheado), conservan un
// fallback local mínimo con la clave, las restricciones y la detección por
// nombre/texto de OverconstrainedError/NotFoundError. Ese fallback debe
// mantenerse alineado con este archivo.
(function () {
  "use strict";

  if (typeof window === "undefined") return;

  if (window.CamaraDispositivo) return;

  const CLAVE_CAMARA = "vie_camara_id";

  function leerCamaraGuardada() {
    try {
      return localStorage.getItem(CLAVE_CAMARA) || "";
    } catch (err) {
      console.error("leer preferencia de cámara:", err);
      return "";
    }
  }

  function guardarCamaraSeleccionada(deviceId) {
    const valor =
      deviceId === null || deviceId === undefined ? "" : String(deviceId);
    try {
      if (valor) localStorage.setItem(CLAVE_CAMARA, valor);
      else localStorage.removeItem(CLAVE_CAMARA);
      return true;
    } catch (err) {
      console.error("guardar preferencia de cámara:", err);
      return false;
    }
  }

  function restriccionesVideoCamara(
    opciones = {},
    usarAutomatica = false,
    idCamara = null,
  ) {
    const id = usarAutomatica
      ? ""
      : idCamara === null || idCamara === undefined
        ? leerCamaraGuardada()
        : idCamara;
    if (id) return { ...opciones, deviceId: { exact: String(id) } };
    if (opciones && opciones.facingMode !== undefined) return { ...opciones };
    return { ...opciones, facingMode: { ideal: "environment" } };
  }

  function esErrorCamaraNoDisponible(err) {
    const nombre = err && err.name ? String(err.name) : "";
    if (nombre) {
      return nombre === "OverconstrainedError" || nombre === "NotFoundError";
    }
    const texto = String(err && err.message ? err.message : err || "");
    return (
      texto.includes("OverconstrainedError") || texto.includes("NotFoundError")
    );
  }

  window.CamaraDispositivo = {
    leerCamaraGuardada,
    guardarCamaraSeleccionada,
    restriccionesVideoCamara,
    esErrorCamaraNoDisponible,
  };
})();
