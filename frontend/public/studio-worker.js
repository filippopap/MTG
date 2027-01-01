/* Network-first, deliberately cache-free. The daemon owns release activation.
   Safe even when the daemon rolls back to a release without a service worker. */
self.addEventListener('install', event => event.waitUntil(self.skipWaiting()));
self.addEventListener('activate', event => event.waitUntil(self.clients.claim()));

self.addEventListener('fetch', event => {
  const request = event.request;
  const url = new URL(request.url);
  // Never intercept API calls, health checks, writes, images, JS or CSS.
  // Immutable fingerprinted bundles remain managed by the normal HTTP cache.
  if (request.method !== 'GET' || request.mode !== 'navigate' ||
      url.origin !== self.location.origin ||
      url.pathname.startsWith('/api/') || url.pathname === '/api' ||
      url.pathname === '/healthz') return;
  event.respondWith(fetch(request, {cache: 'no-store'}).catch(() =>
    new Response(`<!doctype html><html lang="it"><meta charset="utf-8">
      <meta name="viewport" content="width=device-width,initial-scale=1">
      <title>MTG Deck Studio · Server non raggiungibile</title>
      <body style="background:#111a24;color:#eef6fa;font:16px system-ui;padding:24px;max-width:480px;margin:auto">
      <h1>Server non raggiungibile</h1>
      <p>Controlla la connessione a Tailscale e che MTG Deck Studio sia in esecuzione sul PC. Nessun dato personale è disponibile offline.</p>
      <p><a style="color:#70d9bf" href="">Riprova</a></p></body></html>`,
      {status: 503, headers: {'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store',
        'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"}})
  ));
});
