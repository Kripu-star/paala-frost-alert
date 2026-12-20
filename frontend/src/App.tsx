import { useState } from "react";
import { api } from "./api/client";
import type { Lang, Stage } from "./api/types";
import { Hero } from "./components/Hero";
import { Story } from "./components/Story";
import { Sources } from "./components/Sources";

export function App() {
  const [started, setStarted] = useState(window.location.hash === "#demo");
  const [stage, setStage] = useState<Stage>("flowering");
  const [lang, setLang] = useState<Lang>("hi");

  function start() {
    window.location.hash = "demo";
    setStarted(true);
  }

  return (
    <main>
      <Hero onStart={start} started={started} />
      {started && (
        <Story api={api} stage={stage} onStageChange={setStage} lang={lang} onLangChange={setLang} />
      )}
      <Sources />
    </main>
  );
}
