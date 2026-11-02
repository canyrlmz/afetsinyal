import { Link, Stack } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { Pressable, Text } from "react-native";

import { DraftProvider } from "@/lib/draft";
import { C, F } from "@/lib/theme";

export default function RootLayout() {
  return (
    <DraftProvider>
      <StatusBar style="dark" />
      <Stack
        screenOptions={{
          headerTitleStyle: { fontSize: F.h3, fontWeight: "700", color: C.text },
          headerTintColor: C.primary,
          contentStyle: { backgroundColor: C.surface },
          headerBackTitle: "Geri",
        }}
      >
        <Stack.Screen
          name="index"
          options={{
            title: "Afet Yardım",
            headerRight: () => (
              <Link href="/taleplerim" asChild>
                <Pressable accessibilityRole="link" hitSlop={12}>
                  <Text style={{ color: C.primary, fontSize: F.body, fontWeight: "700" }}>Taleplerim</Text>
                </Pressable>
              </Link>
            ),
          }}
        />
        <Stack.Screen name="kontrol" options={{ title: "Bilgileri kontrol edin" }} />
        <Stack.Screen name="tamam" options={{ title: "Talebiniz alındı", headerBackVisible: false, gestureEnabled: false }} />
        <Stack.Screen name="taleplerim" options={{ title: "Taleplerim" }} />
      </Stack>
    </DraftProvider>
  );
}
