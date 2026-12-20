import { useEffect, useRef, useState } from "react";
import type { DemoApi } from "../api/client";
import type { Lang, Replay, ReplyChoice } from "../api/types";

// The 17:30 frost call: ring, answer, hear the voice note with captions,
// press 1 (done) or 2 (not done). The keypress goes to the same reply API.
const KEYS: { choice: ReplyChoice; digit: string; label: Record<Lang, string> }[] = [
  { choice: "done", digit: "1", label: { hi: "हो गया", en: "Done" } },
  { choice: "not_done", digit: "2", label: { hi: "नहीं हुआ", en: "Not done" } },
];
const PROMPT: Record<Lang, string> = {
  hi: "काम हो जाने पर 1 दबाएं। न हो पाए तो 2 दबाएं।",
  en: "Press 1 when you have acted. Press 2 if you could not.",
};
const THANKS: Record<ReplyChoice, Record<Lang, string>> = {
  done: { hi: "धन्यवाद। आपका जवाब दर्ज हो गया: काम हो गया।", en: "Thank you. Your reply is saved: done." },
  not_done: { hi: "धन्यवाद। आपका जवाब दर्ज हो गया: काम नहीं हुआ।", en: "Thank you. Your reply is saved: not done." },
};

type Phase = "ringing" | "live" | "ended";

const clock = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

interface Props {
  api: DemoApi;
  replay: Replay;
  lang: Lang;
}

export function PhoneCall({ api, replay, lang }: Props) {
  const [phase, setPhase] = useState<Phase>("ringing");
  const [seconds, setSeconds] = useState(0);
  const [reply, setReply] = useState<ReplyChoice | null>(null);
  const [saving, setSaving] = useState(false);
  const audio = useRef<HTMLAudioElement>(null);
  const message = replay.message;

  useEffect(() => {
    if (phase !== "live") return;
    const t = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(t);
  }, [phase]);

  function answer() {
    setPhase("live");
    // Started inside the click, so the browser allows the sound.
    audio.current?.play().catch(() => undefined);
  }

  async function press(choice: ReplyChoice) {
    setSaving(true);
    audio.current?.pause();
    try {
      await api.reply(replay.alert_id, choice);
      setReply(choice);
      setPhase("ended");
    } finally {
      setSaving(false);
    }
  }

  if (!message) {
    return (
      <div className="phone phone-call">
        <div className="phone-screen phone-screen-dark">
          <div className="phone-quiet">
            <p>No call tonight.</p>
            <span>Paala stays quiet when the crop is safe. A warning that cries wolf stops being heard.</span>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="phone phone-call">
      {message.audio_url && <audio ref={audio} src={message.audio_url} preload="auto" />}

      {phase === "ringing" && (
        <div className="phone-screen phone-screen-dark ringing">
          <p className="call-time">17:30</p>
          <span className="call-avatar" aria-hidden>P</span>
          <p className="call-name">Paala</p>
          <p className="call-sub">frost alert · incoming call</p>
          <button className="btn btn-answer" onClick={answer}>
            Answer
          </button>
        </div>
      )}

      {phase !== "ringing" && (
        <>
          <header className="phone-header">
            <span className="phone-avatar">P</span>
            <div>
              <strong>Paala · frost alert</strong>
              <span>{phase === "live" ? `on call · ${clock(seconds)}` : `call ended · ${clock(seconds)}`}</span>
            </div>
          </header>

          <div className="phone-screen">
            {!message.audio_url && (
              <p className="phone-stamp">Voice note plays here in the live demo</p>
            )}
            <div className="caption">
              <p className="caption-said">{message.text}</p>
              <ol className="caption-actions">
                {message.actions.map((action) => (
                  <li key={action.id}>
                    {action.text}
                    {action.safety && <p className="bubble-safety">⚠ {action.safety}</p>}
                  </li>
                ))}
              </ol>
            </div>

            {phase === "live" && (
              <>
                <div className="caption">
                  <p className="caption-said">{PROMPT[lang]}</p>
                </div>
                <div className="keypad keypad-reply" role="group" aria-label="Your answer">
                  {KEYS.map((k) => (
                    <button
                      key={k.choice}
                      className={`key key-${k.choice}`}
                      onClick={() => press(k.choice)}
                      disabled={saving}
                    >
                      <span className="key-digit">{k.digit}</span>
                      <span className="key-label">
                        <strong>{k.label[lang]}</strong>
                      </span>
                    </button>
                  ))}
                </div>
              </>
            )}

            {phase === "ended" && reply && (
              <div className="caption caption-done">
                <p className="caption-said">{THANKS[reply][lang]}</p>
              </div>
            )}

            <p className="bubble-why">
              <strong>Why this call:</strong> {replay.why}
            </p>
          </div>
        </>
      )}
    </div>
  );
}
