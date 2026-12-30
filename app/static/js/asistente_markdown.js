// Markdown seguro para las respuestas del asistente. Construye el DOM con
// createElement/createTextNode: cualquier HTML del modelo queda como texto.
(function (global) {
  function urlWikiSegura(valor, base) {
    if (typeof valor !== "string" || typeof base !== "string") return "";
    if (valor.trim().startsWith("//")) return "";
    const prefijo = base.trim().replace(/\/+$/, "");
    if (!prefijo || prefijo.includes("?") || prefijo.includes("#")) return "";
    try {
      const url = new URL(valor);
      const baseUrl = new URL(prefijo + "/");
      if (url.username || url.password) return "";
      // Los fragmentos (#seccion) son válidos dentro de una página de la wiki;
      // una query se rechaza para mantener el contrato de enlaces de referencia.
      if (url.search) return "";
      if (url.protocol !== baseUrl.protocol || url.origin !== baseUrl.origin)
        return "";
      const rutaBase = baseUrl.pathname.replace(/\/+$/, "") + "/";
      if (!url.pathname.startsWith(rutaBase)) return "";
      let segmentos;
      try {
        segmentos = url.pathname
          .split("/")
          .filter(Boolean)
          .map((parte) => {
            let actual = parte;
            for (let i = 0; i < 2; i += 1) {
              let siguiente;
              try {
                siguiente = decodeURIComponent(actual);
              } catch {
                if (i === 0) throw new Error("segmento");
                break;
              }
              actual = siguiente;
              if (
                actual === "." ||
                actual === ".." ||
                actual.includes("/") ||
                actual.includes("\\")
              ) {
                throw new Error("segmento");
              }
            }
            return actual;
          });
      } catch {
        return "";
      }
      if (segmentos.some((segmento) => segmento === "." || segmento === ".."))
        return "";
      return url.href;
    } catch {
      return "";
    }
  }

  function anexarTexto(nodo, texto) {
    if (texto) nodo.appendChild(document.createTextNode(texto));
  }

  function agregarEnlace(nodo, etiqueta, urlTexto, base) {
    const url = urlWikiSegura(urlTexto, base);
    if (!url) {
      anexarTexto(nodo, `[${etiqueta}](${urlTexto})`);
      return;
    }
    const enlace = document.createElement("a");
    enlace.setAttribute("href", url);
    enlace.setAttribute("target", "_blank");
    enlace.setAttribute("rel", "noopener noreferrer");
    anexarTexto(enlace, etiqueta);
    nodo.appendChild(enlace);
  }

  function analizarInline(texto, destino, base, profundidad = 0) {
    if (profundidad > 4) {
      anexarTexto(destino, texto);
      return;
    }
    let i = 0;
    let buffer = "";
    let sinBacktick = false;
    let sinDoble = false;
    let sinSimple = false;
    let sinCorchete = false;
    const vaciar = () => {
      if (!buffer) return;
      anexarTexto(destino, buffer);
      buffer = "";
    };
    while (i < texto.length) {
      const caracter = texto[i];
      if (caracter === "`") {
        if (!sinBacktick) {
          const fin = texto.indexOf("`", i + 1);
          if (fin > i + 1) {
            vaciar();
            const codigo = document.createElement("code");
            codigo.textContent = texto.slice(i + 1, fin);
            destino.appendChild(codigo);
            i = fin + 1;
            continue;
          }
          if (fin === -1) sinBacktick = true;
        }
        buffer += caracter;
        i += 1;
        continue;
      }
      if (caracter === "*" && texto[i + 1] === "*") {
        if (!sinDoble) {
          const fin = texto.indexOf("**", i + 2);
          if (fin > i + 2) {
            vaciar();
            const fuerte = document.createElement("strong");
            analizarInline(
              texto.slice(i + 2, fin),
              fuerte,
              base,
              profundidad + 1,
            );
            destino.appendChild(fuerte);
            i = fin + 2;
            continue;
          }
          if (fin === -1) sinDoble = true;
        }
        buffer += caracter;
        i += 1;
        continue;
      }
      if (caracter === "*") {
        if (!sinSimple) {
          const fin = texto.indexOf("*", i + 1);
          if (fin > i + 1 && texto[i + 1] !== "*" && texto[fin + 1] !== "*") {
            vaciar();
            const enfasis = document.createElement("em");
            analizarInline(
              texto.slice(i + 1, fin),
              enfasis,
              base,
              profundidad + 1,
            );
            destino.appendChild(enfasis);
            i = fin + 1;
            continue;
          }
          if (fin === -1) sinSimple = true;
        }
        buffer += caracter;
        i += 1;
        continue;
      }
      if (caracter === "[") {
        if (sinCorchete) {
          buffer += caracter;
          i += 1;
          continue;
        }
        const cierreEtiqueta = texto.indexOf("]", i + 1);
        if (cierreEtiqueta === -1) {
          sinCorchete = true;
          buffer += caracter;
          i += 1;
          continue;
        }
        if (cierreEtiqueta > i + 1 && texto[cierreEtiqueta + 1] === "(") {
          let nivelParentesis = 0;
          let j = cierreEtiqueta + 2;
          let finUrl = -1;
          for (; j < texto.length; j += 1) {
            if (texto[j] === "(") nivelParentesis += 1;
            else if (texto[j] === ")") {
              if (nivelParentesis === 0) {
                finUrl = j;
                break;
              }
              nivelParentesis -= 1;
            } else if (texto[j] === "\n") {
              break;
            }
          }
          if (finUrl > cierreEtiqueta + 2) {
            vaciar();
            agregarEnlace(
              destino,
              texto.slice(i + 1, cierreEtiqueta),
              texto.slice(cierreEtiqueta + 2, finUrl),
              base,
            );
            i = finUrl + 1;
            continue;
          }
        }
      }
      buffer += caracter;
      i += 1;
    }
    vaciar();
  }

  function esFence(linea) {
    return /^\s*```/.test(linea);
  }

  function esFenceCierre(linea) {
    return /^\s*```\s*$/.test(linea);
  }

  function esItemDesordenado(linea) {
    return /^\s*[-*]\s+/.test(linea);
  }

  function esItemOrdenado(linea) {
    return /^\s*\d+\.\s+/.test(linea);
  }

  function renderizarMarkdown(texto, base) {
    const contenedor = document.createElement("div");
    contenedor.className = "asistente-markdown";
    if (typeof texto !== "string" || !texto) return contenedor;
    const baseSegura = typeof base === "string" ? base : "";
    const lineas = texto.replace(/\r\n?/g, "\n").split("\n");
    let i = 0;
    while (i < lineas.length) {
      const linea = lineas[i];
      if (!linea.trim()) {
        i += 1;
        continue;
      }
      if (esFence(linea)) {
        const codigoLineas = [];
        i += 1;
        while (i < lineas.length && !esFenceCierre(lineas[i])) {
          codigoLineas.push(lineas[i]);
          i += 1;
        }
        if (i < lineas.length) i += 1;
        const pre = document.createElement("pre");
        const codigo = document.createElement("code");
        codigo.textContent = codigoLineas.join("\n");
        pre.appendChild(codigo);
        contenedor.appendChild(pre);
        continue;
      }
      if (esItemDesordenado(linea) || esItemOrdenado(linea)) {
        const ordenada = esItemOrdenado(linea);
        const lista = document.createElement(ordenada ? "ol" : "ul");
        const patron = ordenada ? /^\s*\d+\.\s+(.*)$/ : /^\s*[-*]\s+(.*)$/;
        // Se admiten párrafos, listas planas, negritas, énfasis, código y
        // enlaces; las sublistas indentadas se muestran como ítems hermanos.
        if (ordenada) {
          const inicio = linea.match(/^\s*(\d+)/);
          const numeroInicial = Number.parseInt(inicio ? inicio[1] : "1", 10);
          if (numeroInicial > 1)
            lista.setAttribute("start", String(numeroInicial));
        }
        while (
          i < lineas.length &&
          (ordenada ? esItemOrdenado(lineas[i]) : esItemDesordenado(lineas[i]))
        ) {
          const coincide = lineas[i].match(patron);
          if (!coincide) break;
          const item = document.createElement("li");
          analizarInline(coincide[1], item, baseSegura);
          lista.appendChild(item);
          i += 1;
        }
        contenedor.appendChild(lista);
        continue;
      }
      const parrafoLineas = [];
      while (
        i < lineas.length &&
        lineas[i].trim() &&
        !esFence(lineas[i]) &&
        !esItemDesordenado(lineas[i]) &&
        !esItemOrdenado(lineas[i])
      ) {
        parrafoLineas.push(lineas[i]);
        i += 1;
      }
      const parrafo = document.createElement("p");
      parrafoLineas.forEach((textoLinea, indice) => {
        if (indice > 0) parrafo.appendChild(document.createElement("br"));
        analizarInline(textoLinea, parrafo, baseSegura);
      });
      contenedor.appendChild(parrafo);
    }
    return contenedor;
  }

  global.VieMarkdown = {
    renderizar: renderizarMarkdown,
    urlWikiSegura: urlWikiSegura,
  };
})(window);
