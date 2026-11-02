// 2. adım: konum (GPS / harita / il seçimi), ihtiyaç ve birim kontrolü → gönder.
import * as Location from "expo-location";
import { Redirect, router } from "expo-router";
import { useState } from "react";
import { FlatList, Modal, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";

import MapPicker from "@/components/MapPicker";
import { TURKEY } from "@/components/mapHtml";
import { Banner, Button, Card, Chip } from "@/components/ui";
import { api, ApiError, type AdresSecimi, type Konum } from "@/lib/api";
import { useDraft } from "@/lib/draft";
import { ILLER } from "@/lib/iller";
import { addSaved } from "@/lib/saved";
import { C, F, PRIORITY_COLOR } from "@/lib/theme";
import { st } from "@/components/styles";

const ZOOM: Record<string, number> = { sokak: 17, mahalle: 15, gps: 16, harita: 16, "ilçe": 12, il: 9 };

export default function Kontrol() {
  const { draft, update } = useDraft();
  const [busy, setBusy] = useState<"" | "gps" | "pin" | "send">("");
  const [err, setErr] = useState("");
  const [ilModal, setIlModal] = useState(false);
  const [il, setIl] = useState("");
  const [ilce, setIlce] = useState("");
  const [detay, setDetay] = useState("");

  const a = draft.analiz;
  if (!a) return <Redirect href="/" />;

  const reanalyze = async (konum: Konum | null, adres: AdresSecimi | null, kind: "gps" | "pin") => {
    setBusy(kind);
    setErr("");
    try {
      const analiz = await api.analyze({ mesaj: draft.mesaj, konum: konum ?? undefined, adres: adres ?? undefined });
      update({ analiz, konum, adres });
    } catch (e) {
      setErr(e instanceof ApiError && e.status === 422
        ? "Bu konum Türkiye sınırları dışında görünüyor. Lütfen haritada yerinizi işaretleyin."
        : e instanceof ApiError ? e.message : "Konum güncellenemedi.");
    } finally {
      setBusy("");
    }
  };

  const useGps = async () => {
    setErr("");
    const perm = await Location.requestForegroundPermissionsAsync();
    if (perm.status !== "granted") {
      setErr("Konum izni verilmedi. Haritada yerinize dokunarak işaretleyebilirsiniz.");
      return;
    }
    setBusy("gps");
    try {
      const pos = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.High });
      await reanalyze({ lat: pos.coords.latitude, lon: pos.coords.longitude, kaynak: "gps" }, null, "gps");
    } catch {
      setBusy("");
      setErr("Konum alınamadı. Haritada yerinize dokunarak işaretleyebilirsiniz.");
    }
  };

  const send = async () => {
    setBusy("send");
    setErr("");
    try {
      const sonuc = await api.create({
        mesaj: draft.mesaj, konum: draft.konum ?? undefined, adres: draft.adres ?? undefined,
      });
      await addSaved({ kod: sonuc.kod, zaman: Date.now(), ozet: a.adres || draft.mesaj.slice(0, 60) });
      update({ sonuc });
      router.replace("/tamam");
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Talep gönderilemedi.");
    } finally {
      setBusy("");
    }
  };

  const hasPlace = !!a.adres || a.lat !== null;
  const center = a.lat !== null && a.lon !== null
    ? { lat: a.lat, lon: a.lon, zoom: ZOOM[a.konum_duzeyi] ?? 12 }
    : TURKEY;
  const review = a.birim === "Koordinasyon merkezi";

  return (
    <ScrollView contentContainerStyle={st.page} keyboardShouldPersistTaps="handled">
      <Card title="Konumunuz">
        {a.adres ? <Text style={x.place}>{a.adres}</Text> : null}
        {a.konum_duzeyi === "gps" || a.konum_duzeyi === "harita" ? (
          <Banner kind="ok">Yeriniz işaretlendi. Gerekirse iğneyi sürükleyerek düzeltebilirsiniz.</Banner>
        ) : a.konum_kesin ? (
          <Text style={st.hint}>Mesajınızdaki adrese göre bulundu. Yanlışsa haritada doğru yere dokunun.</Text>
        ) : a.lat !== null ? (
          <Banner kind="warn">
            Tam adresiniz bulunamadı, {a.konum_duzeyi} merkezi gösteriliyor. Ekiplerin sizi bulabilmesi için
            konumunuzu paylaşın veya haritada yerinize dokunun.
          </Banner>
        ) : (
          <Banner kind="warn">Mesajınızda konum bulunamadı. Konumunuzu paylaşın veya haritada yerinize dokunun.</Banner>
        )}

        <Button title="Konumumu kullan (GPS)" icon="📍" onPress={useGps} loading={busy === "gps"}
                variant={a.konum_kesin ? "secondary" : "primary"} />
        <MapPicker
          lat={center.lat} lon={center.lon} zoom={center.zoom} showPin={a.lat !== null} height={280}
          onPick={(lat, lon) => reanalyze({ lat, lon, kaynak: "harita" }, null, "pin")}
        />
        {busy === "pin" ? <Text style={st.hint}>İşaretlediğiniz yerin adresi bulunuyor…</Text> : null}
        <Pressable onPress={() => setIlModal(true)} accessibilityRole="button" hitSlop={8}>
          <Text style={x.link}>Haritayı kullanamıyorum: il / ilçe seç</Text>
        </Pressable>
      </Card>

      <Card title="İhtiyacınız">
        <View style={x.row}>
          {a.ihtiyaclar.map((n) => <Chip key={n} label={n} />)}
          {!review ? <Chip label={a.oncelik} color={PRIORITY_COLOR[a.oncelik]} /> : null}
        </View>
        <Text style={x.body}>
          {review
            ? "Mesajınızı bir görevli okuyup ilgili ekibe yönlendirecek."
            : <>Yönlendirilecek birim: <Text style={{ fontWeight: "800" }}>{a.birim}</Text>
                {a.diger_birimler.length ? ` (ayrıca ${a.diger_birimler.join(", ")})` : ""}</>}
        </Text>
      </Card>

      <Card title="Mesajınız">
        <Text style={x.quote}>{draft.mesaj}</Text>
      </Card>

      {err ? <Banner kind="warn">{err}</Banner> : null}
      <Button title="Yardım talebini gönder" icon="➤" onPress={send} loading={busy === "send"}
              disabled={!hasPlace || (busy !== "" && busy !== "send")} />
      {!hasPlace ? <Text style={[st.hint, { textAlign: "center" }]}>
        Göndermek için konumunuzu paylaşın, haritada işaretleyin veya il seçin.</Text> : null}
      <Button title="Mesajı değiştir" variant="secondary" onPress={() => router.back()} />

      <Modal visible={ilModal} animationType="slide" onRequestClose={() => setIlModal(false)}>
        <View style={x.modal}>
          <Text style={st.h1}>Neredesiniz?</Text>
          {!il ? (
            <FlatList
              data={ILLER}
              keyExtractor={(i) => i}
              renderItem={({ item }) => (
                <Pressable style={x.ilRow} onPress={() => setIl(item)} accessibilityRole="button">
                  <Text style={x.body}>{item}</Text>
                </Pressable>
              )}
            />
          ) : (
            <View style={{ gap: 12 }}>
              <Text style={x.place}>{il}</Text>
              <TextInput style={x.field} placeholder="İlçe (ör. Defne)" value={ilce} onChangeText={setIlce}
                         placeholderTextColor="#94A3B8" />
              <TextInput style={x.field} placeholder="Mahalle, sokak, bina (isteğe bağlı)" value={detay}
                         onChangeText={setDetay} placeholderTextColor="#94A3B8" />
              <Button title="Konumu kaydet" onPress={async () => {
                setIlModal(false);
                await reanalyze(null, { il, ilce: ilce.trim(), detay: detay.trim() }, "pin");
              }} />
              <Button title="Başka il seç" variant="secondary" onPress={() => setIl("")} />
            </View>
          )}
          <Button title="Kapat" variant="secondary" onPress={() => setIlModal(false)} />
        </View>
      </Modal>
    </ScrollView>
  );
}

const x = StyleSheet.create({
  place: { fontSize: F.h2, fontWeight: "800", color: C.text },
  body: { fontSize: F.body, color: C.text, lineHeight: 25 },
  quote: { fontSize: F.body, color: C.muted, lineHeight: 25, fontStyle: "italic" },
  link: { fontSize: F.body, color: C.primary, fontWeight: "700", paddingVertical: 4 },
  row: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  modal: { flex: 1, padding: 20, paddingTop: 48, gap: 12, backgroundColor: C.bg },
  ilRow: { paddingVertical: 14, borderBottomWidth: 1, borderBottomColor: C.border },
  field: {
    backgroundColor: C.bg, borderWidth: 1.5, borderColor: C.border, borderRadius: 12, padding: 14,
    fontSize: F.body, color: C.text,
  },
});
