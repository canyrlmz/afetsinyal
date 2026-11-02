// Düdük düğmesi ve durumu (SOS ve Düdük ekranları). Çalarken ekran yanıp söner: karanlıkta görünürlük.
// Ses / titreşim lib/whistle.ts'te.
import Ionicons from "@expo/vector-icons/Ionicons";
import { useEffect, useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";

import { useT } from "@/lib/i18n";
import { OFF_MS, ON_MS, type useWhistle } from "@/lib/whistle";
import { C, F } from "@/lib/theme";

type Whistle = ReturnType<typeof useWhistle>;

/** Düdük çalarken yanıp sönen arka plan rengi (ekranın kendi arka planına uygulanır). Yazılar okunur kalsın diye
 * beyaz değil, aynı rengin açık tonuyla yanıp söner. */
export function useFlash(active: boolean, base: string, lit = "#EF4444"): string {
  const [tick, setTick] = useState(false);
  useEffect(() => {
    if (!active) return;
    const id = setInterval(() => setTick((v) => !v), 500);
    return () => clearInterval(id);
  }, [active]);
  return active && tick ? lit : base;
}

export default function WhistlePanel({ whistle, dark = false }: { whistle: Whistle; dark?: boolean }) {
  const fg = dark ? "#fff" : C.text;
  const { t } = useT();
  return (
    <View style={x.box}>
      <Pressable onPress={whistle.on ? whistle.stop : whistle.start} accessibilityRole="button"
                 accessibilityLabel={whistle.on ? t("Düdüğü durdur") : t("Düdük sesi çıkar")}
                 style={({ pressed }) => [x.btn, whistle.on ? x.btnOn : x.btnOff, pressed && { opacity: 0.85 }]}>
        <Ionicons name={whistle.on ? "stop-circle" : "megaphone"} size={34} color="#fff" />
        <Text style={x.btnText}>{whistle.on ? t("Sesi durdur") : t("Ses çıkar (düdük)")}</Text>
      </Pressable>
      <Text style={[x.status, { color: fg }]}>
        {!whistle.on
          ? t("Enkaz altındaysanız düdük sesi çıkarın: ekipler sese yönelir. Telefon sessizde olsa da çalar.")
          : whistle.sounding
            ? t("Çalıyor… ({on} sn çalar, {off} sn susar; pil için)", { on: ON_MS / 1000, off: OFF_MS / 1000 })
            : t("Pil için kısa ara. {off} sn içinde yeniden çalacak.", { off: OFF_MS / 1000 })}
      </Text>
    </View>
  );
}

const x = StyleSheet.create({
  box: { gap: 10 },
  btn: {
    minHeight: 84, borderRadius: 20, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 12,
    paddingHorizontal: 20,
  },
  // Hem lacivert (Düdük) hem kırmızı (SOS) zeminde seçilsin: turuncu; çalarken koyu + beyaz çerçeve ("Durdur")
  btnOff: { backgroundColor: "#EA580C" },
  btnOn: { backgroundColor: "#0F172A", borderWidth: 2, borderColor: "#fff" },
  btnText: { color: "#fff", fontSize: F.h3, fontWeight: "800" },
  status: { fontSize: F.small, lineHeight: 21, textAlign: "center" },
});
