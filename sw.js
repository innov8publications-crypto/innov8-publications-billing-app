/* INNOV8 BILLING service worker — cache-first app shell so the app
   installs and runs fully offline on Windows 11 and Android. */
const CACHE_VERSION = "innov8-billing-v20";
const APP_SHELL = [
  "./",
  "./index.html",
  "./manifest.webmanifest",
  "./css/app.css",
  "./js/app.js",
  "./js/db.js",
  "./js/store.js",
  "./js/sync.js",
  "./js/share.js",
  "./js/backup.js",
  "./js/docTemplate.js",
  "./js/pdf.js",
  "./js/report.js",
  "./js/core/money.js",
  "./js/core/numbering.js",
  "./assets/logo.png",
  "./assets/header-original.jpg",
  "./assets/icons/icon-192.png",
  "./assets/icons/icon-512.png",
  "./assets/icons/icon-maskable-512.png",
  "./libs/jspdf.umd.min.js",
  "./libs/html2canvas.min.js",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_VERSION).then((cache) => cache.addAll(APP_SHELL)).then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_VERSION).map((k) => caches.delete(k))),
    ).then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  // Google Identity Services / Drive API must always go to the network.
  if (url.origin !== self.location.origin) return;
  event.respondWith(
    caches.match(request, { ignoreSearch: true }).then(
      (cached) =>
        cached ||
        fetch(request)
          .then((response) => {
            if (response.ok && response.type === "basic") {
              const copy = response.clone();
              caches.open(CACHE_VERSION).then((cache) => cache.put(request, copy));
            }
            return response;
          })
          .catch(() => {
            if (request.mode === "navigate") return caches.match("./index.html");
            throw new Error("Offline and not cached.");
          }),
    ),
  );
});
