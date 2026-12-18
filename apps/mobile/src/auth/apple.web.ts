import { OAuthProvider, reauthenticateWithPopup, type User } from "@firebase/auth";

export async function nativeAppleCredential(): Promise<never> {
  throw new Error("Native Apple sign-in is only available on iOS");
}

export async function appleRevocation(user: User): Promise<{ token: string; token_type: "ACCESS_TOKEN" } | undefined> {
  if (!user.providerData.some(provider => provider.providerId === "apple.com")) return undefined;
  const result = await reauthenticateWithPopup(user, new OAuthProvider("apple.com"));
  const token = OAuthProvider.credentialFromResult(result)?.accessToken;
  if (!token) throw new Error("Apple authorization token is missing");
  return { token, token_type: "ACCESS_TOKEN" };
}
