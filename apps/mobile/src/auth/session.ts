import * as Crypto from "expo-crypto";
import { initializeApp } from "@firebase/app";
import {
  connectAuthEmulator, createUserWithEmailAndPassword, sendEmailVerification,
  sendPasswordResetEmail, signInWithCredential, signInWithEmailAndPassword,
  signOut as firebaseSignOut, type Auth,
} from "@firebase/auth";
import { env, hasFirebase, localAuthAvailable } from "../config/env";
import { nativeAppleCredential } from "./apple";
import { clearDevBypass, devBypassToken } from "./devBypass";
import { createPlatformAuth, googleSignIn } from "./firebasePlatform";
import { secureStorage } from "./secureStorage";

const DEV_KEY = "learni.dev.userid";
const LOCAL_AUTH_KEY = "learni.local.auth.token";
const PROOF_KEY = "learni.firebase.email-proof";
const MFA_HEADER = "X-Learni-Session";
let client: Auth | null = null;

export function firebaseAuth(): Auth | null {
  if (!hasFirebase()) return null;
  if (!client) {
    client = createPlatformAuth(initializeApp({
      apiKey: env.firebaseApiKey, appId: env.firebaseAppId, projectId: env.firebaseProjectId,
      authDomain: env.firebaseAuthDomain || undefined,
    }));
    if (localAuthAvailable && env.firebaseAuthEmulator) connectAuthEmulator(client, env.firebaseAuthEmulator);
  }
  return client;
}

export async function accountEmail(): Promise<string | null> {
  const auth = firebaseAuth();
  await auth?.authStateReady();
  return auth?.currentUser?.email ?? null;
}

export type Provider = "apple" | "google" | "local";

export async function getToken(): Promise<string | null> {
  const auth = firebaseAuth();
  if (auth) {
    await auth.authStateReady();
    return auth.currentUser ? auth.currentUser.getIdToken() : null;
  }
  if (!localAuthAvailable && env.apiMode === "http") return null;
  const bypass = await devBypassToken();
  if (bypass) return bypass;
  const local = await secureStorage.getItem(LOCAL_AUTH_KEY);
  if (local) return local;
  const id = await secureStorage.getItem(DEV_KEY);
  return id ? `dev:${id}` : null;
}

export async function sessionProofHeaders(): Promise<Record<string, string>> {
  if (!hasFirebase()) return {};
  const proof = await secureStorage.getItem(PROOF_KEY);
  return proof ? { [MFA_HEADER]: proof } : {};
}

export async function hasSession(): Promise<boolean> {
  const auth = firebaseAuth();
  if (!auth) return !!(await getToken());
  await auth.authStateReady();
  return !!auth.currentUser && !!(await secureStorage.getItem(PROOF_KEY));
}

export async function signIn(provider: Provider): Promise<PasswordResult> {
  const auth = firebaseAuth();
  if (!auth) {
    if (provider !== "local" || env.apiMode !== "mock") return { ok: false };
    if (!(await secureStorage.getItem(DEV_KEY))) await secureStorage.setItem(DEV_KEY, Crypto.randomUUID());
    return { ok: true };
  }
  await secureStorage.removeItem(PROOF_KEY);
  if (provider === "local") return { ok: false };
  if (provider === "google") {
    if (!(await googleSignIn(auth))) return { ok: false };
  } else {
    const { credential } = await nativeAppleCredential();
    await signInWithCredential(auth, credential);
  }
  let challengeId: string | null = null;
  try {
    challengeId = await requestPasswordEmailCode();
    if (challengeId) return { ok: true, challengeId };
    return { ok: false };
  } finally {
    // Keep the Firebase session only while a successful challenge is pending.
    // The caller completes the Learni session after verifying the code.
    if (!challengeId) await firebaseSignOut(auth);
  }
}

export type PasswordResult = { ok: true; challengeId?: string } | { ok: false; message?: "emailTaken" | "invalidCredentials" | "emailNotVerified" | "verificationMailFailed" };

async function localAuthCall(path: string, email: string, password: string): Promise<PasswordResult> {
  if (!localAuthAvailable || !env.apiUrl) return { ok: false };
  try {
    const res = await fetch(env.apiUrl.replace(/\/$/, "") + path, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email, password }),
    });
    if (res.status === 409) return { ok: false, message: "emailTaken" };
    if (res.status === 401) return { ok: false, message: "invalidCredentials" };
    if (!res.ok) return { ok: false };
    const data = await res.json() as { token?: string };
    if (!data.token) return { ok: false };
    await secureStorage.setItem(LOCAL_AUTH_KEY, data.token);
    return { ok: true };
  } catch { return { ok: false }; }
}

