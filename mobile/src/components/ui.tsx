// Büyük, dokunması kolay temel arayüz parçaları.
import Ionicons from "@expo/vector-icons/Ionicons";
import type { ComponentProps, ReactNode } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, View, type ViewStyle } from "react-native";

import { C, F } from "@/lib/theme";

type Variant = "primary" | "secondary" | "danger";
export type IconName = ComponentProps<typeof Ionicons>["name"];

export function Button({
  title, onPress, variant = "primary", disabled, loading, icon,
}: {
  title: string;
  onPress: () => void;
  variant?: Variant;
  disabled?: boolean;
  loading?: boolean;
  icon?: IconName;
}) {
  const off = disabled || loading;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={title}
      accessibilityState={{ disabled: !!off, busy: !!loading }}
      onPress={off ? undefined : onPress}
      style={({ pressed }) => [
        s.btn,
        variant === "primary" && s.btnPrimary,
        variant === "secondary" && s.btnSecondary,
        variant === "danger" && s.btnDanger,
        pressed && !off && { opacity: 0.85 },
        off && { opacity: 0.5 },
      ]}
    >
      {loading ? (
        <ActivityIndicator color={variant === "secondary" ? C.text : "#fff"} />
      ) : (
        <View style={s.btnRow}>
          {icon ? <Ionicons name={icon} size={22} color={variant === "secondary" ? C.text : "#fff"} /> : null}
          <Text style={[s.btnText, variant === "secondary" && { color: C.text }]}>{title}</Text>
        </View>
      )}
    </Pressable>
  );
}

export function Card({ title, children, style }: { title?: string; children: ReactNode; style?: ViewStyle }) {
  return (
    <View style={[s.card, style]}>
      {/* textTransform:"uppercase" İngilizce kuralla çevirir ("TAKIP"); Türkçe kural: "TAKİP" */}
      {title ? <Text style={s.cardTitle}>{title.toLocaleUpperCase("tr-TR")}</Text> : null}
      {children}
    </View>
  );
}

export function Banner({ kind, children }: { kind: "danger" | "warn" | "ok" | "info"; children: ReactNode }) {
  const bg = { danger: C.dangerBg, warn: C.warnBg, ok: C.okBg, info: C.infoBg }[kind];
  const fg = { danger: C.danger, warn: C.warn, ok: C.ok, info: C.info }[kind];
  return (
    <View style={[s.banner, { backgroundColor: bg, borderColor: fg }]} accessibilityRole="alert">
      <Text style={[s.bannerText, { color: fg }]}>{children}</Text>
    </View>
  );
}

export function Chip({ label, color = C.primary }: { label: string; color?: string }) {
  return (
    <View style={[s.chip, { borderColor: color }]}>
      <Text style={[s.chipText, { color }]}>{label}</Text>
    </View>
  );
}

export const s = StyleSheet.create({
  btn: { minHeight: 56, borderRadius: 14, paddingHorizontal: 20, alignItems: "center", justifyContent: "center" },
  btnPrimary: { backgroundColor: C.primary },
  btnSecondary: { backgroundColor: C.bg, borderWidth: 1.5, borderColor: C.border },
  btnDanger: { backgroundColor: C.primaryDark },
  btnRow: { flexDirection: "row", alignItems: "center", gap: 10 },
  btnText: { color: "#fff", fontSize: F.body, fontWeight: "700" },
  card: { backgroundColor: C.bg, borderWidth: 1, borderColor: C.border, borderRadius: 16, padding: 16, gap: 10 },
  cardTitle: { fontSize: F.small, fontWeight: "700", color: C.muted, letterSpacing: 0.5 },
  banner: { borderWidth: 1, borderRadius: 12, padding: 14 },
  bannerText: { fontSize: F.body, fontWeight: "600", lineHeight: 25 },
  chip: { borderWidth: 1.5, borderRadius: 999, paddingVertical: 6, paddingHorizontal: 12, alignSelf: "flex-start" },
  chipText: { fontSize: F.small, fontWeight: "700" },
});
