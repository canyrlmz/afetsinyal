// Bu telefondan gönderilen talepler ve güncel durumları; kodla sorgu; sunucu adresi ayarı.
import { useFocusEffect } from "expo-router";
import { useCallback, useState } from "react";
import { RefreshControl, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";

import { Banner, Button, Card, Chip } from "@/components/ui";
import { api, ApiError, defaultApiUrl, getApiUrl, setApiUrl, type TalepDurumu } from "@/lib/api";
import { loadSaved, type SavedRequest } from "@/lib/saved";
import { C, F } from "@/lib/theme";
import { st } from "@/components/styles";

const STATUS_COLOR: Record<string, string> = {
  Yeni: "#64748B", "Yönlendirildi": "#2563EB", "Ekip yolda": "#EA580C", "Çözüldü": "#16A34A",
};

export default function Taleplerim() {
  const [saved, setSaved] = useState<SavedRequest[]>([]);
  const [status, setStatus] = useState<Record<string, TalepDurumu | string>>({});
  const [loading, setLoading] = useState(false);
  const [kod, setKod] = useState("");
  const [lookup, setLookup] = useState<TalepDurumu | string | null>(null);
  const [url, setUrl] = useState("");
  const [showServer, setShowServer] = useState(false);

  const refresh = useCallback(async () => {
    setLoading(true);
    const list = await loadSaved();
    setSaved(list);
    const out: Record<string, TalepDurumu | string> = {};
    for (const s of list) {
      try {
        out[s.kod] = await api.status(s.kod);
      } catch (e) {
        out[s.kod] = e instanceof ApiError ? e.message : "Durum alınamadı.";
      }
    }
    setStatus(out);
    setUrl(await getApiUrl());
    setLoading(false);
  }, []);

  useFocusEffect(useCallback(() => { refresh(); }, [refresh]));

  const ask = async () => {
    try {
      setLookup(await api.status(kod));
    } catch (e) {
      setLookup(e instanceof ApiError ? e.message : "Durum alınamadı.");
    }
  };

  return (
    <ScrollView contentContainerStyle={st.page} refreshControl={<RefreshControl refreshing={loading} onRefresh={refresh} />}>
      {saved.length === 0 && !loading ? (
        <Text style={x.body}>Bu telefondan henüz talep gönderilmedi.</Text>
      ) : null}
      {saved.map((s) => {
        const d = status[s.kod];
        return (
          <Card key={s.kod}>
            <View style={x.row}>
              <Text style={x.code}>{s.kod}</Text>
              {d && typeof d !== "string" ? <Chip label={d.durum} color={STATUS_COLOR[d.durum] ?? C.muted} /> : null}
            </View>
            <Text style={x.body}>{typeof d === "object" ? d.adres || s.ozet : s.ozet}</Text>
            {typeof d === "object" ? <Text style={st.hint}>Birim: {d.birim}</Text> : null}
            {typeof d === "string" ? <Text style={[st.hint, { color: C.warn }]}>{d}</Text> : null}
            <Text style={st.hint}>{new Date(s.zaman).toLocaleString("tr-TR")}</Text>
          </Card>
        );
      })}

      <Card title="Kodla sorgula">
        <TextInput style={x.field} value={kod} onChangeText={setKod} autoCapitalize="characters"
                   placeholder="TR-K7M2QX" placeholderTextColor="#94A3B8" />
        <Button title="Sorgula" variant="secondary" onPress={ask} disabled={kod.trim().length < 4} />
        {lookup && typeof lookup === "object" ? (
          <Banner kind="info">{`Durum: ${lookup.durum}\nBirim: ${lookup.birim}\nKonum: ${lookup.adres || "belirtilmedi"}`}</Banner>
        ) : lookup ? <Banner kind="warn">{lookup}</Banner> : null}
      </Card>

      <Text style={x.link} onPress={() => setShowServer(!showServer)}>Sunucu ayarı</Text>
      {showServer ? (
        <Card title="Sunucu adresi">
          <TextInput style={x.field} value={url} onChangeText={setUrl} autoCapitalize="none" autoCorrect={false} />
          <Text style={st.hint}>Varsayılan: {defaultApiUrl()}</Text>
          <Button title="Kaydet" variant="secondary" onPress={async () => { await setApiUrl(url); refresh(); }} />
          <Button title="Varsayılana dön" variant="secondary" onPress={async () => { await setApiUrl(null); refresh(); }} />
        </Card>
      ) : null}
    </ScrollView>
  );
}

const x = StyleSheet.create({
  row: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 8 },
  code: { fontSize: F.h2, fontWeight: "800", color: C.text, letterSpacing: 1 },
  body: { fontSize: F.body, color: C.text, lineHeight: 25 },
  link: { fontSize: F.small, color: C.muted, textAlign: "center", textDecorationLine: "underline" },
  field: {
    backgroundColor: C.bg, borderWidth: 1.5, borderColor: C.border, borderRadius: 12, padding: 14,
    fontSize: F.body, color: C.text,
  },
});
