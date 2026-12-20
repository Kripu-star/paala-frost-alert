import type { Lang } from "../api/types";

const LANGS: { key: Lang; label: string }[] = [
  { key: "hi", label: "हिंदी" },
  { key: "en", label: "English" },
];

interface Props {
  lang: Lang;
  onChange: (lang: Lang) => void;
}

export function LangSwitch({ lang, onChange }: Props) {
  return (
    <div className="lang-switch" role="group" aria-label="Call language">
      <span>Call language</span>
      {LANGS.map((l) => (
        <button key={l.key} aria-pressed={l.key === lang} onClick={() => onChange(l.key)}>
          {l.label}
        </button>
      ))}
    </div>
  );
}
