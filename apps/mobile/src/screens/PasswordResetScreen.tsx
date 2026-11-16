import React, { useState } from "react";
import { TextInput, View } from "react-native";
import { useNavigation } from "@react-navigation/native";
import type { NativeStackNavigationProp } from "@react-navigation/native-stack";
import { Button } from "../components/Button";
import { Screen } from "../components/Screen";
import { Text } from "../components/Text";
import { useI18n } from "../i18n";
import { completePasswordRecovery } from "../state/controller";
import { useTheme } from "../theme";
import type { RootStackParamList } from "../navigation/types";

export function PasswordResetScreen() {
  const navigation = useNavigation<NativeStackNavigationProp<RootStackParamList>>();
  const th = useTheme();
  const { t } = useI18n();
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const input = { borderWidth: 2, borderColor: th.colors.border, borderRadius: th.radius.md, padding: 14, color: th.colors.text, backgroundColor: th.colors.surface, fontSize: 16 };

  const save = async () => {
    if (password.length < 8) { setMessage(t("login.passwordTooShort")); return; }
    if (password !== confirm) { setMessage(t("login.passwordMismatch")); return; }
    setBusy(true); setMessage(null);
    try { if (await completePasswordRecovery(password)) setSaved(true); else setMessage(t("error.generic")); }
    catch { setMessage(t("error.generic")); }
    finally { setBusy(false); }
  };

  return (
    <Screen scroll>
      <View style={{ flex: 1, justifyContent: "center", gap: th.space.md }}>
        <Text variant="display">{t("login.newPasswordTitle")}</Text>
        <Text color="textMuted">{t("login.newPasswordSubtitle")}</Text>
        <TextInput value={password} onChangeText={setPassword} secureTextEntry autoComplete="new-password" placeholder={t("login.passwordPlaceholder")} placeholderTextColor={th.colors.textMuted} style={input} />
        <TextInput value={confirm} onChangeText={setConfirm} secureTextEntry autoComplete="new-password" placeholder={t("login.confirmPassword")} placeholderTextColor={th.colors.textMuted} style={input} />
        <Button label={t("login.savePassword")} loading={busy} disabled={!password || !confirm} onPress={() => void save()} />
        {saved ? <><Text center color="textMuted">{t("login.passwordSavedMfa")}</Text><Button label={t("login.signIn")} onPress={() => navigation.navigate("Login")} /></> : null}
        {message ? <Text center color="textMuted" accessibilityLiveRegion="polite">{message}</Text> : null}
      </View>
    </Screen>
  );
}
