// Sesli mesaj: yazamayan / yazmak istemeyen kişi konuşarak anlatır (en fazla 60 sn). Kayıt dinlenip gönderilir;
// GPS konumu ve (izin verildiyse) geri aranma numarası eklenir. Sunucu sesi anlayamaz: talep "Yüksek" öncelikle
// koordinasyon merkezine düşer, görevli dinleyip yönlendirir. İnternet yoksa telefonda sıraya alınır.
import Ionicons from "@expo/vector-icons/Ionicons";
import {
  RecordingPresets, requestRecordingPermissionsAsync, setAudioModeAsync, useAudioPlayer, useAudioPlayerStatus,
  useAudioRecorder, useAudioRecorderState, type RecordingOptions,
} from "expo-audio";
import { router } from "expo-router";
import { useRef, useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";

import { Banner, Button } from "@/components/ui";
import { api, ApiError, type MesajIstegi } from "@/lib/api";
import { quickGps } from "@/lib/gps";
import { useT } from "@/lib/i18n";
import { phoneForRequest } from "@/lib/phone";
import { useQueue } from "@/lib/queue";
import { addSaved } from "@/lib/saved";
import { st } from "@/components/styles";
import { C, F } from "@/lib/theme";

const MAX_SEC = 60;
// Konuşma için yeterli, yüklemesi hızlı: tek kanal, 64 kbps AAC (60 sn ≈ 0,5 MB)
const OPTIONS: RecordingOptions = {
  ...RecordingPresets.HIGH_QUALITY, numberOfChannels: 1, sampleRate: 22050, bitRate: 64000,
};
// Sunucuya giden yazı (görevli Türkçe okur); kullanıcının ekranda gördüğü metin kendi dilinde
const VOICE_TEXT = "Sesli mesaj gönderildi (yazılı açıklama yok); lütfen dinleyin.";

type Phase = "hazir" | "kayit" | "dinle" | "gonderiliyor" | "gonderildi" | "sirada";

async function toBase64(uri: string): Promise<string> {
  const blob = await (await fetch(uri)).blob();
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result).split(",")[1] ?? "");
    r.onerror = () => reject(r.error);
    r.readAsDataURL(blob);
  });
}

