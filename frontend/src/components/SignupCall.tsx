import type { Lang, Stage } from "../api/types";

// The missed-call sign-up, as the farmer hears it. Pressing a key picks the
// crop stage for the replay, the same choice the real call makes.
const STAGES: { key: Stage; label: Record<Lang, string>; hint: string }[] = [
  { key: "vegetative", label: { hi: "पौध या बढ़वार", en: "Seedling" }, hint: "Leaves only" },
  { key: "flowering", label: { hi: "फूल आना", en: "Flowering" }, hint: "Yellow fields, most at risk" },
  { key: "pod", label: { hi: "फलियाँ बनना", en: "Pod formation" }, hint: "Seeds filling in" },
];

const ASK: Record<Lang, string> = {
  hi: "नमस्ते! आपकी सरसों अभी किस हालत में है?",
  en: "Hello! What stage is your mustard at?",
};
const PIN: Record<Lang, string> = {
  hi: "अपने गाँव का पिन कोड दबाएं, फिर हैश।",
  en: "Type your village PIN code, then hash.",
};
const DONE: Record<Lang, string> = {
  hi: "आपका पंजीकरण हो गया। आपका पाला नंबर है:",
  en: "You're registered. Your Paala number is:",
};

// Illustrative: the real call gives each farmer a random 6-digit ID.
const DEMO_ID = "482715";
const DEMO_PIN = "335001";

interface Props {
  stage: Stage;
  lang: Lang;
  onChange: (stage: Stage) => void;
}

export function SignupCall({ stage, lang, onChange }: Props) {
  return (
    <div className="phone phone-call">
      <header className="phone-header">
        <span className="phone-avatar">P</span>
        <div>
          <strong>Paala</strong>
          <span>calling you back</span>
        </div>
      </header>

      <div className="phone-screen">
        <p className="phone-stamp">You → Paala · missed call · free</p>

        <div className="caption">
          <p className="caption-said">{ASK[lang]}</p>
          {lang === "hi" && <p className="caption-sub">{ASK.en}</p>}
        </div>

        <div className="keypad" role="group" aria-label="Crop stage">
          {STAGES.map((s, i) => (
            <button
              key={s.key}
              className="key"
              aria-pressed={s.key === stage}
              onClick={() => onChange(s.key)}
            >
              <span className="key-digit">{i + 1}</span>
              <span className="key-label">
                <strong>{s.label[lang]}</strong>
                <span>{s.hint}</span>
              </span>
            </button>
          ))}
        </div>

        <div className="caption">
          <p className="caption-said">{PIN[lang]}</p>
          <p className="caption-digits" aria-label={`PIN ${DEMO_PIN}`}>
            {DEMO_PIN.split("").join(" ")} #
          </p>
        </div>

        <div className="caption caption-done">
          <p className="caption-said">{DONE[lang]}</p>
          <p className="paala-id" aria-label={`Paala ID ${DEMO_ID}`}>
            {DEMO_ID.split("").join(" ")}
          </p>
        </div>
      </div>
    </div>
  );
}
