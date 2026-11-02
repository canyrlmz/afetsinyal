// Bu telefondan gönderilen taleplerin kodları (kullanıcı kodu not etmek zorunda kalmasın).
import AsyncStorage from "@react-native-async-storage/async-storage";

const KEY = "taleplerim";

export interface SavedRequest {
  kod: string;
  zaman: number;
  ozet: string;
}

export async function loadSaved(): Promise<SavedRequest[]> {
  try {
    const raw = await AsyncStorage.getItem(KEY);
    return raw ? (JSON.parse(raw) as SavedRequest[]) : [];
  } catch {
    return [];
  }
}

export async function addSaved(item: SavedRequest): Promise<void> {
  const list = (await loadSaved()).filter((x) => x.kod !== item.kod);
  await AsyncStorage.setItem(KEY, JSON.stringify([item, ...list].slice(0, 20)));
}
