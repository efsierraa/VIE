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
  const LARGO_CODIGO_MINIMO = 40;
  const ETIQUETAS_METODO = {
    manual: "digitado a mano",
    pdf417: "código de la cédula",
    qr: "QR (evidencia)",
    mrz: "franja del documento",
  };
  const ETIQUETAS_TIPO_CORTAS = { CC: "C.C.", CE: "C.E.", PAS: "Pasaporte" };

  const TEXTOS = {
    CC: {
      escanear: "Escanear código de la cédula",
      ayudaCodigo: "Método recomendado. Escanea el reverso de la cédula: la cédula amarilla trae el número y los nombres; la cédula digital pide escribir el número y guarda el código como evidencia. Si no lee, usa «Digitar número».",
      ayudaManual: "Escribe el número tal como aparece en la cédula. Queda como método manual, sin evidencia de código.",
      pistaNumero: "Ej: 1020304050",
    },
    CE: {
      escanear: "Escanear código de la cédula de extranjería",
      ayudaCodigo: "Método recomendado. Escanea el código de la cédula de extranjería: se guarda como evidencia y luego escribe el número que aparece en el documento. Si no lee, usa «Digitar número».",
      ayudaManual: "Escribe el número tal como aparece en la cédula de extranjería. Queda como método manual, sin evidencia de código.",
      pistaNumero: "Ej: 1234567",
    },
    PAS: {
      escanear: "",
      ayudaCodigo: "",
      ayudaManual: "El chip NFC del pasaporte no se puede leer desde el navegador. Escribe el número tal como aparece en el pasaporte.",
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

  let secuencia = 0;
  let promesaHtml5Qrcode = null;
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
  }

  function numeroEditable(inst) {
    const tipo = tipoActual(inst);
    if (inst.opciones.modoVerificacion) {
      return inst.estado.metodo === "qr" && Boolean(inst.estado.firma);
    }
    if (tipo === "PAS") return true;
    return inst.modo === "manual" || (Boolean(inst.estado.firma) && inst.estado.metodo === "qr");
  }

  function actualizarInterfaz(inst) {
    const tipo = tipoActual(inst);
    const textos = TEXTOS[tipo] || TEXTOS.CC;
    const esPasaporte = tipo === "PAS";
    const conEscaneo = inst.opciones.conEscaneo && !esPasaporte;
    const enCodigo = inst.modo === "codigo" && !esPasaporte;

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
    inst.ayudaManual.textContent = textos.ayudaManual;
    inst.ayudaCodigo.hidden = !enCodigo;
    inst.ayudaManual.hidden = enCodigo;

    const descripcion = enCodigo ? inst.ayudaCodigo.id : inst.ayudaManual.id;
    inst.numeroInput.setAttribute("aria-describedby", descripcion);
    inst.botonEscanear.setAttribute("aria-describedby", inst.ayudaCodigo.id);
  }

  function aplicarTipo(inst) {
    const tipo = tipoActual(inst);
    inst.estado.tipo = tipo;
    if (tipo === "PAS") inst.modo = "manual";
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

  function detenerCamara(inst) {
    inst.generacionCamara = (inst.generacionCamara || 0) + 1;
    const escaner = inst.escaner;
    inst.escaner = null;
    inst.camaraAbierta = false;
    inst.contenedorCamara.hidden = true;
    inst.botonEscanear.setAttribute("aria-expanded", "false");
    actualizarInterfaz(inst);
    if (escaner) {
      let detener;
      try {
        detener = escaner.stop();
      } catch (err) {
        detener = Promise.resolve();
      }
      return Promise.resolve(detener).catch(() => {}).finally(() => {
        try { escaner.clear(); } catch (err) { /* nodo ya retirado o sin iniciar */ }
        inst.reader.replaceChildren();
      });
    }
    inst.reader.replaceChildren();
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
      marcarEstado(inst, `${prefijo}: ${inst.estado.numero}${nombre ? " · " + nombre : ""}.`, "ok");
      compararYCotejar(inst, datos);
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

  async function alLeerCodigo(inst, lector, texto) {
    if (inst.escaner !== lector || inst.procesandoEscaneo) return;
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
    if (inst.camaraAbierta || inst.navegadorListo || inst.escaner) return;
    inst.navegadorListo = true;
    inst.camaraAbierta = true;
    inst.generacionCamara += 1;
    const generacion = inst.generacionCamara;
    inst.contenedorCamara.hidden = false;
    inst.botonEscanear.setAttribute("aria-expanded", "true");
    actualizarInterfaz(inst);
    marcarEstado(inst, "Apunta al código del reverso del documento…", "");
    try {
      await cargarHtml5Qrcode();
      if (inst.destruido || generacion !== inst.generacionCamara || !inst.contenedorCamara.isConnected) {
        if (generacion === inst.generacionCamara) detenerCamara(inst);
        return;
      }
      const formatos = window.Html5QrcodeSupportedFormats;
      const opcionesLector = { verbose: false, useBarCodeDetectorIfSupported: true };
      if (formatos && typeof formatos.QR_CODE === "number" && typeof formatos.PDF_417 === "number") {
        opcionesLector.formatsToSupport = [formatos.QR_CODE, formatos.PDF_417];
      }
      const lector = new window.Html5Qrcode(inst.reader.id, opcionesLector);
      inst.escaner = lector;
      const id = camaraGuardada();
      const opcionesVideo = id ? { deviceId: { exact: id } } : { facingMode: "environment" };
      const qrbox = (ancho, alto) => ({
        width: Math.max(160, Math.floor(ancho * 0.85)),
        height: Math.max(120, Math.floor(alto * 0.65)),
      });
      const configuracion = {
        fps: 10,
        qrbox,
        videoConstraints: { ...opcionesVideo, width: { ideal: 1920 }, height: { ideal: 1080 } },
      };
      let respaldoAutomatico = false;
      try {
        await lector.start(opcionesVideo, configuracion, (texto) => alLeerCodigo(inst, lector, texto), () => {});
      } catch (err) {
        if (!id) throw err;
        if (inst.destruido || generacion !== inst.generacionCamara || !inst.contenedorCamara.isConnected) {
          try { await lector.stop(); } catch (stopErr) { /* sin iniciar */ }
          try { lector.clear(); } catch (clearErr) { /* sin nodo */ }
          return;
        }
        respaldoAutomatico = true;
        const alterna = { facingMode: "environment" };
        await lector.start(
          alterna,
          { ...configuracion, videoConstraints: { ...alterna, width: { ideal: 1920 }, height: { ideal: 1080 } } },
          (texto) => alLeerCodigo(inst, lector, texto),
          () => {}
        );
      }
      if (inst.destruido || generacion !== inst.generacionCamara || !inst.contenedorCamara.isConnected) {
        try { await lector.stop(); } catch (err) { /* ya detenido */ }
        try { lector.clear(); } catch (err) { /* nodo ya retirado */ }
        if (generacion === inst.generacionCamara) detenerCamara(inst);
        return;
      }
      if (respaldoAutomatico) {
        try { localStorage.removeItem(CLAVE_CAMARA); } catch (err) { /* sin almacenamiento */ }
        marcarEstado(inst, "La cámara guardada no está disponible. Se usó la cámara automática. Apunta al código del reverso del documento…", "aviso");
      }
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
    const estado = { tipo: "CC", numero: "", metodo: "", firma: "", contenido: "" };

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

    const ayudaCodigo = crear("p", {
      class: "hint campo-id-ayuda", id: `id-ayuda-codigo-${idSecuencia}`, "data-id-ayuda-codigo": "",
    });
    const ayudaManual = crear("p", {
      class: "hint campo-id-ayuda", id: `id-ayuda-manual-${idSecuencia}`, "data-id-ayuda-manual": "", hidden: true,
    });

    const contenedorCamara = crear("div", {
      class: "camara-contenedor", id: `id-camara-${idSecuencia}`, "data-id-camara": "", hidden: true,
    });
    const reader = crear("div", { class: "reader", id: `id-reader-${idSecuencia}`, "data-id-reader": "" });
    const cerrar = crear("button", {
      type: "button",
      class: "cerrar-camara",
      "data-id-cerrar-camara": "",
      "aria-label": "Detener cámara",
    }, "✕");
    contenedorCamara.append(reader, cerrar);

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

    fieldset.append(fila, acciones, ayudaCodigo, ayudaManual, contenedorCamara, estadoEl, cotejoEl, metodoInput, firmaInput);
    contenedor.replaceChildren(fieldset);

    const inst = {
      id: idSecuencia,
      contenedor,
      opciones,
      estado,
      modo: "codigo",
      tipoSelect,
      numeroInput,
      botonEscanear,
      botonDigitar,
      ayudaCodigo,
      ayudaManual,
      contenedorCamara,
      reader,
      estadoEl,
      cotejoEl,
      metodoInput,
      firmaInput,
      escaner: null,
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
      const teniaFirma = Boolean(inst.estado.firma);
      const teniaNumero = Boolean(inst.numeroInput.value.trim());
      if (inst.camaraAbierta || inst.navegadorListo) detenerCamara(inst);
      inst.tokenAnalisis += 1;
      inst.analizando = false;
      inst.estado.tipo = nuevo;
      inst.estado.firma = "";
      inst.estado.contenido = "";
      inst.estado.metodo = teniaNumero ? "manual" : "";
      inst.estado.numero = inst.numeroInput.value.trim();
      inst.modo = nuevo === "PAS" || teniaNumero ? "manual" : "codigo";
      actualizarOcultos(inst);
      delete contenedor.dataset.coincide;
      delete contenedor.dataset.metodo;
      aplicarTipo(inst);
      marcarCotejo(inst, "", "");
      if (teniaFirma) {
        marcarEstado(inst, "Se descartó la evidencia del código anterior. Vuelve a escanear el documento o deja el número como digitado a mano.", "aviso");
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
      inst.estado.numero = valor;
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
        marcarEstado(inst, valor ? "Número editado a mano: se descartó la evidencia del código leído." : "", valor ? "aviso" : "");
        return;
      }
      inst.estado.metodo = valor ? "manual" : "";
      actualizarOcultos(inst);
      if (valor) {
        if (inst.modo !== "manual") inst.modo = "manual";
        actualizarInterfaz(inst);
        marcarEstado(inst, "Método manual: este número queda como digitado a mano, sin evidencia de código.", "");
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
      inst.modo = "manual";
      actualizarInterfaz(inst);
      numeroInput.focus({ preventScroll: true });
      if (inst.estado.firma && inst.estado.metodo === "qr") {
        marcarEstado(inst, "Escribe el número que aparece en la cédula; el QR queda como evidencia.", "ok");
      } else {
        marcarEstado(inst, "Método manual: escribe el número tal como aparece en el documento.", "");
      }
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
      },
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
    inst.estado.firma = datos.firma || "";
    inst.estado.contenido = "";
    inst.estado.metodo = String(datos.metodo || "").trim().toLowerCase() || (inst.estado.numero ? "manual" : "");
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
    delete inst.contenedor.dataset.coincide;
    delete inst.contenedor.dataset.metodo;
    marcarCotejo(inst, "", "");
    if (inst.estado.firma) {
      const metodo = ETIQUETAS_METODO[inst.estado.metodo] || inst.estado.metodo;
      marcarEstado(inst, `Documento recibido por código (${metodo}); la evidencia se conserva si no cambias el número ni el tipo.`, "ok");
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
    inst.modo = "codigo";
    actualizarOcultos(inst);
    delete inst.contenedor.dataset.coincide;
    delete inst.contenedor.dataset.metodo;
    aplicarTipo(inst);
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
    return ETIQUETAS_METODO[String(metodo || "").trim().toLowerCase()] || "digitado a mano";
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
    minimoLecturaDocumento: MIN_LECTURA_DOCUMENTO,
    tipos: TIPOS.slice(),
  };
})();
