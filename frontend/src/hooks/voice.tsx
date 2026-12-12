import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import { apiRequest } from "../api/client";
import { afterWakeWord, isMusicControl, isMuteCommand, isUnmuteCommand, stopsMusic } from "../lib/voiceCommands";

/**
 * Hands-free voice, like a smart speaker, using the browser's Web Speech API:
 * - Always listening once switched on (restarts itself after every pause).
 * - "mute" / "chup ho jao" → stops reacting; "Alexa suno" / "ab mujhe suno" / "unmute" → listens again.
 * - Keeps listening while Alexa speaks: talking over her stops her (her own echo is ignored).
 * - Speaks streamed replies sentence by sentence, so she starts talking right away.
 * - "Music mode": while a song plays, only sentences that start with "Alexa …" count,
 *   so song lyrics are not mistaken for commands.
 * - Speaks with the most natural voice available (Microsoft "Natural" voices in Edge).
 *
 * Privacy: Edge/Chrome send microphone audio to Microsoft/Google for recognition.
 */

export interface VoiceSettings {
  /** Speak every reply, also typed ones. */
  speakReplies: boolean;
  /** Recognition language. */
  lang: string;
  /** Chosen voice name ("" = pick the best automatically). */
  voiceName: string;
  rate: number;
  pitch: number;
  /** Hands-free listening switched on (remembered across restarts). */
  handsFree: boolean;
  /** Keep listening while Alexa speaks, so you can interrupt her. */
  bargeIn: boolean;
}

export type VoiceMode = "off" | "listening" | "muted" | "speaking";

/** The recognizer delivers its final text ~1 s after the sound: Alexa's echo can arrive after she stopped. */
export const ECHO_TAIL_MS = 4000;
/** Edge sometimes stops delivering anything without ending the session: restart after this long. */
export const RECOGNITION_STALL_MS = 60_000;
/** Tell the server log what the mic is doing (error codes only, never what was said). */
const lastReport: Record<string, number> = {};
export function reportVoiceEvent(event: string, detail = "") {
  const now = Date.now();
  if (now - (lastReport[event] ?? 0) < 10_000) return; // at most one per kind every 10 s
  lastReport[event] = now;
  void apiRequest("POST", "/client-log", { event, detail: detail.slice(0, 200) }).catch(() => undefined);
}

/** Music mode ends by itself this long after a song of unknown length started. */
const MUSIC_DEFAULT_MS = 6 * 60_000;

const STORAGE_KEY = "alexa.voice";
const DEFAULTS: VoiceSettings = {
  speakReplies: false,
  lang: "en-IN",
  voiceName: "",
  rate: 1,
  pitch: 1,
  handsFree: false,
  bargeIn: true,
};

export const VOICE_LANGUAGES = [
  { value: "en-IN", label: "English (India) – best for Roman Urdu / Hinglish" },
  { value: "en-US", label: "English (US)" },
  { value: "ur-PK", label: "اردو Urdu (Pakistan) – writes in Urdu script" },
  { value: "hi-IN", label: "Hindi (India)" },
];

/** Preferred natural voices per language (Microsoft Edge online voices). */
const PREFERRED_VOICES: Record<string, string[]> = {
  "en-IN": ["Neerja", "Prabhat"],
  "en-US": ["Ava", "Emma", "Jenny", "Aria", "Andrew"],
  "ur-PK": ["Uzma", "Asad"],
  "hi-IN": ["Swara", "Madhur"],
};

function loadSettings(): VoiceSettings {
  try {
    return { ...DEFAULTS, ...JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "{}") };
  } catch {
    return DEFAULTS;
  }
}

