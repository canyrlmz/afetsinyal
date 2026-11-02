"""Türkiye il → ilçe listesini OpenStreetMap'ten (Overpass API) üretir: demo/data/ilceler.json.

    D:\\HumAID\\.venv\\Scripts\\python.exe D:\\HumAID\\humaid_agent\\scripts\\build_ilceler.py
Veri © OpenStreetMap katkıcıları, ODbL. İl = admin_level 4, ilçe = admin_level 6 sınırları. Tek seferlik; çıktı
repoya eklenir, uygulama çalışırken internete gerek duymaz.
"""
import json
import os
import re
import sys

import requests

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "demo", "data", "ilceler.json")
URL = "https://overpass-api.de/api/interpreter"
QUERY = """
[out:json][timeout:180];
area["ISO3166-1"="TR"][admin_level=2]->.tr;
rel(area.tr)["boundary"="administrative"]["admin_level"="4"];
foreach -> .p (
  .p out tags;
  .p map_to_area -> .a;
  rel(area.a)["boundary"="administrative"]["admin_level"="6"];
  out tags;
);
"""


sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "demo"))
from tr import ILLER  # noqa: E402

ALIAS = {"Hakkâri": "Hakkari"}


VALID = re.compile(r"^[A-Za-zÇĞİÖŞÜçğıöşüÂÎÛâîû0-9 .'-]+$")
NOT_ILCE = (" Deresi", " Ada", " Adası")


def valid(name: str) -> bool:
    """OSM'de ilçe düzeyine yanlış girilmiş ada/dere/yabancı bölge kayıtlarını eler."""
    return bool(VALID.match(name)) and not name.endswith(NOT_ILCE)


def clean(name: str) -> str:
    for suf in (" İli", " ili", " İlçesi", " ilçesi", " Merkez"):
        if name.endswith(suf):
            name = name[: -len(suf)]
    return name.strip()


def main():
    r = requests.get(URL, params={"data": QUERY}, headers={"User-Agent": "HumAID-thesis-demo/0.7"}, timeout=240)
    r.raise_for_status()
    out, il = {}, None
    for el in r.json()["elements"]:
        t = el.get("tags", {})
        name = clean(t.get("name:tr") or t.get("name", ""))
        if t.get("admin_level") == "4":
            name = ALIAS.get(name, name)
            il = name if name in ILLER else None              # bölge sınırları (ör. "Ege") atlanır
            if il:
                out.setdefault(il, [])
        elif t.get("admin_level") == "6" and il and valid(name) and name != il and name not in out[il]:
            out[il].append(name)
    for k in out:
        out[k].sort()
    n = sum(map(len, out.values()))
    if len(out) != 81 or n < 900:
        sys.exit(f"Beklenmeyen sonuç: {len(out)} il, {n} ilçe — dosya yazılmadı.")
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"kaynak": "OpenStreetMap (ODbL), Overpass API; il=admin_level 4, ilçe=admin_level 6",
                   "iller": out}, f, ensure_ascii=False, indent=1)
    print(f"{len(out)} il, {n} ilçe → {OUT}")


if __name__ == "__main__":
    main()
