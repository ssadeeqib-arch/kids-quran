/* Offline support: the app itself and its text/timing data are kept on the device.
   Audio is stored by the app in its own cache (kq-audio-v1) and is never touched here. */
const SHELL = "kq-shell-v5";
const FILES = ["./", "index.html", "css/app.css", "js/app.js", "manifest.webmanifest",
  "data/surahs.json", "data/tajweed.json", "data/timing.json", "version.json",
  "fonts/amiri-quran.woff2", "fonts/nunito-400.woff2", "fonts/nunito-700.woff2", "fonts/nunito-800.woff2",
  "icons/icon-192.png", "icons/icon-512.png"];
self.addEventListener("install", (e) => {
  e.waitUntil((async () => {
    const c = await caches.open(SHELL);
    await Promise.all(FILES.map((f) => c.add(f).catch(() => {})));
    self.skipWaiting();
  })());
});
self.addEventListener("activate", (e) => {
  e.waitUntil((async () => {
    for (const k of await caches.keys()) if (k.startsWith("kq-shell-") && k !== SHELL) await caches.delete(k);
    await self.clients.claim();
  })());
});
self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== location.origin) return;           // audio comes from the CDN / app cache
  const stable = /\/(fonts|icons)\//.test(url.pathname);
  e.respondWith((async () => {
    const c = await caches.open(SHELL);
    const hit = await c.match(req, { ignoreSearch: true });
    if (stable && hit) return hit;
    // Online: always take the newest copy (3 s patience). Offline or slow: use the saved copy.
    try {
      const r = await Promise.race([fetch(req), new Promise((_, no) => setTimeout(no, hit ? 3000 : 20000))]);
      if (r && r.ok) { c.put(req, r.clone()); return r; }
      if (hit) return hit;
      return r;
    } catch (err) {
      if (hit) return hit;
      if (req.mode === "navigate") return (await c.match("index.html")) || Response.error();
      return Response.error();
    }
  })());
});