/** Remove Markdown, links and emoji so the voice doesn't read symbols. */
export function textForSpeech(text: string): string {
  return text
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    .replace(/https?:\/\/\S+/g, "")
    .replace(/[*_`#>]/g, "")
    .replace(/^\s*(?:[-•]|\d+\.)\s+/gm, "")
    .replace(/\p{Extended_Pictographic}|️/gu, "")
    .replace(/\s+/g, " ")
    .trim();
}

/** Split into sentence-sized pieces: long utterances get cut off in Chromium browsers. */
export function speechChunks(text: string, max = 180): string[] {
  const sentences = text.match(/[^.!?۔؟\n]+[.!?۔؟]*/g) ?? [text];
  const chunks: string[] = [];
  let current = "";
  for (const sentence of sentences.map((s) => s.trim()).filter(Boolean)) {
    if ((current + " " + sentence).trim().length > max && current) {
      chunks.push(current);
      current = sentence;
    } else {
      current = (current + " " + sentence).trim();
    }
  }
  if (current) chunks.push(current);
  return chunks;
}

export function isNaturalVoice(voice: SpeechSynthesisVoice): boolean {
  return /natural|neural|online/i.test(voice.name);
}

export function pickVoice(
  voices: SpeechSynthesisVoice[],
  lang: string,
  name: string,
): SpeechSynthesisVoice | undefined {
  if (name) {
    const chosen = voices.find((v) => v.name === name);
    if (chosen) return chosen;
  }
  const base = lang.slice(0, 2).toLowerCase();
  const exact = voices.filter((v) => v.lang.toLowerCase() === lang.toLowerCase());
  const sameBase = voices.filter((v) => v.lang.toLowerCase().startsWith(base));
  for (const preferred of PREFERRED_VOICES[lang] ?? []) {
    const found = exact.find((v) => v.name.includes(preferred) && isNaturalVoice(v));
    if (found) return found;
  }
  return (
    exact.find(isNaturalVoice) ??
    sameBase.find(isNaturalVoice) ??
    exact[0] ??
    sameBase[0] ??
    voices.find((v) => v.lang.toLowerCase().startsWith("en") && isNaturalVoice(v))
  );
}

/** A voice that works without internet (Windows' own voices), for when online voices fail. */
export function pickLocalVoice(voices: SpeechSynthesisVoice[], lang: string): SpeechSynthesisVoice | undefined {
  const local = voices.filter((v) => v.localService || !isNaturalVoice(v));
  const base = lang.slice(0, 2).toLowerCase();
  return (
    local.find((v) => v.lang.toLowerCase() === lang.toLowerCase()) ??
    local.find((v) => v.lang.toLowerCase().startsWith(base)) ??
    local.find((v) => v.lang.toLowerCase().startsWith("en"))
  );
}

/** After an online voice failed, use the local voice for this long. */
const LOCAL_VOICE_MS = 10 * 60_000;
/** If speech hasn't started this long after being queued, the online voice is stuck. */
const SPEECH_START_TIMEOUT_MS = 6000;

type UtteranceHandler = (text: string) => void;

export interface SpeechStream {
  push: (text: string) => void;
  end: () => Promise<void>;
}

/** A sentence is complete at . ! ? (also Urdu ۔ ؟) followed by a space, or at a line break. */
const SENTENCE_END = /[.!?۔؟]+["”')\]]*\s+|\n+/;

const normalizeWords = (text: string) =>
  text.toLowerCase().replace(/[^\p{L}\p{N}\s]/gu, " ").split(/\s+/).filter(Boolean);

export const wordCount = (text: string) => normalizeWords(text).length;

/** True when what the mic heard is (mostly) Alexa's own voice coming back through the speakers. */
export function isEcho(heard: string, spoken: string): boolean {
  const words = normalizeWords(heard);
  if (!words.length || !spoken) return false;
  const said = new Set(normalizeWords(spoken));
  const matches = words.filter((w) => said.has(w)).length;
  return matches / words.length >= 0.5;
}

interface VoiceContextValue {
  settings: VoiceSettings;
  updateSettings: (patch: Partial<VoiceSettings>) => void;
  canListen: boolean;
  canSpeak: boolean;
  voices: SpeechSynthesisVoice[];
  mode: VoiceMode;
  musicMode: boolean;
  interim: string;
  error: string | null;
  startHandsFree: () => void;
  stopHandsFree: () => void;
  mute: () => void;
  unmute: () => void;
  /** `seconds`: the song's length, so music mode ends by itself when it is over. */
  setMusicMode: (on: boolean, seconds?: number | null) => void;
  speak: (text: string) => Promise<void>;
  beginSpeech: () => SpeechStream;
  stopSpeaking: () => void;
  /** The chat page registers here to receive what the user said. */
  setUtteranceHandler: (handler: UtteranceHandler | null) => void;
}

const VoiceContext = createContext<VoiceContextValue | null>(null);

const FATAL_ERRORS: Record<string, string> = {
  "not-allowed": "Mic ki ijazat nahi hai. Address bar se mic Allow karein, phir “Suno” dabayein.",
  "service-not-allowed": "Yahan speech recognition nahi chal sakti. Alexa ki desktop window (Edge) use karein.",
  "language-not-supported": "Ye zubaan speech recognition mein nahi hai. Settings mein doosri zubaan chunein.",
};
/** Temporary problems: keep retrying (slower each time) instead of giving up. */
const RETRY_ERRORS: Record<string, string> = {
  network: "Speech recognition ko internet chahiye. Dobara koshish kar rahi hoon…",
  "audio-capture": "Mic nahi mil raha (kisi aur app ne to nahi le liya?). Dobara koshish kar rahi hoon…",
};

interface VoiceProviderProps {
  children: ReactNode;
  /** Called when the user spoke but no chat page is open (e.g. to open it). */
  onUnhandledUtterance?: () => void;
}

export function VoiceProvider({ children, onUnhandledUtterance }: VoiceProviderProps) {
  const [settings, setSettings] = useState<VoiceSettings>(loadSettings);
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([]);
  const [listeningOn, setListeningOn] = useState(false);
  const [muted, setMuted] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [musicMode, setMusicModeState] = useState(false);
  const [interim, setInterim] = useState("");
  const [error, setError] = useState<string | null>(null);

  const Recognition =
    typeof window !== "undefined" ? (window.SpeechRecognition ?? window.webkitSpeechRecognition) : undefined;
  const canListen = Boolean(Recognition);
  const canSpeak = typeof window !== "undefined" && "speechSynthesis" in window;

  // Refs: the recognition callbacks outlive renders, so they read live values from here.
  const settingsRef = useRef(settings);
  settingsRef.current = settings;
  const voicesRef = useRef(voices);
  voicesRef.current = voices;
  const wantRef = useRef(false);
  const mutedRef = useRef(false);
  const musicRef = useRef(false);
  const speakingRef = useRef(false);
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);
  const restartTimer = useRef<number | undefined>(undefined);
  const backoffRef = useRef(250);
  const handlerRef = useRef<UtteranceHandler | null>(null);
  const queueRef = useRef<string[]>([]);
  const speakTokenRef = useRef(0);
  const lastActivityRef = useRef(Date.now());
  const localVoiceUntilRef = useRef(0);
  const musicTimer = useRef<number | undefined>(undefined);
  const unhandledRef = useRef(onUnhandledUtterance);
  unhandledRef.current = onUnhandledUtterance;

  useEffect(() => {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(settings));
  }, [settings]);

  useEffect(() => {
    if (!canSpeak) return;
    const synth = window.speechSynthesis;
    const load = () => {
      const list = synth.getVoices();
      // Natural voices first, then by language.
      setVoices(
        [...list].sort(
          (a, b) => Number(isNaturalVoice(b)) - Number(isNaturalVoice(a)) || a.lang.localeCompare(b.lang),
        ),
      );
    };
    load();
    synth.addEventListener?.("voiceschanged", load);
    return () => synth.removeEventListener?.("voiceschanged", load);
  }, [canSpeak]);

  const updateSettings = useCallback(
    (patch: Partial<VoiceSettings>) => setSettings((current) => ({ ...current, ...patch })),
    [],
  );

  // ---------- listening loop ----------

  const stopRecognition = useCallback(() => {
    window.clearTimeout(restartTimer.current);
    const recognition = recognitionRef.current;
    recognitionRef.current = null;
    if (recognition) {
      recognition.onend = null;
      recognition.abort();
    }
    setInterim("");
  }, []);

  const deliver = useCallback((text: string) => {
    if (handlerRef.current) handlerRef.current(text);
    else {
      queueRef.current.push(text);
      unhandledRef.current?.();
    }
  }, []);

  // `speak` and `handleFinal` call each other indirectly; a ref breaks the cycle.
  const speakRef = useRef<(text: string) => Promise<void>>(async () => {});

  const handleFinal = useCallback(
    (raw: string) => {
      let text = raw.trim();
      if (!text) return;

      if (mutedRef.current) {
        if (isUnmuteCommand(text)) {
          mutedRef.current = false;
          setMuted(false);
          void speakRef.current("Ji, main sun rahi hoon.");
        }
        return; // muted: everything else is ignored
      }
      if (isMuteCommand(text)) {
        mutedRef.current = true;
        setMuted(true);
        void speakRef.current("Theek hai. Jab zaroorat ho, boliye Alexa suno.");
        return;
      }
      if (musicRef.current) {
        // Music mode: only "Alexa ..." (or a short control like "pause karo") counts,
        // so lyrics aren't taken as commands.
        const command = afterWakeWord(text) ?? (isMusicControl(text) ? text : null);
        if (command === null) return;
        if (!command || isUnmuteCommand(text)) {
          setMusicModeRef.current(false);
          if (!command) void speakRef.current("Ji?");
          return;
        }
        if (stopsMusic(command)) setMusicModeRef.current(false); // paused: listen normally again
        text = command;
      } else {
        if (isUnmuteCommand(text)) return; // "Alexa suno" while already listening
        const command = afterWakeWord(text);
        if (command === "") {
          void speakRef.current("Ji?");
          return;
        }
        text = command ?? text;
      }
      deliver(text);
    },
    [deliver],
  );

  // What Alexa said recently, and until when the mic may still hear it: matching text is her own echo.
  const spokenTextRef = useRef("");
  const echoUntilRef = useRef(0);
  const inEchoWindow = () => speakingRef.current || Date.now() < echoUntilRef.current;
  const setMusicModeRef = useRef<(on: boolean, seconds?: number | null) => void>(() => {});
  const interruptRef = useRef<() => void>(() => {});

  const startRecognition = useCallback(() => {
    if (!Recognition || !wantRef.current || recognitionRef.current) return;
    if (speakingRef.current && !settingsRef.current.bargeIn) return;
    const recognition = new Recognition();
    recognition.lang = settingsRef.current.lang;
    recognition.continuous = true;
    recognition.interimResults = true;

    const take = (transcript: string) => {
      if (inEchoWindow() && isEcho(transcript, spokenTextRef.current)) return; // her own voice
      if (speakingRef.current) interruptRef.current(); // the user talked over Alexa
      handleFinal(transcript);
    };

    const alive = () => {
      lastActivityRef.current = Date.now();
    };
    recognition.onstart = alive;
    recognition.onaudiostart = alive;
    recognition.onspeechstart = alive;

    recognition.onresult = (event) => {
      alive();
      backoffRef.current = 250;
      setError((current) => (current && Object.values(RETRY_ERRORS).includes(current) ? null : current));
      let pending = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const transcript = event.results[i][0].transcript;
        if (event.results[i].isFinal) take(transcript);
        else pending += transcript;
      }
      pending = pending.trim();
      if (speakingRef.current) {
        // Barge-in: stop talking as soon as the user clearly starts speaking.
        if (pending && wordCount(pending) >= 2 && !isEcho(pending, spokenTextRef.current)) {
          interruptRef.current();
        } else {
          setInterim("");
          return;
        }
      }
      if (pending && inEchoWindow() && isEcho(pending, spokenTextRef.current)) pending = "";
      setInterim(mutedRef.current ? "" : pending);
    };
    recognition.onerror = (event) => {
      alive();
      if (event.error !== "no-speech" && event.error !== "aborted") reportVoiceEvent("voice-error", event.error);
      if (FATAL_ERRORS[event.error]) {
        wantRef.current = false;
        setListeningOn(false);
        setError(FATAL_ERRORS[event.error]);
      } else if (RETRY_ERRORS[event.error]) {
        setError(RETRY_ERRORS[event.error]);
        backoffRef.current = Math.min(backoffRef.current * 2, 10_000);
      }
      // "no-speech" and "aborted" are normal in a continuous session: just restart.
    };
    recognition.onend = () => {
      alive();
      if (recognitionRef.current !== recognition) return; // an old, replaced session
      recognitionRef.current = null;
      setInterim("");
      if (wantRef.current && (!speakingRef.current || settingsRef.current.bargeIn)) {
        restartTimer.current = window.setTimeout(startRecognition, backoffRef.current);
      }
    };

    recognitionRef.current = recognition;
    alive();
    try {
      recognition.start();
    } catch (err) {
      reportVoiceEvent("voice-start-failed", err instanceof Error ? err.name : "");
      recognitionRef.current = null;
      restartTimer.current = window.setTimeout(startRecognition, 1000);
    }
  }, [Recognition, handleFinal]);

  // ---------- speaking ----------

  const stopSpeaking = useCallback(() => {
    if (!canSpeak) return;
    speakTokenRef.current += 1;
    window.speechSynthesis.cancel();
    speakingRef.current = false;
    echoUntilRef.current = Date.now() + ECHO_TAIL_MS;
    setSpeaking(false);
    if (wantRef.current) startRecognition();
  }, [canSpeak, startRecognition]);
  interruptRef.current = stopSpeaking;

  /**
   * Start speaking text that is still arriving (a streamed reply): each finished sentence
   * is spoken right away. Call `end()` when the text is complete.
   */
  const beginSpeech = useCallback((): SpeechStream => {
    if (!canSpeak) return { push: () => {}, end: () => Promise.resolve() };

    const token = ++speakTokenRef.current;
    window.speechSynthesis.cancel();
    if (!inEchoWindow()) spokenTextRef.current = ""; // else the previous sentence can still echo
    speakingRef.current = true;
    setSpeaking(true);
    if (!settingsRef.current.bargeIn) stopRecognition(); // without barge-in, don't hear herself

    const { lang, voiceName, rate, pitch } = settingsRef.current;
    const useLocal = () => Date.now() < localVoiceUntilRef.current;
    let voice = useLocal()
      ? pickLocalVoice(voicesRef.current, lang) ?? pickVoice(voicesRef.current, lang, voiceName)
      : pickVoice(voicesRef.current, lang, voiceName);
    let buffer = "";
    let queued = 0;
    let ended = false;
    let started = false;
    let switched = false;
    let safety: number | undefined;
    let startCheck: number | undefined;
    const pending: { text: string; done: boolean }[] = [];
    let resolveDone: () => void = () => {};
    const done = new Promise<void>((resolve) => (resolveDone = resolve));

    const finish = () => {
      window.clearTimeout(safety);
      window.clearTimeout(startCheck);
      if (token === speakTokenRef.current) {
        speakingRef.current = false;
        echoUntilRef.current = Date.now() + ECHO_TAIL_MS; // the mic may still deliver her words
        setSpeaking(false);
        if (wantRef.current && !recognitionRef.current) {
          restartTimer.current = window.setTimeout(startRecognition, 300);
        }
      }
      resolveDone();
    };

    const enqueue = (chunk: string) => {
      const item = { text: chunk, done: false };
      pending.push(item);
      queued += 1;
      const utterance = new SpeechSynthesisUtterance(chunk);
      utterance.lang = voice?.lang ?? lang;
      if (voice) utterance.voice = voice;
      utterance.rate = rate;
      utterance.pitch = pitch;
      utterance.onstart = () => {
        started = true;
      };
      const settle = () => {
        item.done = true;
        queued -= 1;
        if (ended && queued === 0) finish();
      };
      utterance.onend = settle;
      utterance.onerror = (event) => {
        const code = (event as SpeechSynthesisErrorEvent | undefined)?.error ?? "";
        if (code !== "interrupted" && code !== "canceled") {
          reportVoiceEvent("tts-error", `${code} ${voice?.name ?? ""}`);
          item.done = false; // not heard: say it again with the local voice
          switchToLocal();
        }
        settle();
      };
      window.speechSynthesis.speak(utterance);
    };

    /** The online voice failed or is stuck: say everything not yet heard with Windows' own voice. */
    const switchToLocal = () => {
      if (switched || token !== speakTokenRef.current) return;
      const local = pickLocalVoice(voicesRef.current, lang);
      if (!local || local === voice) return;
      switched = true;
      localVoiceUntilRef.current = Date.now() + LOCAL_VOICE_MS;
      const unheard = pending.filter((item) => !item.done).map((item) => item.text);
      pending.forEach((item) => (item.done = true));
      voice = local;
      window.speechSynthesis.cancel(); // drop the failing voice's queue (they settle as "canceled")
      unheard.forEach(enqueue); // counted right away, so speech isn't "finished" early
    };

    const say = (piece: string) => {
      const clean = textForSpeech(piece);
      if (!clean || token !== speakTokenRef.current) return;
      for (const chunk of speechChunks(clean)) {
        spokenTextRef.current = (spokenTextRef.current + " " + chunk).slice(-1500);
        enqueue(chunk);
      }
      if (startCheck === undefined) {
        startCheck = window.setTimeout(() => {
          if (!started && token === speakTokenRef.current) {
            reportVoiceEvent("tts-stalled", voice?.name ?? "");
            switchToLocal();
          }
        }, SPEECH_START_TIMEOUT_MS);
      }
      // Some browsers never fire `end`; don't stay "speaking" forever.
      window.clearTimeout(safety);
      safety = window.setTimeout(finish, spokenTextRef.current.length * 90 + 5000);
    };

    return {
      push(text: string) {
        if (token !== speakTokenRef.current) return;
        buffer += text;
        let match: RegExpExecArray | null;
        while ((match = SENTENCE_END.exec(buffer))) {
          const cut = match.index + match[0].length;
          say(buffer.slice(0, cut));
          buffer = buffer.slice(cut);
        }
      },
      end() {
        if (token !== speakTokenRef.current) {
          resolveDone();
          return done;
        }
        say(buffer);
        buffer = "";
        ended = true;
        if (queued === 0) finish();
        return done;
      },
    };
  }, [canSpeak, startRecognition, stopRecognition]);

  const speak = useCallback(
    (text: string): Promise<void> => {
      const stream = beginSpeech();
      stream.push(text);
      return stream.end();
    },
    [beginSpeech],
  );
  speakRef.current = speak;

  // ---------- controls ----------

  const startHandsFree = useCallback(() => {
    if (!Recognition) return;
    setError(null);
    wantRef.current = true;
    mutedRef.current = false;
    setMuted(false);
    setListeningOn(true);
    updateSettings({ handsFree: true });
    startRecognition();
  }, [Recognition, startRecognition, updateSettings]);

  const stopHandsFree = useCallback(() => {
    wantRef.current = false;
    setListeningOn(false);
    updateSettings({ handsFree: false });
    stopRecognition();
  }, [stopRecognition, updateSettings]);

  const mute = useCallback(() => {
    mutedRef.current = true;
    setMuted(true);
  }, []);

  const unmute = useCallback(() => {
    mutedRef.current = false;
    setMuted(false);
  }, []);

  const setMusicMode = useCallback((on: boolean, seconds?: number | null) => {
    window.clearTimeout(musicTimer.current);
    musicRef.current = on;
    setMusicModeState(on);
    if (on) {
      // The song ends by itself: then listen normally again, without needing "Alexa".
      const ms = seconds && seconds > 0 ? seconds * 1000 + 15_000 : MUSIC_DEFAULT_MS;
      musicTimer.current = window.setTimeout(() => {
        musicRef.current = false;
        setMusicModeState(false);
      }, ms);
    }
  }, []);
  setMusicModeRef.current = setMusicMode;

  const setUtteranceHandler = useCallback((handler: UtteranceHandler | null) => {
    handlerRef.current = handler;
    if (handler && queueRef.current.length) {
      const queued = queueRef.current.splice(0);
      queued.forEach((text) => handler(text));
    }
  }, []);

  // Watchdog: the browser's recognizer sometimes goes silent without an "end" event, or a restart
  // gets lost. Then Alexa would look stuck: restart it.
  useEffect(() => {
    const timer = window.setInterval(() => {
      if (!wantRef.current) return;
      if (speakingRef.current && !settingsRef.current.bargeIn) return; // paused on purpose
      const idle = Date.now() - lastActivityRef.current;
      const current = recognitionRef.current;
      if (current && idle > RECOGNITION_STALL_MS) {
        // Stop it and let its normal "end" restart it (starting a new one while the old one is
        // still closing makes Edge fail). If even "end" never comes, replace it.
        reportVoiceEvent("voice-stalled", `${Math.round(idle / 1000)}s`);
        lastActivityRef.current = Date.now();
        current.abort();
        window.setTimeout(() => {
          if (recognitionRef.current === current) {
            recognitionRef.current = null;
            current.onend = null;
            startRecognition();
          }
        }, 3000);
      } else if (!current && idle > 15_000) {
        reportVoiceEvent("voice-restart-lost");
        lastActivityRef.current = Date.now();
        window.clearTimeout(restartTimer.current);
        startRecognition();
      }
    }, 5000);
    return () => {
      window.clearInterval(timer);
      window.clearTimeout(musicTimer.current);
    };
  }, [startRecognition]);

  // Resume hands-free listening after a restart if it was on.
  useEffect(() => {
    if (loadSettings().handsFree && Recognition) startHandsFree();
    return () => {
      wantRef.current = false;
      stopRecognition();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Language changed: restart the recognizer with the new language.
  useEffect(() => {
    if (wantRef.current && recognitionRef.current) {
      stopRecognition();
      startRecognition();
    }
  }, [settings.lang, startRecognition, stopRecognition]);

  const mode: VoiceMode = !listeningOn ? (speaking ? "speaking" : "off") : speaking ? "speaking" : muted ? "muted" : "listening";

  const value = useMemo(
    () => ({
      settings, updateSettings, canListen, canSpeak, voices, mode, musicMode, interim, error,
      startHandsFree, stopHandsFree, mute, unmute, setMusicMode, speak, beginSpeech, stopSpeaking, setUtteranceHandler,
    }),
    [
      settings, updateSettings, canListen, canSpeak, voices, mode, musicMode, interim, error,
      startHandsFree, stopHandsFree, mute, unmute, setMusicMode, speak, beginSpeech, stopSpeaking, setUtteranceHandler,
    ],
  );

  return <VoiceContext.Provider value={value}>{children}</VoiceContext.Provider>;
}

export function useVoice(): VoiceContextValue {
  const context = useContext(VoiceContext);
  if (!context) throw new Error("useVoice must be used inside <VoiceProvider>");
  return context;
}
