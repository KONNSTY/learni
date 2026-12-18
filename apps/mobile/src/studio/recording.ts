export type VoiceClip = { audio_b64: string; audio_seconds: number; audio_mime: string };

export async function openMicrophone(onLimit: () => void, maxSeconds = 30) {
  if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") throw new Error("microphone unavailable");
  const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true } });
  let recorder: MediaRecorder;
  try {
    const mimeType = ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg;codecs=opus"]
      .find((type) => MediaRecorder.isTypeSupported(type));
    recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
    recorder.start();
  } catch (error) {
    stream.getTracks().forEach((track) => track.stop());
    throw error;
  }
  const started = performance.now();
  const chunks: Blob[] = [];
  recorder.addEventListener("dataavailable", (event) => { if (event.data.size) chunks.push(event.data); });
  const limit = window.setTimeout(onLimit, Math.max(1, maxSeconds - 2) * 1000);
  const release = () => {
    clearTimeout(limit);
    stream.getTracks().forEach((track) => track.stop());
  };
  return {
    cancel() {
      if (recorder.state !== "inactive") recorder.stop();
      release();
    },
    async finish(): Promise<VoiceClip> {
      const duration = (performance.now() - started) / 1000;
      try {
        const audio = await new Promise<Blob>((resolve, reject) => {
          if (recorder.state === "inactive") { reject(new Error("recording ended")); return; }
          recorder.addEventListener("error", reject, { once: true });
          recorder.addEventListener("stop", () => resolve(new Blob(chunks, { type: recorder.mimeType })), { once: true });
          recorder.stop();
        });
        if (!audio.size || duration < 0.3) throw new Error("recording too short");
        const base64 = await new Promise<string>((resolve, reject) => {
          const reader = new FileReader();
          reader.onerror = reject;
          reader.onload = () => resolve(String(reader.result).split(",")[1]);
          reader.readAsDataURL(audio);
        });
        const mime = audio.type.split(";")[0];
        if (!["audio/webm", "audio/mp4", "audio/ogg"].includes(mime)) throw new Error("audio format unavailable");
        return { audio_b64: base64, audio_seconds: duration, audio_mime: mime };
      } finally { release(); }
    },
  };
}
