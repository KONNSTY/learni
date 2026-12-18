import { Platform } from "react-native";
import { env } from "../config/env";
import { requestConfig } from "./policy";

export type { Ads } from "./types";
import type { Ads } from "./types";
type Gma = typeof import("react-native-google-mobile-ads");
const load = (): Gma | null => { try { return require("react-native-google-mobile-ads") as Gma; } catch { return null; } };

export function createAds(): Ads {
  const gma = Platform.OS === "ios" || Platform.OS === "android" ? load() : null;
  if (!gma) {
    // Expo Go / Web: Mock
    return { mock: true, async init() {}, async showRewarded() { await new Promise((r) => setTimeout(r, 800)); return true; }, async showInterstitial() {} };
  }
  let inited = false;
  return {
    mock: false,
    async init(ctx) {
      if (inited) return;
      inited = true;
      try {
        if (Platform.OS === "ios") {
          const att = require("expo-tracking-transparency") as typeof import("expo-tracking-transparency");
          if (!ctx.ageBracket || ctx.ageBracket === "18_plus") await att.requestTrackingPermissionsAsync();
        }
        await gma.AdsConsent.gatherConsent(); // Google UMP (TCF) in der EU/UK
        await gma.default().setRequestConfiguration({ ...requestConfig(ctx), maxAdContentRating: gma.MaxAdContentRating.PG });
        await gma.default().initialize();
      } catch { inited = false; }
    },
    showRewarded(ticket) {
      const configuredUnit = Platform.OS === "android" ? env.admobRewardedAndroid : env.admobRewardedIos;
      if (ticket && !configuredUnit) return Promise.resolve(false);
      return new Promise<boolean>((resolve) => {
        const unit = !ticket && (__DEV__ || !configuredUnit) ? gma.TestIds.REWARDED : configuredUnit;
        const ad = gma.RewardedAd.createForAdRequest(unit, ticket ? { serverSideVerificationOptions: { customData: ticket } } : undefined);
        let earned = false;
        const unsubs = [
          ad.addAdEventListener(gma.RewardedAdEventType.LOADED, () => ad.show().catch(() => resolve(false))),
          ad.addAdEventListener(gma.RewardedAdEventType.EARNED_REWARD, () => { earned = true; }),
          ad.addAdEventListener(gma.AdEventType.CLOSED, () => { unsubs.forEach((u) => u()); resolve(earned); }),
          ad.addAdEventListener(gma.AdEventType.ERROR, () => { unsubs.forEach((u) => u()); resolve(false); }),
        ];
        ad.load();
      });
    },
    showInterstitial() {
      return new Promise<void>((resolve) => {
        const unit = __DEV__ || !env.admobInterstitialIos ? gma.TestIds.INTERSTITIAL : env.admobInterstitialIos;
        const ad = gma.InterstitialAd.createForAdRequest(unit);
        const unsubs = [
          ad.addAdEventListener(gma.AdEventType.LOADED, () => ad.show().catch(() => resolve())),
          ad.addAdEventListener(gma.AdEventType.CLOSED, () => { unsubs.forEach((u) => u()); resolve(); }),
          ad.addAdEventListener(gma.AdEventType.ERROR, () => { unsubs.forEach((u) => u()); resolve(); }),
        ];
        ad.load();
      });
    },
  };
}
