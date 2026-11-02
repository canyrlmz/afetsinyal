// Çoklu dil: Türkçe (asıl), English, العربية. Anahtar Türkçe metnin kendisidir; çevirisi yoksa Türkçe gösterilir.
// Seçilen dil telefonda saklanır, talebe de eklenir (sunucu otomatik bilgilendirmeleri bu dilde yazar).
// Sunucudan gelen metinler (birim adı, öneriler) Türkçe kalır; Türkçe model yalnızca Türkçe mesajı anlar.
import AsyncStorage from "@react-native-async-storage/async-storage";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { STRINGS } from "./strings";

export type Lang = "tr" | "en" | "ar";
export const LANGS: { code: Lang; label: string }[] = [
  { code: "tr", label: "Türkçe" }, { code: "en", label: "English" }, { code: "ar", label: "العربية" },
];
const KEY = "dil";

const DICT: Record<Exclude<Lang, "tr">, Record<string, string>> = { en: {}, ar: {} };
for (const [tr, en, ar] of STRINGS) {
  DICT.en[tr] = en;
  DICT.ar[tr] = ar;
}

let current: Lang = detect();

function detect(): Lang {
  try {
    const loc = Intl.DateTimeFormat().resolvedOptions().locale.toLowerCase();
    if (loc.startsWith("ar")) return "ar";
    if (loc.startsWith("en")) return "en";
  } catch {
    // Intl yoksa Türkçe
  }
  return "tr";
}

/** React dışı kullanım (API istemcisi, hata metinleri): o anki dil. */
export function currentLang(): Lang {
  return current;
}

export function translate(text: string, vars?: Record<string, string | number>, lang: Lang = current): string {
  let out = lang === "tr" ? text : DICT[lang][text] ?? text;
  if (vars) for (const [k, v] of Object.entries(vars)) out = out.split(`{${k}}`).join(String(v));
  return out;
}

interface LangCtx {
  lang: Lang;
  rtl: boolean;
  setLang: (l: Lang) => void;
  t: (text: string, vars?: Record<string, string | number>) => string;
}

const Ctx = createContext<LangCtx | null>(null);

export function LangProvider({ children }: { children: ReactNode }) {
  const [lang, setState] = useState<Lang>(current);

  useEffect(() => {
    AsyncStorage.getItem(KEY).then((v) => {
      if (v === "tr" || v === "en" || v === "ar") {
        current = v;
        setState(v);
      }
    }).catch(() => undefined);
  }, []);

  const setLang = useCallback((l: Lang) => {
    current = l;
    setState(l);
    AsyncStorage.setItem(KEY, l).catch(() => undefined);
  }, []);

  const value = useMemo<LangCtx>(() => ({
    lang, rtl: lang === "ar", setLang, t: (text, vars) => translate(text, vars, lang),
  }), [lang, setLang]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useT() {
  const v = useContext(Ctx);
  if (!v) throw new Error("useT, LangProvider içinde kullanılmalı");
  return v;
}
