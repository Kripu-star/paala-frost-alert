import type { Assessment, HourlyPoint, RuleParams } from "../api/types";
import { celsius, hour } from "../format";

function headline(a: Assessment): string {
  if (a.trigger === "direct") return "The air itself will fall past the damage line.";
  if (a.trigger === "radiation") return "Cold, clear and still. That is how frost nights begin.";
  if (a.level === "watch") return "Close to the line, but cloud or wind should keep the frost away.";
  return "A cold night, but not cold enough to hurt the crop at this stage.";
}

function cloudNote(hourly: HourlyPoint[], a: Assessment, rule: RuleParams): string | null {
  const firstCloudy = hourly.find((p) => p.cloud_pct > rule.max_cloud_cover_pct);
  if (!firstCloudy) return null;
  return `Cloud moved in from ${hour(firstCloudy.time)}. Over the whole night it averaged ${a.mean_cloud_pct.toFixed(0)}%, under our ${rule.max_cloud_cover_pct}% limit for a clear sky.`;
}

interface Props {
  assessment: Assessment;
  hourly: HourlyPoint[];
  rule: RuleParams;
}

export function WhyCard({ assessment: a, hourly, rule }: Props) {
  const note = a.clear_sky ? cloudNote(hourly, a, rule) : null;
  const stats = [
    { label: "Forecast low", value: celsius(a.min_temp_c), sub: `around ${hour(a.min_temp_time)}`, tone: "sky" },
    { label: "Paala warns at", value: celsius(a.trigger_c), sub: `${rule.air_margin_c} °C of margin`, tone: "butter" },
    { label: "Damage starts", value: celsius(a.critical_c), sub: a.stage_label.toLowerCase(), tone: "rose" },
    { label: "Sky", value: `${a.mean_cloud_pct.toFixed(0)}% cloud`, sub: a.clear_sky ? "clear" : "cloudy", tone: "lilac" },
    { label: "Wind", value: `${a.mean_wind_kmh} km/h`, sub: a.calm ? "calm" : "breezy", tone: "mint" },
  ];

  return (
    <div className={`card why why-${a.level}`}>
      <p className="why-verdict">{a.level === "none" ? "No alert" : a.level.toUpperCase()}</p>
      <h3 className="why-headline">{headline(a)}</h3>
      <dl className="stats">
        {stats.map((s) => (
          <div key={s.label} className={`stat tone-${s.tone}`}>
            <dt>{s.label}</dt>
            <dd>{s.value}</dd>
            <span>{s.sub}</span>
          </div>
        ))}
      </dl>
      {note && <p className="why-note">{note}</p>}
    </div>
  );
}
