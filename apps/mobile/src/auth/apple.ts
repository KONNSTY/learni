import { Platform } from "react-native";
import * as Crypto from "expo-crypto";
import { OAuthProvider, reauthenticateWithCredential, type User } from "@firebase/auth";

export async function nativeAppleCredential() {
  const apple = await import("expo-apple-authentication");
  const nonce = Crypto.randomUUID();
  const hashed = await Crypto.digestStringAsync(Crypto.CryptoDigestAlgorithm.SHA256, nonce);
  const response = await apple.signInAsync({
    requestedScopes: [apple.AppleAuthenticationScope.FULL_NAME, apple.AppleAuthenticationScope.EMAIL],
    nonce: hashed,
  });
  if (!response.identityToken) throw new Error("Apple ID token is missing");
  return {
    credential: new OAuthProvider("apple.com").credential({ idToken: response.identityToken, rawNonce: nonce }),
    code: response.authorizationCode,
  };
}

export async function appleRevocation(user: User): Promise<{ token: string; token_type: "CODE" } | undefined> {
  if (!user.providerData.some(provider => provider.providerId === "apple.com")) return undefined;
  if (Platform.OS !== "ios") throw new Error("Apple authorization requires iOS or web");
  const { credential, code } = await nativeAppleCredential();
  if (!code) throw new Error("Apple authorization code is missing");
  await reauthenticateWithCredential(user, credential);
  return { token: code, token_type: "CODE" };
}
