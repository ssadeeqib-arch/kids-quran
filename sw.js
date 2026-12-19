/* Offline support: the app itself and its text/timing data are kept on the device.
   Audio is stored by the app in its own cache (kq-audio-v1) and is never touched here. */
const SHELL = "kq-shell-v1";
const FILES = ["./", "index.html", "css/app.css", "js/app.js", "manifest.webmanifest",
  "data/surahs.json", "data/tajweed.json", "data/timing.json",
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
  e.respondWith((async () => {
    const c = await caches.open(SHELL);
    const hit = await c.match(req, { ignoreSearch: true });
    const net = fetch(req).then((r) => { if (r && r.ok) c.put(req, r.clone()); return r; }).catch(() => null);
    if (hit) { e.waitUntil(net); return hit; }          // instant, refreshed in the background
    const r = await net;
    if (r) return r;
    if (req.mode === "navigate") return (await c.match("index.html")) || Response.error();
    return Response.error();
  })());
});
