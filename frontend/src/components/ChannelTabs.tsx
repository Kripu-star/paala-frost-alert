export type Channel = "call" | "whatsapp";

const CHANNELS: { key: Channel; label: string; hint: string }[] = [
  { key: "call", label: "📞 Phone call", hint: "Works today, on any phone" },
  { key: "whatsapp", label: "📱 WhatsApp", hint: "Built; opens to farmers after Meta approval" },
];

interface Props {
  channel: Channel;
  onChange: (channel: Channel) => void;
}

export function ChannelTabs({ channel, onChange }: Props) {
  return (
    <div className="stage-tabs channel-tabs" role="group" aria-label="How the farmer is reached">
      {CHANNELS.map((c) => (
        <button key={c.key} className="stage-tab" aria-pressed={c.key === channel} onClick={() => onChange(c.key)}>
          <strong>{c.label}</strong>
          <span>{c.hint}</span>
        </button>
      ))}
    </div>
  );
}
