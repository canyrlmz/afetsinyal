// Afet Yardım API istemcisi (api/main.py ile aynı sözleşme).
import AsyncStorage from "@react-native-async-storage/async-storage";
import Constants from "expo-constants";
import * as Network from "expo-network";
import { Platform } from "react-native";

import { currentLang, translate } from "./i18n";

export type KonumKaynagi = "gps" | "harita";

export interface Konum {
  lat: number;
  lon: number;
  kaynak: KonumKaynagi;
}

export interface AdresSecimi {
  il: string;
  ilce?: string;
  detay?: string;
}

export interface MesajIstegi {
  mesaj: string;
  konum?: Konum;              // kullanıcının onayladığı konum (GPS düğmesi / haritada işaret): esas alınır
  adres?: AdresSecimi;
  cihaz_konumu?: Konum;       // cihazın kendi GPS'i: mesajdaki yeri ezmez, sunucu karar verir
  sos?: boolean;              // SOS düğmesi: konumsuz da kaydedilir, Kritik
  telefon?: string;           // "ekipler beni arayabilir" dendiyse geri aranma numarası
  ses?: string;               // sesli mesaj (base64); konumsuz da kaydedilir, görevli dinler
  ses_turu?: "m4a" | "webm";
  dil?: "tr" | "en" | "ar";   // uygulama dili: otomatik bilgilendirmeler bu dilde gelir (verilmezse o anki dil)
}

export type Uyari = "konum_bulunamadi" | "konum_kaba" | "harita_erisilemedi";

export interface Analiz {
  ihtiyaclar: string[];
  acil: boolean;
  olasilik: number;
  oncelik: "Kritik" | "Yüksek" | "Normal" | "İncelenecek";
  birim: string;
  diger_birimler: string[];
  adres: string;
  il: string;
  ilce: string;
  lat: number | null;
  lon: number | null;
  konum_duzeyi: string;
  konum_kesin: boolean;
  ozet: string;
  uyarilar: Uyari[];
  notlar: string[];
  gonderen_uzakta: boolean;
  oneriler: string[];          // duruma özel güvenlik önerileri (yangın, sel, gaz kaçağı …)
}

export interface Talep {
  kod: string;
  yeni: boolean;
  durum: string;
  oncelik: string;
  birim: string;
  adres: string;
  bildirim: number;
}

export interface YazismaMesaji {
  zaman: string;
  yon: "merkez" | "vatandas";
  metin: string;
}

