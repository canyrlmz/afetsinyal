// SOS: yazamayacak durumdaki kişi için tek dokunuşla acil çağrı. 3 sn basılı tut (yanlışlıkla basmaya karşı) →
// 5 sn geri sayım (iptal edilebilir) → GPS → gönder (internet yoksa telefonda sıraya alınır + SMS seçeneği) →
// düdük sesi başlar. Sunucu SOS'u arama kurtarma / Kritik olarak kaydeder; konum alınamasa da gönderilir.
import Ionicons from "@expo/vector-icons/Ionicons";
import { router } from "expo-router";
import { useEffect, useState } from "react";
import { Animated, Linking, Pressable, ScrollView, StyleSheet, Text, Vibration, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import WhistlePanel, { useFlash } from "@/components/WhistlePanel";
import { Button } from "@/components/ui";
import { api, ApiError, type Konum, type MesajIstegi } from "@/lib/api";
import { quickGps } from "@/lib/gps";
import { useT } from "@/lib/i18n";
import { phoneForRequest } from "@/lib/phone";
import { useQueue } from "@/lib/queue";
import { addSaved } from "@/lib/saved";
import { getSmsLine, openSms, smsBody } from "@/lib/sms";
import { C, F } from "@/lib/theme";
import { useWhistle } from "@/lib/whistle";

const HOLD_MS = 3000;
const COUNTDOWN = 5;
const SOS_TEXT = "Acil yardım gerekiyor (SOS düğmesiyle gönderildi).";
const RED = "#B91C1C";

type Phase = "hazir" | "sayim" | "gonderiliyor" | "gonderildi" | "sirada" | "hata";

export default function Sos() {
  const insets = useSafeAreaInsets();
  const whistle = useWhistle();
  const { enqueue } = useQueue();
  const { t } = useT();
  const [phase, setPhase] = useState<Phase>("hazir");
  const [count, setCount] = useState(COUNTDOWN);
  const [kod, setKod] = useState("");
  const [konum, setKonum] = useState<Konum | null>(null);
  const [err, setErr] = useState("");
  const [progress] = useState(() => new Animated.Value(0));
  const bg = useFlash(whistle.sounding, RED);

  const holdStart = () => {
    Vibration.vibrate(50);
    Animated.timing(progress, { toValue: 1, duration: HOLD_MS, useNativeDriver: false }).start(({ finished }) => {
      if (finished) {
        Vibration.vibrate(200);
        setCount(COUNTDOWN);
        setPhase("sayim");
      }
    });
  };
  const holdEnd = () => {
    progress.stopAnimation();
    Animated.timing(progress, { toValue: 0, duration: 200, useNativeDriver: false }).start();
  };

  const send = async () => {
    setPhase("gonderiliyor");
    const gps = await quickGps(8000);
    setKonum(gps);
    const istek: MesajIstegi = {
      mesaj: SOS_TEXT, sos: true, konum: gps ?? undefined, telefon: await phoneForRequest(),
    };
    try {
      const r = await api.create(istek);
      await addSaved({ kod: r.kod, zaman: Date.now(), ozet: t("SOS çağrısı") });
      setKod(r.kod);
      setPhase("gonderildi");
      whistle.start();
    } catch (e) {
      if (e instanceof ApiError && [0, 503].includes(e.status)) {   // internet yok: kaybolmasın
        await enqueue(istek, t("SOS çağrısı"));
        setPhase("sirada");
        whistle.start();
      } else {
        setErr(e instanceof ApiError ? e.message : t("Gönderilemedi."));
        setPhase("hata");
      }
    }
  };

  useEffect(() => {
    if (phase !== "sayim") return;
    // Son saniye dolunca gönder; "İptal" aşamayı değiştirince zamanlayıcı temizlenir
    const id = setTimeout(() => (count <= 1 ? send() : setCount(count - 1)), 1000);
    return () => clearTimeout(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- send her durumda güncel değerlerle çağrılıyor
  }, [phase, count]);

  const sms = async () => {
    const ok = await openSms(smsBody(`SOS: ${SOS_TEXT}`, konum), await getSmsLine());
    if (!ok) setErr(t("Bu cihazda SMS uygulaması açılamadı."));
  };

  const width = progress.interpolate({ inputRange: [0, 1], outputRange: ["0%", "100%"] });
  const done = phase === "gonderildi" || phase === "sirada";

  return (
    <View style={[x.screen, { backgroundColor: bg, paddingTop: insets.top + 8, paddingBottom: insets.bottom + 8 }]}>
      <View style={x.top}>
        <Pressable onPress={() => { whistle.stop(); router.back(); }} accessibilityRole="button" hitSlop={10}
                   accessibilityLabel={t("Geri")} style={x.back}>
          <Ionicons name="chevron-back" size={26} color="#fff" />
          <Text style={x.backText}>{t("Geri")}</Text>
        </Pressable>
      </View>
      <ScrollView contentContainerStyle={x.page}>
        {phase === "hazir" ? (
          <>
            <Text style={x.title}>{t("Acil yardım çağrısı (SOS)")}</Text>
            <Text style={x.text}>
              {t("Yazamayacak durumdaysanız kullanın. Konumunuz GPS ile alınır ve çağrınız arama kurtarma ekibine "
                 + "en yüksek öncelikle iletilir.")}
            </Text>
            <Pressable onPressIn={holdStart} onPressOut={holdEnd} accessibilityRole="button"
                       accessibilityLabel={t("SOS göndermek için 3 saniye basılı tutun")} style={x.sos}>
              <Animated.View style={[x.fill, { width }]} />
              <Text style={x.sosText}>SOS</Text>
              <Text style={x.sosHint}>{t("3 saniye basılı tutun")}</Text>
            </Pressable>
            <WhistlePanel whistle={whistle} dark />
          </>
        ) : null}

        {phase === "sayim" ? (
          <>
            <Text style={x.title}>{t("Çağrı gönderiliyor")}</Text>
            <Text style={x.big}>{count}</Text>
            <Text style={x.text}>{t("Yanlışlıkla bastıysanız iptal edin.")}</Text>
            <Pressable onPress={() => setPhase("hazir")} accessibilityRole="button" style={x.cancel}>
              <Text style={x.cancelText}>{t("İptal")}</Text>
            </Pressable>
          </>
        ) : null}

        {phase === "gonderiliyor" ? (
          <>
            <Text style={x.title}>{t("Konumunuz alınıyor ve çağrınız gönderiliyor…")}</Text>
            <Text style={x.text}>{t("Lütfen bekleyin.")}</Text>
          </>
        ) : null}

        {done ? (
          <>
            <View style={x.ok}>
              <Ionicons name={phase === "gonderildi" ? "checkmark-circle" : "time"} size={56} color="#fff" />
              <Text style={x.title}>
                {phase === "gonderildi" ? t("Yardım çağrınız iletildi") : t("Çağrınız telefonda saklandı")}
              </Text>
              {kod ? <Text style={x.code}>{kod}</Text> : null}
              <Text style={x.text}>
                {phase === "gonderildi"
                  ? konum ? t("Konumunuz GPS ile gönderildi. Ekipler size buradan da yazabilir.")
                          : t("Konumunuz alınamadı. Ekipler size yazacak; Taleplerim’den yanıt verin.")
                  : t("İnternet yok. Bağlantı gelince otomatik gönderilecek. Şimdi SMS ile de iletebilirsiniz.")}
              </Text>
            </View>
            {phase === "sirada"
              ? <Button title={t("SMS ile gönder")} icon="chatbox-ellipses-outline" onPress={sms} />
              : null}
            <WhistlePanel whistle={whistle} dark />
            <Button title={t("112’yi ara")} icon="call" variant="secondary" onPress={() => Linking.openURL("tel:112")} />
            {phase === "gonderildi" ? (
              <Button title={t("Taleplerim (yazışma)")} icon="chatbubbles-outline" variant="secondary"
                      onPress={() => router.push("/taleplerim")} />
            ) : null}
          </>
        ) : null}

        {phase === "hata" ? (
          <>
            <Text style={x.title}>{t("Çağrı gönderilemedi")}</Text>
            <Text style={x.text}>{err}</Text>
            <Button title={t("Tekrar dene")} icon="refresh" onPress={send} />
            <Button title={t("112’yi ara")} icon="call" variant="secondary" onPress={() => Linking.openURL("tel:112")} />
          </>
        ) : null}
      </ScrollView>
    </View>
  );
}

const x = StyleSheet.create({
  screen: { flex: 1 },
  top: { paddingHorizontal: 12 },
  back: { flexDirection: "row", alignItems: "center", gap: 2, alignSelf: "flex-start", padding: 4 },
  backText: { color: "#fff", fontSize: F.body, fontWeight: "600" },
  page: { padding: 20, gap: 18, maxWidth: 560, width: "100%", alignSelf: "center" },
  title: { color: "#fff", fontSize: F.h2, fontWeight: "800", textAlign: "center" },
  text: { color: "#FEE2E2", fontSize: F.body, lineHeight: 25, textAlign: "center" },
  sos: {
    alignSelf: "center", width: 240, height: 240, borderRadius: 120, backgroundColor: "#7F1D1D", overflow: "hidden",
    alignItems: "center", justifyContent: "center", borderWidth: 6, borderColor: "#FCA5A5", marginVertical: 8,
  },
  fill: { position: "absolute", left: 0, top: 0, bottom: 0, backgroundColor: "#DC2626" },
  sosText: { color: "#fff", fontSize: 64, fontWeight: "900", letterSpacing: 4 },
  sosHint: { color: "#FEE2E2", fontSize: F.small, fontWeight: "700" },
  big: { color: "#fff", fontSize: 120, fontWeight: "900", textAlign: "center" },
  cancel: {
    alignSelf: "center", backgroundColor: "#fff", borderRadius: 999, paddingHorizontal: 48, paddingVertical: 18,
  },
  cancelText: { color: C.primaryDark, fontSize: F.h2, fontWeight: "800" },
  ok: { alignItems: "center", gap: 8 },
  code: { color: "#fff", fontSize: 28, fontWeight: "800", letterSpacing: 2 },
});
