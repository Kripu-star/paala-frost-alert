import type { DemoApi } from "../api/client";
import type { Stage } from "../api/types";
import { longDate } from "../format";
import { useReplay } from "../useReplay";
import { Chapter } from "./Chapter";
import { NightChart } from "./NightChart";
import { ObservedCard } from "./ObservedCard";
import { PhoneChat } from "./PhoneChat";
import { StageTabs } from "./StageTabs";
import { WhyCard } from "./WhyCard";

interface Props {
  api: DemoApi;
  stage: Stage;
  onStageChange: (stage: Stage) => void;
}

export function Story({ api, stage, onStageChange }: Props) {
  const state = useReplay(api, stage);

  return (
    <div className="story">
      <Chapter number="01" title="The afternoon of 13 January">
        <p>
          You grow mustard on the plains outside Ganganagar, Rajasthan. The forecast for tonight looks
          ordinary. What stage is your crop at?
        </p>
        <StageTabs stage={stage} onChange={onStageChange} />
      </Chapter>

      {state.status === "loading" && <p className="status">Reading tonight's forecast…</p>}
      {state.status === "error" && <p className="status status-error">Could not load the replay: {state.error}</p>}

      {state.status === "ready" && (
        <>
          <Chapter number="02" title="Your phone buzzes">
            <div className="split">
              <PhoneChat key={state.replay.alert_id} api={api} replay={state.replay} />
              <p className="aside">
                Every alert ends with a question: did you do it? The reply tells us whether the warning turned
                into action in the field.
              </p>
            </div>
          </Chapter>

          <Chapter number="03" title="What Paala saw in the forecast">
            <WhyCard assessment={state.replay.assessment} hourly={state.replay.hourly} rule={state.replay.rule} />
            <NightChart
              hourly={state.replay.hourly}
              triggerC={state.replay.assessment.trigger_c}
              criticalC={state.replay.assessment.critical_c}
              observedC={state.replay.observed?.min_temp_c ?? null}
            />
            <p className="fine">
              The decision is plain code with fixed thresholds from the FAO frost manual. AI only writes the
              message. Night of {longDate(state.replay.night_of)}, {state.replay.forecast_source}.
            </p>
          </Chapter>

          {state.replay.observed && (
            <Chapter number="04" title="Then the morning came">
              <ObservedCard
                observed={state.replay.observed}
                assessment={state.replay.assessment}
                rule={state.replay.rule}
              />
            </Chapter>
          )}
        </>
      )}
    </div>
  );
}
