// Ayarlar: acil durum SMS numarası, geri aranma numarası, gizlilik bilgisi; sunucu adresi yalnızca "Geliştirici ayarları" altında.
import Ionicons from "@expo/vector-icons/Ionicons";
import { useEffect, useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";

import CallBackCard from "@/components/CallBackCard";
import { st } from "@/components/styles";
import { Banner, Button, Card } from "@/components/ui";
import { defaultApiUrl, getApiUrl, setApiUrl } from "@/lib/api";
import { LANGS, useT } from "@/lib/i18n";
import { getSmsLine, setSmsLine } from "@/lib/sms";
import { C, F } from "@/lib/theme";

const PRIVACY = [
  "Konumunuz yalnızca siz talep gönderdiğinizde paylaşılır.",
  "Mesajınız yalnızca yardım ekiplerinin görebileceği şekilde iletilir.",
  "SMS ile gelen taleplerde telefon numaranız saklanmaz.",
  "Telefon numaranız yalnızca “Ekipler beni arayabilir” açıksa paylaşılır; yalnızca görevliler görür.",
];

export default function Ayarlar() {
  const { t, lang, setLang } = useT();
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
      <Card title={t("Dil")}>
        <View style={x.langs}>
          {LANGS.map((l) => (
            <Pressable key={l.code} onPress={() => setLang(l.code)} accessibilityRole="button"
                       accessibilityState={{ selected: l.code === lang }}
                       style={[x.langBtn, l.code === lang && x.langOn]}>
              <Text style={[x.langText, l.code === lang && { color: "#fff" }]}>{l.label}</Text>
            </Pressable>
          ))}
        </View>
        <Text style={st.hint}>{t("Ekipler size seçtiğiniz dilde otomatik bilgi gönderir.")}</Text>
      </Card>

      <Card title={t("Acil durum SMS numarası")}>
        <Text style={x.body}>{t("İnternet yokken talebiniz SMS ile bu numaraya gönderilir.")}</Text>
        <TextInput style={x.field} value={sms} onChangeText={setSms} keyboardType="phone-pad"
                   placeholder={t("Numara girin (ör. 0 555 000 00 00)")} placeholderTextColor="#94A3B8"
                   accessibilityLabel={t("Acil durum SMS numarası")} />
        <Text style={st.hint}>{t("Boş bırakırsanız SMS’i kime göndereceğinizi siz seçersiniz (ör. bir yakınınız).")}</Text>
        <Button title={t("Kaydet")} icon="save-outline" variant="secondary"
                onPress={async () => {
                  await setSmsLine(sms);
                  setSms(await getSmsLine());
                  done(t("Numara kaydedildi."));
                }} />
      </Card>

      {saved ? <Banner kind="ok">{saved}</Banner> : null}

      <CallBackCard />

      <Card title={t("Gizlilik")}>
        {PRIVACY.map((p) => (
          <View key={p} style={x.row}>
            <Ionicons name="shield-checkmark-outline" size={20} color={C.ok} />
            <Text style={[x.body, { flex: 1 }]}>{t(p)}</Text>
          </View>
        ))}
      </Card>

      <Pressable onPress={() => setDev(!dev)} accessibilityRole="button" style={x.devToggle}>
        <Ionicons name={dev ? "chevron-up" : "chevron-down"} size={18} color={C.muted} />
        <Text style={x.devText}>{t("Geliştirici ayarları")}</Text>
      </Pressable>
      {dev ? (
        <Card title={t("Sunucu adresi")}>
          <Text style={st.hint}>{t("Uygulamanın talepleri gönderdiği sunucu. Normalde değiştirmeniz gerekmez.")}</Text>
          <TextInput style={x.field} value={url} onChangeText={setUrl} autoCapitalize="none" autoCorrect={false}
                     accessibilityLabel={t("Sunucu adresi")} />
          <Text style={st.hint}>{t("Varsayılan:")} {defaultApiUrl()}</Text>
          <Button title={t("Kaydet")} icon="save-outline" variant="secondary"
                  onPress={async () => { await setApiUrl(url); done(t("Sunucu adresi kaydedildi.")); }} />
          <Button title={t("Varsayılana dön")} variant="secondary"
                  onPress={async () => {
                    await setApiUrl(null);
                    setUrl(await getApiUrl());
                    done(t("Varsayılana dönüldü."));
                  }} />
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
  langs: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  langBtn: { borderRadius: 999, borderWidth: 1.5, borderColor: C.border, paddingHorizontal: 16, paddingVertical: 10 },
  langOn: { backgroundColor: C.primary, borderColor: C.primary },
  langText: { fontSize: F.body, fontWeight: "700", color: C.text },
});
