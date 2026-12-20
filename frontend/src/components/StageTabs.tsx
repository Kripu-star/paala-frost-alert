import type { Stage } from "../api/types";

const STAGES: { key: Stage; label: string; hint: string }[] = [
  { key: "vegetative", label: "Seedling", hint: "Leaves only" },
  { key: "flowering", label: "Flowering", hint: "Yellow fields, most at risk" },
  { key: "pod", label: "Pod formation", hint: "Seeds filling in" },
];

interface Props {
  stage: Stage;
  onChange: (stage: Stage) => void;
}

export function StageTabs({ stage, onChange }: Props) {
  return (
    <div className="stage-tabs" role="group" aria-label="Crop stage">
      {STAGES.map((s) => (
        <button
          key={s.key}
          className="stage-tab"
          aria-pressed={s.key === stage}
          onClick={() => onChange(s.key)}
        >
          <strong>{s.label}</strong>
          <span>{s.hint}</span>
        </button>
      ))}
    </div>
  );
}
