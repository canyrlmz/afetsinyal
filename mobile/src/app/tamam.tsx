// 3. adım: talep alındı, takip kodu ve bekleme önerileri.
import { Redirect, router } from "expo-router";
import { Linking, ScrollView, StyleSheet, Text } from "react-native";

import { Banner, Button, Card } from "@/components/ui";
import { useDraft } from "@/lib/draft";
import { C, F } from "@/lib/theme";
import { st } from "@/components/styles";

export default function Tamam() {
  const { draft, reset } = useDraft();
  const t = draft.sonuc;
  if (!t) return <Redirect href="/" />;
  const review = t.birim === "Koordinasyon merkezi";

  return (
    <ScrollView contentContainerStyle={st.page}>
      <Text style={st.h1} accessibilityRole="header">✓ Talebiniz alındı</Text>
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
        <Text style={x.li}>•  Güvenli bir yerde kalın, mümkünse açık alanda bekleyin.</Text>
        <Text style={x.li}>•  Telefonunuzun şarjını idareli kullanın.</Text>
        <Text style={x.li}>•  Enkaz altındaysanız sesinizi korumak için duvara veya borulara vurun.</Text>
      </Card>
      <Button title="Durum ağırlaşırsa 112'yi arayın" icon="☎" variant="danger"
              onPress={() => Linking.openURL("tel:112")} />
      <Button title="Taleplerim" variant="secondary" onPress={() => { reset(); router.replace("/taleplerim"); }} />
      <Button title="Yeni talep oluştur" variant="secondary" onPress={() => { reset(); router.replace("/"); }} />
    </ScrollView>
  );
}

const x = StyleSheet.create({
  code: { fontSize: 40, fontWeight: "800", color: C.text, letterSpacing: 2 },
  li: { fontSize: F.body, color: C.text, lineHeight: 26 },
});
