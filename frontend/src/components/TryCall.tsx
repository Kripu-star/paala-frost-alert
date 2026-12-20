import { PAALA_NUMBER, displayNumber } from "../config";
import { CallVideo, HAS_CALL_VIDEO } from "./CallVideo";

const STEPS = [
  { n: "1", title: "Give a missed call", text: "Call the Paala line. It rings once and drops: the call is free." },
  { n: "2", title: "Answer the call-back", text: "Paala calls you back in a few seconds, in Hindi." },
  { n: "3", title: "Press, then type your PIN", text: "Press 2 for flowering mustard, then your PIN code and #." },
  { n: "4", title: "Hear your Paala number", text: "You're registered, and frost nights reach you as a call." },
];

export function TryCall() {
  return (
    <section className="try" id="try-call" aria-labelledby="try-title">
      <div className="try-card">
        <p className="sticker sticker-rose">Live line</p>
        <h2 id="try-title">Try it on your own phone</h2>
        <p className="try-number">{displayNumber(PAALA_NUMBER)}</p>
        <a className="btn btn-big btn-call" href={`tel:${PAALA_NUMBER}`}>
          📞 Give a missed call
        </a>

        <ol className="try-steps">
          {STEPS.map((s) => (
            <li key={s.n}>
              <span className="try-step-n">{s.n}</span>
              <div>
                <strong>{s.title}</strong>
                <p>{s.text}</p>
              </div>
            </li>
          ))}
        </ol>

        <div className="try-note">
          <strong>Honest catch:</strong> Paala runs on a free Twilio trial, which only calls back phones we have
          verified. Judging in person? Ask us: adding your number takes a minute. Everyone else can{" "}
          {HAS_CALL_VIDEO ? "watch a real call recorded below, or " : ""}try the same calls, step by step, in
          the web demo. The number is in the US for now; a launch would use an Indian missed-call number.
        </div>
      </div>
      <CallVideo />
    </section>
  );
}
