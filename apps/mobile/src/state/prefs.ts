import AsyncStorage from "@react-native-async-storage/async-storage";
import type { ThemeMode } from "../theme/build";
import type { KV } from "../mock/localApi";

export interface Prefs { language: string | null; onboarded: boolean; consentDone: boolean; aiNoticeAck: boolean; themeMode: ThemeMode; paywallHistory: Record<string, number> }
export const defaultPrefs = (): Prefs => ({ language: null, onboarded: false, consentDone: false, aiNoticeAck: false, themeMode: "system", paywallHistory: {} });
const KEY = "learni.prefs";
let accountKey = KEY;

export function selectPrefsAccount(uid?: string): void {
  accountKey = uid ? `${KEY}.account.${encodeURIComponent(uid)}` : KEY;
}

export const asyncKV: KV = {
  get: (k) => AsyncStorage.getItem(k),
  set: (k, v) => AsyncStorage.setItem(k, v),
  remove: (k) => AsyncStorage.removeItem(k),
};

async function load(key: string): Promise<Prefs> {
  try { const raw = await AsyncStorage.getItem(key); return { ...defaultPrefs(), ...(raw ? JSON.parse(raw) : {}) }; }
  catch { return defaultPrefs(); }
}

export const loadPrefs = () => load(accountKey);
export async function savePrefs(patch: Partial<Prefs>): Promise<void> {
  const key = accountKey;
  try { const current = await load(key); await AsyncStorage.setItem(key, JSON.stringify({ ...current, ...patch })); }
  catch { /* Device preferences are best effort. */ }
}
export const clearPrefs = () => AsyncStorage.removeItem(accountKey).catch(() => {});
export const loadTheme = async () => (await load(KEY)).themeMode;
export async function saveTheme(themeMode: ThemeMode): Promise<void> {
  try { await AsyncStorage.setItem(KEY, JSON.stringify({ ...await load(KEY), themeMode })); }
  catch { /* Device preferences are best effort. */ }
}
