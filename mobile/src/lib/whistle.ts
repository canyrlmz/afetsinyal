// Enkaz düdüğü: yüksek perdeli (≈3 kHz) üçlü düdük sesi (uluslararası tehlike işareti) + titreşim. Telefon sessiz
// moddayken de çalar. Pil enkazda en değerli şey: 10 sn çalar, 20 sn susar, "Durdur"a basılana kadar sürer.
// Ses dosyası scripts/build_whistle.py ile üretilir.
import { createAudioPlayer, setAudioModeAsync, type AudioPlayer } from "expo-audio";
import { useCallback, useEffect, useRef, useState } from "react";
import { Vibration } from "react-native";

const SOURCE = require("../../assets/sounds/duduk.wav");
export const ON_MS = 10000;
export const OFF_MS = 20000;
const VIBRATION = [0, 400, 200, 400, 200, 400, 800];     // düdük kalıbıyla aynı ritim

export function useWhistle() {
  const player = useRef<AudioPlayer | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [on, setOn] = useState(false);              // düdük modu açık mı
  const [sounding, setSounding] = useState(false);  // şu an ses çıkıyor mu (döngünün çalma kısmı)

  const clear = () => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
  };

  const start = useCallback(async () => {
    // Çal / sus döngüsü: her aşama bir sonrakini zamanlar ("Durdur" zamanlayıcıyı siler)
    const cycle = (play: boolean) => {
      const p = player.current;
      if (!p) return;
      if (play) {
        p.seekTo(0).catch(() => undefined);
        p.play();
        Vibration.vibrate(VIBRATION, true);
      } else {
        p.pause();
        Vibration.cancel();
      }
      setSounding(play);
      timer.current = setTimeout(() => cycle(!play), play ? ON_MS : OFF_MS);
    };
    try {
      await setAudioModeAsync({ playsInSilentMode: true, interruptionMode: "doNotMix" });
    } catch {
      // ses modu ayarlanamazsa yine de çalmayı dene
    }
    if (!player.current) {
      player.current = createAudioPlayer(SOURCE);
      player.current.loop = true;
      player.current.volume = 1;
    }
    clear();
    setOn(true);
    cycle(true);
  }, []);

  const stop = useCallback(() => {
    clear();
    player.current?.pause();
    Vibration.cancel();
    setOn(false);
    setSounding(false);
  }, []);

  useEffect(() => () => {                               // ekrandan çıkınca ses ve titreşim kesilsin
    clear();
    Vibration.cancel();
    player.current?.remove();
    player.current = null;
  }, []);

  return { on, sounding, start, stop };
}
