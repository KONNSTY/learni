// Nur oeffentliche Werte (EXPO_PUBLIC_*). Niemals Service-Role-, LLM-, STT-, TTS- oder RevenueCat-Secrets hierher.
// WICHTIG: Expo ersetzt beim Build nur direkte Zugriffe der Form `process.env.EXPO_PUBLIC_NAME` -> kein Alias, kein dynamischer Key.
const V = {
  API_URL: process.env.EXPO_PUBLIC_API_URL,
  API_MODE: process.env.EXPO_PUBLIC_API_MODE,
  ALLOW_MOCK: process.env.EXPO_PUBLIC_ALLOW_MOCK_IN_RELEASE,
  FIREBASE_API_KEY: process.env.EXPO_PUBLIC_FIREBASE_API_KEY,
  FIREBASE_PROJECT_ID: process.env.EXPO_PUBLIC_FIREBASE_PROJECT_ID,
  FIREBASE_APP_ID: process.env.EXPO_PUBLIC_FIREBASE_APP_ID,
  FIREBASE_AUTH_DOMAIN: process.env.EXPO_PUBLIC_FIREBASE_AUTH_DOMAIN,
  FIREBASE_AUTH_EMULATOR: process.env.EXPO_PUBLIC_FIREBASE_AUTH_EMULATOR,
  GOOGLE_WEB_CLIENT_ID: process.env.EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID,
  GOOGLE_IOS_CLIENT_ID: process.env.EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID,
  REVENUECAT_IOS: process.env.EXPO_PUBLIC_REVENUECAT_IOS_KEY,
  REVENUECAT_ANDROID: process.env.EXPO_PUBLIC_REVENUECAT_ANDROID_KEY,
  ADMOB_IOS_APP_ID: process.env.EXPO_PUBLIC_ADMOB_IOS_APP_ID,
  ADMOB_REWARDED_IOS: process.env.EXPO_PUBLIC_ADMOB_REWARDED_IOS,
  ADMOB_REWARDED_ANDROID: process.env.EXPO_PUBLIC_ADMOB_REWARDED_ANDROID,
  ADMOB_INTERSTITIAL_IOS: process.env.EXPO_PUBLIC_ADMOB_INTERSTITIAL_IOS,
};

/** Release-Sicherheit: Mock-Modus (lokales Konto, Pro-Umschalter) gibt es nur in Debug-Builds. Ein Release-Build ohne Backend-URL
 *  faellt NICHT still in den Mock, sondern bleibt im http-Modus (und zeigt Verbindungsfehler). Ausnahme nur bewusst per EXPO_PUBLIC_ALLOW_MOCK_IN_RELEASE=true. */
export function resolveApiMode(vars: { mode?: string; url?: string; allowMock?: string }, dev: boolean): "mock" | "http" {
  const mockAllowed = dev || vars.allowMock === "true";
  if (vars.mode === "http") return "http";
  if (vars.mode === "mock") return mockAllowed ? "mock" : "http";
  return vars.url ? "http" : mockAllowed ? "mock" : "http";
}
const isDev = typeof __DEV__ !== "undefined" ? __DEV__ : true;
export const localAuthAvailable = isDev;
export const mockAllowed = isDev || V.ALLOW_MOCK === "true";

export const env = {
  apiUrl: V.API_URL ?? "",
  apiMode: resolveApiMode({ mode: V.API_MODE, url: V.API_URL, allowMock: V.ALLOW_MOCK }, isDev),
  firebaseApiKey: V.FIREBASE_API_KEY ?? "",
  firebaseProjectId: V.FIREBASE_PROJECT_ID ?? "",
  firebaseAppId: V.FIREBASE_APP_ID ?? "",
  firebaseAuthDomain: V.FIREBASE_AUTH_DOMAIN ?? "",
  firebaseAuthEmulator: V.FIREBASE_AUTH_EMULATOR ?? "",
  googleWebClientId: V.GOOGLE_WEB_CLIENT_ID ?? "",
  googleIosClientId: V.GOOGLE_IOS_CLIENT_ID ?? "",
  revenueCatIosKey: V.REVENUECAT_IOS ?? "",
  revenueCatAndroidKey: V.REVENUECAT_ANDROID ?? "",
  admobIosAppId: V.ADMOB_IOS_APP_ID ?? "",
  admobRewardedIos: V.ADMOB_REWARDED_IOS ?? "",
  admobRewardedAndroid: V.ADMOB_REWARDED_ANDROID ?? "",
  admobInterstitialIos: V.ADMOB_INTERSTITIAL_IOS ?? "",
};
export const hasFirebase = () => !!(env.firebaseApiKey && env.firebaseProjectId && env.firebaseAppId);
