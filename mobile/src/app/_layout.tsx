import { Stack } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useCallback, useState } from "react";
import { View } from "react-native";

import Splash from "@/components/Splash";
import { DraftProvider } from "@/lib/draft";
import { QueueProvider } from "@/lib/queue";
import { C, F } from "@/lib/theme";

export default function RootLayout() {
  const [splash, setSplash] = useState(true);
  const done = useCallback(() => setSplash(false), []);
  return (
    <DraftProvider>
     <QueueProvider>
      <View style={{ flex: 1, backgroundColor: C.surface }}>
        <StatusBar style={splash ? "light" : "dark"} />
        <Stack
          screenOptions={{
            headerTitleStyle: { fontSize: F.h3, fontWeight: "700", color: C.text },
            headerTintColor: C.primary,
            contentStyle: { backgroundColor: C.surface },
            headerBackTitle: "Geri",
          }}
        >
          <Stack.Screen name="index" options={{ headerShown: false, title: "Ana sayfa" }} />
          <Stack.Screen name="kontrol" options={{ title: "Bilgileri kontrol edin" }} />
          <Stack.Screen name="tamam" options={{ headerShown: false, title: "Talebiniz alındı", gestureEnabled: false }} />
          <Stack.Screen name="taleplerim" options={{ title: "Taleplerim" }} />
          <Stack.Screen name="ayarlar" options={{ title: "Ayarlar" }} />
        </Stack>
        {splash ? <Splash onDone={done} /> : null}
      </View>
     </QueueProvider>
    </DraftProvider>
  );
}
