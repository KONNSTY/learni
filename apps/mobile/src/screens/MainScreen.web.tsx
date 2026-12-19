import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import React, { useEffect, useRef, useState } from "react";
import { ApiError, type StudioReply, type StudioState, type StudioTurn } from "../api/types";
import { useI18n } from "../i18n";
import type { RootStackParamList } from "../navigation/types";
import { patchProfile } from "../state/controller";
import { useApp } from "../state/store";
import { openMicrophone } from "../studio/recording";
import { useTheme } from "../theme";
import { playUrl, stopPlayback } from "../voice/playUrl";
import { speakLocal, stopLocalSpeech } from "../voice/speak";
import "../studio/studio.css";

export const LESSON_LENGTH = 8;
type Props = NativeStackScreenProps<RootStackParamList, "Main">;
type Tab = "studio" | "path" | "profile";
type Phase = "idle" | "requesting" | "listening" | "thinking" | "speaking";
const courseNames = { de: ["Sprachstudio", "Lernpfad", "Lernprofil"], en: ["Voice studio", "Course", "Learning profile"] };
const tabs: Tab[] = ["studio", "path", "profile"];

export function MainScreen(props: Props) {
  const language = useApp((s) => s.language) ?? "es";
  const userId = useApp((s) => s.user?.profile.user_id);
  return <VoiceStudio key={`${userId}:${language}`} {...props} language={language} />;
}

