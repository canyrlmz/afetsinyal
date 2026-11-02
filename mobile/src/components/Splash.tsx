// Açılış ekranı: uygulama adı harf harf yazılır, alt başlık belirir, ekran yumuşakça kaybolur (~2,4 sn).
// "Hareketi azalt" açık kullanıcılarda yazı tek seferde gösterilir ve süre kısalır.
import Ionicons from "@expo/vector-icons/Ionicons";
import { useEffect, useState } from "react";
import { AccessibilityInfo, Animated, Easing, StyleSheet, Text, View } from "react-native";

import { useT } from "@/lib/i18n";
import { APP_NAME, APP_TAGLINE, C } from "@/lib/theme";

const LETTER_MS = 90;

export default function Splash({ onDone }: { onDone: () => void }) {
  const { t } = useT();
  const [shown, setShown] = useState(0);
  const [cursor, setCursor] = useState(true);
  // Animasyon değerleri bir kez oluşturulur (useRef(...).current render sırasında okunduğu için lint uyarır)
  const [fade] = useState(() => new Animated.Value(1));
  const [tagline] = useState(() => new Animated.Value(0));
  const [logo] = useState(() => new Animated.Value(0.6));
  const [rise] = useState(() => tagline.interpolate({ inputRange: [0, 1], outputRange: [8, 0] }));

  useEffect(() => {
    let cancelled = false;
    const timers: ReturnType<typeof setTimeout>[] = [];
    const after = (ms: number, fn: () => void) => timers.push(setTimeout(() => !cancelled && fn(), ms));

    const finish = (delay: number) =>
      after(delay, () =>
        Animated.timing(fade, { toValue: 0, duration: 350, useNativeDriver: true }).start(() => onDone()));

    AccessibilityInfo.isReduceMotionEnabled().then((reduce) => {
      if (cancelled) return;
      if (reduce) {
        setShown(APP_NAME.length);
        tagline.setValue(1);
        logo.setValue(1);
        finish(900);
        return;
      }
      Animated.spring(logo, { toValue: 1, friction: 5, useNativeDriver: true }).start();
      for (let i = 1; i <= APP_NAME.length; i++) after(250 + i * LETTER_MS, () => setShown(i));
      const typed = 250 + APP_NAME.length * LETTER_MS;
      after(typed + 120, () =>
        Animated.timing(tagline, { toValue: 1, duration: 450, easing: Easing.out(Easing.quad), useNativeDriver: true })
          .start());
      finish(typed + 1100);
    });
    const blink = setInterval(() => setCursor((c) => !c), 450);
    return () => {
      cancelled = true;
      timers.forEach(clearTimeout);
      clearInterval(blink);
    };
  }, [fade, logo, onDone, tagline]);

  return (
    <Animated.View style={[st.root, { opacity: fade }]} accessibilityLabel={`${APP_NAME}. ${t(APP_TAGLINE)}`}>
      <Animated.View style={[st.mark, { transform: [{ scale: logo }] }]}>
        <Ionicons name="pulse" size={44} color="#fff" />
      </Animated.View>
      <View style={st.row}>
        <Text style={st.name}>{APP_NAME.slice(0, shown)}</Text>
        <Text style={[st.name, st.cursor, { opacity: cursor ? 1 : 0 }]}>|</Text>
      </View>
      <Animated.Text style={[st.tag, { opacity: tagline, transform: [{ translateY: rise }] }]}>
        {t(APP_TAGLINE)}
      </Animated.Text>
    </Animated.View>
  );
}

const st = StyleSheet.create({
  root: {
    position: "absolute", top: 0, left: 0, right: 0, bottom: 0, zIndex: 100, backgroundColor: C.primaryDark,
    alignItems: "center", justifyContent: "center", gap: 18, padding: 24,
  },
  mark: {
    width: 84, height: 84, borderRadius: 24, backgroundColor: "rgba(255,255,255,0.14)",
    borderWidth: 2, borderColor: "rgba(255,255,255,0.35)", alignItems: "center", justifyContent: "center",
  },
  row: { flexDirection: "row", alignItems: "center", minHeight: 52 },
  name: { fontSize: 42, fontWeight: "800", color: "#fff", letterSpacing: 0.5 },
  cursor: { fontWeight: "300", marginLeft: 2 },
  tag: { fontSize: 17, color: "rgba(255,255,255,0.9)", textAlign: "center", lineHeight: 24, maxWidth: 300 },
});
