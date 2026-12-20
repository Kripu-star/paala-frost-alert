import type { Message } from "../api/types";

interface Props {
  message: Message;
  why: string;
}

export function AlertBubble({ message, why }: Props) {
  return (
    <div className="bubble bubble-in">
      <p className="bubble-lead">❄ {message.text}</p>
      <ol className="bubble-actions">
        {message.actions.map((action) => (
          <li key={action.id}>
            {action.text}
            {action.safety && <p className="bubble-safety">⚠ {action.safety}</p>}
          </li>
        ))}
      </ol>
      <p className="bubble-why">
        <strong>Why this alert:</strong> {why}
      </p>
      {message.audio_url ? (
        <audio controls src={message.audio_url} className="bubble-audio" />
      ) : (
        <p className="bubble-voice">▶ Voice note · not recorded yet</p>
      )}
    </div>
  );
}
