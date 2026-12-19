import type { HourlyPoint } from "../api/types";
import { celsius, hour } from "../format";

const W = 640;
const H = 300;
const PAD = { top: 20, right: 96, bottom: 70, left: 52 };
const CLOUD_BAND = 36;

interface Props {
  hourly: HourlyPoint[];
  triggerC: number;
  criticalC: number;
  observedC: number | null;
}

export function NightChart({ hourly, triggerC, criticalC, observedC }: Props) {
  const temps = hourly.map((p) => p.temp_c);
  const lo = Math.floor(Math.min(...temps, criticalC, observedC ?? Infinity)) - 1;
  const hi = Math.ceil(Math.max(...temps)) + 1;
  const plotW = W - PAD.left - PAD.right;
  const plotBottom = H - PAD.bottom;

  const x = (i: number) => PAD.left + (i / (hourly.length - 1)) * plotW;
  const y = (c: number) => PAD.top + ((hi - c) / (hi - lo)) * (plotBottom - PAD.top);
  const line = hourly.map((p, i) => `${x(i)},${y(p.temp_c)}`).join(" ");
  const ticks = Array.from({ length: hi - lo + 1 }, (_, k) => lo + k).filter((c) => c % 2 === 0);

  const threshold = (c: number, label: string, kind: "warn" | "damage") => (
    <g className={`threshold threshold-${kind}`}>
      <line x1={PAD.left} x2={PAD.left + plotW} y1={y(c)} y2={y(c)} />
      <text x={PAD.left + 6} y={y(c) - 6}>{label} {celsius(c)}</text>
    </g>
  );

  return (
    <figure className="card chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Forecast temperature through the night, lowest ${celsius(Math.min(...temps))}`}>
        {ticks.map((c) => (
          <g key={c} className="grid">
            <line x1={PAD.left} x2={PAD.left + plotW} y1={y(c)} y2={y(c)} />
            <text x={PAD.left - 8} y={y(c) + 4}>{c}°</text>
          </g>
        ))}

        {threshold(triggerC, "Paala warns", "warn")}
        {threshold(criticalC, "Damage", "damage")}

        {hourly.map((p, i) => {
          const h = (p.cloud_pct / 100) * CLOUD_BAND;
          return <rect key={p.time} className="cloud-bar" x={x(i) - 8} y={H - 30 - h} width={16} height={h} />;
        })}
        <text className="axis-note" x={PAD.left - 8} y={H - 34}>cloud</text>

        <polyline className="temp-line" points={line} />
        {hourly.map((p, i) => (
          <circle key={p.time} className="temp-dot" cx={x(i)} cy={y(p.temp_c)} r={4} />
        ))}

        {observedC !== null && (
          <g className="observed-mark">
            <circle cx={PAD.left + plotW + 24} cy={y(observedC)} r={7} />
            <text x={PAD.left + plotW + 36} y={y(observedC) - 4}>Station</text>
            <text x={PAD.left + plotW + 36} y={y(observedC) + 12}>{celsius(observedC)}</text>
          </g>
        )}

        {hourly.map((p, i) =>
          i % 2 === 0 ? (
            <text key={p.time} className="hour-label" x={x(i)} y={H - 10}>{hour(p.time)}</text>
          ) : null,
        )}
      </svg>
      <figcaption>Forecast made the day before, hour by hour. The station reading is the recorded daily low.</figcaption>
    </figure>
  );
}
