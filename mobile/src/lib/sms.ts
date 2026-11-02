// SMS yedeği: internet yokken mesaj + gönderenin GPS'i + harita bağlantısıyla SMS taslağı. Alıcı, ayarlarda girilen
// koordinasyon SMS hattıdır (gerçek sistemde bu hatta gelen SMS, API'nin /sms-gelen ucuyla otomatik talebe dönüşür);
// hat girilmemişse alıcıyı kullanıcı seçer (ör. bir yakını). Uygulama SMS'i kendisi göndermez, taslağı açar.
import AsyncStorage from "@react-native-async-storage/async-storage";
import { Linking, Platform } from "react-native";

import type { Konum } from "./api";
import { APP_NAME } from "./theme";

const LINE_KEY = "smsHatti";

export async function getSmsLine(): Promise<string> {
  return (await AsyncStorage.getItem(LINE_KEY)) ?? "";
}

export async function setSmsLine(n: string): Promise<void> {
  const clean = n.replace(/[^\d+]/g, "");
  if (clean) await AsyncStorage.setItem(LINE_KEY, clean);
  else await AsyncStorage.removeItem(LINE_KEY);
}

export function smsBody(mesaj: string, konum: Konum | null): string {
  const lines = [`${APP_NAME} YARDIM TALEBİ`, mesaj.trim().slice(0, 300)];
  if (konum) {
    const lat = konum.lat.toFixed(5);
    const lon = konum.lon.toFixed(5);
    // "Gönderenin" konumu: mesajdaki yer başka olabilir (başkası için yazılıyor olabilir), sunucu ikisini karşılaştırır
    lines.push(`Gönderenin konumu (GPS): ${lat}, ${lon}`);
    lines.push(`Harita: https://www.openstreetmap.org/?mlat=${lat}&mlon=${lon}#map=17/${lat}/${lon}`);
  }
  lines.push(`Saat: ${new Date().toLocaleString("tr-TR")}`);
  return lines.join("\n");
}

export async function openSms(body: string, to = ""): Promise<boolean> {
  // iOS "sms:NUMARA&body=", Android "sms:NUMARA?body=" bekler
  const url = `sms:${to}${Platform.OS === "ios" ? "&" : "?"}body=${encodeURIComponent(body)}`;
  try {
    await Linking.openURL(url);
    return true;
  } catch {
    return false;
  }
}
