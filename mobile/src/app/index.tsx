// Ana sayfa: ne olduğunu ve nerede olduğunu yaz (en acil 4 durum için hızlı ekle; sesli mesaj) → kontrol ekranı.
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
import { LANGS, useT } from "@/lib/i18n";
import { useQueue } from "@/lib/queue";
import { APP_NAME, C, F } from "@/lib/theme";

const MAX = 600;

// Yalnızca en acil durumlar için hazır cümleler (mesaja eklenir; konum yine kullanıcıdan). Cümle her dilde Türkçe
// eklenir: ekipler ve Türkçe model okuyabilsin (etiket kullanıcının dilinde).
const QUICK: { label: string; icon: IconName; text: string }[] = [
  { label: "Enkaz altında", icon: "construct", text: "Enkaz altında kalan var, ses geliyor." },
  { label: "Yaralı / hasta", icon: "medkit", text: "Yaralı / hasta var, sağlık ekibi lazım." },
  { label: "Yangın", icon: "flame", text: "Yangın var, itfaiye lazım." },
  { label: "Sel / su baskını", icon: "thunderstorm", text: "Su baskını var, mahsur kaldık." },
];

export default function Ana() {
  const insets = useSafeAreaInsets();
  const { t, lang, setLang, rtl } = useT();
  const section = [x.section, rtl && x.sectionRtl];       // Arapçada harf aralığı harflerin birleşmesini bozar
  const nextLang = LANGS[(LANGS.findIndex((l) => l.code === lang) + 1) % LANGS.length];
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
      setErr(t("Lütfen ne olduğunu ve nerede olduğunuzu biraz daha ayrıntılı yazın."));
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
      } else setErr(e instanceof ApiError ? e.message : t("Beklenmeyen bir hata oluştu."));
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
          <View style={{ flex: 1 }} />
          {/* Dil: her dokunuş sıradaki dile geçer (Türkçe → English → العربية) */}
          <Pressable onPress={() => setLang(nextLang.code)} accessibilityRole="button" hitSlop={8}
                     accessibilityLabel={`${t("Dil")}: ${LANGS.find((l) => l.code === lang)?.label}`}
                     style={x.lang}>
            <Ionicons name="language" size={18} color={C.text} />
            <Text style={x.langText}>{LANGS.find((l) => l.code === lang)?.label}</Text>
          </Pressable>
        </View>
      </View>

      <ScrollView ref={scroll} style={{ flex: 1 }} contentContainerStyle={x.page} keyboardShouldPersistTaps="handled">
        {/* İnternetsiz kuyruk durumu */}
        {queue.sent.length ? (
          <Pressable onPress={() => { queue.clearSent(); router.push("/taleplerim"); }} accessibilityRole="button">
            <Banner kind="ok">
              {t("Bekleyen talepleriniz gönderildi: {kodlar}. Durumu görmek için dokunun.",
                 { kodlar: queue.sent.join(", ") })}
            </Banner>
          </Pressable>
        ) : null}
        {queue.items.length ? (
          <View style={x.pending}>
            <Ionicons name="time-outline" size={22} color={C.info} />
            <Text style={x.pendingText}>
              {t("{n} talep gönderilmeyi bekliyor. İnternet gelince otomatik gönderilecek.",
                 { n: queue.items.length })}
            </Text>
            <Pressable onPress={queue.flush} accessibilityRole="button" hitSlop={8}>
              <Text style={x.pendingBtn}>{queue.flushing ? t("Deneniyor…") : t("Şimdi dene")}</Text>
            </Pressable>
          </View>
        ) : null}

        {/* 112: tek satır, her zaman en üstte */}
        <Pressable style={x.call} onPress={() => Linking.openURL("tel:112")} accessibilityRole="button"
                   accessibilityLabel={t("Hayati tehlike varsa 112'yi arayın")}>
          <Ionicons name="call" size={20} color={C.primaryDark} />
          <Text style={x.callTitle}>{t("Hayati tehlike varsa önce 112")}</Text>
          <View style={x.callPill}><Text style={x.callPillText}>{t("112’yi ara")}</Text></View>
        </Pressable>

        {/* Mesaj: uygulamanın asıl işi, ekranın en görünür yerinde */}
        <View style={x.labelRow} onLayout={(e) => { inputY.current = e.nativeEvent.layout.y; }}>
          <Text style={x.title} nativeID="mesajLabel">{t("Ne oldu, neredesiniz?")}</Text>
          <Text style={x.counter}>{mesaj.length}/{MAX}</Text>
        </View>
        <TextInput
          accessibilityLabelledBy="mesajLabel"
          accessibilityLabel={t("Ne oldu, neredesiniz?")}
          style={x.input}
          value={mesaj}
          onChangeText={(t) => { setMesaj(t); setErr(""); setQueued(false); }}
          onFocus={revealInput}
          multiline
          maxLength={MAX}
          textAlignVertical="top"
          placeholder={t("Örnek: Antakya Cumhuriyet Mahallesi 5. Sokak'ta enkaz altında 2 kişi var, ses geliyor.")}
          placeholderTextColor="#94A3B8"
        />

        {/* Uyarılar mesaj kutusunun hemen altında: alt şeride konunca kutuyu kapatıyorlardı */}
        {err ? <Banner kind="warn">{err}</Banner> : null}
        {queued ? (
          <Banner kind="ok">{t("Talebiniz telefonunuza kaydedildi. İnternet gelince otomatik gönderilecek.")}</Banner>
        ) : null}
        {offline ? (
          <OfflineOptions mesaj={mesaj.trim()} konum={null} adres={null}
                          onQueued={() => { setOffline(false); setQueued(true); setMesaj(""); }} />
        ) : null}

        {/* Yazmak yerine konuşarak: sesli mesaj (görevli dinler) */}
        <Pressable onPress={() => router.push("/sesli")} accessibilityRole="button"
                   style={({ pressed }) => [x.voice, pressed && { opacity: 0.85 }]}>
          <Ionicons name="mic" size={22} color={C.primary} />
          <Text style={x.voiceText}>{t("Yazmak yerine sesli mesaj gönderin")}</Text>
          <Ionicons name="chevron-forward" size={20} color={C.muted} />
        </Pressable>

        {/* Hızlı ekle: dokununca hazır cümle mesaja eklenir, ikinci dokunuşta çıkar */}
        <Text style={section}>{t("Hızlı ekle")}</Text>
        <View style={x.chips}>
          {QUICK.map((q) => {
            const on = mesaj.includes(q.text);
            return (
              <Pressable key={q.label} onPress={() => toggleQuick(q.text)} accessibilityRole="button"
                         accessibilityState={{ selected: on }}
                         accessibilityLabel={`${t(q.label)}: ${on ? t("mesajdan çıkar") : t("mesaja ekle")}`}
                         style={({ pressed }) => [x.chip, on && x.chipOn, pressed && { opacity: 0.8 }]}>
                <Ionicons name={on ? "checkmark" : q.icon} size={16} color={on ? "#fff" : C.primary} />
                <Text style={[x.chipText, on && { color: "#fff" }]}>{t(q.label)}</Text>
              </Pressable>
            );
          })}
        </View>
        <View style={x.tip}><Ionicons name="mic-outline" size={18} color={C.muted} />
          <Text style={x.tipText}>
            {t("Yeri de yazın (il, ilçe, mahalle). Klavyedeki mikrofonla konuşarak da yazabilirsiniz.")}
          </Text>
        </View>

        {/* Yazamayacak durumdakiler için: tek dokunuşla SOS ve enkaz düdüğü */}
        <Text style={section}>{t("Yazamıyor musunuz?")}</Text>
        <View style={x.emergency}>
          <Pressable onPress={() => router.push("/sos")} accessibilityRole="button"
                     accessibilityLabel={t("SOS: tek dokunuşla acil yardım çağrısı")}
                     style={({ pressed }) => [x.emBtn, x.sosBtn, pressed && { opacity: 0.85 }]}>
            <Ionicons name="alert-circle" size={26} color="#fff" />
            <View style={{ flex: 1 }}>
              <Text style={x.emTitle}>SOS</Text>
              <Text style={x.emText}>{t("Tek dokunuşla çağrı")}</Text>
            </View>
          </Pressable>
          <Pressable onPress={() => router.push("/duduk")} accessibilityRole="button"
                     accessibilityLabel={t("Enkaz düdüğü: ses çıkar")}
                     style={({ pressed }) => [x.emBtn, x.whistleBtn, pressed && { opacity: 0.85 }]}>
            <Ionicons name="megaphone" size={26} color="#fff" />
            <View style={{ flex: 1 }}>
              <Text style={x.emTitle}>{t("Düdük")}</Text>
              <Text style={x.emText}>{t("Enkazda ses çıkar")}</Text>
            </View>
          </Pressable>
        </View>

        {/* Taleplerim */}
        <Link href="/taleplerim" asChild>
          <Pressable style={x.row} accessibilityRole="link">
            <Ionicons name="document-text-outline" size={24} color={C.text} />
            <View style={{ flex: 1 }}>
              <Text style={x.rowTitle}>{t("Taleplerim")}</Text>
              <Text style={x.rowText}>{t("Gönderdiğiniz taleplerin durumu")}</Text>
            </View>
            <Ionicons name="chevron-forward" size={22} color={C.muted} />
          </Pressable>
        </Link>
        <Link href="/ayarlar" asChild>
          <Pressable style={x.row} accessibilityRole="link">
            <Ionicons name="settings-outline" size={24} color={C.text} />
            <View style={{ flex: 1 }}>
              <Text style={x.rowTitle}>{t("Ayarlar")}</Text>
              <Text style={x.rowText}>{t("SMS numarası, geri aranma, dil, gizlilik")}</Text>
            </View>
            <Ionicons name="chevron-forward" size={22} color={C.muted} />
          </Pressable>
        </Link>

        <Text style={x.foot}>{t("Araştırma demosudur: talepler gerçek bir kuruma iletilmez.")}</Text>
      </ScrollView>

      {/* Sabit alt şerit: Devam her zaman görünür; klavye açılınca klavyenin üstüne çıkar */}
      <View style={[x.footer, { paddingBottom: keyboard ? 10 : Math.max(insets.bottom, 12) }]}>
        <Button title={t("Devam")} icon="arrow-forward" onPress={devam} loading={busy} />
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
  page: { padding: 20, paddingTop: 14, gap: 12, maxWidth: 640, width: "100%", alignSelf: "center", paddingBottom: 24 },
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
    flexDirection: "row", alignItems: "center", gap: 10, backgroundColor: C.dangerBg, borderRadius: 14,
    paddingVertical: 10, paddingHorizontal: 14, borderWidth: 1, borderColor: "#FECACA",
  },
  callTitle: { flex: 1, fontSize: F.small, fontWeight: "800", color: C.primaryDark },
  callPill: { backgroundColor: C.primary, borderRadius: 999, paddingHorizontal: 14, paddingVertical: 7 },
  callPillText: { color: "#fff", fontSize: F.small, fontWeight: "800" },
  title: { fontSize: F.h3, fontWeight: "800", color: C.text },
  emergency: { flexDirection: "row", gap: 10 },
  emBtn: { flex: 1, flexDirection: "row", alignItems: "center", gap: 10, borderRadius: 14, padding: 12, minHeight: 64 },
  sosBtn: { backgroundColor: C.primary },
  whistleBtn: { backgroundColor: "#0F172A" },
  emTitle: { color: "#fff", fontSize: F.body, fontWeight: "900", letterSpacing: 0.5 },
  emText: { color: "#F1F5F9", fontSize: 12, fontWeight: "600" },
  section: { fontSize: F.small, fontWeight: "800", color: C.muted, marginTop: 4, textTransform: "uppercase",
             letterSpacing: 0.6 },
  sectionRtl: { letterSpacing: 0, textTransform: "none", fontSize: F.body },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 6 },
  voice: {
    flexDirection: "row", alignItems: "center", gap: 10, backgroundColor: C.bg, borderRadius: 14, padding: 12,
    borderWidth: 1.5, borderColor: C.border,
  },
  voiceText: { flex: 1, fontSize: F.small, fontWeight: "700", color: C.text },
  lang: {
    flexDirection: "row", alignItems: "center", gap: 6, borderWidth: 1, borderColor: C.border, borderRadius: 999,
    paddingHorizontal: 10, paddingVertical: 6, backgroundColor: C.bg,
  },
  langText: { fontSize: 13, fontWeight: "700", color: C.text },
  chip: {
    flexDirection: "row", alignItems: "center", gap: 6, borderRadius: 999, borderWidth: 1.5, borderColor: C.border,
    backgroundColor: C.bg, paddingVertical: 7, paddingHorizontal: 10,
  },
  chipOn: { backgroundColor: C.primary, borderColor: C.primary },
  chipText: { fontSize: 14, fontWeight: "700", color: C.text },
  labelRow: { flexDirection: "row", alignItems: "flex-end", justifyContent: "space-between" },
  counter: { fontSize: 13, color: C.muted },
  input: {
    minHeight: 120, backgroundColor: C.bg, borderWidth: 1.5, borderColor: C.border, borderRadius: 14, padding: 14,
    fontSize: F.body, color: C.text, lineHeight: 25,
  },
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
