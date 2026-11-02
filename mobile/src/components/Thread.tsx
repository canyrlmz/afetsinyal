// Koordinasyon merkeziyle yazışma: gelen/giden mesaj balonları ve yanıt kutusu (Taleplerim kartında).
import Ionicons from "@expo/vector-icons/Ionicons";
import { useState } from "react";
import { StyleSheet, Text, TextInput, View } from "react-native";

import { Button } from "@/components/ui";
import { api, ApiError, type TalepDurumu, type YazismaMesaji } from "@/lib/api";
import { useT } from "@/lib/i18n";
import { C, F } from "@/lib/theme";

function when(iso: string) {
  return new Date(iso).toLocaleString("tr-TR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
}

export function Thread({ kod, mesajlar, onUpdate }: {
  kod: string;
  mesajlar: YazismaMesaji[];
  onUpdate: (d: TalepDurumu) => void;
}) {
  const { t } = useT();
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const send = async () => {
    setBusy(true);
    setErr("");
    try {
      onUpdate(await api.reply(kod, text.trim()));
      setText("");
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : t("Mesaj gönderilemedi."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <View style={x.box}>
      <View style={x.head}>
        <Ionicons name="chatbubbles-outline" size={20} color={C.info} />
        <Text style={x.title}>{t("Koordinasyon merkezi")}</Text>
      </View>
      {mesajlar.length === 0 ? (
        <Text style={x.hint}>{t("Ekipler size buradan soru sorabilir. Ek bilgi vermek isterseniz yazabilirsiniz.")}</Text>
      ) : null}
      {mesajlar.map((m, i) => {
        const merkez = m.yon === "merkez";
        return (
          <View key={`${m.zaman}-${i}`} style={[x.bubble, merkez ? x.them : x.me]}>
            <Text style={[x.msg, !merkez && { color: "#fff" }]}>{m.metin}</Text>
            <Text style={[x.meta, !merkez && { color: "#E2E8F0" }]}>
              {merkez ? t("Koordinasyon merkezi") : t("Siz")} · {when(m.zaman)}
            </Text>
          </View>
        );
      })}
      <TextInput style={x.field} value={text} onChangeText={setText} multiline maxLength={1000}
                 placeholder={t("Yanıtınızı yazın (ör. bina no 9, 3. kat)")} placeholderTextColor="#94A3B8"
                 accessibilityLabel={t("Koordinasyon merkezine yanıt")} />
      {err ? <Text style={[x.hint, { color: C.warn }]}>{err}</Text> : null}
      <Button title={t("Gönder")} icon="send" variant="secondary" onPress={send} loading={busy}
              disabled={text.trim().length === 0} />
    </View>
  );
}

const x = StyleSheet.create({
  box: { gap: 8, borderTopWidth: 1, borderTopColor: C.border, paddingTop: 12, marginTop: 4 },
  head: { flexDirection: "row", alignItems: "center", gap: 6 },
  title: { fontSize: F.small, fontWeight: "700", color: C.info },
  hint: { fontSize: F.small, color: C.muted, lineHeight: 21 },
  bubble: { maxWidth: "88%", borderRadius: 14, paddingVertical: 8, paddingHorizontal: 12, gap: 2 },
  them: { alignSelf: "flex-start", backgroundColor: C.infoBg, borderTopLeftRadius: 4 },
  me: { alignSelf: "flex-end", backgroundColor: C.info, borderTopRightRadius: 4 },
  msg: { fontSize: F.body, color: C.text, lineHeight: 24 },
  meta: { fontSize: 12, color: C.muted },
  field: {
    backgroundColor: C.bg, borderWidth: 1.5, borderColor: C.border, borderRadius: 12, padding: 12,
    fontSize: F.body, color: C.text, minHeight: 48,
  },
});
