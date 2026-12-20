import { useState } from "react";
import { api } from "./api/client";
import type { Lang, Stage } from "./api/types";
import { Hero } from "./components/Hero";
import { Sources } from "./components/Sources";
import { Story } from "./components/Story";
import { Ticker } from "./components/Ticker";
import { TryCall } from "./components/TryCall";

export function App() {
  const [started, setStarted] = useState(window.location.hash === "#demo");
  const [stage, setStage] = useState<Stage>("flowering");
  const [lang, setLang] = useState<Lang>("hi");

  function start() {
    window.location.hash = "demo";
    setStarted(true);
  }

  return (
    <>
      <Ticker />
      <main>
        <Hero onStart={start} started={started} />
        {/* Before the demo starts the live line leads; once it starts, the story comes first. */}
        {!started && <TryCall />}
        {started && (
          <Story api={api} stage={stage} onStageChange={setStage} lang={lang} onLangChange={setLang} />
        )}
        {started && <TryCall />}
        <Sources />
      </main>
    </>
  );
}
