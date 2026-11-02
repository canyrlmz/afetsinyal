// Telefon: Leaflet haritası WebView içinde (Expo Go'da hazır gelir, API anahtarı gerekmez).
import { useMemo } from "react";
import { StyleSheet, View } from "react-native";
import { WebView } from "react-native-webview";

import { C } from "@/lib/theme";
import { mapHtml } from "./mapHtml";

export interface MapPickerProps {
  lat: number;
  lon: number;
  zoom: number;
  showPin: boolean;
  height?: number;
  onPick: (lat: number, lon: number) => void;
}

export default function MapPicker({ lat, lon, zoom, showPin, height = 300, onPick }: MapPickerProps) {
  const html = useMemo(() => mapHtml(lat, lon, zoom, showPin), [lat, lon, zoom, showPin]);
  return (
    <View style={[styles.box, { height }]} accessibilityLabel="Konum seçme haritası. Yerinize dokunun.">
      <WebView
        originWhitelist={["*"]}
        source={{ html }}
        javaScriptEnabled
        scrollEnabled={false}
        nestedScrollEnabled
        onMessage={(e) => {
          try {
            const p = JSON.parse(e.nativeEvent.data) as { lat: number; lon: number };
            onPick(p.lat, p.lon);
          } catch {
            /* tanınmayan mesaj */
          }
        }}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  box: { borderRadius: 14, overflow: "hidden", borderWidth: 1, borderColor: C.border },
});
