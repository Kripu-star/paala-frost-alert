import type { Assessment, Observed, RuleParams } from "../api/types";
import { celsius, longDate } from "../format";

interface Props {
  observed: Observed;
  assessment: Assessment;
  rule: RuleParams;
}

export function ObservedCard({ observed, assessment, rule }: Props) {
  const gap = assessment.min_temp_c - observed.min_temp_c;

  return (
    <div className="card observed">
      <p className="observed-date">{longDate(observed.date)}, dawn</p>
      <p className="observed-temp">{celsius(observed.min_temp_c)}</p>
      <p>
        That is what the weather station at Ganganagar recorded. The forecast had said{" "}
        {celsius(assessment.min_temp_c)}, so the real night came in {celsius(gap)} colder.
      </p>
      <p>
        Forecasts miss, and flowers under an open sky run colder than the air around them. That is why Paala
        warns {rule.air_margin_c} °C above the damage line instead of waiting for the forecast to touch it.
      </p>
      <p className="observed-source">Source: {observed.station}</p>
    </div>
  );
}
