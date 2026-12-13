const CACHE = "vie-v4";
const ASSETS = ["/static/style.css", "/static/app.js", "/static/manifest.json"];

self.addEventListener("install", (e) => {
  e.waitUntil(
    caches.open(CACHE).then((c) => c.addAll(ASSETS)).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

// Network-first para /static: el diseño más reciente siempre, el caché solo salva sin internet.
// Solo se guardan GET exitosos: cache.put rechaza los demás métodos y un 4xx/5xx
// transitorio se serviría sin red mientras el servidor siga fallando.
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (!url.pathname.startsWith("/static/")) return;

  e.respondWith(
    fetch(e.request)
      .then((res) => {
        if (e.request.method === "GET" && res.ok) {
          const copy = res.clone();
          // Un fallo al cachear no debe romper la respuesta que ve el navegador.
          caches
            .open(CACHE)
            .then((c) => c.put(e.request, copy))
            .catch(() => {});
        }
        return res;
      })
      .catch(() => caches.match(e.request))
  );
});
