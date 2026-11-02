// 3. adım: talep alındı, takip kodu ve bekleme önerileri.
import Ionicons from "@expo/vector-icons/Ionicons";
import { Redirect, router } from "expo-router";
import { Linking, ScrollView, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { Banner, Button, Card } from "@/components/ui";
import { useDraft } from "@/lib/draft";
import { useT } from "@/lib/i18n";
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
  const { t: tr, lang } = useT();
  const t = draft.sonuc;
  if (!t) return <Redirect href="/" />;
  const review = t.birim === "Koordinasyon merkezi";
  // Duruma özel öneriler (yangın, sel, gaz kaçağı …); tespit yoksa genel öneriler
  // Sunucunun önerileri Türkçe; başka dilde genel öneriler (çevrilmiş) gösterilir
  const tips = draft.analiz?.oneriler?.length && lang === "tr" ? draft.analiz.oneriler : GENERAL_TIPS.map((s) => tr(s));

  return (
    <ScrollView contentContainerStyle={[st.page, { paddingTop: insets.top + 20, paddingBottom: insets.bottom + 20 }]}>
      <View style={x.done}>
        <View style={x.check}><Ionicons name="checkmark" size={40} color="#fff" /></View>
        <Text style={st.h1} accessibilityRole="header">{tr("Talebiniz alındı")}</Text>
      </View>
      <Card title={tr("Takip kodunuz")}>
        <Text style={x.code} selectable accessibilityLabel={`${tr("Takip kodunuz")} ${t.kod.split("").join(" ")}`}>{t.kod}</Text>
        <Text style={st.hint}>{tr("Bu kod telefonunuza kaydedildi. Durumu “Taleplerim” ekranından görebilirsiniz.")}</Text>
      </Card>
      <Banner kind="ok">
        {review
          ? tr("Talebiniz koordinasyon merkezine ulaştı; bir görevli ilgili ekibe yönlendirecek.")
          : tr("Talebiniz {birim} birimine yönlendirildi.", { birim: t.birim })}
      </Banner>
      {!t.yeni ? (
        <Banner kind="info">
          {tr("Bu talep daha önce de bildirilmiş ({n}. bildirim). Ekipler haberdar.", { n: t.bildirim })}
        </Banner>
      ) : null}

      <Card title={tr("Bu sırada")}>
        {tips.map((tip) => <Text key={tip} style={x.li}>•  {tip}</Text>)}
      </Card>
      <Button title={tr("Durum ağırlaşırsa 112'yi arayın")} icon="call" variant="danger"
              onPress={() => Linking.openURL("tel:112")} />
      <Button title={tr("Taleplerim")} variant="secondary"
              onPress={() => { reset(); router.replace("/taleplerim"); }} />
      <Button title={tr("Yeni talep oluştur")} variant="secondary" onPress={() => { reset(); router.replace("/"); }} />
    </ScrollView>
  );
}

const x = StyleSheet.create({
  done: { alignItems: "center", gap: 12, paddingVertical: 8 },
  check: { width: 72, height: 72, borderRadius: 36, backgroundColor: "#16A34A", alignItems: "center", justifyContent: "center" },
  code: { fontSize: 40, fontWeight: "800", color: C.text, letterSpacing: 2 },
  li: { fontSize: F.body, color: C.text, lineHeight: 26 },
});
