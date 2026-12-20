import type { DemoApi } from "../api/client";
import type { Lang, Stage } from "../api/types";
import { longDate } from "../format";
import { useReplay } from "../useReplay";
import { Chapter } from "./Chapter";
import { NightChart } from "./NightChart";
import { ObservedCard } from "./ObservedCard";
import { LangSwitch } from "./LangSwitch";
import { PhoneCall } from "./PhoneCall";
import { SignupCall } from "./SignupCall";
import { Transcript } from "./Transcript";
import { WhyCard } from "./WhyCard";

interface Props {
  api: DemoApi;
  stage: Stage;
  onStageChange: (stage: Stage) => void;
  lang: Lang;
  onLangChange: (lang: Lang) => void;
}

export function Story({ api, stage, onStageChange, lang, onLangChange }: Props) {
  const state = useReplay(api, stage, lang);

  return (
    <div className="story">
      <Chapter number="01" title="Joining takes one missed call">
        <p>
          You grow mustard on the plains outside Ganganagar, Rajasthan. You saw a poster at the seed shop: give
          Paala a missed call. It costs nothing. A few seconds later Paala calls back with two questions you
          answer on the keypad. What stage is your crop at?
        </p>
        <LangSwitch lang={lang} onChange={onLangChange} />
        <div className="split">
          <SignupCall stage={stage} lang={lang} onChange={onStageChange} />
          <p className="aside">
            No app, no internet, no reading. Any phone can do this. The PIN code tells Paala where your field
            is, and your 6-digit Paala number is what you quote at the KVK or the shop.
          </p>
        </div>
      </Chapter>

      {state.status === "loading" && <p className="status">Reading tonight's forecast…</p>}
      {state.status === "error" && <p className="status status-error">Could not load the replay: {state.error}</p>}

      {state.status === "ready" && (
        <>
          <Chapter number="02" title="13 January, 17:30. Your phone rings">
            <div className="split">
              <PhoneCall key={`${state.replay.alert_id}-${lang}`} api={api} replay={state.replay} lang={lang} />
              <div className="aside">
                <p>
                  Paala calls at half past five, while there is still light to water the field. You hear what to
                  do tonight, and why, in your language. Press <strong>Answer</strong> to listen.
                </p>
                <Transcript replay={state.replay} />
                <p>
                  The call ends with a question: press 1 if you did it, 2 if you could not. That one key tells
                  us whether the warning turned into action in the field.
                </p>
              </div>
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
              message. Night of {longDate(state.replay.night_of)}, {state.replay.forecast_source}. The same
              alert can also go out on WhatsApp; that channel turns on once the business account is approved.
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
