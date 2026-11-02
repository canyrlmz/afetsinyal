"""Konum seçme haritası (Streamlit Custom Component v2, Leaflet + OSM).

Kullanıcı haritaya dokunarak veya iğneyi sürükleyerek tam yerini işaretler; tarayıcı güvenli bağlamdaysa (localhost
veya HTTPS) "Konumumu bul" düğmesi GPS konumunu alır. Seçim Python'a {"lat", "lon", "source"} olarak döner.
Yerel ağda düz HTTP ile açılan telefonlarda tarayıcılar GPS'e izin vermez; o durumda düğme gizlenir.
"""
import streamlit as st

LEAFLET_VER = "1.9.4"

_HTML = f"""
<link rel="stylesheet" href="https://unpkg.com/leaflet@{LEAFLET_VER}/dist/leaflet.css">
<div class="wrap">
  <div class="map"></div>
  <button class="gps" type="button" hidden>
    <span class="ico">&#x2316;</span><span class="txt">Konumumu bul</span>
  </button>
  <div class="hint"></div>
</div>
"""

_CSS = """
:host { display: block; overflow: hidden; }
.wrap { position: relative; overflow: hidden; font-family: var(--st-font, sans-serif); }
.map { width: 100%; border-radius: 10px; border: 1px solid var(--st-border-color, #ddd); z-index: 0; }
.gps {
  position: absolute; right: 10px; bottom: 34px; z-index: 500;
  display: inline-flex; align-items: center; gap: 6px;
  padding: 10px 14px; font-size: 15px; font-weight: 600; cursor: pointer;
  color: #fff; background: var(--st-primary-color, #dc2626); border: 0; border-radius: 999px;
  box-shadow: 0 2px 8px rgba(0,0,0,.25);
}
.gps .ico { font-size: 18px; line-height: 1; }
.gps[disabled] { opacity: .7; cursor: wait; }
.hint { min-height: 1.2em; margin-top: 6px; font-size: 14px; color: var(--st-text-color, #333); opacity: .8; }
.pin {
  width: 26px; height: 26px; border-radius: 50% 50% 50% 0; transform: rotate(-45deg);
  background: var(--st-primary-color, #dc2626); border: 3px solid #fff; box-shadow: 0 2px 6px rgba(0,0,0,.35);
}
"""

_JS = f"""
const INST = new WeakMap();
let leafletPromise = null;
function loadLeaflet() {{
  if (!leafletPromise) leafletPromise = import("https://unpkg.com/leaflet@{LEAFLET_VER}/dist/leaflet-src.esm.js");
  return leafletPromise;
}}

export default function (component) {{
  const {{ data, parentElement, setStateValue }} = component;
  const el = parentElement.querySelector(".map");
  const btn = parentElement.querySelector(".gps");
  const hint = parentElement.querySelector(".hint");
  if (!el) return;
  el.style.height = (data.height || 320) + "px";

  const setHint = (t) => {{ hint.textContent = t || ""; }};
  let inst = INST.get(parentElement);

  if (!inst) {{
    inst = {{ map: null, marker: null, version: null }};
    INST.set(parentElement, inst);
    loadLeaflet().then((L) => {{
      if (INST.get(parentElement) !== inst) return;
      const map = L.map(el, {{ scrollWheelZoom: false, tap: true }}).setView([data.lat, data.lon], data.zoom);
      L.tileLayer("https://tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png", {{
        maxZoom: 19,
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
      }}).addTo(map);
      const icon = L.divIcon({{ className: "", html: '<div class="pin"></div>', iconSize: [26, 26],
                                iconAnchor: [13, 26] }});
      const marker = L.marker([data.lat, data.lon], {{ draggable: true, icon }}).addTo(map);
      const emit = (ll, source) => setStateValue("pick", {{ lat: ll.lat, lon: ll.lng, source, t: Date.now() }});
      map.on("click", (e) => {{ marker.setLatLng(e.latlng); emit(e.latlng, "harita"); }});
      marker.on("dragend", () => emit(marker.getLatLng(), "harita"));
      inst.map = map; inst.marker = marker; inst.version = data.version;
      new ResizeObserver(() => map.invalidateSize()).observe(el);

      if (window.isSecureContext && navigator.geolocation) {{
        btn.hidden = false;
        btn.onclick = () => {{
          btn.disabled = true; setHint("Konumunuz alınıyor…");
          navigator.geolocation.getCurrentPosition((pos) => {{
            const ll = L.latLng(pos.coords.latitude, pos.coords.longitude);
            marker.setLatLng(ll); map.setView(ll, 17); btn.disabled = false;
            setHint(`GPS doğruluğu yaklaşık ${{Math.round(pos.coords.accuracy)}} m`);
            emit(ll, "gps");
          }}, (err) => {{
            btn.disabled = false;
            setHint(err.code === 1 ? "Konum izni verilmedi. Haritaya dokunarak işaretleyebilirsiniz."
                                   : "Konum alınamadı. Haritaya dokunarak işaretleyebilirsiniz.");
          }}, {{ enableHighAccuracy: true, timeout: 15000, maximumAge: 0 }});
        }};
      }}
    }}).catch(() => setHint("Harita yüklenemedi. İnternet bağlantınızı kontrol edin."));
  }} else if (inst.map && inst.version !== data.version) {{
    // Python yeni bir merkez gönderdi (ör. konum düzeltildi)
    inst.version = data.version;
    inst.marker.setLatLng([data.lat, data.lon]);
    inst.map.setView([data.lat, data.lon], data.zoom);
  }}

  return () => {{
    const cur = INST.get(parentElement);
    if (cur && cur.map) cur.map.remove();
    INST.delete(parentElement);
  }};
}}
"""

_PICKER = st.components.v2.component("humaid_map_picker", html=_HTML, css=_CSS, js=_JS)


def map_picker(lat: float, lon: float, zoom: int, *, key: str, version: str = "", height: int = 320):
    """Seçilen nokta: {"lat", "lon", "source": "harita"|"gps"} veya None (henüz seçilmedi)."""
    res = _PICKER(key=key, data={"lat": lat, "lon": lon, "zoom": zoom, "version": version, "height": height},
                  on_pick_change=lambda: None, height=height + 48)
    return res.pick
