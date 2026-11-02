// Web: aynı Leaflet sayfası iframe içinde (react-native-webview web'i desteklemez).
import { useEffect, useMemo, useRef } from "react";

import { useT } from "@/lib/i18n";
import { C } from "@/lib/theme";
import { mapHtml } from "./mapHtml";
import type { MapPickerProps } from "./MapPicker";

export default function MapPicker({ lat, lon, zoom, showPin, height = 300, onPick }: MapPickerProps) {
  const { t } = useT();
  const html = useMemo(() => mapHtml(lat, lon, zoom, showPin), [lat, lon, zoom, showPin]);
  const ref = useRef<HTMLIFrameElement>(null);
  const pick = useRef(onPick);
  useEffect(() => {
    pick.current = onPick;
  }, [onPick]);

  useEffect(() => {
    const onMsg = (e: MessageEvent) => {
      if (e.source !== ref.current?.contentWindow || typeof e.data?.afetYardimPin !== "string") return;
      try {
        const p = JSON.parse(e.data.afetYardimPin) as { lat: number; lon: number };
        pick.current(p.lat, p.lon);
      } catch {
        /* tanınmayan mesaj */
      }
    };
    window.addEventListener("message", onMsg);
    return () => window.removeEventListener("message", onMsg);
  }, []);

  return (
    <iframe
      ref={ref}
      title={t("Konum seçme haritası. Yerinize dokunun.")}
      srcDoc={html}
      style={{ width: "100%", height, border: `1px solid ${C.border}`, borderRadius: 14 }}
    />
  );
}
