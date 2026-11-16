// DEV-BYPASS (temporaer): Login ueberspringen, um das Frontend ohne funktionierende Anmeldung zu testen.
// Entfernen: Datei loeschen und alle Zeilen mit "DEV-BYPASS" (session.ts, controller.ts, LoginScreen.tsx) streichen
// (`grep -rn DEV-BYPASS src`). Nur in Debug-Builds aktiv (__DEV__); das Backend muss dafuer mit APP_ENV=dev laufen.
import * as Crypto from "expo-crypto";
import { secureStorage } from "./secureStorage";

const KEY = "learni.devbypass.userid";
export const devBypassAvailable = typeof __DEV__ !== "undefined" ? __DEV__ : false;

export async function devBypassToken(): Promise<string | null> {
  if (!devBypassAvailable) return null;
  const id = await secureStorage.getItem(KEY);
  return id ? `dev:${id}` : null;
}
export async function enableDevBypass(): Promise<void> {
  if (!(await secureStorage.getItem(KEY))) await secureStorage.setItem(KEY, Crypto.randomUUID());
}
export async function clearDevBypass(): Promise<void> { await secureStorage.removeItem(KEY); }
