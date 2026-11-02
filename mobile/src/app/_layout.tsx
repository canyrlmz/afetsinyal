import { Stack } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useCallback, useState } from "react";
import { View } from "react-native";

import Splash from "@/components/Splash";
import { DraftProvider } from "@/lib/draft";
import { LangProvider, useT } from "@/lib/i18n";
import { QueueProvider } from "@/lib/queue";
import { C, F } from "@/lib/theme";

const DARK_HEADER = { headerStyle: { backgroundColor: "#0F172A" }, headerTintColor: "#fff",
                      headerTitleStyle: { color: "#fff" } };

function Screens({ splash }: { splash: boolean }) {
  const { t } = useT();
  return (
    <>
      <StatusBar style={splash ? "light" : "dark"} />
      <Stack
        screenOptions={{
          headerTitleStyle: { fontSize: F.h3, fontWeight: "700", color: C.text },
          headerTintColor: C.primary,
          contentStyle: { backgroundColor: C.surface },
          headerBackTitle: t("Geri"),
        }}
      >
        <Stack.Screen name="index" options={{ headerShown: false, title: t("Ana sayfa") }} />
        <Stack.Screen name="kontrol" options={{ title: t("Bilgileri kontrol edin") }} />
        <Stack.Screen name="tamam" options={{ headerShown: false, title: t("Talebiniz alındı"), gestureEnabled: false }} />
        <Stack.Screen name="taleplerim" options={{ title: t("Taleplerim") }} />
        <Stack.Screen name="ayarlar" options={{ title: t("Ayarlar") }} />
        <Stack.Screen name="sos" options={{ headerShown: false, title: "SOS" }} />
        <Stack.Screen name="duduk" options={{ title: t("Enkaz düdüğü"), ...DARK_HEADER }} />
        <Stack.Screen name="sesli" options={{ title: t("Sesli mesaj") }} />
      </Stack>
    </>
  );
}

export default function RootLayout() {
  const [splash, setSplash] = useState(true);
  const done = useCallback(() => setSplash(false), []);
  return (
    <LangProvider>
     <DraftProvider>
      <QueueProvider>
       <View style={{ flex: 1, backgroundColor: C.surface }}>
         <Screens splash={splash} />
         {splash ? <Splash onDone={done} /> : null}
       </View>
      </QueueProvider>
     </DraftProvider>
    </LangProvider>
  );
}
