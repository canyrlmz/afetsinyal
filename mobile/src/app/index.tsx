// Ana sayfa: ne olduğunu ve nerede olduğunu yaz (hızlı seçimlerle yardımlı) → kontrol ekranı.
import Ionicons from "@expo/vector-icons/Ionicons";
import { Link, router } from "expo-router";
import { useEffect, useRef, useState } from "react";
import {
  Keyboard, KeyboardAvoidingView, Linking, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, View,
  type ScrollViewInstance,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import OfflineOptions from "@/components/OfflineOptions";
import { Banner, Button, type IconName } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useDraft } from "@/lib/draft";
import { useQueue } from "@/lib/queue";
import { APP_NAME, C, F } from "@/lib/theme";

const MAX = 600;

// Yazmakta zorlanan kullanıcı için hazır cümleler (mesaja eklenir; konum yine kullanıcıdan)
const QUICK: { label: string; icon: IconName; text: string }[] = [
  { label: "Enkaz altında", icon: "construct", text: "Enkaz altında kalan var, ses geliyor." },
  { label: "Yaralı / hasta", icon: "medkit", text: "Yaralı / hasta var, sağlık ekibi lazım." },
  { label: "Yangın", icon: "flame", text: "Yangın var, itfaiye lazım." },
  { label: "Sel / su baskını", icon: "thunderstorm", text: "Su baskını var, mahsur kaldık." },
  { label: "Su / gıda", icon: "water", text: "Su ve gıda ihtiyacı var." },
  { label: "Barınma", icon: "home", text: "Çadır ve battaniye ihtiyacı var." },
  { label: "Kayıp kişi", icon: "search", text: "Yakınımdan haber alamıyorum." },
  { label: "Elektrik", icon: "flash", text: "Elektrik yok, jeneratör / şarj lazım." },
  { label: "Güvenlik", icon: "shield-checkmark", text: "Güvenlik sorunu var, yağma oluyor." },
];

