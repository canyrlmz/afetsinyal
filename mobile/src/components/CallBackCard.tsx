// "Ekipler beni arayabilir": isteğe bağlı geri aranma numarası. Değişince telefonda saklanır; talep gönderilirken
// izin açıksa eklenir (lib/phone.ts). Numara yalnızca koordinasyon merkezindeki görevlilere gösterilir.
import Ionicons from "@expo/vector-icons/Ionicons";
import { useEffect, useState } from "react";
import { StyleSheet, Switch, Text, TextInput, View } from "react-native";

import { useT } from "@/lib/i18n";
import { getCallBack, setCallBack, validPhone } from "@/lib/phone";
import { C, F } from "@/lib/theme";

export default function CallBackCard() {
  const { t } = useT();
  const [izin, setIzin] = useState(false);
  const [telefon, setTelefon] = useState("");

  useEffect(() => {
    getCallBack().then((v) => { setIzin(v.izin); setTelefon(v.telefon); });
  }, []);

  const toggle = (v: boolean) => {
    setIzin(v);
    setCallBack({ izin: v, telefon });
  };
  const change = (v: string) => {
    setTelefon(v);
    setCallBack({ izin, telefon: v });
  };
  const bad = izin && telefon.trim().length > 0 && !validPhone(telefon);

  return (
    <View style={x.box}>
      <View style={x.row}>
        <Ionicons name="call-outline" size={22} color={C.text} />
        <Text style={x.title} nativeID="geriAramaLabel">{t("Ekipler beni arayabilir")}</Text>
        <Switch value={izin} onValueChange={toggle} accessibilityLabelledBy="geriAramaLabel"
                trackColor={{ true: C.primary, false: C.border }} thumbColor="#fff" />
      </View>
      {izin ? (
        <>
          <TextInput style={[x.field, bad && { borderColor: C.warn }]} value={telefon} onChangeText={change}
                     keyboardType="phone-pad" placeholder={t("Telefon numaranız (ör. 0 555 000 00 00)")}
                     placeholderTextColor="#94A3B8" accessibilityLabel={t("Geri aranma numarası")} />
          {bad ? <Text style={[x.hint, { color: C.warn }]}>{t("Numara 10-15 rakam olmalı.")}</Text> : null}
        </>
      ) : null}
      <Text style={x.hint}>
        {t("İsteğe bağlı. Numaranızı yalnızca koordinasyon merkezindeki görevliler görür; Taleplerim’den "
           + "kaldırabilirsiniz.")}
      </Text>
    </View>
  );
}

const x = StyleSheet.create({
  box: { backgroundColor: C.bg, borderRadius: 16, padding: 16, gap: 10, borderWidth: 1, borderColor: C.border },
  row: { flexDirection: "row", alignItems: "center", gap: 10 },
  title: { flex: 1, fontSize: F.body, fontWeight: "700", color: C.text },
  hint: { fontSize: F.small, color: C.muted, lineHeight: 21 },
  field: {
    backgroundColor: C.bg, borderWidth: 1.5, borderColor: C.border, borderRadius: 12, padding: 14,
    fontSize: F.body, color: C.text,
  },
});
