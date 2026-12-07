/* Deriv Smart Trader Pro — service worker
   • app shell is precached → the terminal opens instantly and fully offline
   • navigations: network-first (3.5 s budget) so a new deploy is picked up, cache fallback when offline
   • same-origin assets: stale-while-revalidate · fonts / CDN libraries: runtime cache
   • NEVER intercepts the Deriv API, WebSockets, OAuth or Supabase — trading traffic always goes straight to the network
   • a new version waits until the user taps "Refresh" (never reloads a page that has live trades open) */
const VERSION = 'dsp-2026-12-07-1';
const SHELL = VERSION + '-shell', RUNTIME = VERSION + '-rt';
const CORE = ['./', 'index.html', 'manifest.webmanifest', 'icons/icon-192.png', 'icons/icon-512.png', 'icons/icon-maskable-512.png', 'icons/apple-touch-icon.png'];
const BYPASS = /(^|\.)(derivws\.com|deriv\.com|deriv\.me|binary\.com|supabase\.co|supabase\.in)$/;
const OFFLINE_HTML = '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Offline</title><body style="margin:0;display:grid;place-items:center;min-height:100vh;background:#06090f;color:#e8edf7;font:16px system-ui;text-align:center"><div><h2>You are offline</h2><p>Open the app once while online so it can cache itself, then it works offline.</p></div>';

self.addEventListener('install', e => {
  e.waitUntil(caches.open(SHELL).then(c => Promise.all(CORE.map(u => c.add(new Request(u, { cache: 'reload' })).catch(() => {})))));
});
self.addEventListener('activate', e => {
  e.waitUntil((async () => {
    for (const k of await caches.keys()) if (!k.startsWith(VERSION)) await caches.delete(k);
    if (self.registration.navigationPreload) { try { await self.registration.navigationPreload.enable(); } catch (_) {} }
    await self.clients.claim();
  })());
});
self.addEventListener('message', e => { if (e.data === 'SKIP_WAITING') self.skipWaiting(); });

async function networkFirst(req, preload) {
  const cache = await caches.open(SHELL);
  try {
    const res = await Promise.race([preload ? preload.then(r => r || fetch(req)) : fetch(req), new Promise((_, rej) => setTimeout(() => rej(new Error('slow')), 3500))]);
    if (res && res.ok) cache.put('index.html', res.clone());
    return res;
  } catch (_) {
    return (await cache.match('index.html')) || (await cache.match('./')) || new Response(OFFLINE_HTML, { headers: { 'Content-Type': 'text/html; charset=utf-8' }, status: 200 });
  }
}
async function swr(req, name) {
  const cache = await caches.open(name), hit = await cache.match(req);
  const net = fetch(req).then(res => { if (res && (res.ok || res.type === 'opaque')) cache.put(req, res.clone()); return res; }).catch(() => null);
  return hit || (await net) || new Response('', { status: 504 });
}
self.addEventListener('fetch', e => {
  const req = e.request; if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (!/^https?:$/.test(url.protocol) || BYPASS.test(url.hostname)) return;
  if (req.mode === 'navigate') { e.respondWith(networkFirst(req, e.preloadResponse)); return; }
  if (url.origin === self.location.origin) { e.respondWith(swr(req, SHELL)); return; }
  if (/fonts\.(googleapis|gstatic)\.com|cdn\.jsdelivr\.net|cdnjs\.cloudflare\.com/.test(url.hostname)) e.respondWith(swr(req, RUNTIME));
});
self.addEventListener('notificationclick', e => {
  e.notification.close();
  e.waitUntil((async () => {
    const all = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
    for (const c of all) { if ('focus' in c) return c.focus(); }
    return self.clients.openWindow('./');
  })());
});
