// Bu telefondan gönderilen talepler, güncel durumları ve koordinasyon merkeziyle yazışma; bekleyenler; kodla sorgu.
import { useFocusEffect } from "expo-router";
import { useCallback, useState } from "react";
import { Pressable, RefreshControl, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";

import { Thread } from "@/components/Thread";
import { Banner, Button, Card, Chip } from "@/components/ui";
import { api, ApiError, type TalepDurumu } from "@/lib/api";
import { useT } from "@/lib/i18n";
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
  const { t } = useT();

  const refresh = useCallback(async () => {
    setLoading(true);
    await flush();                               // bekleyen varsa önce göndermeyi dene
    const list = await loadSaved();
    setSaved(list);
    const out: Record<string, TalepDurumu | string> = {};
    if (list.length) {
      try {
        const found = await api.statuses(list.map((s) => s.kod));        // tek istek (sunucu istek sınırı)
        for (const s of list) out[s.kod] = found[s.kod] ?? t("Bu kodla bir talep bulunamadı.");
      } catch (e) {
        const msg = e instanceof ApiError ? e.message : t("Durum alınamadı.");
        for (const s of list) out[s.kod] = msg;
      }
    }
    setStatus(out);
    setLoading(false);
  }, [flush, t]);

  // Ekran açıkken 5 sn'de bir sessizce yenile: koordinasyon merkezinin yeni mesajı ve durum değişikliği
  // kullanıcı ekranı çekip yenilemeden görünsün. Hata (internet yok vb.) eski bilgiyi silmez.
  const poll = useCallback(async () => {
    const list = await loadSaved();
    let out: Record<string, TalepDurumu> = {};
    if (list.length) {
      try {
        out = await api.statuses(list.map((s) => s.kod));
      } catch {
        // sessiz: bir sonraki denemede yeniden alınır
      }
    }
    setSaved(list);
    setStatus((prev) => ({ ...prev, ...out }));
  }, []);

  useFocusEffect(useCallback(() => {
    refresh();
    const timer = setInterval(poll, 5000);
    return () => clearInterval(timer);
  }, [refresh, poll]));

  const ask = async () => {
    try {
      setLookup(await api.status(kod));
    } catch (e) {
      setLookup(e instanceof ApiError ? e.message : t("Durum alınamadı."));
    }
  };

  return (
    <ScrollView contentInsetAdjustmentBehavior="automatic" contentContainerStyle={st.page} refreshControl={<RefreshControl refreshing={loading} onRefresh={refresh} />}>
      {queue.items.map((p) => (
        <Card key={p.id}>
          <View style={x.row}>
            <Text style={[x.code, { fontSize: F.body }]}>{t("Henüz gönderilmedi")}</Text>
            <Chip label={t("Bekliyor")} color={C.info} />
          </View>
          <Text style={x.body}>{p.ozet}</Text>
          <Text style={st.hint}>
            {p.hata ?? t("İnternet gelince otomatik gönderilecek.")}
            {p.istek.konum ? `  ·  ${t("GPS konumu eklendi")}` : ""}
          </Text>
          <Text style={st.hint}>{new Date(p.zaman).toLocaleString("tr-TR")}</Text>
        </Card>
      ))}
      {saved.length === 0 && queue.items.length === 0 && !loading ? (
        <Text style={x.body}>{t("Bu telefondan henüz talep gönderilmedi.")}</Text>
      ) : null}
      {saved.map((s) => {
        const d = status[s.kod];
        return (
          <Card key={s.kod}>
            <View style={x.row}>
              <Text style={x.code}>{s.kod}</Text>
              {d && typeof d !== "string" ? <Chip label={d.durum} color={STATUS_COLOR[d.durum] ?? C.muted} /> : null}
            </View>
            {d && typeof d !== "string" && d.mesajlar?.at(-1)?.yon === "merkez" ? (
              <View style={x.row}><Chip label={t("Koordinasyon merkezinden yeni mesaj")} color={C.info} /></View>
            ) : null}
            <Text style={x.body}>{typeof d === "object" ? d.adres || s.ozet : s.ozet}</Text>
            {typeof d === "object" ? <Text style={st.hint}>{t("Birim:")} {d.birim}</Text> : null}
            {typeof d === "object" && d.olay_bildirim > 1 ? (
              <Text style={st.hint}>
                {t("Bu olayı siz dahil {n} kişi bildirdi; ekipler tek olay olarak takip ediyor.", { n: d.olay_bildirim })}
              </Text>
            ) : null}
            {typeof d === "string" ? <Text style={[st.hint, { color: C.warn }]}>{d}</Text> : null}
            <Text style={st.hint}>{new Date(s.zaman).toLocaleString("tr-TR")}</Text>
            {typeof d === "object" && d.telefon_var ? (
              <View style={x.row}>
                <Text style={[st.hint, { flex: 1 }]}>{t("Numaranız ekiplerle paylaşıldı (sizi arayabilirler).")}</Text>
                <Pressable accessibilityRole="button" hitSlop={8} onPress={async () => {
                  try {
                    const nd = await api.removePhone(s.kod);
                    setStatus((prev) => ({ ...prev, [s.kod]: nd }));
                  } catch {
                    // bağlantı yoksa bir sonraki yenilemede yeniden denenebilir
                  }
                }}>
                  <Text style={x.link}>{t("Numaramı kaldır")}</Text>
                </Pressable>
              </View>
            ) : null}
            {typeof d === "object" ? (
              <Thread kod={s.kod} mesajlar={d.mesajlar ?? []}
                      onUpdate={(nd) => setStatus((prev) => ({ ...prev, [s.kod]: nd }))} />
            ) : null}
          </Card>
        );
      })}

      <Card title={t("Kodla sorgula")}>
        <TextInput style={x.field} value={kod} onChangeText={setKod} autoCapitalize="characters"
                   placeholder="TR-K7M2QX" placeholderTextColor="#94A3B8" />
        <Button title={t("Sorgula")} variant="secondary" onPress={ask} disabled={kod.trim().length < 4} />
        {lookup && typeof lookup === "object" ? (
          <Banner kind="info">
            {`${t("Durum:")} ${lookup.durum}\n${t("Birim:")} ${lookup.birim}\n${t("Konum:")} `
              + (lookup.adres || t("belirtilmedi"))}
          </Banner>
        ) : lookup ? <Banner kind="warn">{lookup}</Banner> : null}
      </Card>

    </ScrollView>
  );
}

const x = StyleSheet.create({
  row: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 8 },
  code: { fontSize: F.h2, fontWeight: "800", color: C.text, letterSpacing: 1 },
  body: { fontSize: F.body, color: C.text, lineHeight: 25 },
  link: { fontSize: F.small, color: C.primary, fontWeight: "700", textDecorationLine: "underline" },
  field: {
    backgroundColor: C.bg, borderWidth: 1.5, borderColor: C.border, borderRadius: 12, padding: 14,
    fontSize: F.body, color: C.text,
  },
});
