// Bu telefondan gönderilen talepler ve güncel durumları; bekleyenler; kodla sorgu.
import { useFocusEffect } from "expo-router";
import { useCallback, useState } from "react";
import { RefreshControl, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";

import { Banner, Button, Card, Chip } from "@/components/ui";
import { api, ApiError, type TalepDurumu } from "@/lib/api";
import { useQueue } from "@/lib/queue";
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
  const queue = useQueue();
  const { flush } = queue;

  const refresh = useCallback(async () => {
    setLoading(true);
    await flush();                               // bekleyen varsa önce göndermeyi dene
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
    setLoading(false);
  }, [flush]);

  useFocusEffect(useCallback(() => { refresh(); }, [refresh]));

  const ask = async () => {
    try {
      setLookup(await api.status(kod));
    } catch (e) {
      setLookup(e instanceof ApiError ? e.message : "Durum alınamadı.");
    }
  };

  return (
    <ScrollView contentInsetAdjustmentBehavior="automatic" contentContainerStyle={st.page} refreshControl={<RefreshControl refreshing={loading} onRefresh={refresh} />}>
      {queue.items.map((p) => (
        <Card key={p.id}>
          <View style={x.row}>
            <Text style={[x.code, { fontSize: F.body }]}>Henüz gönderilmedi</Text>
            <Chip label="Bekliyor" color={C.info} />
          </View>
          <Text style={x.body}>{p.ozet}</Text>
          <Text style={st.hint}>
            {p.hata ?? "İnternet gelince otomatik gönderilecek."}
            {p.istek.konum ? "  ·  GPS konumu eklendi" : ""}
          </Text>
          <Text style={st.hint}>{new Date(p.zaman).toLocaleString("tr-TR")}</Text>
        </Card>
      ))}
      {saved.length === 0 && queue.items.length === 0 && !loading ? (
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

    </ScrollView>
  );
}

const x = StyleSheet.create({
  row: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 8 },
  code: { fontSize: F.h2, fontWeight: "800", color: C.text, letterSpacing: 1 },
  body: { fontSize: F.body, color: C.text, lineHeight: 25 },
  field: {
    backgroundColor: C.bg, borderWidth: 1.5, borderColor: C.border, borderRadius: 12, padding: 14,
    fontSize: F.body, color: C.text,
  },
});
