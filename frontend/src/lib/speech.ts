/** Never fall back to the default (possibly network-backed) speech services. */
interface Recognition {
  lang: string;
  processLocally: boolean;
  start(): void;
  abort(): void;
  onresult: (event: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void;
  onend: () => void;
  onerror: () => void;
}
type LocalRecognition = {
  new (): Recognition;
  available?: (options: { langs: string[]; processLocally: boolean }) => Promise<string>;
};

function engine() {
  const w = window as Window & { SpeechRecognition?: LocalRecognition; webkitSpeechRecognition?: LocalRecognition };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition;
}

/** Check for the API without starting the browser's speech service on page load. */
export function supportsLocalRecognition() {
  const API = engine();
  return !!API?.available && "processLocally" in API.prototype;
}

export async function canRecognize() {
  try {
    const API = engine();
    return (
      !!API &&
      "processLocally" in new API() &&
      !!API.available &&
      (await API.available({ langs: ["en-US"], processLocally: true })) === "available"
    );
  } catch {
    return false;
  }
}

export function recognize(done: (text: string) => void, failed: () => void) {
  const API = engine();
  if (!API) throw new Error("Speech unavailable");
  const input = new API();
  if (!("processLocally" in input)) throw new Error("Local recognition unavailable");
  input.lang = "en-US";
  input.processLocally = true;
  if (!input.processLocally) throw new Error("Local recognition unavailable");
  let active = true;
  input.onresult = (e) => {
    if (active) {
      const text = e.results[0]?.[0]?.transcript;
      if (text) done(text);
      else failed();
    }
    active = false;
  };
  input.onend = input.onerror = () => {
    if (active) failed();
    active = false;
  };
  input.start();
  return () => {
    active = false;
    input.abort();
  };
}

export function speak(text: string, failed: () => void) {
  const synth = window.speechSynthesis;
  const voice = synth?.getVoices().find((v) => v.localService && /^en[-_]/i.test(v.lang));
  if (!voice) return failed();
  synth.cancel();
  const message = new SpeechSynthesisUtterance(text);
  message.lang = voice.lang;
  message.voice = voice;
  message.onerror = (e) => {
    if (!["canceled", "interrupted"].includes(e.error)) failed();
  };
  synth.speak(message);
}
