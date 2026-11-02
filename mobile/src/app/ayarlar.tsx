// Ayarlar: acil durum SMS numarası, gizlilik bilgisi; sunucu adresi yalnızca "Geliştirici ayarları" altında.
import Ionicons from "@expo/vector-icons/Ionicons";
import { useEffect, useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";

import { st } from "@/components/styles";
import { Banner, Button, Card } from "@/components/ui";
import { defaultApiUrl, getApiUrl, setApiUrl } from "@/lib/api";
import { getSmsLine, setSmsLine } from "@/lib/sms";
import { C, F } from "@/lib/theme";

const PRIVACY = [
  "Konumunuz yalnızca siz talep gönderdiğinizde paylaşılır.",
  "Mesajınız yalnızca yardım ekiplerinin görebileceği şekilde iletilir.",
  "SMS ile gelen taleplerde telefon numaranız saklanmaz.",
];

export default function Ayarlar() {
  const [sms, setSms] = useState("");
  const [url, setUrl] = useState("");
  const [saved, setSaved] = useState("");
  const [dev, setDev] = useState(false);

  useEffect(() => {
    getSmsLine().then(setSms);
    getApiUrl().then(setUrl);
  }, []);

  const done = (what: string) => {
    setSaved(what);
    setTimeout(() => setSaved(""), 2500);
  };

  return (
    <ScrollView contentInsetAdjustmentBehavior="automatic" contentContainerStyle={st.page}
                keyboardShouldPersistTaps="handled">
      <Card title="Acil durum SMS numarası">
        <Text style={x.body}>İnternet yokken talebiniz SMS ile bu numaraya gönderilir.</Text>
        <TextInput style={x.field} value={sms} onChangeText={setSms} keyboardType="phone-pad"
                   placeholder="Numara girin (ör. 0 555 000 00 00)" placeholderTextColor="#94A3B8"
                   accessibilityLabel="Acil durum SMS numarası" />
        <Text style={st.hint}>Boş bırakırsanız SMS’i kime göndereceğinizi siz seçersiniz (ör. bir yakınınız).</Text>
        <Button title="Kaydet" icon="save-outline" variant="secondary"
                onPress={async () => { await setSmsLine(sms); setSms(await getSmsLine()); done("Numara kaydedildi."); }} />
      </Card>

      {saved ? <Banner kind="ok">{saved}</Banner> : null}

      <Card title="Gizlilik">
        {PRIVACY.map((p) => (
          <View key={p} style={x.row}>
            <Ionicons name="shield-checkmark-outline" size={20} color={C.ok} />
            <Text style={[x.body, { flex: 1 }]}>{p}</Text>
          </View>
        ))}
      </Card>

      <Pressable onPress={() => setDev(!dev)} accessibilityRole="button" style={x.devToggle}>
        <Ionicons name={dev ? "chevron-up" : "chevron-down"} size={18} color={C.muted} />
        <Text style={x.devText}>Geliştirici ayarları</Text>
      </Pressable>
      {dev ? (
        <Card title="Sunucu adresi">
          <Text style={st.hint}>Uygulamanın talepleri gönderdiği sunucu. Normalde değiştirmeniz gerekmez.</Text>
          <TextInput style={x.field} value={url} onChangeText={setUrl} autoCapitalize="none" autoCorrect={false}
                     accessibilityLabel="Sunucu adresi" />
          <Text style={st.hint}>Varsayılan: {defaultApiUrl()}</Text>
          <Button title="Kaydet" icon="save-outline" variant="secondary"
                  onPress={async () => { await setApiUrl(url); done("Sunucu adresi kaydedildi."); }} />
          <Button title="Varsayılana dön" variant="secondary"
                  onPress={async () => { await setApiUrl(null); setUrl(await getApiUrl()); done("Varsayılana dönüldü."); }} />
        </Card>
      ) : null}
    </ScrollView>
  );
}

const x = StyleSheet.create({
  body: { fontSize: F.body, color: C.text, lineHeight: 25 },
  row: { flexDirection: "row", gap: 10, alignItems: "flex-start" },
  field: {
    backgroundColor: C.bg, borderWidth: 1.5, borderColor: C.border, borderRadius: 12, padding: 14,
    fontSize: F.body, color: C.text,
  },
  devToggle: { flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 6, paddingVertical: 8 },
  devText: { fontSize: F.small, color: C.muted, fontWeight: "600" },
});
