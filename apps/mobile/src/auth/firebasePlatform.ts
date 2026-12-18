import type { FirebaseApp } from "@firebase/app";
import * as FirebaseAuth from "@firebase/auth";
import { GoogleAuthProvider, initializeAuth, signInWithCredential, type Auth, type Persistence } from "@firebase/auth";
import { env } from "../config/env";
import { secureStorage } from "./secureStorage";

// Metro selects Firebase's React Native entry point. Its platform-only export is absent from the shared declarations.
const { getReactNativePersistence } = FirebaseAuth as typeof FirebaseAuth & {
  getReactNativePersistence(storage: typeof secureStorage): Persistence;
};

export const createPlatformAuth = (app: FirebaseApp) =>
  initializeAuth(app, { persistence: getReactNativePersistence(secureStorage) });

export const googleAvailable = !!env.googleWebClientId;

export async function googleSignIn(auth: Auth): Promise<boolean> {
  const { GoogleSignin } = await import("@react-native-google-signin/google-signin");
  GoogleSignin.configure({ webClientId: env.googleWebClientId, iosClientId: env.googleIosClientId || undefined });
  await GoogleSignin.hasPlayServices();
  const result = await GoogleSignin.signIn();
  if (result.type !== "success" || !result.data.idToken) return false;
  await signInWithCredential(auth, GoogleAuthProvider.credential(result.data.idToken));
  return true;
}
