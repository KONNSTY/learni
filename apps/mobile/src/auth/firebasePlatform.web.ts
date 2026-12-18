import { getAuth, GoogleAuthProvider, signInWithPopup, type Auth } from "@firebase/auth";
import { env } from "../config/env";

export const createPlatformAuth = getAuth;
export const googleAvailable = !!env.firebaseAuthDomain;

export async function googleSignIn(auth: Auth): Promise<boolean> {
  await signInWithPopup(auth, new GoogleAuthProvider());
  return true;
}
