import { useEffect, useState } from "react";
import type { DemoApi } from "./api/client";
import type { Lang, Replay, Stage } from "./api/types";

type State =
  | { status: "loading" }
  | { status: "ready"; replay: Replay }
  | { status: "error"; error: string };

export function useReplay(api: DemoApi, stage: Stage, lang: Lang): State {
  const [state, setState] = useState<State>({ status: "loading" });

  useEffect(() => {
    let current = true;
    setState({ status: "loading" });
    api
      .replay(stage, lang)
      .then((replay) => current && setState({ status: "ready", replay }))
      .catch((e: Error) => current && setState({ status: "error", error: e.message }));
    return () => {
      current = false;
    };
  }, [api, stage, lang]);

  return state;
}
