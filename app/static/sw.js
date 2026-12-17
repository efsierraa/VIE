const CACHE = "vie-v5";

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

function guardarEnCache(request, res) {
  if (!res.ok) return;
  const copy = res.clone();
  // Un fallo al cachear no debe romper la respuesta que ve el navegador.
  caches
    .open(CACHE)
    .then((c) => c.put(request, copy))
    .catch((err) => console.warn("No se pudo cachear", request.url, err));
}

// Solo se interceptan GET de este origen bajo /static.
// Las URLs con ?v=hash son inmutables: caché primero y sin viaje de red.
// Las demás (manifest, iconos, bandera) usan red primero y el caché salva sin internet.
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== self.location.origin || !url.pathname.startsWith("/static/")) return;

  if (url.searchParams.has("v")) {
    e.respondWith(
      caches.match(e.request).then((cacheada) => {
        if (cacheada) return cacheada;
        return fetch(e.request).then((res) => {
          guardarEnCache(e.request, res);
          return res;
        });
      })
    );
    return;
  }

  e.respondWith(
    fetch(e.request)
      .then((res) => {
        guardarEnCache(e.request, res);
        return res;
      })
      .catch(() => caches.match(e.request))
  );
});
