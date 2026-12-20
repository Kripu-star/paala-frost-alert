import type { Lang, Replay, ReplyChoice, SavedReply, Stage } from "./types";
import { mockApi } from "./mock";

export interface DemoApi {
  replay(stage: Stage, lang: Lang): Promise<Replay>;
  reply(alertId: string, reply: ReplyChoice): Promise<SavedReply>;
}

const SCENARIO = "ganganagar-2026-01-13";

function httpApi(baseUrl: string): DemoApi {
  async function post<T>(path: string, body: unknown): Promise<T> {
    const res = await fetch(`${baseUrl}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!res.ok) throw new Error(`${path} failed with ${res.status}`);
    return res.json();
  }

  return {
    replay: (stage, lang) => post("/demo/replay", { scenario: SCENARIO, crop: "mustard", stage, lang }),
    reply: (alertId, reply) => post("/demo/reply", { alert_id: alertId, reply }),
  };
}

const baseUrl = import.meta.env.VITE_API_URL;

export const api: DemoApi = baseUrl ? httpApi(baseUrl) : mockApi;
