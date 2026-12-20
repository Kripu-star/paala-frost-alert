import type { Lang } from "../api/types";

// The real setup conversation of the WhatsApp bot (backend/services/onboarding.py),
// shown as it appears on the farmer's phone. Every answer is a tap.
const STEPS: Record<Lang, { bot: string; taps: string; farmer: string }[]> = {
  hi: [
    { bot: "नमस्ते! 🙏 मैं पाला सहायक हूँ। भाषा चुनें:", taps: "हिंदी · English · ਪੰਜਾਬੀ · বাংলা", farmer: "हिंदी" },
    { bot: "आपका खेत कहाँ है? 📍 लोकेशन भेजें या ज़िला चुनें।", taps: "📍 Location · ज़िला सूची", farmer: "श्रीगंगानगर" },
    { bot: "कौन सी फसल लगाई है?", taps: "🌼 सरसों · 🌾 गेहूं (जल्द) · 🫘 चना (जल्द)", farmer: "🌼 सरसों" },
    { bot: "फसल अभी किस अवस्था में है?", taps: "पौध / बढ़वार · फूल आना · फलियाँ बनना", farmer: "फूल आना" },
    { bot: "पाले का खतरा हो तो शाम को किस समय संदेश भेजूँ?", taps: "शाम 4 · 5 · 6 बजे", farmer: "शाम 5 बजे" },
  ],
  en: [
    { bot: "Namaste! 🙏 I am Paala Sahayak. Choose your language:", taps: "हिंदी · English · ਪੰਜਾਬੀ · বাংলা", farmer: "English" },
    { bot: "Where is your field? 📍 Send your location or pick a district.", taps: "📍 Location · district list", farmer: "Sri Ganganagar" },
    { bot: "Which crop have you sown?", taps: "🌼 Mustard · 🌾 Wheat (soon) · 🫘 Gram (soon)", farmer: "🌼 Mustard" },
    { bot: "What stage is the crop at now?", taps: "Seedling · Flowering · Pod formation", farmer: "Flowering" },
    { bot: "At what time in the evening should I message you?", taps: "4 · 5 · 6 pm", farmer: "5 pm" },
  ],
};
const DONE: Record<Lang, string> = {
  hi: "👍 सब तैयार! सरसों (फूल आना), श्रीगंगानगर। खतरा होने पर ही शाम 5 बजे संदेश भेजूँगा। \"बदलें\" लिखकर कभी भी भाषा, जगह, फसल या समय बदलें।",
  en: "👍 All set! Mustard (flowering), Sri Ganganagar. I message you at 5 pm only when there is danger. Type \"change\" any time to update language, place, crop or time.",
};

export function WhatsAppSetup({ lang }: { lang: Lang }) {
  return (
    <div className="phone">
      <header className="phone-header">
        <span className="phone-avatar">P</span>
        <div>
          <strong>Paala Sahayak</strong>
          <span>WhatsApp</span>
        </div>
      </header>
      <div className="phone-screen">
        <div className="bubble bubble-out">नमस्ते</div>
        {STEPS[lang].map((s) => (
          <div key={s.farmer} className="wa-step">
            <div className="bubble bubble-in">
              {s.bot}
              <span className="wa-taps">{s.taps}</span>
            </div>
            <div className="bubble bubble-out">{s.farmer}</div>
          </div>
        ))}
        <div className="bubble bubble-in">{DONE[lang]}</div>
      </div>
    </div>
  );
}