export interface TalepDurumu {
  kod: string;
  durum: string;
  birim: string;
  adres: string;
  guncelleme: string;
  olay_bildirim: number;
  mesajlar: YazismaMesaji[];
  telefon_var: boolean;
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

const API_URL_KEY = "apiUrl";
const DEVICE_KEY = "cihazKimligi";

/** Bu kurulum için rastgele kimlik (kişisel veri değil): API aynı cihazdan kısa sürede çok talebi sınırlar. */
export async function deviceId(): Promise<string> {
  const saved = await AsyncStorage.getItem(DEVICE_KEY);
  if (saved) return saved;
  const id = Array.from({ length: 32 }, () => Math.floor(Math.random() * 16).toString(16)).join("");
  await AsyncStorage.setItem(DEVICE_KEY, id);
  return id;
}
const PORT = (Constants.expoConfig?.extra as { apiPort?: number } | undefined)?.apiPort ?? 8765;

/** Geliştirmede API, Expo sunucusunu çalıştıran bilgisayarda: telefon o bilgisayarın IP'sini zaten biliyor. */
export function defaultApiUrl(): string {
  if (Platform.OS === "web" && typeof window !== "undefined") {
    // Geliştirmede (Expo, 8081) API ayrı portta; derlenmiş web sürümünü API kendisi sunar (aynı adres, ör. tünel)
    return window.location.port === "8081"
      ? `${window.location.protocol}//${window.location.hostname}:${PORT}`
      : window.location.origin;
  }
  const host = Constants.expoConfig?.hostUri?.split(":")[0];
  return `http://${host || "127.0.0.1"}:${PORT}`;
}

export async function getApiUrl(): Promise<string> {
  return (await AsyncStorage.getItem(API_URL_KEY)) || defaultApiUrl();
}

export async function setApiUrl(url: string | null): Promise<void> {
  if (url && url.trim()) await AsyncStorage.setItem(API_URL_KEY, url.trim().replace(/\/+$/, ""));
  else await AsyncStorage.removeItem(API_URL_KEY);
}

function detailText(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return translate("Gönderilen bilgiler geçersiz. Lütfen mesajınızı kontrol edin.");
  return translate("Beklenmeyen bir hata oluştu.");
}

const OFFLINE = "İnternet bağlantısı yok.";       // ApiError metinleri o anki dile çevrilir

async function request<T>(path: string, init?: RequestInit, timeoutMs = 15000): Promise<T> {
  // Bağlantı yoksa isteği hiç atma: zaman aşımını (15 sn) beklemeden hemen "internet yok" de
  try {
    const net = await Network.getNetworkStateAsync();
    if (net.isConnected === false || net.isInternetReachable === false) throw new ApiError(0, translate(OFFLINE));
  } catch (e) {
    if (e instanceof ApiError) throw e;             // ağ durumu okunamazsa yine de dene
  }
  const base = await getApiUrl();
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  let res: Response;
  try {
    res = await fetch(`${base}/api/v1${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
      signal: ctrl.signal,
    });
  } catch {
    throw new ApiError(0, translate("Sunucuya ulaşılamadı. İnternet bağlantınızı kontrol edin."));
  } finally {
    clearTimeout(timer);
  }
  if (!res.ok) {
    let detail: unknown;
    try {
      detail = (await res.json()).detail;
    } catch {
      detail = undefined;
    }
    if (res.status === 503) {
      throw new ApiError(503, translate("Sistem hazırlanıyor, birkaç saniye sonra tekrar deneyin."));
    }
    if (res.status === 429) throw new ApiError(429, translate("Çok fazla deneme yapıldı. Lütfen biraz bekleyin."));
    throw new ApiError(res.status, detailText(detail));
  }
  return (await res.json()) as T;
}

export const api = {
  health: () => request<{ durum: string; surum: string }>("/saglik", undefined, 5000),
  analyze: (body: MesajIstegi) => request<Analiz>("/analiz", { method: "POST", body: JSON.stringify(body) }),
  create: async (body: MesajIstegi) => request<Talep>("/talepler", {
    method: "POST", body: JSON.stringify({ dil: currentLang(), ...body }),
    headers: { "X-Cihaz-Kimligi": await deviceId() },
  }, body.ses ? 60000 : 15000),                    // ses yüklemesi yavaş ağda uzun sürebilir
  // Cihaz kimliği gönderilir: koordinasyon merkeziyle yazışmayı yalnızca talebi gönderen telefon görür
  status: async (kod: string) => request<TalepDurumu>(`/talepler/${encodeURIComponent(kod.trim().toUpperCase())}`, {
    headers: { "X-Cihaz-Kimligi": await deviceId() },
  }),
  // Taleplerim: birden çok talep tek istekte (her biri ayrı sorulursa sunucunun istek sınırı dolar)
  statuses: async (kodlar: string[]) => request<Record<string, TalepDurumu>>("/talepler/durumlar", {
    method: "POST", body: JSON.stringify({ kodlar: kodlar.slice(0, 30) }),
    headers: { "X-Cihaz-Kimligi": await deviceId() },
  }),
  removePhone: async (kod: string) => request<TalepDurumu>(
    `/talepler/${encodeURIComponent(kod.trim().toUpperCase())}/telefon`, {
      method: "DELETE", headers: { "X-Cihaz-Kimligi": await deviceId() },
    }),
  reply: async (kod: string, metin: string) => request<TalepDurumu>(
    `/talepler/${encodeURIComponent(kod.trim().toUpperCase())}/mesajlar`, {
      method: "POST", body: JSON.stringify({ metin }), headers: { "X-Cihaz-Kimligi": await deviceId() },
    }),
};
