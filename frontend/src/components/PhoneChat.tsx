import { useState } from "react";
import type { DemoApi } from "../api/client";
import type { Replay, ReplyChoice } from "../api/types";
import { dayMonth } from "../format";
import { AlertBubble } from "./AlertBubble";

const REPLY_LABEL: Record<ReplyChoice, string> = { done: "Done", not_done: "Not done" };
const ACK: Record<ReplyChoice, string> = {
  done: "Thank you. Your reply is saved: done.",
  not_done: "Thank you. Your reply is saved: not done.",
};

interface Props {
  api: DemoApi;
  replay: Replay;
}

export function PhoneChat({ api, replay }: Props) {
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
          <strong>Paala</strong>
          <span>frost alerts</span>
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

        {reply && <div className="bubble bubble-out">{REPLY_LABEL[reply]}</div>}
        {saved && reply && <div className="bubble bubble-in">{ACK[reply]}</div>}
      </div>

      {replay.message && !reply && (
        <footer className="phone-replies">
          {(Object.keys(REPLY_LABEL) as ReplyChoice[]).map((choice) => (
            <button key={choice} className={`btn btn-${choice}`} onClick={() => send(choice)}>
              {REPLY_LABEL[choice]}
            </button>
          ))}
        </footer>
      )}
    </div>
  );
}