export default function Sesli() {
  const { t } = useT();
  const { enqueue } = useQueue();
  const recorder = useAudioRecorder(OPTIONS);
  const rec = useAudioRecorderState(recorder, 250);
  const [uri, setUri] = useState<string | null>(null);
  const player = useAudioPlayer(uri ?? undefined);
  const playing = useAudioPlayerStatus(player).playing;
  const [phase, setPhase] = useState<Phase>("hazir");
  const [kod, setKod] = useState("");
  const [err, setErr] = useState("");
  const seconds = Math.floor((rec.durationMillis ?? 0) / 1000);
  const limit = useRef<ReturnType<typeof setTimeout> | null>(null);

  const start = async () => {
    setErr("");
    const perm = await requestRecordingPermissionsAsync();
    if (!perm.granted) {
      setErr(t("Mikrofon izni verilmedi. Ayarlardan izin verebilir ya da mesajınızı yazabilirsiniz."));
      return;
    }
    await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
    await recorder.prepareToRecordAsync();
    recorder.record();
    setPhase("kayit");
    limit.current = setTimeout(() => stop(), MAX_SEC * 1000);      // 60 sn dolunca kendiliğinden durur
  };

  const stop = async () => {
    if (limit.current) clearTimeout(limit.current);
    limit.current = null;
    await recorder.stop();
    await setAudioModeAsync({ allowsRecording: false, playsInSilentMode: true });
    setUri(recorder.uri);
    setPhase("dinle");
  };

  const listen = () => {
    if (playing) player.pause();
    else {
      player.seekTo(0);
      player.play();
    }
  };

  const send = async () => {
    if (!uri) return;
    setPhase("gonderiliyor");
    setErr("");
    let istek: MesajIstegi;
    try {
      const ext = uri.split("?")[0].split(".").pop()?.toLowerCase();
      istek = {
        mesaj: VOICE_TEXT, ses: await toBase64(uri), ses_turu: ext === "webm" ? "webm" : "m4a",
        konum: (await quickGps(8000)) ?? undefined, telefon: await phoneForRequest(),
      };
    } catch {
      setErr(t("Kayıt okunamadı. Lütfen yeniden kaydedin."));
      setPhase("dinle");
      return;
    }
    try {
      const r = await api.create(istek);
      await addSaved({ kod: r.kod, zaman: Date.now(), ozet: t("Sesli mesaj") });
      setKod(r.kod);
      setPhase("gonderildi");
    } catch (e) {
      if (e instanceof ApiError && [0, 503].includes(e.status)) {
        await enqueue(istek, t("Sesli mesaj"));
        setPhase("sirada");
      } else {
        setErr(e instanceof ApiError ? e.message : t("Gönderilemedi."));
        setPhase("dinle");
      }
    }
  };

  const again = () => {
    player.pause();
    setUri(null);
    setPhase("hazir");
  };

  if (phase === "gonderildi" || phase === "sirada") {
    return (
      <ScrollView contentContainerStyle={st.page}>
        <View style={x.done}>
          <Ionicons name={phase === "gonderildi" ? "checkmark-circle" : "time"} size={64}
                    color={phase === "gonderildi" ? C.ok : C.info} />
          <Text style={st.h1}>
            {phase === "gonderildi" ? t("Sesli mesajınız iletildi") : t("Sesli mesajınız telefonda saklandı")}
          </Text>
          {kod ? <Text style={x.code}>{kod}</Text> : null}
          <Text style={x.body}>
            {phase === "gonderildi"
              ? t("Bir görevli mesajınızı dinleyip ilgili ekibe yönlendirecek. Size Taleplerim’den yazabilir.")
              : t("İnternet yok. Bağlantı gelince otomatik gönderilecek.")}
          </Text>
        </View>
        <Button title={t("Taleplerim")} icon="document-text-outline" onPress={() => router.replace("/taleplerim")} />
        <Button title={t("Ana sayfa")} variant="secondary" onPress={() => router.replace("/")} />
      </ScrollView>
    );
  }

  return (
    <ScrollView contentContainerStyle={st.page}>
      <Text style={x.body}>
        {t("Ne olduğunu ve nerede olduğunuzu anlatın (en fazla 60 saniye). Bir görevli dinleyip ilgili ekibe yönlendirir.")}
      </Text>

      <Pressable onPress={phase === "kayit" ? stop : phase === "hazir" ? start : undefined}
                 accessibilityRole="button" disabled={phase !== "hazir" && phase !== "kayit"}
                 accessibilityLabel={phase === "kayit" ? t("Kaydı durdur") : t("Kaydı başlat")}
                 style={({ pressed }) => [x.mic, phase === "kayit" && x.micOn, pressed && { opacity: 0.85 },
                                          phase !== "hazir" && phase !== "kayit" && { opacity: 0.4 }]}>
        <Ionicons name={phase === "kayit" ? "stop" : "mic"} size={64} color="#fff" />
      </Pressable>
      <Text style={x.timer}>
        {phase === "kayit"
          ? `${t("Kaydediliyor")} · 0:${String(seconds).padStart(2, "0")} / 1:00`
          : phase === "hazir" ? t("Kayda başlamak için dokunun") : `0:${String(seconds).padStart(2, "0")}`}
      </Text>

      {err ? <Banner kind="warn">{err}</Banner> : null}

      {phase === "dinle" || phase === "gonderiliyor" ? (
        <>
          <Button title={playing ? t("Durdur") : t("Dinle")} icon={playing ? "pause" : "play"} variant="secondary"
                  onPress={listen} />
          <Button title={t("Gönder")} icon="send" onPress={send} loading={phase === "gonderiliyor"} />
          <Button title={t("Yeniden kaydet")} icon="refresh" variant="secondary" onPress={again}
                  disabled={phase === "gonderiliyor"} />
          <Text style={st.hint}>{t("Konumunuz GPS ile eklenir.")}</Text>
        </>
      ) : null}
    </ScrollView>
  );
}

const x = StyleSheet.create({
  body: { fontSize: F.body, color: C.text, lineHeight: 25, textAlign: "center" },
  mic: {
    alignSelf: "center", width: 160, height: 160, borderRadius: 80, backgroundColor: C.primary, alignItems: "center",
    justifyContent: "center", marginVertical: 12,
  },
  micOn: { backgroundColor: "#7F1D1D", borderWidth: 6, borderColor: "#FCA5A5" },
  timer: { fontSize: F.h3, fontWeight: "700", color: C.text, textAlign: "center" },
  done: { alignItems: "center", gap: 10, paddingVertical: 12 },
  code: { fontSize: 32, fontWeight: "800", color: C.text, letterSpacing: 2 },
});
