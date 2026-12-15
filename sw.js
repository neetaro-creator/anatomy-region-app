// 電波の無い所でも開けるように、一度読んだファイルを端末に置く。版を上げたら CACHE の名前も上げる（app/main.js の VERSION と同じ値）。
const CACHE = 'anatomy-0.8.0';
const FILES = ['./', 'index.html', 'app/style.css', 'app/main.js', 'app/regions.js', 'app/reading.js', 'data/yomi_bp3d.json', 'vendor/three/three.module.js', 'vendor/three/three.core.js',
  'vendor/three/OrbitControls.js', 'data/landmarks.json', 'data/skin.json', 'data/skin.bin', 'data/muscle.json', 'data/muscle.bin',
  'data/bone.json', 'data/bone.bin', 'data/organ.json', 'data/organ.bin', 'manifest.webmanifest',
  'icons/apple-touch-icon.png', 'icons/icon-192.png', 'icons/icon-512.png', 'icons/icon-maskable-512.png'];
self.addEventListener('install', (e) => { e.waitUntil(caches.open(CACHE).then((c) => c.addAll(FILES)).then(() => self.skipWaiting())); });
self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', (e) => {
  if (e.request.method !== 'GET') return;
  e.respondWith(caches.match(e.request, { ignoreSearch: true }).then((r) => r || fetch(e.request)));
});
