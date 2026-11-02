// Ekranların ortak sayfa stilleri.
import { StyleSheet } from "react-native";

import { C, F } from "@/lib/theme";

export const st = StyleSheet.create({
  page: { padding: 20, gap: 16, maxWidth: 640, width: "100%", alignSelf: "center" },
  h1: { fontSize: F.h1, fontWeight: "800", color: C.text },
  lead: { fontSize: F.body + 1, color: C.text, lineHeight: 27 },
  label: { fontSize: F.body, fontWeight: "700", color: C.text, marginTop: 4 },
  input: {
    minHeight: 160, backgroundColor: C.bg, borderWidth: 1.5, borderColor: C.border, borderRadius: 14, padding: 14,
    fontSize: F.body, color: C.text, lineHeight: 25,
  },
  hint: { fontSize: F.small, color: C.muted, lineHeight: 21 },
  foot: { fontSize: 13, color: C.muted, textAlign: "center", marginTop: 8 },
});
