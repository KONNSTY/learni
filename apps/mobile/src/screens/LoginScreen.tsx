import React, { useState } from "react";
import { Platform, TextInput, View } from "react-native";
import { Button } from "../components/Button";
import { Screen } from "../components/Screen";
import { Text } from "../components/Text";
import { env, hasFirebase, localAuthAvailable } from "../config/env";
import { googleAvailable } from "../auth/firebasePlatform";
import { requestPasswordEmailCode, signOut as cancelAuth } from "../auth/session";
import { useI18n } from "../i18n";
import { completeEmailSignIn, devSignIn, requestPasswordReset, signIn, signInWithPassword, signUp, verifyPasswordEmailCode } from "../state/controller";
import { devBypassAvailable } from "../auth/devBypass"; // DEV-BYPASS
import { useTheme } from "../theme";
import { useApp } from "../state/store";

export function LoginScreen() {
  const th = useTheme();
  const { t } = useI18n();
  const pilotEmailOnly = useApp((s) => s.config?.feature_flags.manual_pro_pilot === true);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [mode, setMode] = useState<"login" | "register">("login");
  const [challengeId, setChallengeId] = useState<string | null>(null);
  const [otp, setOtp] = useState("");
  const [codeVerified, setCodeVerified] = useState(false);

  const firebase = hasFirebase();
  const http = env.apiMode === "http";
  const passwordLoginAvailable = http && !!env.apiUrl && (firebase || localAuthAvailable);
  const input = { borderWidth: 2, borderColor: th.colors.border, borderRadius: th.radius.md, padding: 14, color: th.colors.text, backgroundColor: th.colors.surface, fontSize: 16 };

  const oauth = async (p: "apple" | "google") => {
    setBusy(p); setMsg(null);
    try {
      const result = await signIn(p);
      if (result.startsWith("otpRequired:")) {
        setChallengeId(result.slice("otpRequired:".length));
        setMsg(t("login.otpSent"));
      } else if (result === "failed") setMsg(t("error.generic"));
    }
    catch { setMsg(t("error.generic")); } finally { setBusy(null); }
  };
  const submit = async () => {
    setBusy("submit"); setMsg(null);
    const e = email.trim();
    try {
      if (mode === "register") {
        if (password !== confirm) { setMsg(t("login.passwordMismatch")); return; }
        if (password.length < 8) { setMsg(t("login.passwordTooShort")); return; }
        const r = await signUp(e, password);
        if (r === "emailTaken") setMsg(t("login.emailTaken"));
        else if (r === "emailSent" || r === "verificationMailFailed") {
          setMode("login");
          setPassword("");
          setConfirm("");
          setMsg(t(r === "emailSent" ? "login.confirmationSent" : "login.registrationMailFailed"));
        }
        else if (r === "failed") setMsg(t("error.generic"));
      } else {
        const r = await signInWithPassword(e, password);
        if (r === "invalidCredentials") setMsg(t("login.invalidCredentials"));
        else if (r === "emailNotVerified") setMsg(t("login.confirmationSent"));
        else if (r === "verificationMailFailed") setMsg(t("login.verificationMailFailed"));
        else if (r.startsWith("otpRequired:")) {
          const id = r.slice("otpRequired:".length);
          if (id) setChallengeId(id);
          setPassword("");
          setMsg(t("login.otpSent"));
        }
        else if (r === "failed") setMsg(t("error.generic"));
      }
    } catch { setMsg(t("error.generic")); } finally { setBusy(null); }
  };
  const verifyCode = async () => {
    if (!challengeId) return;
    setBusy("verify"); setMsg(null);
    try {
      if (!(await verifyPasswordEmailCode(challengeId, otp.trim()))) {
        setMsg(t("login.otpInvalid"));
        return;
      }
      setCodeVerified(true);
      setOtp("");
      await finishLogin();
    } catch { setMsg(t("error.generic")); } finally { setBusy(null); }
  };
  const finishLogin = async () => {
    setBusy("complete"); setMsg(null);
    try { await completeEmailSignIn(); }
    catch { setMsg(t("login.profileSyncFailed")); }
    finally { setBusy(null); }
  };
  const cancelCode = async () => {
    setBusy("cancel"); setMsg(null);
    try {
      await cancelAuth();
      setChallengeId(null);
      setCodeVerified(false);
      setOtp("");
    } catch { setMsg(t("error.generic")); } finally { setBusy(null); }
  };
  const resendCode = async () => {
    setBusy("submit"); setMsg(null);
    try {
      const id = await requestPasswordEmailCode();
      if (id) {
        setChallengeId(id);
        setOtp(""); setMsg(t("login.otpSent"));
      } else setMsg(t("login.resendLater"));
    } catch { setMsg(t("error.generic")); } finally { setBusy(null); }
  };
  const local = async () => {
    setBusy("local"); setMsg(null);
    try { if (await signIn("local") !== "ok") setMsg(t("error.generic")); }
    catch { setMsg(t("error.generic")); } finally { setBusy(null); }
  };

  return (
    <Screen scroll>
      <View style={{ flex: 1, justifyContent: "flex-end", gap: th.space.md }}>
        <Text variant="display">{mode === "register" ? t("login.registerTitle") : t("login.title")}</Text>
        <Text color="textMuted">{t("login.subtitle")}</Text>
        <View style={{ height: th.space.lg }} />

        {passwordLoginAvailable && !challengeId && (
          <View style={{ gap: th.space.sm }}>
            <TextInput testID="login-email" value={email} onChangeText={setEmail} autoCapitalize="none" keyboardType="email-address" autoComplete="email" placeholder={t("login.emailPlaceholder")} placeholderTextColor={th.colors.textMuted} style={input} />
            <TextInput testID="login-password" value={password} onChangeText={setPassword} secureTextEntry autoCapitalize="none" autoComplete={mode === "register" ? "new-password" : "password"} placeholder={t("login.passwordPlaceholder")} placeholderTextColor={th.colors.textMuted} style={input} />
            {mode === "register" && <TextInput testID="login-confirm" value={confirm} onChangeText={setConfirm} secureTextEntry autoCapitalize="none" autoComplete="new-password" placeholder={t("login.confirmPassword")} placeholderTextColor={th.colors.textMuted} style={input} />}
            <Button testID="login-submit" label={mode === "register" ? t("login.register") : t("login.signIn")} disabled={!email.includes("@") || !password} loading={busy === "submit"} onPress={submit} />
            {mode === "login" && firebase && passwordLoginAvailable && <Button testID="login-forgot-password" label={t("login.forgotPassword")} variant="ghost" disabled={!email.includes("@")} loading={busy === "reset"} onPress={async () => { setBusy("reset"); setMsg(null); try { setMsg(await requestPasswordReset(email.trim()) ? t("login.resetSent") : t("error.generic")); } catch { setMsg(t("error.generic")); } finally { setBusy(null); } }} />}
            <Button testID="login-toggle-mode" label={mode === "register" ? t("login.haveAccount") : t("login.noAccount")} variant="ghost" onPress={() => { setMode(mode === "register" ? "login" : "register"); setMsg(null); }} />
          </View>
        )}

        {http && challengeId && (
          <View style={{ gap: th.space.sm }}>
            {codeVerified ? (
              <Button testID="login-retry-sync" label={t("login.retrySync")} disabled={busy !== null} loading={busy === "complete"} onPress={finishLogin} />
            ) : (
              <>
                <TextInput testID="login-email-otp" value={otp} onChangeText={setOtp} keyboardType="number-pad" autoComplete="one-time-code" maxLength={6} placeholder={t("login.otpPlaceholder")} placeholderTextColor={th.colors.textMuted} style={input} />
                <Button testID="login-verify-otp" label={t("login.verifyCode")} disabled={otp.length !== 6 || busy !== null} loading={busy === "verify"} onPress={verifyCode} />
                <Button testID="login-resend-otp" label={t("login.resendCode")} variant="ghost" disabled={busy !== null} loading={busy === "submit"} onPress={resendCode} />
              </>
            )}
            <Button testID="login-cancel-otp" label={t("login.cancelCode")} variant="ghost" disabled={busy !== null} loading={busy === "cancel"} onPress={cancelCode} />
          </View>
        )}

        {http && firebase && !pilotEmailOnly && !challengeId && (
          <>
            {Platform.OS === "ios" && <Button testID="login-apple" label={t("login.apple")} loading={busy === "apple"} onPress={() => oauth("apple")} />}
            {googleAvailable && <Button testID="login-google" label={t("login.google")} variant="secondary" loading={busy === "google"} onPress={() => oauth("google")} />}
          </>
        )}

        {!http && !firebase && <Button testID="login-local" label={t("login.continueLocal")} loading={busy === "local"} onPress={local} />}

        {/* DEV-BYPASS */}
        {devBypassAvailable && !firebase && <Button testID="login-dev-bypass" label="DEV: Ohne Anmeldung weiter" variant="ghost" loading={busy === "dev"} onPress={async () => { setBusy("dev"); try { await devSignIn(); } catch { setMsg(t("error.generic")); } finally { setBusy(null); } }} />}

        {msg ? <Text center color="textMuted" accessibilityLiveRegion="polite">{msg}</Text> : null}
        {!http && !firebase && <Text variant="caption" center color="textMuted">{t("login.devHint")}</Text>}
        <Text variant="caption" center color="textMuted">{t(pilotEmailOnly ? "login.pilotNotice" : "login.terms")}</Text>
      </View>
    </Screen>
  );
}
