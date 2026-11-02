// Enkaz düdüğü: yalnızca ses (talep göndermez). Enkaz altında kalan kişi ekiplerin sesi duyup yönelmesi için kullanır.
import Ionicons from "@expo/vector-icons/Ionicons";
import { router } from "expo-router";
import { ScrollView, StyleSheet, Text, View } from "react-native";

import WhistlePanel, { useFlash } from "@/components/WhistlePanel";
import { Button } from "@/components/ui";
import { useT } from "@/lib/i18n";
import { F } from "@/lib/theme";
import { useWhistle } from "@/lib/whistle";

const TIPS = [
  "Ekipler sesi duyunca size yönelir; telefonu ağzınıza değil, boşluğa doğru tutun.",
  "Bağırmak yerine düdük kullanın: daha uzağa gider ve gücünüzü korur.",
  "Pil için ses 10 sn çalar, 20 sn susar. Ekiplerin sesini duyarsanız hemen yeniden başlatın.",
];

export default function Duduk() {
  const whistle = useWhistle();
  const { t } = useT();
  const bg = useFlash(whistle.sounding, "#0F172A", "#334155");
  return (
    <ScrollView style={{ backgroundColor: bg }} contentContainerStyle={x.page}>
      <Ionicons name="megaphone" size={56} color="#FCA5A5" style={{ alignSelf: "center" }} />
      <Text style={x.title}>{t("Enkaz düdüğü")}</Text>
      <WhistlePanel whistle={whistle} dark />
      <View style={x.tips}>
        {TIPS.map((tip) => (
          <View key={tip} style={x.tip}>
            <Ionicons name="information-circle-outline" size={20} color="#CBD5E1" />
            <Text style={x.tipText}>{t(tip)}</Text>
          </View>
        ))}
      </View>
      <Button title={t("SOS çağrısı gönder")} icon="alert-circle"
              onPress={() => { whistle.stop(); router.replace("/sos"); }} />
    </ScrollView>
  );
}

const x = StyleSheet.create({
  page: { padding: 20, gap: 18, maxWidth: 560, width: "100%", alignSelf: "center" },
  title: { color: "#fff", fontSize: F.h2, fontWeight: "800", textAlign: "center" },
  tips: { gap: 10 },
  tip: { flexDirection: "row", gap: 8, alignItems: "flex-start" },
  tipText: { flex: 1, color: "#E2E8F0", fontSize: F.small, lineHeight: 21 },
});
