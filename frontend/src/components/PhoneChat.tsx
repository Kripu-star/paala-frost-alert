import { useState } from "react";
import type { DemoApi } from "../api/client";
import type { Lang, Replay, ReplyChoice } from "../api/types";
import { dayMonth } from "../format";
import { AlertBubble } from "./AlertBubble";

// The same reply buttons and answers as the WhatsApp bot (backend/services/onboarding.py).
const REPLY_LABEL: Record<Lang, Record<ReplyChoice, string>> = {
  hi: { done: "✅ हो गया", not_done: "❌ नहीं हो पाया" },
  en: { done: "✅ Done", not_done: "❌ Could not do it" },
};
const ACK: Record<Lang, Record<ReplyChoice, string>> = {
  hi: { done: "धन्यवाद! ✅ दर्ज हुआ: काम हो गया।",
        not_done: "धन्यवाद, दर्ज हुआ। दूसरे उपायों के लिए आज रात से पहले अपने नज़दीकी KVK या कृषि अधिकारी से सलाह लें।" },
  en: { done: "Thank you! ✅ Saved: done.",
        not_done: "Thanks, saved. For other options, check with your nearest KVK or agriculture officer before tonight." },
};

interface Props {
  api: DemoApi;
  replay: Replay;
  lang: Lang;
}

export function PhoneChat({ api, replay, lang }: Props) {
  const [reply, setReply] = useState<ReplyChoice | null>(null);
  const [saved, setSaved] = useState(false);

  async function send(choice: ReplyChoice) {
    setReply(choice);
    await api.reply(replay.alert_id, choice);
    setSaved(true);
  }

  return (
    <div className="phone">
      <header className="phone-header">
        <span className="phone-avatar">P</span>
        <div>
          <strong>Paala Sahayak</strong>
          <span>WhatsApp</span>
        </div>
      </header>

      <div className="phone-screen">
        <p className="phone-stamp">{dayMonth(replay.night_of)} · afternoon</p>

        {replay.message ? (
          <AlertBubble message={replay.message} why={replay.why} />
        ) : (
          <div className="phone-quiet">
            <p>No message today.</p>
            <span>Paala stays quiet when the crop is safe. A warning that cries wolf stops being read.</span>
          </div>
        )}

        {reply && <div className="bubble bubble-out">{REPLY_LABEL[lang][reply]}</div>}
        {saved && reply && <div className="bubble bubble-in">{ACK[lang][reply]}</div>}
      </div>

      {replay.message && !reply && (
        <footer className="phone-replies">
          {(Object.keys(REPLY_LABEL[lang]) as ReplyChoice[]).map((choice) => (
            <button key={choice} className={`btn btn-${choice}`} onClick={() => send(choice)}>
              {REPLY_LABEL[lang][choice]}
            </button>
          ))}
        </footer>
      )}
    </div>
  );
}
