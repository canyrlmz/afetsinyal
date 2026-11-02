// 3. adım: talep alındı, takip kodu ve bekleme önerileri.
import Ionicons from "@expo/vector-icons/Ionicons";
import { Redirect, router } from "expo-router";
import { Linking, ScrollView, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { Banner, Button, Card } from "@/components/ui";
import { useDraft } from "@/lib/draft";
import { C, F } from "@/lib/theme";
import { st } from "@/components/styles";

const GENERAL_TIPS = [
  "Güvenli bir yerde kalın, mümkünse açık alanda bekleyin.",
  "Telefonunuzun şarjını idareli kullanın.",
  "Enkaz altındaysanız sesinizi korumak için duvara veya borulara vurun.",
];

export default function Tamam() {
  const { draft, reset } = useDraft();
  const insets = useSafeAreaInsets();
  const t = draft.sonuc;
  if (!t) return <Redirect href="/" />;
  const review = t.birim === "Koordinasyon merkezi";
  // Duruma özel öneriler (yangın, sel, gaz kaçağı …); tespit yoksa genel öneriler
  const tips = draft.analiz?.oneriler?.length ? draft.analiz.oneriler : GENERAL_TIPS;

  return (
    <ScrollView contentContainerStyle={[st.page, { paddingTop: insets.top + 20, paddingBottom: insets.bottom + 20 }]}>
      <View style={x.done}>
        <View style={x.check}><Ionicons name="checkmark" size={40} color="#fff" /></View>
        <Text style={st.h1} accessibilityRole="header">Talebiniz alındı</Text>
      </View>
      <Card title="Takip kodunuz">
        <Text style={x.code} selectable accessibilityLabel={`Takip kodu ${t.kod.split("").join(" ")}`}>{t.kod}</Text>
        <Text style={st.hint}>Bu kod telefonunuza kaydedildi. Durumu “Taleplerim” ekranından görebilirsiniz.</Text>
      </Card>
      <Banner kind="ok">
        {review
          ? "Talebiniz koordinasyon merkezine ulaştı; bir görevli ilgili ekibe yönlendirecek."
          : `Talebiniz ${t.birim} birimine yönlendirildi.`}
      </Banner>
      {!t.yeni ? <Banner kind="info">Bu talep daha önce de bildirilmiş ({t.bildirim}. bildirim). Ekipler haberdar.</Banner> : null}

      <Card title="Bu sırada">
        {tips.map((tip) => <Text key={tip} style={x.li}>•  {tip}</Text>)}
      </Card>
      <Button title="Durum ağırlaşırsa 112'yi arayın" icon="call" variant="danger"
              onPress={() => Linking.openURL("tel:112")} />
      <Button title="Taleplerim" variant="secondary" onPress={() => { reset(); router.replace("/taleplerim"); }} />
      <Button title="Yeni talep oluştur" variant="secondary" onPress={() => { reset(); router.replace("/"); }} />
    </ScrollView>
  );
}

const x = StyleSheet.create({
  done: { alignItems: "center", gap: 12, paddingVertical: 8 },
  check: { width: 72, height: 72, borderRadius: 36, backgroundColor: "#16A34A", alignItems: "center", justifyContent: "center" },
  code: { fontSize: 40, fontWeight: "800", color: C.text, letterSpacing: 2 },
  li: { fontSize: F.body, color: C.text, lineHeight: 26 },
});
