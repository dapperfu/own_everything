// (13 Dec) The mobile pages install as an app (a PWA). On every page a phone opens: the bar's colour (theme-color)
// follows the page's own theme (the dark switch, never the system's), and in a secure context (this Mac's localhost; https later) the service worker
// that lets Chrome offer Install (sw.js: it keeps nothing). A phone on the Wi-Fi (plain http) installs from the manifest alone.
(function () {
  var root = document.documentElement, bar = document.querySelector('meta[name="theme-color"]');
  function tint() { if (bar) bar.setAttribute('content', getComputedStyle(root).getPropertyValue('--bg').trim() || '#ffffff'); }
  new MutationObserver(tint).observe(root, { attributes: true, attributeFilter: ['data-theme'] });
  tint();
  if (window.isSecureContext && 'serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(function () { /* this visit without it */ });
})();
