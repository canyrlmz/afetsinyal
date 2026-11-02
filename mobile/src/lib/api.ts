// Afet Yardım API istemcisi (api/main.py ile aynı sözleşme).
import AsyncStorage from "@react-native-async-storage/async-storage";
import Constants from "expo-constants";
import { Platform } from "react-native";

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
  konum?: Konum;
  adres?: AdresSecimi;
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

export interface TalepDurumu {
  kod: string;
  durum: string;
  birim: string;
  adres: string;
  guncelleme: string;
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

const API_URL_KEY = "apiUrl";
const PORT = (Constants.expoConfig?.extra as { apiPort?: number } | undefined)?.apiPort ?? 8765;

/** Geliştirmede API, Expo sunucusunu çalıştıran bilgisayarda: telefon o bilgisayarın IP'sini zaten biliyor. */
export function defaultApiUrl(): string {
  if (Platform.OS === "web" && typeof window !== "undefined") {
    return `${window.location.protocol}//${window.location.hostname}:${PORT}`;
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
  if (Array.isArray(detail)) return "Gönderilen bilgiler geçersiz. Lütfen mesajınızı kontrol edin.";
  return "Beklenmeyen bir hata oluştu.";
}

async function request<T>(path: string, init?: RequestInit, timeoutMs = 25000): Promise<T> {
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
    throw new ApiError(0, "Sunucuya ulaşılamadı. İnternet bağlantınızı kontrol edin.");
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
    if (res.status === 503) throw new ApiError(503, "Sistem hazırlanıyor, birkaç saniye sonra tekrar deneyin.");
    if (res.status === 429) throw new ApiError(429, "Çok fazla deneme yapıldı. Lütfen biraz bekleyin.");
    throw new ApiError(res.status, detailText(detail));
  }
  return (await res.json()) as T;
}

export const api = {
  health: () => request<{ durum: string; surum: string }>("/saglik", undefined, 5000),
  analyze: (body: MesajIstegi) => request<Analiz>("/analiz", { method: "POST", body: JSON.stringify(body) }),
  create: (body: MesajIstegi) => request<Talep>("/talepler", { method: "POST", body: JSON.stringify(body) }),
  status: (kod: string) => request<TalepDurumu>(`/talepler/${encodeURIComponent(kod.trim().toUpperCase())}`),
};
