"""Leaflet + OpenStreetMap haritası (st.iframe ile gösterilen bağımsız HTML).

pydeck/Carto altlığı yavaş ağda boş beyaz kalabildiği için raster OSM karoları kullanılır. Mesaj metinleri HTML'e
JSON olarak gömülür ve açılır pencerede textContent ile yazılır (metin içindeki HTML/JS çalışmaz).
"""
import json

LEAFLET_CSS = ("https://unpkg.com/leaflet@1.9.4/dist/leaflet.css",
               "sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=")
LEAFLET_JS = ("https://unpkg.com/leaflet@1.9.4/dist/leaflet.js",
              "sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=")
TURKEY = (38.9, 35.2, 6)                 # Türkiye ortası, yakınlık


def _json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def map_html(points: list, height: int = 520, center=TURKEY) -> str:
    """points: [{lat, lon, color, radius, title, lines:[str], count}] — çizim sırası listedekiyle aynı."""
    return f"""<!doctype html><html><head><meta charset="utf-8">
<link rel="stylesheet" href="{LEAFLET_CSS[0]}" integrity="{LEAFLET_CSS[1]}" crossorigin="">
<script src="{LEAFLET_JS[0]}" integrity="{LEAFLET_JS[1]}" crossorigin=""></script>
<style>
  html,body{{margin:0;height:100%;font-family:Inter,system-ui,sans-serif}}
  #m{{height:{height}px;border-radius:8px}}
  .p b{{display:block;margin-bottom:4px}} .p div{{margin:2px 0;max-width:280px}} .p .n{{color:#64748b}}
</style></head><body><div id="m"></div><script>
const pts = {_json(points)};
const map = L.map('m', {{scrollWheelZoom: false}}).setView([{center[0]}, {center[1]}], {center[2]});
L.tileLayer('https://tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png', {{maxZoom: 19,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> katkıcıları'}}).addTo(map);
const ll = [];
for (const p of pts) {{
  const box = document.createElement('div'); box.className = 'p';
  const b = document.createElement('b'); b.textContent = p.title; box.appendChild(b);
  for (const [i, line] of p.lines.entries()) {{
    const d = document.createElement('div'); d.textContent = line; if (i > 0) d.className = 'n'; box.appendChild(d);
  }}
  L.circleMarker([p.lat, p.lon], {{radius: p.radius, color: '#fff', weight: 2, fillColor: p.color,
    fillOpacity: p.opacity ?? 0.9}}).bindPopup(box).addTo(map);
  ll.push([p.lat, p.lon]);
}}
if (ll.length) map.fitBounds(ll, {{padding: [40, 40], maxZoom: 13}});
</script></body></html>"""
