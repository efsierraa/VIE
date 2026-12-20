// Campo de identificación: tipo de documento (cédula de ciudadanía, cédula de
// extranjería o pasaporte) y recepción por el código del documento o digitado.
// El estado vive en los campos del formulario (visibles y ocultos); el módulo
// construye el DOM y habla con /api/documentos/analizar.
(function () {
  "use strict";

  const TIPOS = [
    { valor: "CC", etiqueta: "Cédula de ciudadanía" },
    { valor: "CE", etiqueta: "Cédula de extranjería" },
    { valor: "PAS", etiqueta: "Pasaporte" },
  ];
  const CLAVE_CAMARA = "vie_camara_id";
  const URL_HTML5_QRCODE = "https://cdn.jsdelivr.net/npm/html5-qrcode@2.3.8/html5-qrcode.min.js";
  const INTEGRIDAD_HTML5_QRCODE = "sha384-c9d8RFSL+u3exBOJ4Yp3HUJXS4znl9f+z66d1y54ig+ea249SpqR+w1wyvXz/lk+";
  const URL_JSQR = "https://cdn.jsdelivr.net/npm/jsqr@1.4.0/dist/jsQR.js";
  const INTEGRIDAD_JSQR = "sha384-b5Ya4Bq3qCyz39m2ISh+4DxjAIljdeFwK/BsXLuj9gugaNwAcj/ia15fxNZL9Nlx";
  const INTERVALO_DOCUMENTO_MS = 160;
  const METODOS_CODIGO = new Set(["pdf417", "qr", "mrz"]);
  const ETIQUETAS_METODO = {
    manual: "digitado a mano",
    pdf417: "código de la cédula",
    qr: "QR (evidencia)",
    mrz: "franja del documento",
    foto: "foto del documento",
  };
  const ETIQUETAS_TIPO_CORTAS = { CC: "C.C.", CE: "C.E.", PAS: "Pasaporte" };

  const TEXTOS = {
    CC: {
      escanear: "Escanear código de la cédula",
      ayudaCodigo: "Método recomendado. Escanea el reverso de la cédula: la cédula amarilla trae el número y los nombres; la cédula digital pide escribir el número y guarda el código como evidencia. Acerca la cámara al QR hasta que ocupe el marco; si no lee, usa «Tomar foto del documento» y digita el número.",
      ayudaManual: "Escribe el número tal como aparece en la cédula. Si el documento no tiene código legible, toma una foto de soporte: el número solo no basta.",
      pistaNumero: "Ej: 1020304050",
    },
    CE: {
      escanear: "Escanear código de la cédula de extranjería",
      ayudaCodigo: "Método recomendado. Escanea el código de la cédula de extranjería: se guarda como evidencia y luego escribe el número que aparece en el documento. Acerca la cámara al QR hasta que ocupe el marco; si no lee, usa «Tomar foto del documento» y digita el número.",
      ayudaManual: "Escribe el número tal como aparece en la cédula de extranjería. Si el documento no tiene código legible, toma una foto de soporte: el número solo no basta.",
      pistaNumero: "Ej: 1234567",
    },
    PAS: {
      escanear: "",
      ayudaCodigo: "",
      ayudaManual: "El chip NFC del pasaporte no se puede leer desde el navegador. Toma una foto de la página de datos y escribe el número tal como aparece en el pasaporte.",
      pistaNumero: "Ej: AB123456",
    },
  };

  const TEXTOS_VERIFICACION = {
    etiquetaNumero: "Número leído del documento",
    pistaNumero: "Se llena al escanear",
    pistaQr: "El QR no trae número en claro",
    capturado: "Código capturado. Comparando con la evidencia…",
    lecturaCorta: "La lectura es demasiado corta para un documento. Escanea o pega el código completo.",
    qrLeido: "QR capturado. Escribe el número que aparece en el documento para cotejarlo con la evidencia.",
    qrEscribiendo: "Número escrito. Cotejando con la evidencia…",
    qrSinNumero: "Escribe el número que aparece en el documento para cotejar el QR.",
    formatoInvalido: "El código leído no es un documento válido para cotejar.",
  };
  const MIN_LECTURA_DOCUMENTO = 16;
  const TEXTOS_FOTO = {
    sinCodigo: "Sin código legible: toma una foto del documento. Se guarda cifrada 12 meses y solo la ven guarda y administración.",
    conCodigo: "Foto de soporte opcional: puedes tomarla como respaldo. Se guarda cifrada 12 meses y solo la ven guarda y administración.",
    lista: "Foto de soporte lista para guardar. Se guardará cifrada 12 meses; solo la ven guarda y administración.",
    pasaporte: "Toma una foto de la página de datos del pasaporte. El chip NFC no se lee en el navegador.",
    faltante: "Falta evidencia: escanea el código del documento o toma una foto de soporte.",
    errorTipo: "La foto debe ser JPEG, PNG o WEBP.",
    errorGrande: "La foto es demasiado grande. Toma una foto más cercana o elige otra imagen.",
    errorLeer: "No se pudo leer la imagen. Si tu cámara guarda en HEIC, cambia a JPEG o elige otra foto.",
  };

  const TEXTOS_INDICADOR_DOCUMENTO = {
    rojo: "Apunta al código",
    amarillo: "Sostén, acerca o aleja",
    verde: "Mantén quieto",
  };

  let secuencia = 0;
  let promesaHtml5Qrcode = null;
  let promesaJsQR = null;
  let ultimoEnfocado = null;
  const instancias = new Map();

  function crear(tag, atributos, texto) {
    const el = document.createElement(tag);
    if (atributos) {
      Object.entries(atributos).forEach(([clave, valor]) => {
        if (valor === null || valor === undefined || valor === false) return;
        if (clave === "class") el.className = valor;
        else el.setAttribute(clave, valor === true ? "" : String(valor));
      });
    }
    if (texto !== undefined && texto !== null) el.textContent = texto;
    return el;
  }

  function leerRespuesta(r) {
    if (typeof window.leerJson === "function") return window.leerJson(r);
    return r.json().catch(() => ({}));
  }

  function mensajeError(j) {
    if (j && typeof j.detail === "string") return j.detail;
    if (j && Array.isArray(j.detail) && j.detail.length && j.detail[0] && j.detail[0].msg) return j.detail[0].msg;
    return "No se pudo analizar el código";
  }

  function cargarHtml5Qrcode() {
    if (typeof window.Html5Qrcode === "function") return Promise.resolve();
    if (promesaHtml5Qrcode) return promesaHtml5Qrcode;
    promesaHtml5Qrcode = new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = URL_HTML5_QRCODE;
      script.integrity = INTEGRIDAD_HTML5_QRCODE;
      script.crossOrigin = "anonymous";
      script.async = true;
      script.onload = () => {
        if (typeof window.Html5Qrcode === "function") resolve();
        else {
          script.remove();
          reject(new Error("El lector QR no quedó disponible"));
        }
      };
      script.onerror = () => {
        script.remove();
        reject(new Error("No se pudo cargar el lector QR"));
      };
      document.head.append(script);
    }).catch((err) => {
      promesaHtml5Qrcode = null;
      throw err;
    });
    return promesaHtml5Qrcode;
  }

  function cargarJsQR() {
    if (typeof window.jsQR === "function") return Promise.resolve();
    if (promesaJsQR) return promesaJsQR;
    promesaJsQR = new Promise((resolve, reject) => {
      const script = document.createElement("script");
      let terminado = false;
      let temporizador = null;
      const terminar = (error) => {
        if (terminado) return;
        terminado = true;
        if (temporizador) clearTimeout(temporizador);
        if (error) {
          script.remove();
          reject(error);
        } else {
          resolve();
        }
      };
      script.src = URL_JSQR;
      script.integrity = INTEGRIDAD_JSQR;
      script.crossOrigin = "anonymous";
      script.async = true;
      script.onload = () => {
        if (typeof window.jsQR === "function") terminar();
        else terminar(new Error("El lector QR de documentos no quedó disponible"));
      };
      script.onerror = () => terminar(new Error("No se pudo cargar el lector QR de documentos"));
      temporizador = setTimeout(
        () => terminar(new Error("Tiempo de espera agotado al cargar el lector QR de documentos")),
        10000
      );
      document.head.append(script);
    }).catch((err) => {
      promesaJsQR = null;
      throw err;
    });
    return promesaJsQR;
  }

  function camaraGuardada() {
    try {
      return localStorage.getItem(CLAVE_CAMARA) || "";
    } catch (err) {
      return "";
    }
  }

  function normalizarPalabras(valor) {
    return String(valor || "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .split(/[^a-z0-9]+/)
      .filter((p) => p.length > 1);
  }

  // "completa" exige el mismo conjunto de palabras; "parcial" es un subconjunto
  // (por ejemplo, falta un apellido); "no" si no se parecen.
  function compararNombres(esperado, leido) {
    const a = normalizarPalabras(esperado);
    const b = normalizarPalabras(leido);
    if (!a.length || !b.length) return "vacio";
    const sa = new Set(a);
    const sb = new Set(b);
    const aEnB = [...sa].every((p) => sb.has(p));
    const bEnA = [...sb].every((p) => sa.has(p));
    if (aEnB && bEnA) return "completa";
    if (aEnB || bEnA) return "parcial";
    return "no";
  }

  function tipoActual(inst) {
    return (inst.tipoSelect.value || "CC").toUpperCase();
  }

  function textosDelTipo(inst) {
    return TEXTOS[tipoActual(inst)] || TEXTOS.CC;
  }

  function quitarClasesEstado(el) {
    el.classList.remove("campo-id-ok", "campo-id-aviso", "campo-id-error");
  }

  function marcarEstado(inst, texto, tipo) {
    inst.estadoEl.textContent = texto || "";
    quitarClasesEstado(inst.estadoEl);
    if (tipo === "ok") inst.estadoEl.classList.add("campo-id-ok");
    else if (tipo === "aviso") inst.estadoEl.classList.add("campo-id-aviso");
    else if (tipo === "error") inst.estadoEl.classList.add("campo-id-error");
    if (texto && tipo === "error") inst.estadoEl.setAttribute("role", "alert");
    else inst.estadoEl.setAttribute("role", "status");
    if (inst.numeroInput) {
      if (tipo === "error") inst.numeroInput.setAttribute("aria-invalid", "true");
      else inst.numeroInput.removeAttribute("aria-invalid");
    }
  }

  function marcarCotejo(inst, texto, tipo) {
    inst.cotejoEl.textContent = texto || "";
    quitarClasesEstado(inst.cotejoEl);
    if (tipo === "ok") inst.cotejoEl.classList.add("campo-id-ok");
    else if (tipo === "aviso") inst.cotejoEl.classList.add("campo-id-aviso");
    else if (tipo === "error") inst.cotejoEl.classList.add("campo-id-error");
    if (texto && tipo === "error") inst.cotejoEl.setAttribute("role", "alert");
    else inst.cotejoEl.setAttribute("role", "status");
  }

  function notificarEvento(inst, nombre, dato) {
    const fn = inst.opciones[nombre];
    if (typeof fn !== "function") return;
    Promise.resolve()
      .then(() => fn(dato))
      .catch((err) => {
        console.error("evento de verificación:", err);
        marcarEstado(inst, "No se pudo actualizar el estado del cotejo. Inténtalo de nuevo.", "error");
      });
  }

  function actualizarOcultos(inst) {
    inst.metodoInput.value = inst.estado.metodo || "";
    inst.firmaInput.value = inst.estado.firma || "";
    if (inst.fotoHidden) inst.fotoHidden.value = inst.estado.foto || "";
  }

  function blobADataUrl(blob) {
    return new Promise((resolve, reject) => {
      const lector = new FileReader();
      lector.onload = () => resolve(String(lector.result || ""));
      lector.onerror = () => reject(new Error(TEXTOS_FOTO.errorLeer));
      lector.readAsDataURL(blob);
    });
  }

  function comprimirFotoDocumento(file) {
    return new Promise((resolve, reject) => {
      if (!file || !/^image\/(jpeg|png|webp)$/i.test(file.type || "")) {
        reject(new Error(TEXTOS_FOTO.errorTipo));
        return;
      }
      if (file.size > 10 * 1024 * 1024) {
        reject(new Error(TEXTOS_FOTO.errorGrande));
        return;
      }
      const url = URL.createObjectURL(file);
      const img = new Image();
      img.onload = async () => {
        try {
          if (!img.naturalWidth || !img.naturalHeight) {
            throw new Error(TEXTOS_FOTO.errorLeer);
          }
          const max = 1500;
          const escala = Math.min(1, max / Math.max(img.naturalWidth, img.naturalHeight));
          const w = Math.max(1, Math.round(img.naturalWidth * escala));
          const h = Math.max(1, Math.round(img.naturalHeight * escala));
          const canvas = document.createElement("canvas");
          canvas.width = w;
          canvas.height = h;
          const ctx = canvas.getContext("2d");
          if (!ctx) throw new Error(TEXTOS_FOTO.errorLeer);
          ctx.drawImage(img, 0, 0, w, h);
          let calidad = 0.85;
          const aBlob = (q) => new Promise((res) => canvas.toBlob(res, "image/jpeg", q));
          let blob = await aBlob(calidad);
          if (!blob) throw new Error(TEXTOS_FOTO.errorLeer);
          for (let intento = 0; blob && blob.size > 2_000_000 && intento < 4; intento += 1) {
            calidad -= 0.1;
            blob = await aBlob(calidad);
          }
          if (!blob) throw new Error(TEXTOS_FOTO.errorLeer);
          if (blob.size > 2_300_000) throw new Error(TEXTOS_FOTO.errorGrande);
          const data = await blobADataUrl(blob);
          if (data.length > 2_900_000) throw new Error(TEXTOS_FOTO.errorGrande);
          resolve(data);
        } catch (err) {
          reject(err instanceof Error ? err : new Error(TEXTOS_FOTO.errorLeer));
        } finally {
          URL.revokeObjectURL(url);
        }
      };
      img.onerror = () => {
        URL.revokeObjectURL(url);
        reject(new Error(TEXTOS_FOTO.errorLeer));
      };
      img.src = url;
    });
  }

  function textoAyudaFoto(inst) {
    const esPasaporte = tipoActual(inst) === "PAS";
    if (inst.estado.foto) return "Puedes cambiar la foto o quitarla antes de guardar; se guardará cifrada 12 meses.";
    const tieneCodigo = Boolean(inst.estado.firma && METODOS_CODIGO.has(inst.estado.metodo));
    if (tieneCodigo) return TEXTOS_FOTO.conCodigo;
    return esPasaporte ? TEXTOS_FOTO.pasaporte : TEXTOS_FOTO.sinCodigo;
  }

  function urlFotoSegura(url) {
    const texto = String(url || "").trim();
    if (!texto) return "";
    try {
      const u = new URL(texto, window.location.origin);
      if (u.origin !== window.location.origin) return "";
      return u.pathname + u.search + u.hash;
    } catch (err) {
      return "";
    }
  }

  function actualizarFotoUI(inst) {
    if (
      !inst.accionesFoto || !inst.ayudaFoto || !inst.fotoImg ||
      !inst.botonFoto || !inst.fotoPreview || !inst.fotoExistenteLink
    ) {
      return;
    }
    const visible = !inst.opciones.modoVerificacion && inst.opciones.conFoto !== false && !inst.opciones.soloNumero;
    inst.accionesFoto.hidden = !visible;
    if (!visible) return;
    const esPasaporte = tipoActual(inst) === "PAS";
    const conFoto = Boolean(inst.estado.foto);
    const valorExistente = urlFotoSegura(inst.estado.fotoExistente);
    const existente = Boolean(valorExistente);
    inst.botonFoto.textContent = conFoto || existente
      ? "Cambiar foto del documento"
      : (esPasaporte ? "Tomar foto del pasaporte" : "Tomar foto del documento");
    inst.ayudaFoto.textContent = textoAyudaFoto(inst);
    inst.fotoExistenteLink.hidden = !(existente && !conFoto);
    if (existente) inst.fotoExistenteLink.href = valorExistente;
    inst.fotoPreview.hidden = !conFoto;
    if (conFoto) inst.fotoImg.src = inst.estado.foto;
    else inst.fotoImg.removeAttribute("src");
  }

  function limpiarEvidenciaPrevia(inst) {
    inst.estado.evidenciaPrevia = "";
    inst.estado.fotoExistente = "";
    actualizarFotoUI(inst);
  }

  // Un código nuevo reemplaza la evidencia previa; se fija como referencia
  // para que editar el número no restaure una evidencia de otro documento.
  function fijarEvidenciaDeCodigo(inst) {
    inst.estado.evidenciaPrevia = "";
    inst.estado.fotoExistente = "";
    inst.estado.evidenciaOriginal = "";
    inst.estado.fotoOriginal = "";
    inst.estado.numeroOriginal = inst.estado.numero;
    inst.estado.tipoOriginal = inst.estado.tipo;
    actualizarFotoUI(inst);
  }

  function restaurarEvidenciaSiVuelveAlOriginal(inst, valor) {
    const volvio = inst.estado.numeroOriginal !== null
      && valor === inst.estado.numeroOriginal
      && tipoActual(inst) === inst.estado.tipoOriginal;
    if (!volvio || inst.estado.firma || inst.estado.foto) return false;
    if (!inst.estado.evidenciaOriginal && !inst.estado.fotoOriginal) return false;
    inst.estado.evidenciaPrevia = inst.estado.evidenciaOriginal;
    inst.estado.fotoExistente = inst.estado.fotoOriginal;
    actualizarFotoUI(inst);
    return true;
  }

  function numeroEditable(inst) {
    const tipo = tipoActual(inst);
    if (inst.opciones.modoVerificacion) {
      return inst.estado.metodo === "qr" && Boolean(inst.estado.firma);
    }
    if (inst.opciones.soloNumero) return true;
    if (tipo === "PAS") return true;
    return inst.modo === "manual" || (Boolean(inst.estado.firma) && inst.estado.metodo === "qr");
  }

  function actualizarInterfaz(inst) {
    const tipo = tipoActual(inst);
    const textos = TEXTOS[tipo] || TEXTOS.CC;
    const esPasaporte = tipo === "PAS";
    const soloNumero = Boolean(inst.opciones.soloNumero);
    const conEscaneo = inst.opciones.conEscaneo && !esPasaporte && !soloNumero;
    const enCodigo = inst.modo === "codigo" && !esPasaporte && !soloNumero;

    inst.numeroInput.inputMode = tipo === "CC" ? "numeric" : "text";
    if (inst.opciones.modoVerificacion) {
      inst.numeroInput.placeholder = inst.estado.metodo === "qr"
        ? TEXTOS_VERIFICACION.pistaQr
        : TEXTOS_VERIFICACION.pistaNumero;
    } else {
      inst.numeroInput.placeholder = textos.pistaNumero;
    }
    inst.numeroInput.readOnly = !numeroEditable(inst);
    inst.numeroInput.required = Boolean(inst.opciones.obligatorio);
    inst.tipoSelect.disabled = Boolean(inst.opciones.modoVerificacion);

    inst.botonEscanear.hidden = !conEscaneo;
    inst.botonEscanear.textContent = inst.camaraAbierta ? "Detener cámara" : (inst.opciones.ayudaEscanear || textos.escanear);
    inst.botonDigitar.hidden = !conEscaneo || Boolean(inst.opciones.modoVerificacion);
    inst.ayudaCodigo.textContent = inst.opciones.ayuda || textos.ayudaCodigo;
    inst.ayudaManual.textContent = soloNumero && inst.opciones.ayuda
      ? inst.opciones.ayuda
      : textos.ayudaManual;
    inst.ayudaCodigo.hidden = !enCodigo;
    inst.ayudaManual.hidden = enCodigo;
    actualizarFotoUI(inst);

    const descripcion = enCodigo ? inst.ayudaCodigo.id : inst.ayudaManual.id;
    const descripciones = [descripcion, inst.estadoEl.id, inst.cotejoEl.id];
    if (inst.ayudaFoto && !inst.accionesFoto.hidden) descripciones.push(inst.ayudaFoto.id);
    inst.numeroInput.setAttribute("aria-describedby", descripciones.join(" "));
    inst.botonEscanear.setAttribute("aria-describedby", inst.ayudaCodigo.id);
  }

  function aplicarTipo(inst) {
    const tipo = tipoActual(inst);
    inst.estado.tipo = tipo;
    if (inst.opciones.soloNumero || tipo === "PAS") inst.modo = "manual";
    else if (inst.modo !== "manual") inst.modo = "codigo";
    actualizarInterfaz(inst);
  }

  function cancelarProgramacionQr(inst) {
    if (inst.temporizadorQr) {
      clearTimeout(inst.temporizadorQr);
      inst.temporizadorQr = null;
    }
  }

  function descartarFirma(inst) {
    inst.estado.firma = "";
    inst.estado.contenido = "";
    inst.estado.metodo = inst.numeroInput.value.trim() ? "manual" : "";
    inst.estado.numero = inst.numeroInput.value.trim();
    delete inst.contenedor.dataset.metodo;
    delete inst.contenedor.dataset.coincide;
    actualizarOcultos(inst);
    if (inst.botonEscanear) actualizarInterfaz(inst);
  }

  function esErrorCamaraNoDisponible(err) {
    const nombre = err && err.name ? String(err.name) : "";
    const texto = String(err && err.message ? err.message : err || "");
    return nombre === "OverconstrainedError" || nombre === "NotFoundError"
      || texto.includes("OverconstrainedError") || texto.includes("NotFoundError");
  }

  function zoomDigitalDocumento(caja) {
    if (!caja || caja.dataset.zoomModo !== "digital") return 1;
    const valor = Number(caja.dataset.zoomNivel);
    return Number.isFinite(valor) && valor > 1 ? valor : 1;
  }

  function aplicarControlesCamaraDocumento(video) {
    const stream = video && video.srcObject;
    if (!stream || typeof stream.getVideoTracks !== "function") return;
    const pista = stream.getVideoTracks()[0] || null;
    if (!pista || typeof pista.getCapabilities !== "function" || typeof pista.applyConstraints !== "function") return;
    let capacidades;
    try { capacidades = pista.getCapabilities(); } catch (err) { return; }
    const modos = [];
    for (const [clave, valor] of [
      ["focusMode", "continuous"],
      ["exposureMode", "continuous"],
      ["whiteBalanceMode", "continuous"],
    ]) {
      const disponibles = capacidades && capacidades[clave];
      if (Array.isArray(disponibles) && disponibles.includes(valor)) modos.push([clave, valor]);
    }
    if (!modos.length) return;
    Promise.allSettled(modos.map(async ([clave, valor]) => {
      try { await pista.applyConstraints({ advanced: [{ [clave]: valor }] }); }
      catch (err) { console.warn("control de cámara no aplicado:", clave, err); }
    }));
  }

  async function abrirStreamDocumento() {
    if (!navigator.mediaDevices || typeof navigator.mediaDevices.getUserMedia !== "function") {
      throw new Error("La cámara no está disponible en este navegador");
    }
    const id = camaraGuardada();
    const base = { width: { ideal: 1920 }, height: { ideal: 1080 } };
    const pedir = (video) => navigator.mediaDevices.getUserMedia({ audio: false, video });
    let respaldo = false;
    let stream;
    try {
      stream = await pedir(id ? { ...base, deviceId: { exact: id } } : { ...base, facingMode: { ideal: "environment" } });
    } catch (err) {
      if (!id || !esErrorCamaraNoDisponible(err)) throw err;
      respaldo = true;
      stream = await pedir({ ...base, facingMode: { ideal: "environment" } });
    }
    if (!id) {
      const pista = stream.getVideoTracks ? stream.getVideoTracks()[0] : null;
      const facing = pista && typeof pista.getSettings === "function" ? pista.getSettings().facingMode : "";
      if (facing === "user") {
        stream.getTracks().forEach((track) => track.stop());
        try {
          stream = await pedir({ ...base, facingMode: { exact: "environment" } });
        } catch (err) {
          stream = await pedir({ ...base, facingMode: { ideal: "environment" } });
        }
      }
    }
    return { stream, respaldo };
  }

  function limpiarMotorDocumento(inst) {
    const motor = inst.motorDocumento;
    inst.motorDocumento = null;
    if (!motor) return;
    if (motor.lector) {
      try { motor.lector.clear(); } catch (err) { /* nodo oculto ya retirado */ }
    }
    if (motor.contenedor && motor.contenedor.parentNode) motor.contenedor.remove();
    if (motor.canvas) {
      motor.canvas.width = 0;
      motor.canvas.height = 0;
    }
    motor.canvas = null;
    motor.contexto = null;
    motor.imagenMejorada = null;
    motor.histograma = null;
  }

  async function crearMotorDocumento(inst) {
    let detectorPdf = null;
    if (typeof window.BarcodeDetector === "function") {
      try {
        const soportes = await window.BarcodeDetector.getSupportedFormats();
        if (soportes.includes("pdf417")) {
          detectorPdf = new window.BarcodeDetector({ formats: ["pdf417"] });
        }
      } catch (err) {
        console.warn("BarcodeDetector para PDF417:", err);
      }
    }
    let lector = null;
    let contenedor = null;
    if (!detectorPdf) {
      await cargarHtml5Qrcode();
      const id = `lector-doc-${inst.id}-${Date.now()}`;
      contenedor = document.createElement("div");
      contenedor.id = id;
      contenedor.className = "solo-lector";
      contenedor.style.position = "absolute";
      contenedor.style.width = "1px";
      contenedor.style.height = "1px";
      contenedor.style.overflow = "hidden";
      document.body.append(contenedor);
      const formatos = window.Html5QrcodeSupportedFormats;
      const opciones = { verbose: false };
      if (formatos) opciones.formatsToSupport = [formatos.PDF_417];
      lector = new window.Html5Qrcode(id, opciones);
    }
    try { await cargarJsQR(); }
    catch (err) {
      console.warn("jsQR para documentos:", err);
      marcarEstado(inst, "No se pudo cargar el lector QR de documentos. Si es cédula digital, usa «Tomar foto del documento».", "aviso");
    }
    return {
      detectorPdf,
      lector,
      contenedor,
      ocupado: false,
      canvas: null,
      contexto: null,
      imagenMejorada: null,
      histograma: new Uint32Array(256),
      ultimoZxing: 0,
      ultimoMejorado: 0,
    };
  }

  function recortarDocumento(inst, video) {
    const motor = inst.motorDocumento;
    if (!motor) return null;
    const ancho = video.videoWidth || video.width || 0;
    const alto = video.videoHeight || video.height || 0;
    if (!ancho || !alto) return null;
    const nivel = zoomDigitalDocumento(inst.contenedorCamara);
    const anchoRecorte = nivel > 1 ? Math.max(1, Math.round(ancho / nivel)) : ancho;
    const altoRecorte = nivel > 1 ? Math.max(1, Math.round(alto / nivel)) : alto;
    const canvas = motor.canvas || (motor.canvas = document.createElement("canvas"));
    if (canvas.width !== anchoRecorte || canvas.height !== altoRecorte) {
      canvas.width = anchoRecorte;
      canvas.height = altoRecorte;
    }
    const ctx = motor.contexto || (motor.contexto = canvas.getContext("2d", { willReadFrequently: true }));
    if (!ctx) return null;
    if (nivel > 1) {
      ctx.drawImage(
        video,
        Math.round((ancho - anchoRecorte) / 2),
        Math.round((alto - altoRecorte) / 2),
        anchoRecorte,
        altoRecorte,
        0,
        0,
        anchoRecorte,
        altoRecorte
      );
    } else {
      ctx.drawImage(video, 0, 0, anchoRecorte, altoRecorte);
    }
    return canvas;
  }

  function blobDocumento(canvas) {
    return new Promise((resolve) => {
      if (!canvas || typeof canvas.toBlob !== "function") { resolve(null); return; }
      canvas.toBlob((blob) => resolve(blob), "image/jpeg", 0.92);
    });
  }

  function textoQrDeResultado(qr) {
    if (!qr) return "";
    const bytes = qr.binaryData;
    if (bytes && typeof bytes.length === "number" && bytes.length) {
      let texto = "";
      for (let i = 0; i < bytes.length; i += 4096) {
        const trozo = Array.prototype.slice.call(bytes, i, i + 4096);
        texto += String.fromCharCode.apply(null, trozo);
      }
      return texto;
    }
    return typeof qr.data === "string" ? qr.data : "";
  }

  function grisPixel(datos, indice) {
    return (datos[indice] * 77 + datos[indice + 1] * 150 + datos[indice + 2] * 29) >> 8;
  }

  function percentilHistograma(hist, total, fraccion) {
    const objetivo = Math.max(1, Math.round(total * fraccion));
    let acumulado = 0;
    for (let i = 0; i < 256; i += 1) {
      acumulado += hist[i];
      if (acumulado >= objetivo) return i;
    }
    return 255;
  }

  function imagenContrasteDocumento(motor, imagen) {
    const src = imagen.data;
    const total = src.length >> 2;
    if (!total) return null;
    const hist = motor.histograma;
    hist.fill(0);
    for (let i = 0, j = 0; i < total; i += 1, j += 4) hist[grisPixel(src, j)] += 1;
    const bajo = percentilHistograma(hist, total, 0.02);
    const alto = percentilHistograma(hist, total, 0.98);
    const rango = Math.max(1, alto - bajo);
    if (!motor.imagenMejorada || motor.imagenMejorada.width !== imagen.width || motor.imagenMejorada.height !== imagen.height) {
      motor.imagenMejorada = new ImageData(imagen.width, imagen.height);
    }
    const out = motor.imagenMejorada.data;
    for (let i = 0, j = 0; i < total; i += 1, j += 4) {
      const v = Math.max(0, Math.min(255, Math.round(((grisPixel(src, j) - bajo) * 255) / rango)));
      out[j] = v;
      out[j + 1] = v;
      out[j + 2] = v;
      out[j + 3] = 255;
    }
    return motor.imagenMejorada;
  }

  function fijarIndicadorDocumento(inst, estado) {
    const valido = Object.prototype.hasOwnProperty.call(TEXTOS_INDICADOR_DOCUMENTO, estado) ? estado : "rojo";
    const ind = inst.indicadorDocumento;
    if (ind) {
      if (ind.dataset.estado !== valido) ind.dataset.estado = valido;
      if (ind.classList.contains("hidden")) ind.classList.remove("hidden");
      if (inst.indicadorDocumentoTexto && inst.indicadorDocumentoTexto.textContent !== TEXTOS_INDICADOR_DOCUMENTO[valido]) {
        inst.indicadorDocumentoTexto.textContent = TEXTOS_INDICADOR_DOCUMENTO[valido];
      }
    }
    if (inst.contenedorCamara.dataset.estadoIndicador !== valido) {
      inst.contenedorCamara.dataset.estadoIndicador = valido;
    }
  }

  function ocultarIndicadorDocumento(inst) {
    const ind = inst.indicadorDocumento;
    if (ind) {
      ind.classList.add("hidden");
      ind.dataset.estado = "inactivo";
    }
    if (inst.indicadorDocumentoTexto) inst.indicadorDocumentoTexto.textContent = "";
    delete inst.contenedorCamara.dataset.estadoIndicador;
  }

  function medirCalidadDocumento(imagen, memoria) {
    const ancho = imagen.width;
    const alto = imagen.height;
    const roiX0 = Math.floor(ancho * 0.06);
    const roiX1 = Math.floor(ancho * 0.94);
    const roiY0 = Math.floor(alto * 0.22);
    const roiY1 = Math.floor(alto * 0.78);
    const anchoRoi = roiX1 - roiX0;
    const altoRoi = roiY1 - roiY0;
    if (anchoRoi < 8 || altoRoi < 8) return { contraste: 0, nitidez: 0, bordes: 0 };
    const rw = Math.min(640, anchoRoi);
    const rh = Math.max(4, Math.round((altoRoi * rw) / anchoRoi));
    const total = rw * rh;
    const memo = memoria || {};
    if (!memo.gris || memo.rw !== rw || memo.rh !== rh) {
      memo.rw = rw;
      memo.rh = rh;
      memo.gris = new Uint8Array(total);
      memo.hist = new Uint32Array(256);
    }
    const gris = memo.gris;
    const hist = memo.hist;
    hist.fill(0);
    const datos = imagen.data;
    const pasoX = anchoRoi / rw;
    const pasoY = altoRoi / rh;
    for (let y = 0; y < rh; y += 1) {
      const sy = Math.min(alto - 1, roiY0 + Math.floor(y * pasoY));
      for (let x = 0; x < rw; x += 1) {
        const sx = Math.min(ancho - 1, roiX0 + Math.floor(x * pasoX));
        const j = (sy * ancho + sx) * 4;
        const v = grisPixel(datos, j);
        gris[y * rw + x] = v;
        hist[v] += 1;
      }
    }
    const contraste = percentilHistograma(hist, total, 0.95) - percentilHistograma(hist, total, 0.05);
    if (contraste < 18) return { contraste, nitidez: 0, bordes: 0 };
    let lapSuma = 0;
    let interior = 0;
    let bordes = 0;
    let pares = 0;
    const umbral = Math.max(10, contraste * 0.15);
    for (let y = 1; y < rh - 1; y += 1) {
      for (let x = 1; x < rw - 1; x += 1) {
        const i = y * rw + x;
        const c = gris[i];
        const l = gris[i - 1];
        const r = gris[i + 1];
        const u = gris[i - rw];
        const d = gris[i + rw];
        lapSuma += Math.abs(4 * c - l - r - u - d);
        interior += 1;
        bordes += Math.abs(c - l) > umbral ? 1 : 0;
        bordes += Math.abs(c - u) > umbral ? 1 : 0;
        pares += 2;
      }
    }
    const nitidez = interior > 0 ? (lapSuma / interior) / Math.max(contraste, 1) : 0;
    const bordesRatio = pares > 0 ? bordes / pares : 0;
    return { contraste, nitidez, bordes: bordesRatio };
  }

  function actualizarFocoDocumento(inst, canvas, imagen) {
    if (!imagen) {
      fijarIndicadorDocumento(inst, "rojo");
      return;
    }
    const calidad = medirCalidadDocumento(imagen, inst.focoMemo || (inst.focoMemo = {}));
    let base = "rojo";
    if (calidad.contraste >= 25 && calidad.bordes >= 0.025) {
      if (calidad.nitidez >= 0.10 && calidad.bordes >= 0.06) base = "verde";
      else if (calidad.nitidez >= 0.04 && calidad.bordes >= 0.035) base = "amarillo";
    }
    const foco = inst.focoDocumento || (inst.focoDocumento = { estado: "rojo", pendiente: "", cuenta: 0 });
    let destino = base;
    if (base === "rojo" && foco.estado === "amarillo" && calidad.nitidez >= 0.03 && calidad.bordes >= 0.03) destino = "amarillo";
    if (base === "amarillo" && foco.estado === "verde" && calidad.nitidez >= 0.085 && calidad.bordes >= 0.055) destino = "verde";
    if (destino === foco.estado) {
      foco.pendiente = "";
      foco.cuenta = 0;
    } else if (destino === foco.pendiente) {
      foco.cuenta += 1;
      if (foco.cuenta >= 2) {
        foco.estado = destino;
        foco.pendiente = "";
        foco.cuenta = 0;
      }
    } else {
      foco.pendiente = destino;
      foco.cuenta = 1;
    }
    fijarIndicadorDocumento(inst, foco.estado);
  }

  async function detectarTextoDocumento(inst, video) {
    const motor = inst.motorDocumento;
    if (!motor) return "";
    const canvas = recortarDocumento(inst, video);
    if (!canvas) return "";
    let imagen = null;
    try {
      imagen = motor.contexto ? motor.contexto.getImageData(0, 0, canvas.width, canvas.height) : null;
    } catch (err) {
      console.debug("cuadro de documento:", err);
    }
    actualizarFocoDocumento(inst, canvas, imagen);

    if (typeof window.jsQR === "function" && imagen) {
      try {
        const qr = window.jsQR(imagen.data, canvas.width, canvas.height, { inversionAttempts: "dontInvert" });
        const texto = textoQrDeResultado(qr);
        if (texto) return texto;
      } catch (err) {
        console.debug("jsQR documento:", err);
      }
      const ahora = Date.now();
      if (ahora - motor.ultimoMejorado >= 280) {
        motor.ultimoMejorado = ahora;
        try {
          const mejorada = imagenContrasteDocumento(motor, imagen);
          if (mejorada) {
            const qr = window.jsQR(mejorada.data, canvas.width, canvas.height, { inversionAttempts: "dontInvert" });
            const texto = textoQrDeResultado(qr);
            if (texto) return texto;
          }
        } catch (err) {
          console.debug("jsQR contraste documento:", err);
        }
      }
    }

    if (motor.ocupado) return "";
    const ahoraPdf = Date.now();
    if (motor.detectorPdf) {
      if (ahoraPdf - motor.ultimoZxing < 140) return "";
      motor.ocupado = true;
      motor.ultimoZxing = ahoraPdf;
      try {
        const codigos = await motor.detectorPdf.detect(canvas);
        const primero = Array.isArray(codigos)
          ? codigos.find((c) => c && typeof c.rawValue === "string" && c.rawValue)
          : null;
        return primero ? primero.rawValue : "";
      } catch (err) {
        return "";
      } finally {
        motor.ocupado = false;
      }
    }
    if (!motor.lector || ahoraPdf - motor.ultimoZxing < 220) return "";
    motor.ocupado = true;
    motor.ultimoZxing = ahoraPdf;
    try {
      const blob = await blobDocumento(canvas);
      if (!blob) return "";
      const archivo = new File([blob], "documento.jpg", { type: blob.type || "image/jpeg" });
      const resultado = await motor.lector.scanFileV2(archivo, false);
      return resultado && typeof resultado.decodedText === "string" ? resultado.decodedText : "";
    } catch (err) {
      // «No MultiFormat Readers were able to detect the code» es un cuadro sin
      // código legible; el bucle sigue probando sin llenar la consola.
      return "";
    } finally {
      motor.ocupado = false;
    }
  }

  function iniciarBucleDocumento(inst, sesion, video) {
    const tick = async () => {
      sesion.timer = null;
      if (inst.sesionCamara !== sesion || inst.destruido) return;
      if (!document.hidden && video.readyState >= 2 && video.videoWidth) {
        let texto = "";
        try { texto = await detectarTextoDocumento(inst, video); }
        catch (err) { console.debug("lectura de documento:", err); }
        if (inst.sesionCamara !== sesion || inst.destruido) return;
        if (texto && texto.trim()) {
          alLeerCodigo(inst, sesion, texto.trim());
          return;
        }
      }
      if (inst.sesionCamara === sesion) sesion.timer = setTimeout(tick, INTERVALO_DOCUMENTO_MS);
    };
    sesion.timer = setTimeout(tick, 80);
  }

  function detenerCamara(inst) {
    inst.generacionCamara = (inst.generacionCamara || 0) + 1;
    const sesion = inst.sesionCamara;
    inst.sesionCamara = null;
    inst.camaraAbierta = false;
    if (sesion && sesion.timer) clearTimeout(sesion.timer);
    const stream = inst.videoDocumento && inst.videoDocumento.srcObject
      ? inst.videoDocumento.srcObject
      : (sesion ? sesion.stream : null);
    if (stream && typeof stream.getTracks === "function") {
      try { stream.getTracks().forEach((track) => track.stop()); } catch (err) { /* pista ya detenida */ }
    }
    if (inst.videoDocumento) {
      try { inst.videoDocumento.pause(); } catch (err) { /* video ya retirado */ }
      inst.videoDocumento.srcObject = null;
      inst.videoDocumento = null;
    }
    limpiarMotorDocumento(inst);
    ocultarIndicadorDocumento(inst);
    inst.focoMemo = null;
    inst.focoGris = null;
    inst.focoDocumento = { estado: "rojo", pendiente: "", cuenta: 0 };
    if (typeof window.ocultarZoomCamara === "function") {
      try { window.ocultarZoomCamara(inst.contenedorCamara); } catch (err) { /* control ausente */ }
    }
    inst.reader.replaceChildren();
    inst.contenedorCamara.hidden = true;
    inst.botonEscanear.setAttribute("aria-expanded", "false");
    actualizarInterfaz(inst);
    return Promise.resolve();
  }

  function evaluarCoincidencia(inst, esperadoTexto, leido, lugar) {
    const resultado = compararNombres(esperadoTexto, leido);
    inst.contenedor.dataset.coincide = resultado === "completa" ? "si" : (resultado === "parcial" ? "parcial" : "no");
    if (resultado === "completa") {
      marcarCotejo(inst, "Los nombres coinciden con " + lugar + ".", "ok");
    } else if (resultado === "parcial") {
      marcarCotejo(inst, "Coincidencia parcial de nombres: compara el documento con " + lugar + " (" + leido + ").", "aviso");
    } else {
      marcarCotejo(inst, "Los nombres NO coinciden con " + lugar + ": revisa el documento. El documento dice: " + leido + ".", "error");
    }
  }

  function compararYCotejar(inst, datos) {
    const nombres = (datos.nombres || "").trim();
    const apellidos = (datos.apellidos || "").trim();
    const leido = [nombres, apellidos].filter(Boolean).join(" ");
    if (!leido) {
      marcarCotejo(inst, "", "");
      return;
    }
    if (inst.opciones.compararCon) {
      const esperado = inst.opciones.compararCon;
      const esperadoTexto = [esperado.nombres, esperado.apellidos].filter(Boolean).join(" ");
      if (!esperadoTexto.trim()) {
        marcarCotejo(inst, "El documento trae: " + leido + ".", "");
        return;
      }
      evaluarCoincidencia(inst, esperadoTexto, leido, "la etiqueta");
      return;
    }
    const campoNombres = inst.opciones.nombresId ? document.getElementById(inst.opciones.nombresId) : null;
    const campoApellidos = inst.opciones.apellidosId ? document.getElementById(inst.opciones.apellidosId) : null;
    if (!campoNombres && !campoApellidos) return;
    const vacios = (!campoNombres || !campoNombres.value.trim()) && (!campoApellidos || !campoApellidos.value.trim());
    if (vacios) {
      if (campoNombres && nombres) campoNombres.value = nombres;
      if (campoApellidos && apellidos) campoApellidos.value = apellidos;
      inst.contenedor.dataset.coincide = "si";
      marcarCotejo(inst, "Nombres completados desde el documento.", "ok");
      return;
    }
    const actual = [campoNombres ? campoNombres.value : "", campoApellidos ? campoApellidos.value : ""].join(" ");
    evaluarCoincidencia(inst, actual, leido, "el formulario");
  }

  function avisoQrSinNombres(inst) {
    if (inst.opciones.compararCon) {
      marcarCotejo(inst, "El QR no trae nombres en claro: compara la cédula con la etiqueta.", "aviso");
    } else if (inst.opciones.nombresId || inst.opciones.apellidosId) {
      marcarCotejo(inst, "El QR no trae nombres en claro: compara el documento con los nombres escritos.", "aviso");
    }
  }

  function emitirCapturaVerificacion(inst, token) {
    if (typeof inst.opciones.alCapturar !== "function") return;
    const captura = {
      tipo: tipoActual(inst),
      numero: inst.estado.numero || "",
      metodo: inst.estado.metodo,
      firma: inst.estado.firma,
      formato: inst.estado.metodo,
      contenido: inst.estado.contenido,
    };
    Promise.resolve()
      .then(() => {
        if (inst.destruido || token !== inst.tokenAnalisis) return;
        return inst.opciones.alCapturar(captura);
      })
      .catch((err) => {
        console.error("captura para verificación:", err);
        notificarEvento(inst, "alErrorLectura", "No se pudo procesar la captura del documento.");
      });
  }

  function programarComparacionQr(inst) {
    cancelarProgramacionQr(inst);
    const token = inst.tokenAnalisis;
    const contenidoProgramado = inst.estado.contenido;
    const numeroProgramado = inst.estado.numero;
    inst.temporizadorQr = setTimeout(() => {
      inst.temporizadorQr = null;
      if (
        inst.destruido ||
        token !== inst.tokenAnalisis ||
        inst.estado.metodo !== "qr" ||
        !inst.estado.firma ||
        !inst.estado.numero ||
        inst.estado.numero !== numeroProgramado ||
        inst.estado.contenido !== contenidoProgramado
      ) {
        return;
      }
      emitirCapturaVerificacion(inst, token);
    }, 350);
  }

  function aplicarLectura(inst, datos, contenido = "", token = null) {
    const formato = datos.formato;
    const escritoPrevio = inst.numeroInput.value.trim();
    if (inst.opciones.modoVerificacion) {
      const formatosValidos = ["pdf417", "mrz", "qr"];
      if (!formatosValidos.includes(formato)) {
        const mensaje = TEXTOS_VERIFICACION.formatoInvalido;
        marcarEstado(inst, mensaje, "error");
        notificarEvento(inst, "alErrorLectura", mensaje);
        return;
      }
    }
    if (datos.tipo && TEXTOS[datos.tipo] && datos.tipo !== tipoActual(inst)) {
      inst.tipoSelect.value = datos.tipo;
    }
    inst.estado.tipo = tipoActual(inst);
    inst.estado.firma = datos.firma || "";
    inst.estado.contenido = contenido || "";
    if (inst.opciones.modoVerificacion) {
      if (formato === "qr") {
        inst.estado.numero = "";
        inst.numeroInput.value = "";
        inst.estado.metodo = "qr";
        inst.modo = "codigo";
        actualizarOcultos(inst);
        inst.contenedor.dataset.metodo = formato;
        marcarEstado(inst, TEXTOS_VERIFICACION.qrLeido, "aviso");
        actualizarInterfaz(inst);
        inst.numeroInput.focus({ preventScroll: true });
        // Se compara enseguida firma, tipo y formato; si todo coincide, el
        // servidor responde requiere_numero y el campo habilitado pide escribir
        // el número para completar el cotejo.
        emitirCapturaVerificacion(inst, token);
        return;
      }
      inst.estado.numero = datos.numero || "";
      inst.estado.metodo = formato;
      inst.numeroInput.value = inst.estado.numero;
      inst.modo = "codigo";
      fijarEvidenciaDeCodigo(inst);
      actualizarOcultos(inst);
      inst.contenedor.dataset.metodo = formato;
      marcarEstado(inst, TEXTOS_VERIFICACION.capturado, "");
      actualizarInterfaz(inst);
      emitirCapturaVerificacion(inst, token);
      return;
    }
    if (formato === "pdf417" || formato === "mrz") {
      inst.estado.numero = datos.numero || "";
      inst.estado.metodo = formato;
      inst.numeroInput.value = inst.estado.numero;
      inst.modo = "codigo";
      actualizarOcultos(inst);
      inst.contenedor.dataset.metodo = formato;
      const nombre = datos.nombre_completo || [datos.nombres, datos.apellidos].filter(Boolean).join(" ");
      const prefijo = formato === "pdf417" ? "Código de la cédula leído" : "Franja del documento leída";
      const avisoNumero = escritoPrevio && inst.estado.numero && escritoPrevio !== inst.estado.numero
        ? `El número escrito (${escritoPrevio}) no coincidía con el código (${inst.estado.numero}); se usó el del código.`
        : "";
      marcarEstado(
        inst,
        `${prefijo}: ${inst.estado.numero}${nombre ? " · " + nombre : ""}.${avisoNumero ? " " + avisoNumero : ""}`,
        avisoNumero ? "aviso" : "ok"
      );
      compararYCotejar(inst, datos);
      if (avisoNumero) marcarCotejo(inst, avisoNumero, "error");
      actualizarInterfaz(inst);
      return;
    }
    // QR de cédula digital o de extranjería: se guarda como evidencia; no trae el número.
    const metodoPrevio = inst.estado.metodo;
    const numeroDeCodigoPrevio = (metodoPrevio === "pdf417" || metodoPrevio === "mrz") && Boolean(inst.estado.numero);
    inst.estado.metodo = "qr";
    inst.modo = "codigo";
    if (numeroDeCodigoPrevio) {
      // El número del PDF417/MRZ pertenecía a otro código; no debe viajar con la firma del QR.
      inst.estado.numero = "";
      inst.numeroInput.value = "";
    }
    fijarEvidenciaDeCodigo(inst);
    actualizarOcultos(inst);
    inst.contenedor.dataset.metodo = "qr";
    avisoQrSinNombres(inst);
    if (numeroDeCodigoPrevio) {
      marcarEstado(inst, "QR guardado como evidencia (la app no lo valida con la Registraduría). Se limpió el número leído antes; escribe el número que aparece en la cédula.", "ok");
    } else if (inst.estado.numero) {
      marcarEstado(inst, "QR guardado como evidencia (la app no lo valida con la Registraduría). Confirma que el número escrito coincide con la cédula.", "ok");
    } else {
      marcarEstado(inst, "QR guardado como evidencia (la app no lo valida con la Registraduría). Escribe el número que aparece en la cédula.", "ok");
    }
    actualizarInterfaz(inst);
    inst.numeroInput.focus({ preventScroll: true });
  }

  async function analizarContenido(inst, contenido) {
    if (inst.analizando) {
      marcarEstado(inst, "Ya hay un código en análisis; espera un momento.", "aviso");
      return false;
    }
    cancelarProgramacionQr(inst);
    inst.analizando = true;
    const token = ++inst.tokenAnalisis;
    if (inst.opciones.modoVerificacion) notificarEvento(inst, "alIniciarCaptura");
    // La evidencia anterior se conserva hasta que el nuevo código se valide:
    // si el análisis falla o se descarta, el estado previo queda intacto.
    marcarEstado(inst, "Analizando el código…", "");
    try {
      const r = await fetch("/api/documentos/analizar", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tipo: tipoActual(inst), contenido }),
      });
      const j = await leerRespuesta(r);
      if (token !== inst.tokenAnalisis || inst.destruido) return false;
      if (!r.ok || !j.ok) {
        const mensaje = mensajeError(j);
        marcarEstado(inst, mensaje, "error");
        if (inst.opciones.modoVerificacion) notificarEvento(inst, "alErrorLectura", mensaje);
        return false;
      }
      aplicarLectura(inst, j, contenido, token);
      return true;
    } catch (err) {
      if (token !== inst.tokenAnalisis || inst.destruido) return false;
      console.error("analizar documento:", err);
      const mensaje = "No se pudo analizar el código. Revisa tu conexión o digita el número.";
      marcarEstado(inst, mensaje, "error");
      if (inst.opciones.modoVerificacion) notificarEvento(inst, "alErrorLectura", mensaje);
      return false;
    } finally {
      if (token === inst.tokenAnalisis) inst.analizando = false;
    }
  }

  async function alLeerCodigo(inst, sesion, texto) {
    if (inst.sesionCamara !== sesion || inst.procesandoEscaneo) return;
    inst.procesandoEscaneo = true;
    try {
      await detenerCamara(inst);
      await analizarContenido(inst, texto);
    } catch (err) {
      console.error("lectura de código de documento:", err);
      marcarEstado(inst, "No se pudo procesar el código leído. Digita el número del documento.", "error");
    } finally {
      inst.procesandoEscaneo = false;
    }
  }

  async function iniciarCamara(inst) {
    if (inst.camaraAbierta || inst.navegadorListo || inst.sesionCamara) return;
    inst.navegadorListo = true;
    inst.camaraAbierta = true;
    inst.generacionCamara += 1;
    const generacion = inst.generacionCamara;
    inst.contenedorCamara.hidden = false;
    inst.botonEscanear.setAttribute("aria-expanded", "true");
    actualizarInterfaz(inst);
    inst.focoDocumento = { estado: "rojo", pendiente: "", cuenta: 0 };
    fijarIndicadorDocumento(inst, "rojo");
    marcarEstado(inst, "Apunta al código del reverso. En la cédula digital, acerca el QR hasta que ocupe el marco; el zoom ayuda si está lejos.", "");
    try {
      const motor = await crearMotorDocumento(inst);
      if (inst.destruido || generacion !== inst.generacionCamara || !inst.contenedorCamara.isConnected) {
        if (motor) {
          if (motor.lector) { try { motor.lector.clear(); } catch (err) { /* sin nodo */ } }
          if (motor.contenedor && motor.contenedor.parentNode) motor.contenedor.remove();
        }
        if (generacion === inst.generacionCamara) detenerCamara(inst);
        return;
      }
      inst.motorDocumento = motor;
      const apertura = await abrirStreamDocumento();
      if (inst.destruido || generacion !== inst.generacionCamara || !inst.contenedorCamara.isConnected) {
        try { apertura.stream.getTracks().forEach((track) => track.stop()); } catch (err) { /* sin pista */ }
        limpiarMotorDocumento(inst);
        if (generacion === inst.generacionCamara) detenerCamara(inst);
        return;
      }
      const video = crear("video", {
        class: "video-camara",
        autoplay: "",
        playsinline: "",
        muted: "",
        "aria-label": "Vista de la cámara para escanear el código del documento",
      });
      video.muted = true;
      video.playsInline = true;
      video.srcObject = apertura.stream;
      inst.reader.replaceChildren(video);
      await new Promise((resolve, reject) => {
        let listo = false;
        let temporizador = null;
        const terminar = (error) => {
          if (listo) return;
          listo = true;
          if (temporizador) clearTimeout(temporizador);
          if (error) reject(error);
          else resolve();
        };
        video.addEventListener("loadedmetadata", () => terminar(), { once: true });
        video.addEventListener("canplay", () => terminar(), { once: true });
        video.addEventListener("error", () => terminar(new Error("No se pudo reproducir el video de la cámara")), { once: true });
        Promise.resolve(video.play()).then(() => terminar()).catch((err) => terminar(err));
        temporizador = setTimeout(() => terminar(), 1500);
      });
      if (inst.destruido || generacion !== inst.generacionCamara || !inst.contenedorCamara.isConnected) {
        try { apertura.stream.getTracks().forEach((track) => track.stop()); } catch (err) { /* sin pista */ }
        video.srcObject = null;
        if (generacion === inst.generacionCamara) detenerCamara(inst);
        return;
      }
      inst.videoDocumento = video;
      const sesion = { stream: apertura.stream, timer: null, generacion };
      inst.sesionCamara = sesion;
      aplicarControlesCamaraDocumento(video);
      if (typeof window.activarZoomCamara === "function") window.activarZoomCamara(inst.reader);
      if (apertura.respaldo) {
        try { localStorage.removeItem(CLAVE_CAMARA); } catch (err) { /* sin almacenamiento */ }
        marcarEstado(inst, "La cámara guardada no está disponible. Se usó la cámara automática. Apunta al código del reverso del documento…", "aviso");
      }
      iniciarBucleDocumento(inst, sesion, video);
      actualizarInterfaz(inst);
    } catch (err) {
      if (generacion !== inst.generacionCamara) return;
      console.error("iniciar cámara de documento:", err);
      detenerCamara(inst);
      marcarEstado(inst, "No se pudo abrir la cámara. Digita el número del documento.", "error");
    } finally {
      inst.navegadorListo = false;
    }
  }

  function crearInstancia(contenedor, opciones) {
    const idSecuencia = ++secuencia;
    const campos = opciones.campos || {};
    const estado = {
      tipo: "CC",
      numero: "",
      metodo: "",
      firma: "",
      contenido: "",
      foto: "",
      fotoExistente: "",
      evidenciaPrevia: "",
      numeroOriginal: null,
      tipoOriginal: "",
      evidenciaOriginal: "",
      fotoOriginal: "",
    };

    const fieldset = crear("fieldset", { class: "form campo-id-conjunto" });
    const legend = crear("legend", null, opciones.etiqueta || "Identificación");
    if (!opciones.obligatorio) legend.append(crear("span", { class: "opcional" }, " (opcional)"));
    fieldset.append(legend);

    const fila = crear("div", { class: "campo-id-fila" });
    const etiquetaTipo = crear("label", null, "Tipo de documento");
    const tipoSelect = crear("select", { name: campos.tipo || "id_tipo", "data-id-tipo": "" });
    TIPOS.forEach((t) => tipoSelect.append(crear("option", { value: t.valor }, t.etiqueta)));
    etiquetaTipo.append(tipoSelect);

    const etiquetaNumero = crear("label");
    etiquetaNumero.append(crear("span", null, opciones.modoVerificacion ? TEXTOS_VERIFICACION.etiquetaNumero : "Número"));
    const numeroInput = crear("input", {
      type: "text",
      name: campos.numero || "id_number",
      maxlength: "30",
      autocomplete: "off",
      inputmode: "numeric",
      "data-id-numero": "",
    });
    if (opciones.numeroId) numeroInput.id = opciones.numeroId;
    if (opciones.obligatorio) numeroInput.required = true;
    if (opciones.modoVerificacion) numeroInput.setAttribute("data-lector-usb", "");
    etiquetaNumero.append(numeroInput);
    fila.append(etiquetaTipo, etiquetaNumero);

    const acciones = crear("div", { class: "campo-id-acciones" });
    const botonEscanear = crear("button", {
      type: "button",
      class: "campo-id-escanear",
      "data-id-escanear": "",
      "aria-controls": `id-camara-${idSecuencia}`,
      "aria-expanded": "false",
    }, "Escanear código de la cédula");
    const botonDigitar = crear("button", {
      type: "button",
      class: "secundario",
      "data-id-digitar": "",
    }, "Digitar número");
    acciones.append(botonEscanear, botonDigitar);

    const accionesFoto = crear("div", { class: "campo-id-foto-acciones", "data-id-foto-acciones": "" });
    const botonFoto = crear("button", {
      type: "button",
      class: "secundario",
      "data-id-foto-tomar": "",
      "aria-describedby": `id-ayuda-foto-${idSecuencia}`,
    }, "Tomar foto del documento");
    const fotoArchivo = crear("input", {
      type: "file",
      accept: "image/jpeg,image/png,image/webp",
      capture: "environment",
      class: "hidden",
      "data-id-foto-archivo": "",
      tabindex: "-1",
    });
    const fotoPreview = crear("div", {
      class: "campo-id-foto-vista", "data-id-foto-vista": "", hidden: true,
    });
    const fotoAmpliar = crear("button", {
      type: "button",
      class: "campo-id-foto-miniatura",
      "data-ampliar-imagen": "",
      "data-imagen-alt": "Foto de soporte del documento",
      "aria-label": "Ampliar foto de soporte del documento",
    });
    const fotoImg = crear("img", {
      alt: "Vista previa de la foto de soporte del documento",
      "data-id-foto-img": "",
    });
    fotoAmpliar.append(fotoImg);
    const fotoQuitar = crear("button", {
      type: "button", class: "small secundario", "data-id-foto-quitar": "",
    }, "Quitar foto");
    fotoPreview.append(fotoAmpliar, fotoQuitar);
    const fotoExistenteLink = crear("a", {
      class: "small",
      "data-id-foto-existente": "",
      "data-ampliar-imagen": "",
      "data-imagen-alt": "Foto de soporte guardada del documento",
      href: "#",
      hidden: true,
    }, "Ver foto de soporte guardada");
    const ayudaFoto = crear("p", {
      class: "hint campo-id-ayuda",
      id: `id-ayuda-foto-${idSecuencia}`,
      "data-id-ayuda-foto": "",
    });
    const fotoHidden = crear("input", {
      type: "hidden", name: campos.foto || "id_foto_b64", "data-id-foto": "",
    });
    accionesFoto.append(
      botonFoto, fotoArchivo, fotoPreview, fotoExistenteLink, ayudaFoto, fotoHidden
    );

    const ayudaCodigo = crear("p", {
      class: "hint campo-id-ayuda", id: `id-ayuda-codigo-${idSecuencia}`, "data-id-ayuda-codigo": "",
    });
    const ayudaManual = crear("p", {
      class: "hint campo-id-ayuda", id: `id-ayuda-manual-${idSecuencia}`, "data-id-ayuda-manual": "", hidden: true,
    });

    const contenedorCamara = crear("div", {
      class: "camara-contenedor camara-documento", id: `id-camara-${idSecuencia}`, "data-id-camara": "", hidden: true,
    });
    const reader = crear("div", { class: "reader", id: `id-reader-${idSecuencia}`, "data-id-reader": "" });
    const cerrar = crear("button", {
      type: "button",
      class: "cerrar-camara",
      "data-id-cerrar-camara": "",
      "aria-label": "Detener cámara",
    }, "✕");
    const zoomCamara = crear("div", {
      class: "zoom-camara hidden",
      "data-zoom-camara": "",
      role: "group",
      "aria-label": "Zoom de la cámara",
      hidden: true,
    });
    const zoomMenos = crear("button", {
      type: "button", class: "zoom-btn", "data-zoom": "menos",
      "aria-label": "Alejar cámara", disabled: true,
    }, "−");
    const zoomValor = crear("output", { class: "zoom-valor", "aria-live": "polite" }, "1×");
    const zoomEstado = crear("span", {
      class: "zoom-estado hidden", role: "status", "aria-live": "polite",
    });
    const zoomMas = crear("button", {
      type: "button", class: "zoom-btn", "data-zoom": "mas",
      "aria-label": "Acercar cámara", disabled: true,
    }, "+");
    zoomCamara.append(zoomMenos, zoomValor, zoomEstado, zoomMas);
    const indicadorDocumento = crear("span", {
      class: "camara-indicador hidden",
      "data-id-indicador-documento": "",
      "data-estado": "inactivo",
      role: "status",
      "aria-live": "polite",
      "aria-atomic": "true",
    });
    const indicadorPunto = crear("span", { class: "camara-indicador-punto", "aria-hidden": "true" });
    const indicadorTexto = crear("span", { "data-id-indicador-documento-texto": "" });
    indicadorDocumento.append(indicadorPunto, indicadorTexto);
    contenedorCamara.append(reader, zoomCamara, indicadorDocumento, cerrar);

    const estadoEl = crear("p", {
      class: "hint campo-id-estado",
      id: `id-estado-${idSecuencia}`,
      role: "status",
      "aria-live": "polite",
      "aria-atomic": "true",
      "data-id-estado": "",
    });
    const cotejoEl = crear("p", {
      class: "hint campo-id-cotejo",
      id: `id-cotejo-${idSecuencia}`,
      role: "status",
      "aria-live": "polite",
      "aria-atomic": "true",
      "data-id-cotejo": "",
    });
    const metodoInput = crear("input", { type: "hidden", name: campos.metodo || "id_metodo", "data-id-metodo": "" });
    const firmaInput = crear("input", { type: "hidden", name: campos.firma || "id_firma", "data-id-firma": "" });

    fieldset.append(
      fila, acciones, accionesFoto, ayudaCodigo, ayudaManual,
      contenedorCamara, estadoEl, cotejoEl, metodoInput, firmaInput
    );
    contenedor.replaceChildren(fieldset);

    const inst = {
      id: idSecuencia,
      contenedor,
      opciones,
      estado,
      modo: opciones.soloNumero ? "manual" : "codigo",
      tipoSelect,
      numeroInput,
      botonEscanear,
      botonDigitar,
      accionesFoto,
      botonFoto,
      fotoArchivo,
      fotoPreview,
      fotoImg,
      fotoAmpliar,
      fotoQuitar,
      fotoExistenteLink,
      ayudaFoto,
      fotoHidden,
      ayudaCodigo,
      ayudaManual,
      contenedorCamara,
      reader,
      zoomCamara,
      indicadorDocumento,
      indicadorDocumentoTexto: indicadorTexto,
      estadoEl,
      cotejoEl,
      metodoInput,
      firmaInput,
      sesionCamara: null,
      motorDocumento: null,
      videoDocumento: null,
      camaraAbierta: false,
      navegadorListo: false,
      generacionCamara: 0,
      procesandoEscaneo: false,
      analizando: false,
      tokenAnalisis: 0,
      temporizadorQr: null,
      destruido: false,
    };

    tipoSelect.addEventListener("change", () => {
      const anterior = inst.estado.tipo;
      const nuevo = tipoActual(inst);
      if (anterior === nuevo) return;
      const teniaEvidencia = Boolean(
        inst.estado.firma || inst.estado.foto || inst.estado.fotoExistente || inst.estado.evidenciaPrevia
      );
      const teniaNumero = Boolean(inst.numeroInput.value.trim());
      if (inst.camaraAbierta || inst.navegadorListo) detenerCamara(inst);
      inst.tokenAnalisis += 1;
      inst.analizando = false;
      inst.estado.tipo = nuevo;
      inst.estado.firma = "";
      inst.estado.contenido = "";
      inst.estado.foto = "";
      inst.estado.fotoExistente = "";
      inst.estado.evidenciaPrevia = "";
      inst.estado.evidenciaOriginal = "";
      inst.estado.fotoOriginal = "";
      inst.estado.numeroOriginal = null;
      inst.estado.tipoOriginal = "";
      inst.fotoHidden.value = "";
      inst.fotoArchivo.value = "";
      inst.estado.metodo = teniaNumero ? "manual" : "";
      inst.estado.numero = inst.numeroInput.value.trim();
      inst.modo = inst.opciones.soloNumero || nuevo === "PAS" || teniaNumero ? "manual" : "codigo";
      actualizarOcultos(inst);
      delete contenedor.dataset.coincide;
      delete contenedor.dataset.metodo;
      aplicarTipo(inst);
      marcarCotejo(inst, "", "");
      if (teniaEvidencia) {
        marcarEstado(inst, "Cambió el tipo de documento: vuelve a escanear el código o toma una foto de soporte.", "aviso");
      } else {
        marcarEstado(inst, "", "");
      }
    });

    numeroInput.addEventListener("input", () => {
      const valor = numeroInput.value.trim();
      if (inst.opciones.modoVerificacion) {
        if (
          inst.estado.metodo !== "qr" ||
          !inst.estado.firma ||
          inst.numeroInput.readOnly
        ) {
          return;
        }
        inst.estado.numero = valor;
        actualizarOcultos(inst);
        cancelarProgramacionQr(inst);
        if (!valor) {
          marcarEstado(inst, TEXTOS_VERIFICACION.qrSinNumero, "aviso");
          return;
        }
        marcarEstado(inst, TEXTOS_VERIFICACION.qrEscribiendo, "");
        programarComparacionQr(inst);
        return;
      }
      if (
        inst.estado.evidenciaPrevia &&
        inst.estado.numeroOriginal !== null &&
        valor !== inst.estado.numeroOriginal
      ) {
        inst.estado.firma = "";
        inst.estado.contenido = "";
        limpiarEvidenciaPrevia(inst);
        delete contenedor.dataset.metodo;
        delete contenedor.dataset.coincide;
      } else if (!inst.estado.firma && !inst.estado.foto) {
        restaurarEvidenciaSiVuelveAlOriginal(inst, valor);
      }
      inst.estado.numero = valor;
      if (inst.opciones.soloNumero) {
        inst.estado.metodo = valor ? "manual" : "";
        inst.modo = "manual";
        actualizarOcultos(inst);
        actualizarInterfaz(inst);
        marcarEstado(
          inst,
          valor ? "Número guardado como referencia; no necesitas código ni foto." : "",
          valor ? "ok" : ""
        );
        return;
      }
      if (inst.estado.firma && inst.estado.metodo === "qr") {
        actualizarOcultos(inst);
        actualizarInterfaz(inst);
        if (valor) {
          marcarEstado(inst, "Número escrito. El QR queda guardado como evidencia (la app no lo valida con la Registraduría).", "ok");
        } else {
          marcarEstado(inst, "Escribe el número que aparece en la cédula. El QR queda como evidencia.", "ok");
        }
        return;
      }
      if (inst.estado.firma) {
        descartarFirma(inst);
        if (inst.estado.foto) {
          inst.estado.metodo = "foto";
          actualizarOcultos(inst);
          actualizarInterfaz(inst);
          marcarEstado(inst, valor ? "Número editado: se descartó la evidencia de código; queda la foto de soporte." : "", valor ? "aviso" : "");
          return;
        }
        marcarEstado(inst, valor ? "Número editado a mano: se descartó la evidencia del código leído." : "", valor ? "aviso" : "");
        return;
      }
      if (inst.estado.foto) {
        inst.estado.metodo = "foto";
        actualizarOcultos(inst);
        if (inst.modo !== "manual") inst.modo = "manual";
        actualizarInterfaz(inst);
        marcarEstado(
          inst,
          valor ? TEXTOS_FOTO.lista : TEXTOS_FOTO.faltante,
          valor ? "ok" : "aviso"
        );
        return;
      }
      inst.estado.metodo = valor ? "manual" : "";
      actualizarOcultos(inst);
      if (valor) {
        if (inst.modo !== "manual") inst.modo = "manual";
        actualizarInterfaz(inst);
        marcarEstado(inst, "Sin evidencia: falta escanear el código o tomar una foto de soporte.", "aviso");
      } else {
        actualizarInterfaz(inst);
        marcarEstado(inst, "", "");
      }
    });

    botonDigitar.addEventListener("click", () => {
      if (inst.camaraAbierta || inst.navegadorListo) detenerCamara(inst);
      inst.tokenAnalisis += 1;
      inst.analizando = false;
      inst.estado.numero = inst.numeroInput.value.trim();
      if (inst.estado.firma && inst.estado.metodo !== "qr") {
        descartarFirma(inst);
        marcarCotejo(inst, "", "");
      }
      if (inst.estado.foto) inst.estado.metodo = "foto";
      inst.modo = "manual";
      actualizarOcultos(inst);
      actualizarInterfaz(inst);
      numeroInput.focus({ preventScroll: true });
      if (inst.estado.firma && inst.estado.metodo === "qr") {
        marcarEstado(inst, "Escribe el número que aparece en la cédula; el QR queda como evidencia.", "ok");
      } else if (inst.estado.foto) {
        marcarEstado(inst, "Escribe el número tal como aparece en el documento; la foto de soporte queda lista para guardar.", "");
      } else {
        marcarEstado(inst, "Escribe el número. Si el documento no tiene código legible, toma una foto de soporte.", "");
      }
    });

    botonFoto.addEventListener("click", () => {
      inst.fotoArchivo.click();
      if (inst.camaraAbierta || inst.navegadorListo) detenerCamara(inst);
    });

    inst.fotoArchivo.addEventListener("change", async () => {
      const archivo = inst.fotoArchivo.files && inst.fotoArchivo.files[0];
      inst.fotoArchivo.value = "";
      if (!archivo) return;
      marcarEstado(inst, "Preparando la foto del documento…", "");
      try {
        const data = await comprimirFotoDocumento(archivo);
        if (inst.destruido) return;
        const teniaCodigo = Boolean(inst.estado.firma && METODOS_CODIGO.has(inst.estado.metodo));
        const previaCodigo = Boolean(
          inst.estado.evidenciaPrevia && METODOS_CODIGO.has(inst.estado.evidenciaPrevia)
        );
        inst.estado.foto = data;
        inst.fotoHidden.value = data;
        if (!teniaCodigo) {
          if (
            previaCodigo &&
            inst.estado.numeroOriginal !== null &&
            inst.numeroInput.value.trim() === inst.estado.numeroOriginal &&
            tipoActual(inst) === inst.estado.tipoOriginal
          ) {
            // Se deja el método vacío para que el servidor conserve la evidencia
            // previa del mismo documento y añada esta foto opcional.
            inst.estado.metodo = "";
            inst.estado.firma = "";
            inst.estado.contenido = "";
          } else {
            inst.estado.metodo = "foto";
            inst.estado.firma = "";
            inst.estado.contenido = "";
            inst.modo = "manual";
          }
        }
        actualizarOcultos(inst);
        actualizarInterfaz(inst);
        marcarEstado(inst, TEXTOS_FOTO.lista, "ok");
        inst.fotoAmpliar.focus({ preventScroll: true });
      } catch (err) {
        if (!inst.destruido) {
          marcarEstado(inst, err && err.message ? err.message : TEXTOS_FOTO.errorLeer, "error");
        }
      }
    });

    inst.fotoQuitar.addEventListener("click", () => {
      inst.estado.foto = "";
      inst.fotoHidden.value = "";
      inst.fotoArchivo.value = "";
      if (!(inst.estado.firma && METODOS_CODIGO.has(inst.estado.metodo))) {
        if (inst.estado.evidenciaPrevia) {
          inst.estado.metodo = "";
          inst.estado.fotoExistente = inst.estado.fotoOriginal;
        } else {
          inst.estado.metodo = inst.numeroInput.value.trim() ? "manual" : "";
        }
      }
      actualizarOcultos(inst);
      actualizarInterfaz(inst);
      if (inst.estado.evidenciaPrevia) {
        marcarEstado(inst, "Se retiró la foto nueva; se conserva la evidencia guardada. Si querías cambiarla, vuelve a tomar la foto.", "aviso");
      } else {
        marcarEstado(inst, TEXTOS_FOTO.faltante, "aviso");
      }
      if (!inst.accionesFoto.hidden) inst.botonFoto.focus({ preventScroll: true });
      else inst.numeroInput.focus({ preventScroll: true });
    });

    botonEscanear.addEventListener("click", () => {
      if (inst.camaraAbierta) {
        detenerCamara(inst);
        botonEscanear.focus({ preventScroll: true });
        return;
      }
      if (inst.modo !== "codigo") {
        inst.modo = "codigo";
        actualizarInterfaz(inst);
      }
      iniciarCamara(inst);
    });

    cerrar.addEventListener("click", () => {
      detenerCamara(inst);
      botonEscanear.focus({ preventScroll: true });
    });

    fieldset.addEventListener("focusin", (event) => {
      // Solo el campo Número arma la lectura de un documento por lector USB.
      if (event.target === numeroInput) ultimoEnfocado = inst;
    });

    contenedor.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && inst.camaraAbierta) {
        event.preventDefault();
        detenerCamara(inst);
        botonEscanear.focus({ preventScroll: true });
      }
    });

    instancias.set(contenedor, inst);
    aplicarTipo(inst);
    actualizarOcultos(inst);
    actualizarFotoUI(inst);
    marcarEstado(inst, "", "");
    marcarCotejo(inst, "", "");
    return inst;
  }

  function opcionesDesdeDataset(contenedor) {
    const d = contenedor.dataset;
    return {
      campos: {
        numero: d.campoNumero || "id_number",
        tipo: d.campoTipo || "id_tipo",
        metodo: d.campoMetodo || "id_metodo",
        firma: d.campoFirma || "id_firma",
        foto: d.campoFoto || "id_foto_b64",
      },
      conFoto: d.conFoto !== "0",
      soloNumero: d.soloNumero === "1",
      etiqueta: d.etiqueta || "Identificación",
      obligatorio: d.obligatorio === "1",
      conEscaneo: d.conEscaneo !== "0",
      numeroId: d.numeroId || "",
      nombresId: d.nombresId || "",
      apellidosId: d.apellidosId || "",
      ayuda: d.ayuda || "",
      ayudaEscanear: d.ayudaEscanear || "",
      compararCon: null,
    };
  }

  function montar(contenedor, opciones = {}) {
    if (!contenedor) return null;
    const existente = instancias.get(contenedor);
    if (existente) return existente;
    const tieneDatos = Boolean(contenedor.dataset && Object.keys(contenedor.dataset).length);
    const base = tieneDatos ? opcionesDesdeDataset(contenedor) : {};
    const combinadas = { ...base, ...opciones, campos: { ...(base.campos || {}), ...(opciones.campos || {}) } };
    contenedor.setAttribute("data-identificacion", "");
    return crearInstancia(contenedor, combinadas);
  }

  function instanciaDe(raiz) {
    if (!raiz) return null;
    if (instancias.has(raiz)) return instancias.get(raiz);
    const contenedor = raiz.matches && raiz.matches("[data-identificacion]")
      ? raiz
      : raiz.querySelector ? raiz.querySelector("[data-identificacion]") : null;
    return contenedor ? instancias.get(contenedor) || montar(contenedor) : null;
  }

  function inicializar() {
    document.querySelectorAll("[data-identificacion]").forEach((contenedor) => {
      if (!instancias.has(contenedor)) montar(contenedor);
    });
  }

  function leer(raiz) {
    const inst = instanciaDe(raiz);
    if (!inst) return null;
    // El input es la fuente de verdad del número: el lector USB restaura el
    // valor del campo cuando una ráfaga no es un código de documento.
    inst.estado.numero = inst.numeroInput.value.trim();
    return {
      tipo: tipoActual(inst),
      numero: inst.estado.numero,
      metodo: inst.estado.metodo || "",
      firma: inst.estado.firma || "",
      contenido: inst.estado.contenido || "",
      foto: inst.estado.foto || "",
      evidenciaPrevia: inst.estado.evidenciaPrevia || "",
    };
  }

  function establecer(raiz, datos = {}) {
    const inst = instanciaDe(raiz);
    if (!inst) return null;
    if (ultimoEnfocado === inst && document.activeElement !== inst.numeroInput) ultimoEnfocado = null;
    inst.tokenAnalisis += 1;
    inst.analizando = false;
    const tipo = String(datos.tipo || "CC").toUpperCase();
    inst.tipoSelect.value = TEXTOS[tipo] ? tipo : "CC";
    inst.estado.tipo = inst.tipoSelect.value;
    inst.numeroInput.value = datos.numero || "";
    inst.estado.numero = inst.numeroInput.value.trim();
    inst.estado.numeroOriginal = inst.estado.numero;
    inst.estado.firma = datos.firma || "";
    inst.estado.contenido = "";
    inst.estado.foto = "";
    inst.estado.fotoExistente = datos.fotoUrl || "";
    inst.estado.evidenciaPrevia = datos.evidenciaPrevia || "";
    inst.estado.tipoOriginal = inst.estado.tipo;
    inst.estado.evidenciaOriginal = inst.estado.evidenciaPrevia;
    inst.estado.fotoOriginal = inst.estado.fotoExistente;
    inst.fotoHidden.value = "";
    inst.fotoArchivo.value = "";
    const tienePrevia = Boolean(inst.estado.evidenciaPrevia || inst.estado.fotoExistente);
    inst.estado.metodo = String(datos.metodo || "").trim().toLowerCase()
      || (inst.estado.numero && !tienePrevia ? "manual" : "");
    if (inst.estado.firma && !inst.estado.metodo) inst.estado.metodo = "qr";
    if (inst.tipoSelect.value === "PAS" && inst.estado.firma && inst.estado.metodo !== "mrz") {
      // Un pasaporte solo tiene evidencia de código si vino de una MRZ TD3.
      inst.estado.firma = "";
      inst.estado.metodo = inst.estado.numero ? "manual" : "";
    }
    if (inst.estado.numero && !inst.estado.firma) inst.modo = "manual";
    else inst.modo = inst.estado.firma ? "codigo" : (inst.tipoSelect.value === "PAS" ? "manual" : "codigo");
    aplicarTipo(inst);
    actualizarOcultos(inst);
    actualizarFotoUI(inst);
    delete inst.contenedor.dataset.coincide;
    delete inst.contenedor.dataset.metodo;
    marcarCotejo(inst, "", "");
    if (inst.estado.firma) {
      const metodo = ETIQUETAS_METODO[inst.estado.metodo] || inst.estado.metodo;
      marcarEstado(inst, `Documento recibido por código (${metodo}); la evidencia se conserva si no cambias el número ni el tipo.`, "ok");
    } else if (tienePrevia) {
      const previa = ETIQUETAS_METODO[inst.estado.evidenciaPrevia] || inst.estado.evidenciaPrevia || "foto de soporte";
      marcarEstado(
        inst,
        `Evidencia guardada (${previa}). Si cambias el documento, escanea el código o toma una foto nueva.`
          + (inst.estado.fotoExistente ? " Puedes ver o reemplazar la foto de soporte." : ""),
        ""
      );
    } else {
      marcarEstado(inst, "", "");
    }
    return inst;
  }

  function reiniciar(raiz) {
    const inst = instanciaDe(raiz);
    if (!inst) return;
    if (ultimoEnfocado === inst) ultimoEnfocado = null;
    cancelarProgramacionQr(inst);
    inst.tokenAnalisis += 1;
    inst.analizando = false;
    if (inst.camaraAbierta || inst.navegadorListo) detenerCamara(inst);
    inst.estado.tipo = "CC";
    inst.tipoSelect.value = "CC";
    inst.numeroInput.value = "";
    inst.estado.numero = "";
    inst.estado.metodo = "";
    inst.estado.firma = "";
    inst.estado.contenido = "";
    inst.estado.foto = "";
    inst.estado.fotoExistente = "";
    inst.estado.evidenciaPrevia = "";
    inst.estado.numeroOriginal = null;
    inst.estado.evidenciaOriginal = "";
    inst.estado.fotoOriginal = "";
    inst.estado.tipoOriginal = "";
    inst.fotoHidden.value = "";
    inst.fotoArchivo.value = "";
    inst.modo = inst.opciones.soloNumero ? "manual" : "codigo";
    actualizarOcultos(inst);
    delete inst.contenedor.dataset.coincide;
    delete inst.contenedor.dataset.metodo;
    aplicarTipo(inst);
    actualizarFotoUI(inst);
    marcarEstado(inst, "", "");
    marcarCotejo(inst, "", "");
  }

  function marcarError(raiz, texto) {
    const inst = instanciaDe(raiz);
    if (!inst) return;
    marcarEstado(inst, texto, "error");
    if (inst.numeroInput.readOnly) {
      inst.modo = "manual";
      actualizarInterfaz(inst);
    }
    inst.numeroInput.focus({ preventScroll: true });
  }

  // Solo se auto-consumen códigos que se identifican sin ambigüedad como
  // documento: PDF417 de cédula o texto MRZ. Un QR opaco o un token de pase o
  // paquete sigue su flujo normal.
  function esCodigoDocumentoFuerte(texto) {
    const valor = String(texto || "");
    const posPdf = valor.indexOf("PubDSK_");
    if (posPdf >= 0) return posPdf <= 32 && valor.length >= 120;
    const compacto = valor.toUpperCase().replace(/[^A-Z0-9<]/g, "");
    return /^(?:ID|I<|IC|AC|P<)[A-Z]{3}/.test(compacto) && compacto.length >= 60;
  }

  // Un lector USB en modo teclado puede enviar el código como ráfaga. Solo se
  // consume si el foco está en el campo Número de una identificación.
  function recibirLectura(texto) {
    const valor = String(texto || "");
    if (!valor.trim()) return false;
    const activo = document.activeElement;
    let inst = null;
    for (const candidata of instancias.values()) {
      if (candidata.contenedor.isConnected && candidata.numeroInput === activo) {
        inst = candidata;
        break;
      }
    }
    if (!inst) return false;
    // En una identificación normal solo se consume un PDF417/MRZ fuerte para no
    // confundir tecleo rápido con un código. En el diálogo de cotejo se acepta
    // cualquier lectura completa del lector 2D (incluido el QR) porque el foco
    // está en el campo dedicado; si el QR ya se leyó y el campo está editable,
    // una ráfaga numérica se toma como el número escrito, no como otro código.
    if (inst.opciones.modoVerificacion) {
      const limpio = valor.trim();
      if (
        inst.estado.metodo === "qr" &&
        inst.estado.firma &&
        !inst.numeroInput.readOnly &&
        /^\d{1,15}$/.test(limpio)
      ) {
        inst.estado.numero = limpio;
        inst.numeroInput.value = limpio;
        actualizarOcultos(inst);
        cancelarProgramacionQr(inst);
        marcarEstado(inst, TEXTOS_VERIFICACION.qrEscribiendo, "");
        programarComparacionQr(inst);
        return true;
      }
      if (limpio.length < MIN_LECTURA_DOCUMENTO) {
        marcarEstado(inst, TEXTOS_VERIFICACION.lecturaCorta, "error");
        notificarEvento(inst, "alErrorLectura", TEXTOS_VERIFICACION.lecturaCorta);
        return true;
      }
    } else if (!esCodigoDocumentoFuerte(valor)) {
      return false;
    }
    if (inst.camaraAbierta || inst.navegadorListo) detenerCamara(inst);
    analizarContenido(inst, valor);
    return true;
  }

  function destruir(raiz) {
    if (!raiz) return;
    let inst = instancias.get(raiz);
    if (!inst) {
      const contenedor = raiz.matches && raiz.matches("[data-identificacion]")
        ? raiz
        : raiz.querySelector ? raiz.querySelector("[data-identificacion]") : null;
      inst = contenedor ? instancias.get(contenedor) : null;
    }
    if (!inst) return;
    cancelarProgramacionQr(inst);
    inst.destruido = true;
    inst.tokenAnalisis += 1;
    inst.analizando = false;
    if (inst.camaraAbierta || inst.navegadorListo) detenerCamara(inst);
    instancias.delete(inst.contenedor);
    if (ultimoEnfocado === inst) ultimoEnfocado = null;
  }

  function instanciaEnfocada() {
    return ultimoEnfocado && ultimoEnfocado.contenedor.isConnected ? ultimoEnfocado : null;
  }

  function etiquetaTipo(tipo) {
    return ETIQUETAS_TIPO_CORTAS[String(tipo || "CC").toUpperCase()] || ETIQUETAS_TIPO_CORTAS.CC;
  }

  function etiquetaMetodo(metodo) {
    const clave = String(metodo || "").trim().toLowerCase();
    if (!clave) return ETIQUETAS_METODO.manual;
    return ETIQUETAS_METODO[clave] || "método no reconocido";
  }

  function esMetodoCodigo(metodo) {
    return METODOS_CODIGO.has(String(metodo || "").trim().toLowerCase());
  }

  function evidenciaPresente(doc) {
    if (!doc) return false;
    const codigo = Boolean(doc.firma && esMetodoCodigo(doc.metodo));
    return Boolean(doc.foto) || codigo;
  }

  function fijarEstado(raiz, texto, tipo = "") {
    const inst = instanciaDe(raiz);
    if (!inst) return false;
    const clase = ["", "ok", "aviso", "error"].includes(String(tipo || "")) ? String(tipo || "") : "";
    marcarEstado(inst, texto || "", clase);
    return true;
  }

  if (typeof document !== "undefined") {
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", inicializar);
    } else {
      inicializar();
    }
  }

  window.Identificacion = {
    montar,
    inicializar,
    leer,
    establecer,
    reiniciar,
    marcarError,
    destruir,
    recibirLectura,
    instanciaEnfocada,
    etiquetaTipo,
    etiquetaMetodo,
    fijarEstado,
    evidenciaPresente,
    esMetodoCodigo,
    minimoLecturaDocumento: MIN_LECTURA_DOCUMENTO,
    tipos: TIPOS.slice(),
  };
})();
