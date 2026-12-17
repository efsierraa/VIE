const CACHE = "vie-v5";
const PREFIJO_ESTATICOS = "/static/";

self.addEventListener("install", (e) => {
  e.waitUntil(self.skipWaiting());
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

function respuestaSinConexion() {
  return new Response("", { status: 504, statusText: "Offline" });
}

function guardarEnCache(request, res) {
  if (!res.ok) return Promise.resolve();
  const copy = res.clone();
  // Un fallo al cachear no debe romper la respuesta que ve el navegador.
  return caches
    .open(CACHE)
    .then((c) => c.put(request, copy))
    .catch((err) => console.warn("No se pudo cachear", request.url, err));
}

// Solo se interceptan GET de este origen bajo /static.
// Las URLs con ?v=hash son inmutables: caché primero y sin viaje de red.
// Las demás (manifest, iconos, bandera) usan red primero y el caché salva sin internet.
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== self.location.origin || !url.pathname.startsWith(PREFIJO_ESTATICOS)) return;

  // Mantener sincronizado con _url_versionada de app/main.py: hash de 10 hex.
  const version = url.searchParams.get("v");
  if (version && /^[0-9a-f]{10}$/.test(version)) {
    e.respondWith(
      caches.match(e.request)
        .then((cacheada) => {
          if (cacheada) return cacheada;
          return fetch(e.request)
            .then((res) => {
              // Un 4xx/5xx no se guarda: el siguiente intento vuelve a la red.
              if (res.ok) e.waitUntil(guardarEnCache(e.request, res));
              return res;
            });
        })
        .catch((err) => {
          console.warn("No se pudo cargar sin caché", e.request.url, err);
          return respuestaSinConexion();
        })
    );
    return;
  }

  e.respondWith(
    fetch(e.request)
      .then((res) => {
        if (res.ok) e.waitUntil(guardarEnCache(e.request, res));
        return res;
      })
      .catch((err) => {
        console.warn("No se pudo cargar sin caché", e.request.url, err);
        return caches.match(e.request).then(
          (cacheada) => cacheada || respuestaSinConexion()
        );
      })
  );
});
