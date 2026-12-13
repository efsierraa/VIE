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
// Solo se interceptan GET y solo se guardan respuestas exitosas: cache.put rechaza
// otros métodos, y un 4xx/5xx transitorio se serviría sin red mientras el servidor falla.
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || !url.pathname.startsWith("/static/")) return;

  e.respondWith(
    fetch(e.request)
      .then((res) => {
        if (res.ok) {
          const copy = res.clone();
          // Un fallo al cachear no debe romper la respuesta que ve el navegador.
          caches
            .open(CACHE)
            .then((c) => c.put(e.request, copy))
            .catch((err) => console.warn("No se pudo cachear", e.request.url, err));
        }
        return res;
      })
      .catch(() => caches.match(e.request))
  );
});
