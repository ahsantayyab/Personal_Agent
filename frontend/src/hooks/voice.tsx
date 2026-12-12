import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";

/**
 * Voice input (speech-to-text) and output (text-to-speech) using the browser's
 * built-in Web Speech API. No downloads and no extra RAM.
 * Privacy: Chrome/Edge send microphone audio to Google/Microsoft for recognition.
 * Local Whisper is planned as a private alternative.
 */

export interface VoiceSettings {
  speakReplies: boolean;
  lang: string;
}

const STORAGE_KEY = "aura.voice";
const DEFAULTS: VoiceSettings = { speakReplies: false, lang: "en-US" };

export const VOICE_LANGUAGES = [
  { value: "en-US", label: "English (US)" },
  { value: "en-IN", label: "English (India) - good for Roman Urdu mix" },
  { value: "ur-PK", label: "اردو Urdu (Pakistan)" },
];

function loadSettings(): VoiceSettings {
  try {
    return { ...DEFAULTS, ...JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "{}") };
  } catch {
    return DEFAULTS;
  }
}

/** Remove Markdown symbols so the voice doesn't read "asterisk asterisk". */
export function textForSpeech(text: string): string {
  return text
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/[*_`#>]/g, "")
    .replace(/^\s*[-•]\s+/gm, "")
    .replace(/\s+/g, " ")
    .trim();
}

interface ListenHandlers {
  onInterim?: (text: string) => void;
  onFinal: (text: string) => void;
  onError?: (message: string) => void;
}

interface VoiceContextValue {
  settings: VoiceSettings;
  updateSettings: (patch: Partial<VoiceSettings>) => void;
  canListen: boolean;
  canSpeak: boolean;
  listening: boolean;
  listen: (handlers: ListenHandlers) => void;
  stopListening: () => void;
  speak: (text: string) => void;
  stopSpeaking: () => void;
}

const VoiceContext = createContext<VoiceContextValue | null>(null);

const ERROR_MESSAGES: Record<string, string> = {
  "not-allowed": "Microphone permission was denied. Allow it in the browser's address bar.",
  "no-speech": "I didn't hear anything. Try again.",
  network: "Speech recognition needs an internet connection in this browser.",
  "audio-capture": "No microphone was found.",
};

export function VoiceProvider({ children }: { children: ReactNode }) {
  const [settings, setSettings] = useState<VoiceSettings>(loadSettings);
  const [listening, setListening] = useState(false);
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);

  const Recognition = typeof window !== "undefined"
    ? (window.SpeechRecognition ?? window.webkitSpeechRecognition)
    : undefined;
  const canListen = Boolean(Recognition);
  const canSpeak = typeof window !== "undefined" && "speechSynthesis" in window;

  useEffect(() => {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(settings));
  }, [settings]);

  const updateSettings = useCallback(
    (patch: Partial<VoiceSettings>) => setSettings((current) => ({ ...current, ...patch })),
    [],
  );

  const stopSpeaking = useCallback(() => {
    if (canSpeak) window.speechSynthesis.cancel();
  }, [canSpeak]);

  const speak = useCallback(
    (text: string) => {
      if (!canSpeak) return;
      const clean = textForSpeech(text);
      if (!clean) return;
      window.speechSynthesis.cancel();
      const utterance = new SpeechSynthesisUtterance(clean);
      utterance.lang = settings.lang;
      const voice = window.speechSynthesis
        .getVoices()
        .find((v) => v.lang.toLowerCase().startsWith(settings.lang.slice(0, 2).toLowerCase()));
      if (voice) utterance.voice = voice;
      window.speechSynthesis.speak(utterance);
    },
    [canSpeak, settings.lang],
  );

  const stopListening = useCallback(() => recognitionRef.current?.stop(), []);

  const listen = useCallback(
    ({ onInterim, onFinal, onError }: ListenHandlers) => {
      if (!Recognition) return;
      recognitionRef.current?.abort();
      stopSpeaking(); // don't let AURA hear itself

      const recognition = new Recognition();
      recognition.lang = settings.lang;
      recognition.continuous = false;
      recognition.interimResults = true;
      let finalText = "";

      recognition.onresult = (event) => {
        let interim = "";
        for (let i = event.resultIndex; i < event.results.length; i++) {
          const transcript = event.results[i][0].transcript;
          if (event.results[i].isFinal) finalText += transcript;
          else interim += transcript;
        }
        onInterim?.((finalText + interim).trim());
      };
      recognition.onerror = (event) => {
        if (event.error !== "aborted") onError?.(ERROR_MESSAGES[event.error] ?? `Voice error: ${event.error}`);
      };
      recognition.onend = () => {
        setListening(false);
        recognitionRef.current = null;
        if (finalText.trim()) onFinal(finalText.trim());
      };

      recognitionRef.current = recognition;
      setListening(true);
      recognition.start();
    },
    [Recognition, settings.lang, stopSpeaking],
  );

  const value = useMemo(
    () => ({
      settings, updateSettings, canListen, canSpeak, listening,
      listen, stopListening, speak, stopSpeaking,
    }),
    [settings, updateSettings, canListen, canSpeak, listening, listen, stopListening, speak, stopSpeaking],
  );

  return <VoiceContext.Provider value={value}>{children}</VoiceContext.Provider>;
}

export function useVoice(): VoiceContextValue {
  const context = useContext(VoiceContext);
  if (!context) throw new Error("useVoice must be used inside <VoiceProvider>");
  return context;
}
