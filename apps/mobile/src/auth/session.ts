import * as Crypto from "expo-crypto";
import * as WebBrowser from "expo-web-browser";
import * as Linking from "expo-linking";
import { createClient, type SupabaseClient } from "@supabase/supabase-js";
import { env, hasSupabase } from "../config/env";
import { secureStorage } from "./secureStorage";
import { clearDevBypass, devBypassToken } from "./devBypass"; // DEV-BYPASS

const DEV_KEY = "learni.dev.userid";
const LOCAL_AUTH_KEY = "learni.local.auth.token";
let client: SupabaseClient | null = null;

export function supabase(): SupabaseClient | null {
  if (!hasSupabase()) return null;
  client ??= createClient(env.supabaseUrl, env.supabaseAnonKey, { auth: { storage: secureStorage, autoRefreshToken: true, persistSession: true, detectSessionInUrl: false } });
  return client;
}

export async function accountEmail(): Promise<string | null> {
  const sb = supabase();
  if (!sb) return null;
  const { data } = await sb.auth.getUser();
  return data.user?.email ?? null;
}

/** Lokales Konto ohne Server (Testmodus). Token `dev:<uuid>` funktioniert nur gegen ein Backend mit APP_ENV=dev. */
async function devUserId(): Promise<string> {
  let id = await secureStorage.getItem(DEV_KEY);
  if (!id) { id = Crypto.randomUUID(); await secureStorage.setItem(DEV_KEY, id); }
  return id;
}

export type Provider = "apple" | "google" | "email";

export async function getToken(): Promise<string | null> {
  const bypass = await devBypassToken(); if (bypass) return bypass; // DEV-BYPASS
  const local = await secureStorage.getItem(LOCAL_AUTH_KEY); if (local) return local;
  const sb = supabase();
  if (!sb) return (await secureStorage.getItem(DEV_KEY)) ? `dev:${await devUserId()}` : null;
  const { data } = await sb.auth.getSession();
  return data.session?.access_token ?? null;
}

export async function hasSession(): Promise<boolean> { return (await getToken()) !== null; }

export async function signIn(provider: Provider, email?: string): Promise<{ ok: boolean; message?: "emailSent" }> {
  const sb = supabase();
  if (!sb) { await devUserId(); return { ok: true }; }
  if (provider === "apple") {
    const AppleAuth = await import("expo-apple-authentication");
    const nonce = Crypto.randomUUID();
    const hashed = await Crypto.digestStringAsync(Crypto.CryptoDigestAlgorithm.SHA256, nonce);
    const cred = await AppleAuth.signInAsync({ requestedScopes: [AppleAuth.AppleAuthenticationScope.FULL_NAME, AppleAuth.AppleAuthenticationScope.EMAIL], nonce: hashed });
    if (!cred.identityToken) return { ok: false };
    const { error } = await sb.auth.signInWithIdToken({ provider: "apple", token: cred.identityToken, nonce });
    return { ok: !error };
  }
  if (provider === "google") {
    const redirectTo = Linking.createURL("auth-callback");
    const { data, error } = await sb.auth.signInWithOAuth({ provider: "google", options: { redirectTo, skipBrowserRedirect: true } });
    if (error || !data.url) return { ok: false };
    const res = await WebBrowser.openAuthSessionAsync(data.url, redirectTo);
    if (res.type !== "success") return { ok: false };
    const code = new URL(res.url).searchParams.get("code");
    if (!code) return { ok: false };
    const { error: e2 } = await sb.auth.exchangeCodeForSession(code);
    return { ok: !e2 };
  }
  if (!email) return { ok: false };
  const { error } = await sb.auth.signInWithOtp({ email, options: { emailRedirectTo: Linking.createURL("auth-callback") } });
  return { ok: !error, message: "emailSent" };
}

export type LocalAuthResult = { ok: boolean; message?: "emailTaken" | "invalidCredentials" | "otpRequired"; challengeId?: string };

async function localAuthCall(path: string, email: string, password: string): Promise<LocalAuthResult> {
  if (!env.apiUrl) return { ok: false };
  try {
    const res = await fetch(env.apiUrl.replace(/\/$/, "") + path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    });
    if (res.status === 409) return { ok: false, message: "emailTaken" };
    if (res.status === 401) return { ok: false, message: "invalidCredentials" };
    if (!res.ok) return { ok: false };
    const data = (await res.json()) as { token?: string };
    if (!data?.token) return { ok: false };
    await secureStorage.setItem(LOCAL_AUTH_KEY, data.token);
    return { ok: true };
  } catch {
    return { ok: false };
  }
}

