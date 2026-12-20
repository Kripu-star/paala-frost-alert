import type { Replay } from "../api/types";

// What the farmer hears on the call, readable without answering it.
export function Transcript({ replay }: { replay: Replay }) {
  const m = replay.message;
  return (
    <details className="transcript" open>
      <summary>What the farmer hears</summary>
      {m ? (
        <>
          <p className="transcript-lead">{m.text}</p>
          <ol>
            {m.actions.map((a) => (
              <li key={a.id}>{a.text}</li>
            ))}
          </ol>
          {m.audio_url && <audio controls src={m.audio_url} className="transcript-audio" />}
        </>
      ) : (
        <p className="transcript-lead">Nothing: no call tonight. The crop is safe at this stage.</p>
      )}
    </details>
  );
}