async function authenticatedMailCall(path: string, body?: { challenge_id: string; code: string }): Promise<Response | null> {
  const token = await firebaseAuth()?.currentUser?.getIdToken();
  if (!token || !env.apiUrl) return null;
  return fetch(`${env.apiUrl.replace(/\/$/, "")}/v1/auth/${path}`, {
    method: "POST", headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
    body: body ? JSON.stringify(body) : undefined,
  });
}

export async function requestPasswordEmailCode(): Promise<string | null> {
  const res = await authenticatedMailCall("email-mfa/start");
  if (!res?.ok) return null;
  const data = await res.json() as { challenge_id?: string };
  return data.challenge_id ?? null;
}

function authError(error: unknown): string | undefined {
  return (error as { code?: string } | null)?.code;
}

async function sendVerification(user: NonNullable<Auth["currentUser"]>, domainMail: boolean): Promise<boolean> {
  try {
    if (domainMail) return (await authenticatedMailCall("email/verify"))?.ok === true;
    await sendEmailVerification(user);
    return true;
  } catch {
    return false;
  }
}

export async function signInWithPassword(email: string, password: string, domainMail = false): Promise<PasswordResult> {
  const auth = firebaseAuth();
  if (!auth) return localAuthCall("/v1/auth/login", email, password);
  await secureStorage.removeItem(PROOF_KEY);
  try {
    const { user } = await signInWithEmailAndPassword(auth, email.trim(), password);
    if (!user.emailVerified) {
      const sent = await sendVerification(user, domainMail);
      await firebaseSignOut(auth);
      return { ok: false, message: sent ? "emailNotVerified" : "verificationMailFailed" };
    }
    const challengeId = await requestPasswordEmailCode();
    if (challengeId) return { ok: true, challengeId };
  } catch (error) {
    if (["auth/invalid-credential", "auth/wrong-password", "auth/user-not-found", "auth/user-disabled", "auth/invalid-email"].includes(authError(error) ?? "")) {
      return { ok: false, message: "invalidCredentials" };
    }
  }
  await firebaseSignOut(auth);
  return { ok: false };
}

export async function verifyPasswordEmailCode(challengeId: string, code: string): Promise<boolean> {
  const res = await authenticatedMailCall("email-mfa/verify", { challenge_id: challengeId, code });
  if (!res?.ok) return false;
  const data = await res.json() as { session_proof?: string };
  if (!data.session_proof) return false;
  await secureStorage.setItem(PROOF_KEY, data.session_proof);
  return true;
}

export async function signUp(email: string, password: string, domainMail = false): Promise<PasswordResult & { verificationMail?: "sent" | "failed" }> {
  const auth = firebaseAuth();
  if (!auth) return localAuthCall("/v1/auth/register", email, password);
  await secureStorage.removeItem(PROOF_KEY);
  try {
    const { user } = await createUserWithEmailAndPassword(auth, email.trim(), password);
    const sent = await sendVerification(user, domainMail);
    return { ok: true, verificationMail: sent ? "sent" : "failed" };
  } catch (error) {
    return { ok: false, message: authError(error) === "auth/email-already-in-use" ? "emailTaken" : undefined };
  } finally {
    await firebaseSignOut(auth);
  }
}

export async function resetPassword(email: string, domainMail = false): Promise<boolean> {
  const auth = firebaseAuth();
  if (!auth || !email.trim()) return false;
  try {
    if (domainMail) {
      if (!env.apiUrl) return false;
      const response = await fetch(`${env.apiUrl.replace(/\/$/, "")}/v1/auth/password/reset`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: email.trim() }),
      });
      return response.ok;
    }
    await sendPasswordResetEmail(auth, email.trim());
    return true;
  } catch (error) {
    return authError(error) === "auth/user-not-found";
  }
}

export async function signOut(): Promise<void> {
  await clearDevBypass();
  await secureStorage.removeItem(LOCAL_AUTH_KEY);
  await secureStorage.removeItem(PROOF_KEY);
  await secureStorage.removeItem(DEV_KEY);
  const auth = firebaseAuth();
  if (auth) await firebaseSignOut(auth);
}
