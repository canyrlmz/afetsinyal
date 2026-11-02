// İnternetsiz kuyruk: gönderilemeyen talepler telefonda saklanır, bağlantı gelince kendiliğinden gönderilir.
// Tetikleyiciler: açılış, bağlantının geri gelmesi (expo-network), uygulamanın öne gelmesi, kuyruk doluyken 20 sn'de bir.
import AsyncStorage from "@react-native-async-storage/async-storage";
import * as Network from "expo-network";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { AppState } from "react-native";

import { api, ApiError, type MesajIstegi } from "./api";
import { addSaved } from "./saved";

const KEY = "kuyruk";
const RETRY_MS = 20000;

export interface Pending {
  id: string;
  zaman: number;
  istek: MesajIstegi;
  ozet: string;
  hata?: string;               // sunucu reddettiyse (ör. konum eksik) kullanıcıya gösterilir
}

interface QueueCtx {
  items: Pending[];
  sent: string[];              // bu oturumda kuyruktan gönderilen takip kodları (bildirim için)
  flushing: boolean;
  enqueue: (istek: MesajIstegi, ozet: string) => Promise<void>;
  flush: () => Promise<void>;
  clearSent: () => void;
}

const Ctx = createContext<QueueCtx | null>(null);

async function load(): Promise<Pending[]> {
  try {
    const raw = await AsyncStorage.getItem(KEY);
    return raw ? (JSON.parse(raw) as Pending[]) : [];
  } catch {
    return [];
  }
}

async function save(items: Pending[]) {
  await AsyncStorage.setItem(KEY, JSON.stringify(items));
}

export function QueueProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Pending[]>([]);
  const [sent, setSent] = useState<string[]>([]);
  const [flushing, setFlushing] = useState(false);
  const busy = useRef(false);

  const flush = useCallback(async () => {
    if (busy.current) return;
    busy.current = true;
    setFlushing(true);
    try {
      const list = await load();
      const keep: Pending[] = [];
      let stop = false;
      for (const p of list) {
        if (stop) { keep.push(p); continue; }
        try {
          const t = await api.create(p.istek);
          await addSaved({ kod: t.kod, zaman: p.zaman, ozet: t.adres || p.ozet });
          setSent((s) => [...s, t.kod]);
        } catch (e) {
          // Bağlantı yok / sistem hazırlanıyor / sınır: sonra yeniden dene. Diğer red: hatayı göster, sakla.
          if (e instanceof ApiError && [0, 429, 503].includes(e.status)) stop = true;
          keep.push(e instanceof ApiError && ![0, 429, 503].includes(e.status) ? { ...p, hata: e.message } : p);
        }
      }
      // Gönderim sürerken eklenen talepler kaybolmasın: depoyu yeniden oku, yeni gelenleri koru
      const latest = await load();
      const merged = [...keep, ...latest.filter((x) => !list.some((l) => l.id === x.id))];
      await save(merged);
      setItems(merged);
    } finally {
      busy.current = false;
      setFlushing(false);
    }
  }, []);

  const enqueue = useCallback(async (istek: MesajIstegi, ozet: string) => {
    const p: Pending = { id: `${Date.now()}-${Math.random().toString(16).slice(2, 8)}`, zaman: Date.now(), istek, ozet };
    const next = [...(await load()), p];
    await save(next);
    setItems(next);
  }, []);

  useEffect(() => {
    load().then(setItems).then(() => flush());
    const net = Network.addNetworkStateListener((s) => { if (s.isConnected) flush(); });
    const app = AppState.addEventListener("change", (st) => { if (st === "active") flush(); });
    return () => { net.remove(); app.remove(); };
  }, [flush]);

  useEffect(() => {
    if (!items.length) return;
    const t = setInterval(flush, RETRY_MS);
    return () => clearInterval(t);
  }, [items.length, flush]);

  const value = useMemo(() => ({ items, sent, flushing, enqueue, flush, clearSent: () => setSent([]) }),
    [items, sent, flushing, enqueue, flush]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useQueue() {
  const v = useContext(Ctx);
  if (!v) throw new Error("useQueue, QueueProvider içinde kullanılmalı");
  return v;
}
