// "Ekipler beni arayabilir": isteğe bağlı geri aranma numarası. Telefonda saklanır; yalnızca kullanıcı izin
// verdiğinde talebe eklenir ve yalnızca koordinasyon merkezindeki görevliler görür.
import AsyncStorage from "@react-native-async-storage/async-storage";

const KEY = "geriArama";

export interface CallBack {
  izin: boolean;
  telefon: string;
}

export async function getCallBack(): Promise<CallBack> {
  try {
    const raw = await AsyncStorage.getItem(KEY);
    return raw ? (JSON.parse(raw) as CallBack) : { izin: false, telefon: "" };
  } catch {
    return { izin: false, telefon: "" };
  }
}

export async function setCallBack(v: CallBack): Promise<void> {
  await AsyncStorage.setItem(KEY, JSON.stringify({ izin: v.izin, telefon: cleanPhone(v.telefon) }));
}

export function cleanPhone(t: string): string {
  return t.replace(/[^\d+]/g, "");
}

export function validPhone(t: string): boolean {
  return /^\+?\d{10,15}$/.test(cleanPhone(t));
}

/** Talebe eklenecek numara: izin varsa ve geçerliyse. */
export async function phoneForRequest(): Promise<string | undefined> {
  const cb = await getCallBack();
  return cb.izin && validPhone(cb.telefon) ? cleanPhone(cb.telefon) : undefined;
}
