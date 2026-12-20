import { useState } from "react";
import type { DemoApi } from "../api/client";
import type { Lang, Stage } from "../api/types";
import { longDate } from "../format";
import { useReplay } from "../useReplay";
import { Chapter } from "./Chapter";
import { type Channel, ChannelTabs } from "./ChannelTabs";
import { NightChart } from "./NightChart";
import { ObservedCard } from "./ObservedCard";
import { LangSwitch } from "./LangSwitch";
import { PhoneCall } from "./PhoneCall";
import { PhoneChat } from "./PhoneChat";
import { StageTabs } from "./StageTabs";
import { SignupCall } from "./SignupCall";
import { Transcript } from "./Transcript";
import { WhatsAppSetup } from "./WhatsAppSetup";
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
  const [channel, setChannel] = useState<Channel>("call");

  return (
    <div className="story">
      <ChannelTabs channel={channel} onChange={setChannel} />
      <p className="try-telegram">
        🧪 <strong>Try the real bot yourself:</strong> open{" "}
        <a href="https://t.me/PaalaSahayakBot" target="_blank" rel="noreferrer">t.me/PaalaSahayakBot</a> on
        Telegram, press <em>Start</em> for the same setup chat, or send <code>/demo</code> for a real frost-night
        alert with the Hindi voice note. (Telegram is our open test line; farmers use the call and WhatsApp.)
      </p>
      <LangSwitch lang={lang} onChange={onLangChange} />

      {channel === "whatsapp" && (
        <Chapter number="01" title="Joining on WhatsApp: five taps">
          <div className="split">
            <WhatsAppSetup lang={lang} />
            <div className="aside">
              <p>
                For farmers with a smartphone. They scan a QR code on a KVK poster, and Paala sets them up with
                taps, not typing: language, field location, crop, stage and the evening hour they want the message.
                Then it checks tonight's forecast for that field straight away.
              </p>
              <p>
                <strong>Status:</strong> the bot is built and runs on AWS. We tested it end to end on the 360dialog
                WhatsApp sandbox (see the video). Meta has not yet approved our business number, so the public QR code
                goes here once it does. Until then, the phone call works for everyone.
              </p>
              <p className="fine">Punjabi and Bengali come from Amazon Translate, labelled, and every number must survive the translation.</p>
            </div>
          </div>
        </Chapter>
      )}

      {channel === "call" && (
      <Chapter number="01" title="Joining takes one missed call">
        <p>
          You grow mustard on the plains outside Ganganagar, Rajasthan. You saw a poster at the seed shop: give
          Paala a missed call. It costs nothing. A few seconds later Paala calls back with two questions you
          answer on the keypad. What stage is your crop at?
        </p>
        <div className="split">
          <SignupCall stage={stage} lang={lang} onChange={onStageChange} />
          <div className="aside">
            <p>
              No app, no internet, no reading. Any phone can do this. The PIN code tells Paala where your field
              is.
            </p>
            <p className="fine">
              Your number stays private: it is used only to call you with frost alerts, and never shared.
            </p>
          </div>
        </div>
      </Chapter>
      )}

      {state.status === "loading" && <p className="status">Reading tonight's forecast…</p>}
      {state.status === "error" && <p className="status status-error">Could not load the replay: {state.error}</p>}

      {state.status === "ready" && (
        <>
{channel === "call" ? (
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
          ) : (
          <Chapter number="02" title="13 January, 17:00. A WhatsApp message">
            <StageTabs stage={stage} onChange={onStageChange} />
            <div className="split">
              <PhoneChat key={`${state.replay.alert_id}-${lang}`} api={api} replay={state.replay} lang={lang} />
              <div className="aside">
                <p>
                  The same alert as the call, as a message: what to do this evening, the IMD spray doses copied word
                  for word with the safety line, and a Hindi voice note for anyone who prefers to listen.
                </p>
                <p>
                  Two buttons, <strong>✅ हो गया</strong> and <strong>❌ नहीं हो पाया</strong>: one tap tells us whether
                  the warning turned into action. Switch the stage: seedling mustard is hardier, so on the same night
                  Paala stays quiet.
                </p>
              </div>
            </div>
          </Chapter>
          )}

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
