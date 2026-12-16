// (13 Dec) The mobile pages install as an app (a PWA). The service worker, registered only in a secure context (this Mac's localhost; https later):
// its one job is that Chrome offers Install. It keeps nothing and answers nothing, so every request goes to this Mac as before: the pages change with
// every merge, and a kept copy would run new code on an old server or show private data offline.
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', event => event.waitUntil(self.clients.claim()));
