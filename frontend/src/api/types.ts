export type Stage = "vegetative" | "flowering" | "pod";
export type Level = "alert" | "watch" | "none";
export type ReplyChoice = "done" | "not_done";
export type Lang = "hi" | "en";

export interface HourlyPoint {
  time: string;
  temp_c: number;
  dew_point_c: number;
  cloud_pct: number;
  wind_kmh: number;
}

export interface Assessment {
  level: Level;
  trigger: "direct" | "radiation" | null;
  crop: string;
  stage: Stage;
  stage_label: string;
  min_temp_c: number;
  min_temp_time: string;
  mean_cloud_pct: number;
  mean_wind_kmh: number;
  min_dew_point_c: number | null;
  critical_c: number;
  trigger_c: number;
  clear_sky: boolean;
  calm: boolean;
}

export interface Action {
  id: string;
  text: string;
  source: string;
  verbatim: boolean;
  safety?: string;
}

export interface Message {
  text: string;
  lang?: "hi" | "en";
  actions: Action[];
  audio_url: string | null;
  generated_by: "config" | "bedrock";
}

export interface Observed {
  station: string;
  date: string;
  min_temp_c: number;
}

export interface RuleParams {
  max_cloud_cover_pct: number;
  max_wind_speed_kmh: number;
  air_margin_c: number;
}

export interface Replay {
  alert_id: string;
  place: { name: string; lat: number; lon: number };
  night_of: string;
  forecast_source: string;
  hourly: HourlyPoint[];
  assessment: Assessment;
  why: string;
  message: Message | null;
  delivery: { channel: "demo" | "whatsapp" | "voice"; status: string };
  observed: Observed | null;
  rule: RuleParams;
}

export interface SavedReply {
  alert_id: string;
  reply: ReplyChoice;
  saved_at: string;
}
