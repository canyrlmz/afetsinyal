// İnternet yokken: talebi kuyruğa al (bağlantı gelince otomatik gider) veya SMS taslağı aç. Cihazın GPS'i
// (internetsiz çalışır) "cihaz konumu" olarak eklenir: mesajdaki yeri ezmez, sunucu karşılaştırır.
import Ionicons from "@expo/vector-icons/Ionicons";
import { useEffect, useState } from "react";
import { StyleSheet, Text, View } from "react-native";

import { Banner, Button } from "@/components/ui";
import type { AdresSecimi, Konum } from "@/lib/api";
import { quickGps } from "@/lib/gps";
import { useT } from "@/lib/i18n";
import { useQueue } from "@/lib/queue";
import { getSmsLine, openSms, smsBody } from "@/lib/sms";
import { C, F } from "@/lib/theme";

export default function OfflineOptions({ mesaj, konum, adres, onQueued }: {
  mesaj: string;
  konum: Konum | null;            // kullanıcının onayladığı konum (varsa)
  adres: AdresSecimi | null;
  onQueued: () => void;
}) {
  const { enqueue } = useQueue();
  const { t } = useT();
  const [busy, setBusy] = useState<"" | "kuyruk" | "sms">("");
  const [note, setNote] = useState("");
  const [line, setLine] = useState("");

  useEffect(() => { getSmsLine().then(setLine); }, []);

  const queue = async () => {
    setBusy("kuyruk");
    const device = konum ? null : await quickGps();
    await enqueue({ mesaj, konum: konum ?? undefined, adres: adres ?? undefined, cihaz_konumu: device ?? undefined },
                  mesaj.slice(0, 60));
    setBusy("");
    onQueued();
  };

  const sms = async () => {
    setBusy("sms");
    const ok = await openSms(smsBody(mesaj, konum ?? (await quickGps())), line);
    setBusy("");
    if (!ok) setNote(t("Bu cihazda SMS uygulaması açılamadı."));
  };

  return (
    <View style={x.box} accessibilityRole="alert">
      <View style={x.head}>
        <Ionicons name="cloud-offline" size={24} color={C.warn} />
        <Text style={x.title}>{t("İnternet bağlantısı yok")}</Text>
      </View>
      <Text style={x.text}>
        {t("Talebiniz kaybolmaz. Telefonunuza kaydedip bağlantı gelince otomatik gönderebilir ya da SMS ile "
           + "iletebilirsiniz. Bulunduğunuz yer GPS ile eklenir (internet gerekmez).")}
      </Text>
      <Button title={t("Bağlantı gelince otomatik gönder")} icon="time-outline" onPress={queue}
              loading={busy === "kuyruk"}
              disabled={busy === "sms"} />
      <Button title={t("SMS ile gönder")} icon="chatbox-ellipses-outline" variant="secondary" onPress={sms}
              loading={busy === "sms"} disabled={busy === "kuyruk"} />
      <Text style={x.hint}>
        {line
          ? t("SMS koordinasyon hattına ({line}) gider ve otomatik talebe dönüşür.", { line })
          : t("Koordinasyon SMS hattı ayarlanmamış: SMS uygulamasında alıcıyı siz seçin (ör. bir yakınınız). "
              + "Hat numarası Ayarlar’dan girilir.")}
      </Text>
      {note ? <Banner kind="warn">{note}</Banner> : null}
    </View>
  );
}

const x = StyleSheet.create({
  box: { backgroundColor: C.warnBg, borderRadius: 16, padding: 16, gap: 10, borderWidth: 1, borderColor: "#FDE68A" },
  head: { flexDirection: "row", alignItems: "center", gap: 10 },
  title: { fontSize: F.body, fontWeight: "800", color: C.warn },
  text: { fontSize: F.small, color: C.text, lineHeight: 21 },
  hint: { fontSize: 13, color: C.muted, lineHeight: 18 },
});
