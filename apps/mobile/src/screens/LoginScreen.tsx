import React, { useState } from "react";
import { Platform, TextInput, View } from "react-native";
import { Button } from "../components/Button";
import { Screen } from "../components/Screen";
import { Text } from "../components/Text";
import { env, hasSupabase } from "../config/env";
import { useI18n } from "../i18n";
import { devSignIn, requestPasswordReset, signIn, signInWithPassword, signUp, verifyPasswordEmailCode } from "../state/controller";
import { devBypassAvailable } from "../auth/devBypass"; // DEV-BYPASS
import { useTheme } from "../theme";

export function LoginScreen() {
  const th = useTheme();
  const { t } = useI18n();
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [mode, setMode] = useState<"login" | "register">("login");
  const [challengeId, setChallengeId] = useState<string | null>(null);
  const [otp, setOtp] = useState("");

  const supabase = hasSupabase();
  const http = env.apiMode === "http";
  const passwordLoginAvailable = http || (supabase && !!env.apiUrl);
  const input = { borderWidth: 2, borderColor: th.colors.border, borderRadius: th.radius.md, padding: 14, color: th.colors.text, backgroundColor: th.colors.surface, fontSize: 16 };

  const oauth = async (p: "apple" | "google" | "email") => {
    setBusy(p); setMsg(null);
    try { const r = await signIn(p, email.trim()); if (r === "emailSent") setMsg(t("login.emailSent")); else if (r === "failed") setMsg(t("error.generic")); }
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
        else if (r === "emailSent") setMsg(t("login.confirmationSent"));
        else if (r === "passwordSignInRequired") { setMode("login"); setMsg(t("login.accountCreatedSignIn")); }
        else if (r === "failed") setMsg(t("error.generic"));
      } else {
        const r = await signInWithPassword(e, password);
        if (r === "invalidCredentials") setMsg(t("login.invalidCredentials"));
        else if (r.startsWith("otpRequired:")) {
          const id = r.slice("otpRequired:".length);
          if (id) setChallengeId(id);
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
      const ok = await verifyPasswordEmailCode(email.trim(), password, challengeId, otp.trim());
      if (ok) return;
      setMsg(t("login.otpInvalid"));
    } catch { setMsg(t("error.generic")); } finally { setBusy(null); }
  };
  const resendCode = async () => {
    setBusy("submit"); setMsg(null);
    try {
      const r = await signInWithPassword(email.trim(), password);
      if (r.startsWith("otpRequired:")) {
        const id = r.slice("otpRequired:".length);
        if (id) setChallengeId(id);
        setOtp(""); setMsg(t("login.otpSent"));
      } else setMsg(t("login.resendLater"));
    } catch { setMsg(t("error.generic")); } finally { setBusy(null); }
  };
  const local = async () => {
    setBusy("local"); setMsg(null);
    try { const r = await signIn("email"); if (r === "failed") setMsg(t("error.generic")); }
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
            {mode === "login" && supabase && passwordLoginAvailable && <Button testID="login-forgot-password" label={t("login.forgotPassword")} variant="ghost" disabled={!email.includes("@")} loading={busy === "reset"} onPress={async () => { setBusy("reset"); setMsg(null); try { setMsg(await requestPasswordReset(email.trim()) ? t("login.resetSent") : t("error.generic")); } catch { setMsg(t("error.generic")); } finally { setBusy(null); } }} />}
            <Button testID="login-toggle-mode" label={mode === "register" ? t("login.haveAccount") : t("login.noAccount")} variant="ghost" onPress={() => { setMode(mode === "register" ? "login" : "register"); setMsg(null); }} />
          </View>
        )}

        {http && challengeId && (
          <View style={{ gap: th.space.sm }}>
            <TextInput testID="login-email-otp" value={otp} onChangeText={setOtp} keyboardType="number-pad" autoComplete="one-time-code" maxLength={6} placeholder={t("login.otpPlaceholder")} placeholderTextColor={th.colors.textMuted} style={input} />
            <Button testID="login-verify-otp" label={t("login.verifyCode")} disabled={otp.length !== 6} loading={busy === "verify"} onPress={verifyCode} />
            <Button testID="login-resend-otp" label={t("login.resendCode")} variant="ghost" loading={busy === "submit"} onPress={() => void resendCode()} />
            <Button testID="login-cancel-otp" label={t("login.cancelCode")} variant="ghost" onPress={() => { setChallengeId(null); setOtp(""); setMsg(null); }} />
          </View>
        )}

        {supabase && (
          <>
            {Platform.OS === "ios" && <Button testID="login-apple" label={t("login.apple")} loading={busy === "apple"} onPress={() => oauth("apple")} />}
            <Button testID="login-google" label={t("login.google")} variant="secondary" loading={busy === "google"} onPress={() => oauth("google")} />
          </>
        )}

        {!http && !supabase && <Button testID="login-local" label={t("login.continueLocal")} loading={busy === "local"} onPress={local} />}

        {/* DEV-BYPASS */}
        {devBypassAvailable && <Button testID="login-dev-bypass" label="DEV: Ohne Anmeldung weiter" variant="ghost" loading={busy === "dev"} onPress={async () => { setBusy("dev"); try { await devSignIn(); } catch { setMsg(t("error.generic")); } finally { setBusy(null); } }} />}

        {msg ? <Text center color="textMuted" accessibilityLiveRegion="polite">{msg}</Text> : null}
        {!http && !supabase && <Text variant="caption" center color="textMuted">{t("login.devHint")}</Text>}
        <Text variant="caption" center color="textMuted">{t("login.terms")}</Text>
      </View>
    </Screen>
  );
}
