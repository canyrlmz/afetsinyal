// Leaflet + OpenStreetMap sayfası. Haritaya dokunma / iğneyi sürükleme → {lat, lon} mesajı.
// Telefonda WebView (window.ReactNativeWebView), web'de iframe (window.parent.postMessage) üzerinden iletilir.
export const TURKEY = { lat: 38.9, lon: 35.2, zoom: 5 };

export function mapHtml(lat: number, lon: number, zoom: number, showPin: boolean): string {
  const init = JSON.stringify({ lat, lon, zoom, showPin });
  return `<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1">
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
  integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=" crossorigin="">
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"
  integrity="sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=" crossorigin=""></script>
<style>
  html,body,#m{margin:0;height:100%}
  .pin{width:30px;height:30px;border-radius:50% 50% 50% 0;transform:rotate(-45deg);background:#DC2626;
       border:3px solid #fff;box-shadow:0 2px 6px rgba(0,0,0,.4)}
</style></head><body><div id="m"></div><script>
(function () {
  var s = ${init};
  // Dokunmatik ekranda tek parmak sürükleme kapalı: sayfa kaydırılırken harita kaymasın. Çift dokunma yakınlaştırması
  // da kapalı: dokunma işaretleme içindir, art arda dokunmak haritayı fark ettirmeden yakınlaştırıyordu.
  // Yakınlaştırma için +/− düğmeleri ve iki parmak; iğne sürüklenebilir.
  var map = L.map('m', { zoomControl: true, dragging: !L.Browser.mobile, doubleClickZoom: false })
    .setView([s.lat, s.lon], s.zoom);
  L.control.scale({ imperial: false, position: 'bottomleft' }).addTo(map);
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>' }).addTo(map);
  var icon = L.divIcon({ className: '', html: '<div class="pin"></div>', iconSize: [30, 30], iconAnchor: [15, 30] });
  var marker = null;
  function send(ll) {
    var msg = JSON.stringify({ lat: ll.lat, lon: ll.lng });
    if (window.ReactNativeWebView) window.ReactNativeWebView.postMessage(msg);
    else if (window.parent !== window) window.parent.postMessage({ afetYardimPin: msg }, '*');
  }
  function place(ll) {
    if (!marker) {
      marker = L.marker(ll, { draggable: true, icon: icon }).addTo(map);
      marker.on('dragend', function () { send(marker.getLatLng()); });
    } else marker.setLatLng(ll);
  }
  if (s.showPin) place(L.latLng(s.lat, s.lon));
  map.on('click', function (e) { place(e.latlng); send(e.latlng); });
  // WebView/iframe boyutu ilk anda 0 olabilir: yerleşim bitince boyutu ve istenen görünümü yeniden uygula
  var userMoved = false;
  map.on('zoomstart dragstart', function (e) { if (e.hard !== true) userMoved = true; });
  [150, 600].forEach(function (ms) {
    setTimeout(function () {
      map.invalidateSize();
      if (!userMoved) map.setView([s.lat, s.lon], s.zoom, { animate: false });
    }, ms);
  });
})();
</script></body></html>`;
}
