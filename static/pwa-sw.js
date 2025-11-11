// Service Worker PWA básico
self.addEventListener('install', function(e) {
  self.skipWaiting();
});

self.addEventListener('activate', function(e) {
  return self.clients.claim();
});

self.addEventListener('fetch', function(event) {
  // Padrão: apenas repassa as requisições
  event.respondWith(fetch(event.request));
});