export default function Ana() {
  const insets = useSafeAreaInsets();
  const { draft, update } = useDraft();
  const [mesaj, setMesaj] = useState(draft.mesaj);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [keyboard, setKeyboard] = useState(false);
  const [offline, setOffline] = useState(false);
  const [queued, setQueued] = useState(false);
  const queue = useQueue();
  const scroll = useRef<ScrollViewInstance>(null);
  const inputY = useRef(0);

  // Klavye açıkken alt şeritteki güvenli alan boşluğu gereksiz (klavye zaten orayı kaplıyor)
  useEffect(() => {
    const show = Keyboard.addListener(Platform.OS === "ios" ? "keyboardWillShow" : "keyboardDidShow",
                                      () => setKeyboard(true));
    const hide = Keyboard.addListener(Platform.OS === "ios" ? "keyboardWillHide" : "keyboardDidHide",
                                      () => setKeyboard(false));
    return () => { show.remove(); hide.remove(); };
  }, []);

  // Mesaj kutusuna dokununca kutuyu görünür alana getir (yoksa klavyenin arkasında kalıp kör yazılıyor)
  const revealInput = () =>
    setTimeout(() => scroll.current?.scrollTo({ y: Math.max(0, inputY.current - 56), animated: true }), 300);

  // Hızlı seçim aç/kapa: ilk dokunuş hazır cümleyi ekler, ikincisi mesajdan çıkarır
  const toggleQuick = (t: string) => setMesaj((m) => {
    if (m.includes(t)) {
      return m.replace(t, "").replace(/\s{2,}/g, " ").replace(/^\s*\.\s*/, "").trim();
    }
    const base = m.trim();
    const sep = !base ? "" : /[.!?]$/.test(base) ? " " : ". ";        // önceki cümleyi noktayla kapat
    return `${base}${sep}${t}`.slice(0, MAX);
  });

  const devam = async () => {
    const m = mesaj.trim();
    if (m.length < 10) {
      setErr("Lütfen ne olduğunu ve nerede olduğunuzu biraz daha ayrıntılı yazın.");
      return;
    }
    setErr("");
    setOffline(false);
    setQueued(false);
    setBusy(true);
    try {
      const analiz = await api.analyze({ mesaj: m });
      update({ mesaj: m, analiz, konum: null, cihazKonumu: null, adres: null, sonuc: null });
      router.push("/kontrol");
    } catch (e) {
      if (e instanceof ApiError && e.status === 0) {                       // bağlantı yok: kuyruk / SMS seçenekleri
        Keyboard.dismiss();
        setOffline(true);
        setTimeout(() => scroll.current?.scrollToEnd({ animated: true }), 250);
      } else setErr(e instanceof ApiError ? e.message : "Beklenmeyen bir hata oluştu.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <KeyboardAvoidingView style={{ flex: 1, backgroundColor: C.surface }}
                          behavior={Platform.OS === "ios" ? "padding" : undefined}>
      {/* Sabit üst şerit: durum çubuğunun arkası opak, içerik saatin altına girmez */}
      <View style={[x.topBar, { paddingTop: insets.top + 8 }]}>
        <View style={x.brand}>
          <View style={x.mark}><Ionicons name="pulse" size={22} color="#fff" /></View>
          <Text style={x.brandName}>{APP_NAME}</Text>
        </View>
      </View>

      <ScrollView ref={scroll} style={{ flex: 1 }} contentContainerStyle={x.page} keyboardShouldPersistTaps="handled">
        {/* İnternetsiz kuyruk durumu */}
        {queue.sent.length ? (
          <Pressable onPress={() => { queue.clearSent(); router.push("/taleplerim"); }} accessibilityRole="button">
            <Banner kind="ok">
              {`Bekleyen ${queue.sent.length > 1 ? "talepleriniz" : "talebiniz"} gönderildi: ${queue.sent.join(", ")}. `
                + "Durumu görmek için dokunun."}
            </Banner>
          </Pressable>
        ) : null}
        {queue.items.length ? (
          <View style={x.pending}>
            <Ionicons name="time-outline" size={22} color={C.info} />
            <Text style={x.pendingText}>
              {queue.items.length} talep gönderilmeyi bekliyor. İnternet gelince otomatik gönderilecek.
            </Text>
            <Pressable onPress={queue.flush} accessibilityRole="button" hitSlop={8}>
              <Text style={x.pendingBtn}>{queue.flushing ? "Deneniyor…" : "Şimdi dene"}</Text>
            </Pressable>
          </View>
        ) : null}

        {/* 112 */}
        <Pressable style={x.call} onPress={() => Linking.openURL("tel:112")} accessibilityRole="button"
                   accessibilityLabel="Hayati tehlike varsa 112'yi arayın">
          <View style={x.callIcon}><Ionicons name="call" size={22} color={C.primary} /></View>
          <View style={{ flex: 1 }}>
            <Text style={x.callTitle}>Hayati tehlike mi var?</Text>
            <Text style={x.callText}>Önce 112 Acil Çağrı’yı arayın</Text>
          </View>
          <View style={x.callPill}><Text style={x.callPillText}>112</Text></View>
        </Pressable>

        {/* Hızlı seçim */}
        <Text style={x.section}>Ne oldu?</Text>
        <View style={x.grid}>
          {QUICK.map((q) => {
            const on = mesaj.includes(q.text);
            return (
              <Pressable key={q.label} onPress={() => toggleQuick(q.text)} accessibilityRole="button"
                         accessibilityState={{ selected: on }}
                         accessibilityLabel={on ? `${q.label}: mesajdan çıkar` : `${q.label}: mesaja ekle`}
                         style={({ pressed }) => [x.quick, on && x.quickOn, pressed && { opacity: 0.8 }]}>
                <Ionicons name={q.icon} size={22} color={on ? "#fff" : C.primary} />
                <Text style={[x.quickText, on && { color: "#fff" }]}>{q.label}</Text>
              </Pressable>
            );
          })}
        </View>

        {/* Mesaj */}
        <View style={x.labelRow} onLayout={(e) => { inputY.current = e.nativeEvent.layout.y; }}>
          <Text style={x.section} nativeID="mesajLabel">Mesajınız</Text>
          <Text style={x.counter}>{mesaj.length}/{MAX}</Text>
        </View>
        <TextInput
          accessibilityLabelledBy="mesajLabel"
          accessibilityLabel="Mesajınız"
          style={x.input}
          value={mesaj}
          onChangeText={(t) => { setMesaj(t); setErr(""); setQueued(false); }}
          onFocus={revealInput}
          multiline
          maxLength={MAX}
          textAlignVertical="top"
          placeholder="Örnek: Antakya Cumhuriyet Mahallesi 5. Sokak'ta enkaz altında 2 kişi var, ses geliyor."
          placeholderTextColor="#94A3B8"
        />
        <View style={x.tips}>
          <View style={x.tip}><Ionicons name="location-outline" size={18} color={C.muted} />
            <Text style={x.tipText}>İl, ilçe, mahalle ve sokak yazın; sonraki adımda GPS ile de ekleyebilirsiniz.</Text></View>
          <View style={x.tip}><Ionicons name="mic-outline" size={18} color={C.muted} />
            <Text style={x.tipText}>Yazamıyorsanız klavyedeki mikrofonla konuşarak yazdırabilirsiniz.</Text></View>
        </View>

        {/* Uyarılar mesaj kutusunun hemen altında: alt şeride konunca kutuyu kapatıyorlardı */}
        {err ? <Banner kind="warn">{err}</Banner> : null}
        {queued ? (
          <Banner kind="ok">Talebiniz telefonunuza kaydedildi. İnternet gelince otomatik gönderilecek.</Banner>
        ) : null}
        {offline ? (
          <OfflineOptions mesaj={mesaj.trim()} konum={null} adres={null}
                          onQueued={() => { setOffline(false); setQueued(true); setMesaj(""); }} />
        ) : null}

        {/* Taleplerim */}
        <Link href="/taleplerim" asChild>
          <Pressable style={x.row} accessibilityRole="link">
            <Ionicons name="document-text-outline" size={24} color={C.text} />
            <View style={{ flex: 1 }}>
              <Text style={x.rowTitle}>Taleplerim</Text>
              <Text style={x.rowText}>Gönderdiğiniz taleplerin durumu</Text>
            </View>
            <Ionicons name="chevron-forward" size={22} color={C.muted} />
          </Pressable>
        </Link>
        <Link href="/ayarlar" asChild>
          <Pressable style={x.row} accessibilityRole="link">
            <Ionicons name="settings-outline" size={24} color={C.text} />
            <View style={{ flex: 1 }}>
              <Text style={x.rowTitle}>Ayarlar</Text>
              <Text style={x.rowText}>Acil durum SMS numarası, gizlilik</Text>
            </View>
            <Ionicons name="chevron-forward" size={22} color={C.muted} />
          </Pressable>
        </Link>

        <Text style={x.foot}>Araştırma demosudur: talepler gerçek bir kuruma iletilmez.</Text>
      </ScrollView>

      {/* Sabit alt şerit: Devam her zaman görünür; klavye açılınca klavyenin üstüne çıkar */}
      <View style={[x.footer, { paddingBottom: keyboard ? 10 : Math.max(insets.bottom, 12) }]}>
        <Button title="Devam" icon="arrow-forward" onPress={devam} loading={busy} />
      </View>
    </KeyboardAvoidingView>
  );
}

const x = StyleSheet.create({
  pending: {
    flexDirection: "row", alignItems: "center", gap: 10, backgroundColor: C.infoBg, borderRadius: 14, padding: 14,
    borderWidth: 1, borderColor: "#BFDBFE",
  },
  pendingText: { flex: 1, fontSize: F.small, color: C.info, fontWeight: "600", lineHeight: 20 },
  pendingBtn: { fontSize: F.small, color: C.info, fontWeight: "800", textDecorationLine: "underline" },
  page: { padding: 20, paddingTop: 14, gap: 14, maxWidth: 640, width: "100%", alignSelf: "center", paddingBottom: 24 },
  topBar: {
    backgroundColor: C.surface, paddingHorizontal: 20, paddingBottom: 10, borderBottomWidth: 1,
    borderBottomColor: C.border,
  },
  footer: {
    backgroundColor: C.bg, paddingHorizontal: 20, paddingTop: 12, gap: 10, borderTopWidth: 1, borderTopColor: C.border,
  },
  brand: { flexDirection: "row", alignItems: "center", gap: 10, maxWidth: 600, width: "100%", alignSelf: "center" },
  mark: { width: 36, height: 36, borderRadius: 10, backgroundColor: C.primary, alignItems: "center", justifyContent: "center" },
  brandName: { fontSize: 22, fontWeight: "800", color: C.text, letterSpacing: 0.3 },
  call: {
    flexDirection: "row", alignItems: "center", gap: 12, backgroundColor: C.dangerBg, borderRadius: 16, padding: 14,
    borderWidth: 1, borderColor: "#FECACA",
  },
  callIcon: { width: 44, height: 44, borderRadius: 22, backgroundColor: "#fff", alignItems: "center", justifyContent: "center" },
  callTitle: { fontSize: F.body, fontWeight: "800", color: C.primaryDark },
  callText: { fontSize: F.small, color: C.primaryDark },
  callPill: { backgroundColor: C.primary, borderRadius: 999, paddingHorizontal: 16, paddingVertical: 8 },
  callPillText: { color: "#fff", fontSize: F.body, fontWeight: "800" },
  section: { fontSize: F.body, fontWeight: "800", color: C.text, marginTop: 6 },
  grid: { flexDirection: "row", flexWrap: "wrap", gap: 10 },
  quick: {
    width: "31%", flexGrow: 1, minHeight: 78, borderRadius: 14, borderWidth: 1.5, borderColor: C.border,
    backgroundColor: C.bg, alignItems: "center", justifyContent: "center", gap: 6, padding: 8,
  },
  quickOn: { backgroundColor: C.primary, borderColor: C.primary },
  quickText: { fontSize: F.small, fontWeight: "700", color: C.text, textAlign: "center" },
  labelRow: { flexDirection: "row", alignItems: "flex-end", justifyContent: "space-between" },
  counter: { fontSize: 13, color: C.muted },
  input: {
    minHeight: 140, backgroundColor: C.bg, borderWidth: 1.5, borderColor: C.border, borderRadius: 14, padding: 14,
    fontSize: F.body, color: C.text, lineHeight: 25,
  },
  tips: { gap: 6 },
  tip: { flexDirection: "row", gap: 8, alignItems: "flex-start" },
  tipText: { flex: 1, fontSize: F.small, color: C.muted, lineHeight: 21 },
  row: {
    flexDirection: "row", alignItems: "center", gap: 12, backgroundColor: C.bg, borderRadius: 16, padding: 16,
    borderWidth: 1, borderColor: C.border, marginTop: 4,
  },
  rowTitle: { fontSize: F.body, fontWeight: "700", color: C.text },
  rowText: { fontSize: F.small, color: C.muted },
  foot: { fontSize: 13, color: C.muted, textAlign: "center", marginTop: 4 },
});