export async function signInWithPassword(email: string, password: string): Promise<LocalAuthResult> {
  const sb = supabase();
  if (sb) {
    // Password grants stay server-side until the email factor is verified.
    if (!env.apiUrl) return { ok: false };
    try {
      const res = await fetch(env.apiUrl.replace(/\/$/, "") + "/v1/auth/email-mfa/start", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: email.trim(), password }),
      });
      if (res.status === 401) return { ok: false, message: "invalidCredentials" };
      if (!res.ok) return { ok: false };
      const data = (await res.json()) as { status?: string; challenge_id?: string };
      return data.status === "otp_required" && data.challenge_id
        ? { ok: true, message: "otpRequired", challengeId: data.challenge_id }
        : { ok: false };
    } catch { return { ok: false }; }
  }
  if (env.apiMode !== "http") return { ok: false };
  return localAuthCall("/v1/auth/login", email, password);
}

export async function verifyPasswordEmailCode(email: string, password: string, challengeId: string, code: string): Promise<boolean> {
  const sb = supabase();
  if (!sb || !env.apiUrl) return false;
  try {
    const res = await fetch(env.apiUrl.replace(/\/$/, "") + "/v1/auth/email-mfa/verify", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email: email.trim(), password, challenge_id: challengeId, code }),
    });
    if (!res.ok) return false;
    const session = (await res.json()) as { access_token?: string; refresh_token?: string };
    if (!session.access_token || !session.refresh_token) return false;
    const { error } = await sb.auth.setSession({ access_token: session.access_token, refresh_token: session.refresh_token });
    return !error;
  } catch { return false; }
}

export async function signUp(email: string, password: string): Promise<LocalAuthResult & { emailConfirmationRequired?: boolean; passwordSignInRequired?: boolean }> {
  const sb = supabase();
  if (sb) {
    const { data, error } = await sb.auth.signUp({ email: email.trim(), password });
    if (error) return { ok: false, message: error.message.toLowerCase().includes("already") ? "emailTaken" : undefined };
    if (!data.session) return { ok: true, emailConfirmationRequired: true };
    await sb.auth.signOut();
    return { ok: true, passwordSignInRequired: true };
  }
  if (env.apiMode !== "http") return { ok: false };
  return localAuthCall("/v1/auth/register", email, password);
}

export async function resetPassword(email: string): Promise<boolean> {
  const sb = supabase();
  if (!sb || !email.trim()) return false;
  const { error } = await sb.auth.resetPasswordForEmail(email.trim(), { redirectTo: Linking.createURL("password-reset") });
  return !error;
}

export async function completeEmailAuthLink(url: string): Promise<"recovery" | "confirmed" | null> {
  const sb = supabase();
  if (!sb) return null;
  let parsed: URL;
  try { parsed = new URL(url); } catch { return null; }
  const code = parsed.searchParams.get("code");
  if (!code) return null;
  const { error } = await sb.auth.exchangeCodeForSession(code);
  if (error) return null;
  if (parsed.searchParams.get("type") === "recovery" || parsed.pathname.endsWith("password-reset")) return "recovery";
  // Email confirmation and magic-link sessions are not the password-plus-email-code flow.
  await sb.auth.signOut();
  return "confirmed";
}

export async function updatePassword(password: string): Promise<boolean> {
  const sb = supabase();
  if (!sb) return false;
  const { error } = await sb.auth.updateUser({ password });
  return !error;
}

export async function signOut(): Promise<void> {
  await clearDevBypass(); // DEV-BYPASS
  await secureStorage.removeItem(LOCAL_AUTH_KEY);
  const sb = supabase();
  if (sb) await sb.auth.signOut();
  else await secureStorage.removeItem(DEV_KEY);
}

/** Nach Konto-Loeschung: lokale Reste entfernen. */
export async function wipeLocalSession(): Promise<void> {
  try { await signOut(); } catch { /* */ }
  await secureStorage.removeItem(DEV_KEY);
}
