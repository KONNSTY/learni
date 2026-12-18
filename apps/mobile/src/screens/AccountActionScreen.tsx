import { ActionCodeOperation, applyActionCode, checkActionCode, confirmPasswordReset, verifyPasswordResetCode } from "@firebase/auth";
import React, { useEffect, useRef, useState } from "react";
import { StyleSheet, TextInput, View } from "react-native";
import { firebaseAuth } from "../auth/session";
import { Button } from "../components/Button";
import { Screen } from "../components/Screen";
import { Text } from "../components/Text";
import { useI18n } from "../i18n";
import { useTheme } from "../theme";

type Action = { mode: "verifyEmail" | "resetPassword"; code: string };
type Stage = "checking" | "newPassword" | "done" | "invalid";

function readAction(): Action | null {
  const params = new URLSearchParams(window.location.hash.slice(1));
  const mode = params.get("mode");
  const code = params.get("oobCode");
  return (mode === "verifyEmail" || mode === "resetPassword") && code ? { mode, code } : null;
}

export function AccountActionScreen() {
  const [action, setAction] = useState(readAction);
  useEffect(() => {
    const onHashChange = () => setAction(readAction());
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);
  return <AccountActionForm key={action ? `${action.mode}:${action.code}` : "invalid"} action={action} />;
}

function AccountActionForm({ action }: { action: Action | null }) {
  const { t } = useI18n();
  const theme = useTheme();
  const started = useRef(false);
  const [stage, setStage] = useState<Stage>("checking");
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    window.history.replaceState(null, "", window.location.pathname);

    async function inspectAction() {
      const auth = firebaseAuth();
      if (!auth || !action) {
        setStage("invalid");
        return;
      }
      try {
        if (action.mode === "verifyEmail") {
          const details = await checkActionCode(auth, action.code);
          if (details.operation !== ActionCodeOperation.VERIFY_EMAIL) {
            setStage("invalid");
            return;
          }
          await applyActionCode(auth, action.code);
          setStage("done");
        } else {
          await verifyPasswordResetCode(auth, action.code);
          setStage("newPassword");
        }
      } catch {
        setStage("invalid");
      }
    }

    void inspectAction();
  }, [action]);

  async function savePassword() {
    const auth = firebaseAuth();
    if (!auth || action?.mode !== "resetPassword" || password.length < 8 || password !== confirmation) return;
    setBusy(true);
    setFailed(false);
    try {
      await confirmPasswordReset(auth, action.code, password);
      setPassword("");
      setConfirmation("");
      setStage("done");
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  const reset = action?.mode === "resetPassword";
  const inputStyle = [
    styles.input,
    { borderColor: theme.colors.border, color: theme.colors.text, backgroundColor: theme.colors.surface },
  ];

  return (
    <Screen scroll>
      <View style={styles.content}>
        <Text variant="title" accessibilityRole="header">{t(reset ? "action.resetTitle" : "action.verifyTitle")}</Text>
        {stage === "checking" && <Text accessibilityLiveRegion="polite">{t("action.checking")}</Text>}
        {stage === "invalid" && <Text accessibilityLiveRegion="polite">{t("action.invalid")}</Text>}
        {stage === "done" && (
          <Text testID="account-action-done" accessibilityLiveRegion="polite">
            {t(reset ? "action.resetDone" : "action.verifyDone")}
          </Text>
        )}
        {stage === "newPassword" && (
          <>
            <TextInput testID="account-action-password" accessibilityLabel={t("action.password")} placeholder={t("action.password")}
              placeholderTextColor={theme.colors.textMuted} style={inputStyle} autoComplete="new-password" secureTextEntry
              value={password} onChangeText={setPassword} maxLength={128} editable={!busy} />
            <TextInput testID="account-action-confirm" accessibilityLabel={t("login.confirmPassword")} placeholder={t("login.confirmPassword")}
              placeholderTextColor={theme.colors.textMuted} style={inputStyle} autoComplete="new-password" secureTextEntry
              value={confirmation} onChangeText={setConfirmation} maxLength={128} editable={!busy} />
            {failed && <Text accessibilityLiveRegion="polite" color="error">{t("action.resetFailed")}</Text>}
            <Button testID="account-action-save" label={t("action.save")} disabled={password.length < 8 || password !== confirmation}
              loading={busy} onPress={() => void savePassword()} />
          </>
        )}
        <Button label={t("login.signIn")} variant="secondary" onPress={() => window.location.assign("/")} />
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  content: { alignSelf: "center", width: "100%", maxWidth: 480, gap: 16, marginVertical: "auto", paddingVertical: 24 },
  input: { borderWidth: 1, borderRadius: 8, padding: 14, fontSize: 16 },
});