function VoiceStudio({ navigation, language }: Props & { language: string }) {
  const { locale } = useI18n();
  const de = locale === "de";
  const copy = (german: string, english: string) => de ? german : english;
  const theme = useTheme();
  const api = useApp((s) => s.api)!;
  const profile = useApp((s) => s.user?.profile);
  const maxAudioSeconds = useApp((s) => s.config?.voice?.max_audio_seconds);
  const languages = useApp((s) => s.languages);
  const isTest = useApp((s) => s.testMode);
  const target = languages.find((lang) => lang.code === language)?.native_name ?? language;
  const [state, setState] = useState<StudioState | null>(null);
  const [tab, setTab] = useState<Tab>("studio");
  const [chosen, setChosen] = useState("");
  const [reply, setReply] = useState<StudioReply | null>(null);
  const explanation = reply?.hint;
  const [phase, setPhase] = useState<Phase>("idle");
  const [translation, setTranslation] = useState(profile?.settings.show_translation ?? true);
  const [voice, setVoice] = useState(profile?.settings.avatar_voice ?? true);
  const [textMode, setTextMode] = useState(false);
  const [text, setText] = useState("");
  const [problem, setProblem] = useState("");
  const [loading, setLoading] = useState(true);
  const [loadAgain, setLoadAgain] = useState(0);
  const [hobbies, setHobbies] = useState(profile?.interests?.hobbies ?? "");
  const [favorite, setFavorite] = useState(profile?.interests?.favorite_animal ?? "");
  const [profileStatus, setProfileStatus] = useState("");
  const [saving, setSaving] = useState(false);
  const recording = useRef<Awaited<ReturnType<typeof openMicrophone>> | null>(null);
  const lifetime = useRef(0);
  const activity = useRef(0);
  const lock = useRef(false);
  const mainRef = useRef<HTMLElement>(null);
  const lesson = state?.lessons.find((item) => item.id === chosen) ??
    state?.lessons.find((item) => !item.completed) ?? state?.lessons[0];
  const busy = phase === "requesting" || phase === "thinking";
  const blocked = !state?.credits.remaining;
  const speaking = phase === "speaking";
  const listening = phase === "listening";

  useEffect(() => {
    const life = ++lifetime.current;
    return () => {
      if (lifetime.current === life) lifetime.current++;
      activity.current++;
      recording.current?.cancel();
      recording.current = null;
      stopPlayback();
      stopLocalSpeech();
    };
  }, []);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setProblem("");
    if (!api.studio) {
      setProblem(de ? "Verbinde die Learni-API, um das Sprachstudio zu öffnen." : "Connect the Learni API to open the voice studio.");
      setLoading(false);
      return;
    }
    void api.studio(language).then((data) => { if (active) setState(data); }).catch(() => {
      if (active) setProblem(de ? "Der Lernpfad ist gerade nicht erreichbar." : "The course is currently unavailable.");
    }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [api, language, loadAgain, de]);

  function interrupt() {
    activity.current++;
    stopPlayback();
    stopLocalSpeech();
    recording.current?.cancel();
    recording.current = null;
    setPhase("idle");
  }

  function play(response: StudioReply, slow = false) {
    stopPlayback();
    stopLocalSpeech();
    const key = ++activity.current;
    const segments = response.audio.length ? response.audio : response.caption ? [{ text: response.caption, audio_url: null, mock: false }] : [];
    if (!segments.length) { setPhase("idle"); return; }
    setPhase("speaking");
    function playSegment(index: number) {
      if (activity.current !== key) return;
      const segment = segments[index];
      if (!segment) { setPhase("idle"); return; }
      const done = () => playSegment(index + 1);
      if (segment.audio_url && !segment.mock && !slow) playUrl(segment.audio_url, done);
      else speakLocal(segment.text, language, slow, done);
    }
    playSegment(0);
  }

  function playExplanation(explanation: string) {
    interrupt();
    const key = activity.current;
    setPhase("speaking");
    speakLocal(explanation, profile?.ui_language ?? locale, false, () => {
      if (activity.current === key) setPhase("idle");
    });
  }

  async function send(input: Omit<StudioTurn, "language" | "lesson_id">) {
    if (!api.studioTurn || !lesson || lock.current) return;
    const life = lifetime.current;
    const key = ++activity.current;
    lock.current = true;
    setProblem("");
    setPhase("thinking");
    try {
      const result = await api.studioTurn({ ...input, language, lesson_id: lesson.id });
      if (lifetime.current !== life || activity.current !== key) return;
      setState(result.state);
      if (!result.caption) {
        setProblem(copy("Learni hat dich akustisch nicht verstanden. Versuch es noch einmal.", "Learni couldn’t hear you clearly. Try again."));
        return;
      }
      setChosen(lesson.id);
      setReply(result);
      if (input.text) setText("");
      if (voice) play(result);
    } catch (error) {
      if (lifetime.current !== life || activity.current !== key) return;
      const status = error instanceof ApiError ? error.status : 0;
      if (status === 403 && error instanceof ApiError && error.detail.includes("consent_required")) navigation.navigate("Consent", { mode: "voice" });
      else setProblem(status === 402 || status === 429
        ? copy("Dein aktuelles Gesprächskontingent ist aufgebraucht oder noch nicht aktiv.", "Your conversation allowance has run out or is awaiting activation.")
        : copy("Learni ist gerade nicht erreichbar. Versuch es gleich noch einmal.", "Learni is temporarily unavailable. Try again shortly."));
    } finally {
      lock.current = false;
      if (lifetime.current === life && activity.current === key) setPhase("idle");
    }
  }

  async function finishRecording() {
    const active = recording.current;
    if (!active) return;
    const key = activity.current;
    recording.current = null;
    setPhase("thinking");
    try {
      const clip = await active.finish();
      if (activity.current === key) await send(clip);
    } catch {
      if (activity.current !== key) return;
      setPhase("idle");
      setProblem(copy("Die Aufnahme war zu kurz oder konnte nicht gelesen werden.", "The recording was too short or couldn’t be read."));
    }
  }

  async function talk() {
    if (busy || blocked || lock.current) return;
    if (listening) { await finishRecording(); return; }
    if (!reply) { await send({ opening: true }); return; }
    if (!profile?.consents.voice_processing) { interrupt(); navigation.navigate("Consent", { mode: "voice" }); return; }
    interrupt();
    const key = activity.current;
    setProblem("");
    setPhase("requesting");
    try {
      const mic = await openMicrophone(() => { void finishRecording(); }, maxAudioSeconds);
      if (activity.current !== key) { mic.cancel(); return; }
      recording.current = mic;
      setPhase("listening");
    } catch {
      if (activity.current !== key) return;
      setPhase("idle");
      setProblem(copy("Das Mikrofon ist nicht verfügbar. Du kannst deine Antwort tippen.", "The microphone is unavailable. You can type your reply."));
      setTextMode(true);
    }
  }

  function go(next: Tab) {
    if (next !== tab) interrupt();
    setTab(next);
    mainRef.current?.scrollTo({ top: 0 });
  }

  const count = state?.lessons.filter((item) => item.completed).length ?? 0;
  const caption = reply?.caption;
  const status = phase === "thinking" ? copy("Learni antwortet …", "Learni is replying…")
    : phase === "requesting" ? copy("Mikrofon wird geöffnet …", "Opening the microphone…")
    : listening ? copy("Learni hört zu", "Learni is listening")
    : speaking ? copy("Learni spricht", "Learni is speaking")
    : copy("Bereit zum Sprechen", "Ready to talk");
  const micLabel = listening ? copy("Aufnahme senden", "Send recording") : reply
    ? copy("Antwort sprechen", "Speak your reply") : copy("Mit Learni sprechen", "Talk to Learni");

  return (
    <div className="studio" data-theme={theme.scheme}>
      <main className="studio-scroll" ref={mainRef}>
        <div className="studio-inner">
          <header className="studio-nav">
            <button className="studio-brand" onClick={() => go("studio")} aria-label="Learni">learni<span>.</span></button>
            <nav aria-label={copy("Hauptnavigation", "Main navigation")}>
              {tabs.map((item, i) => <button key={item} aria-current={tab === item ? "page" : undefined} onClick={() => go(item)}>{courseNames[locale][i]}</button>)}
            </nav>
            <button className="studio-language" disabled={busy || listening} onClick={() => { interrupt(); navigation.navigate("Language", { mode: "switch" }); }} aria-label={copy("Lernsprache wechseln", "Change study language")}>
              <span>{target}</span><b>{language.toUpperCase()}</b>
            </button>
          </header>

          {tab === "studio" && <>
            <section className="studio-stage" data-phase={phase} aria-labelledby="voice-title">
              <div className="studio-intro">
                <h1 id="voice-title">{copy("Dein Gespräch", "Your conversation")}</h1>
                {lesson && <p>{target}<span aria-hidden="true"> / </span>{lesson.title}</p>}
              </div>
              <div className="studio-presence">
                <div className="studio-orb" aria-hidden="true"><i /><i /><span /></div>
                <span className="studio-status" role="status"><i />{status}</span>
              </div>
              <div className="studio-caption" aria-live="polite">
                {caption ? <>
                  <p lang={language}>{caption}</p>
                  {translation && reply?.translation && reply.translation !== caption && <small>{reply.translation}</small>}
                </> : <p>{lesson?.goal ?? copy("Hier beginnt dein Gespräch mit Learni.", "Your conversation with Learni starts here.")}</p>}
                {explanation && <div className="studio-explanation">
                  <small><strong>{copy("Kurz erklärt", "Quick explanation")}</strong> · {explanation}</small>
                  <button type="button" disabled={busy || listening} onClick={() => playExplanation(explanation)}>
                    {copy("Erklärung anhören", "Listen to explanation")}
                  </button>
                </div>}
                {reply?.transcript && <small className="studio-transcript">{copy("Du", "You")} · <span lang={language}>{reply.transcript}</span></small>}
              </div>
              <div className="studio-controls">
                <button type="button" disabled={!reply || busy || listening} onClick={() => { if (reply) play(reply, true); }}>{copy("Langsamer", "Slower")}</button>
                <button className="studio-primary" type="button" disabled={busy || (blocked && !listening)} onClick={() => void talk()}><span className="studio-mic" aria-hidden="true" />{micLabel}</button>
                <button type="button" aria-pressed={translation} onClick={() => setTranslation(!translation)}>{copy("Übersetzung", "Translation")}</button>
              </div>
              <div className="studio-utility">
                <button disabled={!reply || busy || listening} onClick={() => { if (speaking) interrupt(); else if (reply) play(reply); }}>{speaking ? copy("Stopp", "Stop") : copy("Wiederholen", "Replay")}</button>
                <button aria-pressed={voice} onClick={() => { if (speaking) interrupt(); setVoice(!voice); }}>{voice ? copy("Ton an", "Sound on") : copy("Ton aus", "Sound off")}</button>
                <button aria-expanded={textMode} onClick={() => setTextMode(!textMode)}>{copy("Antwort tippen", "Type a reply")}</button>
                {listening && <button onClick={interrupt}>{copy("Aufnahme verwerfen", "Discard recording")}</button>}
              </div>
              {textMode && <form className="studio-form" onSubmit={(event) => {
                event.preventDefault();
                if (!text.trim() || blocked || busy || listening) return;
                interrupt();
                void send({ text: text.trim() });
              }}>
                <input aria-label={copy("Deine Antwort", "Your reply")} maxLength={500} value={text} onChange={(event) => setText(event.currentTarget.value)} placeholder={copy("Deine Antwort", "Your reply")} />
                <button className="studio-primary" disabled={!text.trim() || blocked || busy || listening}>{copy("Senden", "Send")}</button>
              </form>}
              {state && blocked && <p className="studio-note">{state.credits.limit
                ? copy("Deine Credits für heute sind aufgebraucht.", "You’ve used today’s credits.")
                : copy("Für Gespräche brauchst du aktive Credits.", "You need active credits to start a conversation.")}</p>}
              {lesson && <p className="studio-note" role="status">{lesson.completed
                ? copy("Lektion abgeschlossen · 15 XP", "Lesson complete · 15 XP")
                : copy(`${lesson.spoken_turns} von ${state?.turns_per_lesson} gesprochenen Antworten`, `${lesson.spoken_turns} of ${state?.turns_per_lesson} spoken replies`)}</p>}
            </section>
            {state && <section className="studio-stats" aria-label={copy("Lernfortschritt", "Progress")}>
              {[[state.hearts ?? "∞", copy("Herzen", "Hearts")], [state.xp, "XP"], [state.credits.remaining, "Credits"]].map(([value, label]) =>
                <div key={label}><strong>{value}</strong><span>{label}</span></div>)}
            </section>}
          </>}

          {tab === "path" && <section className="studio-page" aria-labelledby="path-title">
            <h1 id="path-title">{copy("Dein Lernpfad", "Your course")}</h1>
            {state && <>
              <p>{target} · {count} / {state.lessons.length} {copy("Lektionen abgeschlossen", "lessons complete")}</p>
              <p className="studio-source">
                <span>{copy("Kursquelle", "Course source")}</span>
                <a href={state.source.url} target="_blank" rel="noreferrer">{state.source.publisher} · {state.source.title}</a>
                {language === "en" && <span>learningenglish.voanews.com</span>}
              </p>
              <div className="studio-course">
                {state.lessons.map((item) => <article key={item.id} className="studio-panel studio-lesson">
                  <div>
                    <h2>{item.title}</h2>
                    <p>{item.goal}</p>
                    <a className="studio-lesson-source" href={item.source_url ?? state.source.url} target="_blank" rel="noreferrer">
                      {copy("Originaleinheit", "Source unit")} {item.reference}{item.page > 0 && (
                        <> · {copy(`PDF-Seite ${item.page}`, `PDF page ${item.page}`)}</>
                      )}
                    </a>
                  </div>
                  <button className="studio-primary" onClick={() => { setChosen(item.id); setReply(null); setProblem(""); go("studio"); }}>
                    {item.completed ? copy("Wiederholen", "Review") : copy("Öffnen", "Open")}
                  </button>
                </article>)}
              </div>
            </>}
          </section>}

          {tab === "profile" && <section className="studio-page" aria-labelledby="profile-title">
            <h1 id="profile-title">{copy("Dein Lernprofil", "Your learning profile")}</h1>
            {state && <>
              <div className="studio-stats">
                {[[state.level, copy("Einstufung", "Placement")], [state.spoken_turns, copy("Gesprochene Antworten", "Spoken replies")], [state.xp, "XP"]].map(([value, label]) =>
                  <div key={label}><strong>{value}</strong><span>{label}</span></div>)}
              </div>
              {state.lessons.some((item) => item.objective_demonstrated) && <div className="studio-panel">
                <h2>{copy("Was du schon gezeigt hast", "What you’ve demonstrated")}</h2>
                <ul>{state.lessons.filter((item) => item.objective_demonstrated).map((item) => <li key={item.id}>{item.title}</li>)}</ul>
              </div>}
              <div className="studio-panel"><h2>{copy("Was du weiter üben kannst", "What to practise next")}</h2>
                {state.practice_focus.length ? <ul>{state.practice_focus.map((skill) => <li key={skill}>
                  {({ vocabulary: copy("Wortschatz", "Vocabulary"), grammar: copy("Grammatik", "Grammar"), comprehension: copy("Verstehen", "Comprehension") } as Record<string, string>)[skill]}
                </li>)}</ul> : <p>{copy("Learni sammelt Übungsschwerpunkte in deinen Gesprächen.", "Learni identifies areas to practise during your conversations.")}</p>}
              </div>
            </>}
            <form className="studio-panel studio-profile" onSubmit={(event) => {
              event.preventDefault();
              if (saving) return;
              setSaving(true);
              void patchProfile({ interests: { hobbies, favorite_animal: favorite } })
                .then(() => setProfileStatus(copy("Gespeichert.", "Saved.")))
                .catch(() => setProfileStatus(copy("Speichern fehlgeschlagen.", "Couldn’t save.")))
                .finally(() => setSaving(false));
            }}>
              <h2>{copy("Deine Interessen", "Your interests")}</h2>
              <p>{copy("Learni kann deine Interessen als Gesprächsideen verwenden.", "Learni can use your interests for conversation ideas.")}</p>
              <label>{copy("Hobbys", "Hobbies")}<input value={hobbies} maxLength={120} onChange={(e) => setHobbies(e.currentTarget.value)} /></label>
              <label>{copy("Lieblingstier", "Favourite animal")}<input value={favorite} maxLength={50} onChange={(e) => setFavorite(e.currentTarget.value)} /></label>
              <div><button className="studio-primary" disabled={saving}>{copy("Speichern", "Save")}</button> <span role="status">{profileStatus}</span></div>
            </form>
            <button className="studio-primary" onClick={() => navigation.navigate("Profile")}>{copy("Konto und Einstellungen", "Account and settings")}</button>
          </section>}

          {loading && <p role="status">{copy("Lernpfad wird geladen …", "Loading your course…")}</p>}
          {problem && <div className="studio-panel studio-error" role="status">{problem}{!state && !loading && api.studio && <button onClick={() => setLoadAgain(loadAgain + 1)}>{copy("Erneut laden", "Retry")}</button>}</div>}
          <footer>{copy("Learni ist ein KI-Sprachtrainer.", "Learni is an AI language tutor.")}{(isTest || reply?.test_mode) && <span> · {copy("Testmodus", "Test mode")}</span>}</footer>
        </div>
      </main>
    </div>
  );
}
