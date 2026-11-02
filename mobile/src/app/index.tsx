// 1. adım: ne olduğunu ve nerede olduğunu yaz.
import { router } from "expo-router";
import { useState } from "react";
import { KeyboardAvoidingView, Linking, Platform, ScrollView, Text, TextInput } from "react-native";

import { st } from "@/components/styles";
import { Banner, Button } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useDraft } from "@/lib/draft";

export default function Yaz() {
  const { draft, update } = useDraft();
  const [mesaj, setMesaj] = useState(draft.mesaj);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const devam = async () => {
    const m = mesaj.trim();
    if (m.length < 10) {
      setErr("Lütfen ne olduğunu biraz daha ayrıntılı yazın.");
      return;
    }
    setErr("");
    setBusy(true);
    try {
      const analiz = await api.analyze({ mesaj: m });
      update({ mesaj: m, analiz, konum: null, adres: null, sonuc: null });
      router.push("/kontrol");
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Beklenmeyen bir hata oluştu.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <ScrollView contentContainerStyle={st.page} keyboardShouldPersistTaps="handled">
        <Text style={st.h1} accessibilityRole="header">Yardım isteyin</Text>
        <Text style={st.lead}>
          Ne olduğunu ve <Text style={{ fontWeight: "800" }}>nerede</Text> olduğunuzu yazın. Mesajınız ilgili ekibe
          iletilir.
        </Text>

        <Button title="Hayati tehlike varsa 112'yi arayın" icon="☎" variant="danger"
                onPress={() => Linking.openURL("tel:112")} />

        <Text style={st.label} nativeID="mesajLabel">Mesajınız</Text>
        <TextInput
          accessibilityLabelledBy="mesajLabel"
          accessibilityLabel="Mesajınız"
          style={st.input}
          value={mesaj}
          onChangeText={setMesaj}
          multiline
          maxLength={600}
          textAlignVertical="top"
          placeholder="Örnek: Antakya Cumhuriyet Mahallesi 5. Sokak'ta enkaz altında 2 kişi var, ses geliyor."
          placeholderTextColor="#94A3B8"
        />
        <Text style={st.hint}>
          İl, ilçe, mahalle ve sokak adını yazarsanız ekipler sizi daha hızlı bulur. Sonraki adımda konumunuzu
          GPS ile veya haritada işaretleyerek ekleyebilirsiniz.
        </Text>

        {err ? <Banner kind="warn">{err}</Banner> : null}
        <Button title="Devam" icon="→" onPress={devam} loading={busy} />

        <Text style={st.foot}>Araştırma demosudur: talepler gerçek bir kuruma iletilmez.</Text>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}
