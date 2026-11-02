// 2. adım: konum (GPS / harita / il seçimi), ihtiyaç ve birim kontrolü → gönder.
import * as Location from "expo-location";
import { Redirect, router } from "expo-router";
import { useEffect, useRef, useState } from "react";
import { FlatList, Modal, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";

import CallBackCard from "@/components/CallBackCard";
import MapPicker from "@/components/MapPicker";
import { TURKEY } from "@/components/mapHtml";
import { Banner, Button, Card, Chip } from "@/components/ui";
import { api, ApiError, type AdresSecimi, type Konum } from "@/lib/api";
import { useDraft } from "@/lib/draft";
import { useT } from "@/lib/i18n";
import { ILLER } from "@/lib/iller";
import { addSaved } from "@/lib/saved";
import OfflineOptions from "@/components/OfflineOptions";
import { quickGps } from "@/lib/gps";
import { phoneForRequest } from "@/lib/phone";
import { C, F, PRIORITY_COLOR } from "@/lib/theme";
import { st } from "@/components/styles";

const ZOOM: Record<string, number> = { sokak: 17, mahalle: 15, semt: 15, gps: 16, harita: 16, "ilçe": 12, il: 11 };

export default function Kontrol() {
  const { draft, update, reset } = useDraft();
  const { t } = useT();
  const [busy, setBusy] = useState<"" | "gps" | "pin" | "send">("");
  const [err, setErr] = useState("");
  const [offline, setOffline] = useState(false);
  const [ilModal, setIlModal] = useState(false);
  const [il, setIl] = useState("");
  const [ilce, setIlce] = useState("");
  const [detay, setDetay] = useState("");
  const autoTried = useRef(false);

  const reanalyze = async (konum: Konum | null, adres: AdresSecimi | null, kind: "gps" | "pin") => {
    setBusy(kind);
    setErr("");
    try {
      const analiz = await api.analyze({ mesaj: draft.mesaj, konum: konum ?? undefined, adres: adres ?? undefined });
      update({ analiz, konum, adres });
    } catch (e) {
      setErr(e instanceof ApiError && e.status === 422
        ? t("Bu konum Türkiye sınırları dışında görünüyor. Lütfen haritada yerinizi işaretleyin.")
        : e instanceof ApiError ? e.message : t("Konum güncellenemedi."));
    } finally {
      setBusy("");
    }
  };

  const takeGps = async () => {
    setErr("");
    const perm = await Location.requestForegroundPermissionsAsync();
    if (perm.status !== "granted") {
      setErr(t("Konum izni verilmedi. Haritada yerinize dokunarak işaretleyebilirsiniz."));
      return;
    }
    setBusy("gps");
    try {
      const pos = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.High });
      await reanalyze({ lat: pos.coords.latitude, lon: pos.coords.longitude, kaynak: "gps" }, null, "gps");
    } catch {
      setBusy("");
      setErr(t("Konum alınamadı. Haritada yerinize dokunarak işaretleyebilirsiniz."));
    }
  };

  // Metinden bulunan konum kesin değilse cihazın GPS'ini bir kez kendiliğinden al ve "cihaz konumu" olarak gönder:
  // sunucu mesajdaki yerle karşılaştırır. Yakınsa daha kesin olan GPS kullanılır; uzaksa mesajdaki yer kalır ve
  // aşağıda "Talep kimin için?" sorulur (kişi başkası için yazıyor olabilir).
  const autoGps = async () => {
    const device = await quickGps();
    if (!device) return;
    setBusy("gps");
    try {
      const analiz = await api.analyze({ mesaj: draft.mesaj, cihaz_konumu: device });
      update({ analiz, cihazKonumu: device });
    } catch {
      /* sessizce geç: kullanıcı yine elle seçebilir */
    } finally {
      setBusy("");
    }
  };

  useEffect(() => {
    const an = draft.analiz;
    if (autoTried.current || !an || an.konum_kesin || draft.konum) return;
    autoTried.current = true;
    autoGps();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- yalnızca ekran ilk açıldığında bir kez
  }, []);

  const a = draft.analiz;
  if (!a) return <Redirect href="/" />;

  const send = async () => {
    setBusy("send");
    setErr("");
    try {
      const sonuc = await api.create({
        mesaj: draft.mesaj, konum: draft.konum ?? undefined, adres: draft.adres ?? undefined,
        cihaz_konumu: draft.konum ? undefined : draft.cihazKonumu ?? undefined,
        telefon: await phoneForRequest(),
      });
      await addSaved({ kod: sonuc.kod, zaman: Date.now(), ozet: a.adres || draft.mesaj.slice(0, 60) });
      update({ sonuc });
      router.replace("/tamam");
    } catch (e) {
      if (e instanceof ApiError && e.status === 0) setOffline(true);      // bağlantı koptu: kuyruk / SMS
      else setErr(e instanceof ApiError ? e.message : t("Talep gönderilemedi."));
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
    <ScrollView contentInsetAdjustmentBehavior="automatic" contentContainerStyle={st.page} keyboardShouldPersistTaps="handled">
      <Card title={t("Konumunuz")}>
        {a.adres ? <Text style={x.place}>{a.adres}</Text> : null}
        {a.konum_duzeyi === "gps" || a.konum_duzeyi === "harita" ? (
          <Banner kind="ok">{t("Yeriniz işaretlendi. Gerekirse iğneyi sürükleyerek düzeltebilirsiniz.")}</Banner>
        ) : a.konum_kesin ? (
          <Text style={st.hint}>{t("Mesajınızdaki adrese göre bulundu. Yanlışsa haritada doğru yere dokunun.")}</Text>
        ) : a.lat !== null ? (
          <Banner kind="warn">
            {t("Tam adresiniz bulunamadı, {duzey} merkezi gösteriliyor. Ekiplerin sizi bulabilmesi için "
               + "konumunuzu paylaşın veya haritada yerinize dokunun.", { duzey: a.konum_duzeyi })}
          </Banner>
        ) : (
          <Banner kind="warn">
            {t("Mesajınızda konum bulunamadı. Konumunuzu paylaşın veya haritada yerinize dokunun.")}
          </Banner>
        )}

        {a.gonderen_uzakta && draft.cihazKonumu && !draft.konum ? (
          <View style={x.who} accessibilityRole="alert">
            <Text style={x.whoTitle}>{t("Talep kimin için?")}</Text>
            <Text style={x.body}>
              {t("Mesajınızda yazan yer:")} <Text style={{ fontWeight: "800" }}>{a.adres}</Text>.{" "}
              {t("Şu an başka bir yerdesiniz.")}
            </Text>
            <Button title={t("Mesajdaki yer (başkası için)")} icon="people-outline" variant="secondary"
                    onPress={() => update({ analiz: { ...a, gonderen_uzakta: false, notlar: [] } })} />
            <Button title={t("Bulunduğum yer (GPS)")} icon="locate-outline" variant="secondary"
                    onPress={() => reanalyze(draft.cihazKonumu, null, "gps")} />
          </View>
        ) : (
          a.notlar?.map((n) => <Banner key={n} kind="info">{n}</Banner>)
        )}
        <Button title={t("Konumumu kullan (GPS)")} icon="locate" onPress={takeGps} loading={busy === "gps"}
                variant={a.konum_kesin ? "secondary" : "primary"} />
        <MapPicker
          lat={center.lat} lon={center.lon} zoom={center.zoom} showPin={a.lat !== null} height={280}
          onPick={(lat, lon) => reanalyze({ lat, lon, kaynak: "harita" }, null, "pin")}
        />
        {busy === "pin" ? <Text style={st.hint}>{t("İşaretlediğiniz yerin adresi bulunuyor…")}</Text> : null}
        <Pressable onPress={() => setIlModal(true)} accessibilityRole="button" hitSlop={8}>
          <Text style={x.link}>{t("Haritayı kullanamıyorum: il / ilçe seç")}</Text>
        </Pressable>
      </Card>

      <Card title={t("İhtiyacınız")}>
        <View style={x.row}>
          {a.ihtiyaclar.map((n) => <Chip key={n} label={n} />)}
          {!review ? <Chip label={a.oncelik} color={PRIORITY_COLOR[a.oncelik]} /> : null}
        </View>
        <Text style={x.body}>
          {review
            ? t("Mesajınızı bir görevli okuyup ilgili ekibe yönlendirecek.")
            : <>{t("Yönlendirilecek birim:")} <Text style={{ fontWeight: "800" }}>{a.birim}</Text>
                {a.diger_birimler.length ? ` (${t("ayrıca")} ${a.diger_birimler.join(", ")})` : ""}</>}
        </Text>
      </Card>

      <Card title={t("Mesajınız")}>
        <Text style={x.quote}>{draft.mesaj}</Text>
      </Card>

      <CallBackCard />

      {err ? <Banner kind="warn">{err}</Banner> : null}
      {offline ? (
        <OfflineOptions
          mesaj={draft.mesaj}
          konum={draft.konum ?? (a.lat !== null && a.lon !== null && (a.konum_duzeyi === "gps" || a.konum_duzeyi === "harita")
            ? { lat: a.lat, lon: a.lon, kaynak: a.konum_duzeyi } : null)}
          adres={draft.adres}
          onQueued={() => { reset(); router.replace("/"); }}
        />
      ) : null}
      <Button title={t("Yardım talebini gönder")} icon="send" onPress={send} loading={busy === "send"}
              disabled={!hasPlace || (busy !== "" && busy !== "send")} />
      {!hasPlace ? <Text style={[st.hint, { textAlign: "center" }]}>
        {t("Göndermek için konumunuzu paylaşın, haritada işaretleyin veya il seçin.")}</Text> : null}
      <Text style={x.legal}>
        {t("Asılsız ihbar, gerçekten yardım bekleyenlerin önüne geçer ve yasal yaptırıma tabidir.")}
      </Text>
      <Button title={t("Mesajı değiştir")} variant="secondary" onPress={() => router.back()} />

      <Modal visible={ilModal} animationType="slide" onRequestClose={() => setIlModal(false)}>
        <View style={x.modal}>
          <Text style={st.h1}>{t("Neredesiniz?")}</Text>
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
              <TextInput style={x.field} placeholder={t("İlçe (ör. Defne)")} value={ilce} onChangeText={setIlce}
                         placeholderTextColor="#94A3B8" />
              <TextInput style={x.field} placeholder={t("Mahalle, sokak, bina (isteğe bağlı)")} value={detay}
                         onChangeText={setDetay} placeholderTextColor="#94A3B8" />
              <Button title={t("Konumu kaydet")} onPress={async () => {
                setIlModal(false);
                await reanalyze(null, { il, ilce: ilce.trim(), detay: detay.trim() }, "pin");
              }} />
              <Button title={t("Başka il seç")} variant="secondary" onPress={() => setIl("")} />
            </View>
          )}
          <Button title={t("Kapat")} variant="secondary" onPress={() => setIlModal(false)} />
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
  legal: { fontSize: 13, color: C.muted, textAlign: "center", lineHeight: 18 },
  who: { backgroundColor: C.infoBg, borderRadius: 14, padding: 14, gap: 10, borderWidth: 1, borderColor: "#BFDBFE" },
  whoTitle: { fontSize: F.body, fontWeight: "800", color: C.info },
  row: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  modal: { flex: 1, padding: 20, paddingTop: 48, gap: 12, backgroundColor: C.bg },
  ilRow: { paddingVertical: 14, borderBottomWidth: 1, borderBottomColor: C.border },
  field: {
    backgroundColor: C.bg, borderWidth: 1.5, borderColor: C.border, borderRadius: 12, padding: 14,
    fontSize: F.body, color: C.text,
  },
});
