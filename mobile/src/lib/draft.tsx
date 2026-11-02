// Ekranlar arasında paylaşılan taslak talep (mesaj → kontrol → gönderildi).
import { createContext, useContext, useMemo, useState, type ReactNode } from "react";

import type { AdresSecimi, Analiz, Konum, Talep } from "./api";

interface Draft {
  mesaj: string;
  analiz: Analiz | null;
  konum: Konum | null;          // kullanıcının onayladığı konum
  cihazKonumu: Konum | null;    // cihazın kendi GPS'i (onaysız; mesajdaki yeri ezmez)
  adres: AdresSecimi | null;
  sonuc: Talep | null;
}

const EMPTY: Draft = { mesaj: "", analiz: null, konum: null, cihazKonumu: null, adres: null, sonuc: null };

const Ctx = createContext<{ draft: Draft; update: (p: Partial<Draft>) => void; reset: () => void } | null>(null);

export function DraftProvider({ children }: { children: ReactNode }) {
  const [draft, setDraft] = useState<Draft>(EMPTY);
  const value = useMemo(
    () => ({
      draft,
      update: (p: Partial<Draft>) => setDraft((d) => ({ ...d, ...p })),
      reset: () => setDraft(EMPTY),
    }),
    [draft],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useDraft() {
  const v = useContext(Ctx);
  if (!v) throw new Error("useDraft, DraftProvider içinde kullanılmalı");
  return v;
}
