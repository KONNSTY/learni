import { createAudioPlayer } from "expo-audio";
import { Platform } from "react-native";
import { getToken, sessionProofHeaders } from "../auth/session";
import { env } from "../config/env";

let current: ReturnType<typeof createAudioPlayer> | null = null;
let blobUrl: string | null = null;
let playback = 0;

function isPrivateAudio(url: string): boolean {
  if (!env.apiUrl) return false;
  const base = new URL(env.apiUrl.replace(/\/$/, "") + "/");
  const target = new URL(url);
  return target.origin === base.origin && target.pathname.startsWith(base.pathname + "v1/private-audio/");
}

export function playUrl(url: string, onDone?: () => void): void {
  stopPlayback();
  const id = playback;
  const start = async () => {
    let source: { uri: string; headers?: Record<string, string> } = { uri: url };
    if (isPrivateAudio(url)) {
      const token = await getToken();
      if (!token) throw new Error("Sign-in required");
      const headers = { Authorization: `Bearer ${token}`, ...await sessionProofHeaders() };
      if (Platform.OS === "web") {
        const result = await fetch(url, { headers, redirect: "error" });
        if (!result.ok) throw new Error("Audio unavailable");
        const audio = await result.blob();
        if (id !== playback) return;
        blobUrl = URL.createObjectURL(audio);
        source = { uri: blobUrl };
      } else {
        source = { uri: url, headers };
      }
    }
    if (id !== playback) return;
    const player = createAudioPlayer(source);
    current = player;
    const sub = player.addListener("playbackStatusUpdate", (status: { didJustFinish?: boolean }) => {
      if (status.didJustFinish && id === playback) {
        sub.remove();
        stopPlayback();
        onDone?.();
      }
    });
    player.play();
  };
  void start().catch(() => {
    if (id !== playback) return;
    stopPlayback();
    onDone?.();
  });
}

export function stopPlayback(): void {
  playback++;
  try { current?.pause(); current?.remove(); } catch { /* */ }
  current = null;
  if (blobUrl) URL.revokeObjectURL(blobUrl);
  blobUrl = null;
}
