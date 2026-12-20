"""Optional: let Amazon Bedrock reword the opening sentence of an alert (D-28).

Only the opening sentence is sent. The actions, doses and safety line never
leave our config, so the model cannot change them. Any failure, or any reply
that drops the forecast temperature or runs long, falls back to the template.
Switched on by setting BEDROCK_MODEL_ID (e.g. apac.amazon.nova-lite-v1:0).
"""

from __future__ import annotations

import os

from .messages import AlertMessage, format_temp

PROMPT = {
    "en": "Rewrite this frost warning for a farmer in plain, warm English, one or two short "
          "sentences. Keep every number and time exactly. Add no advice. Text: {text}",
    "hi": "इस पाला चेतावनी को किसान के लिए सरल, अपनापन भरी हिंदी में एक-दो छोटे वाक्यों में "
          "दोबारा लिखें। हर संख्या और समय बिल्कुल वैसा ही रखें। कोई नई सलाह न जोड़ें। पाठ: {text}",
}
MAX_CHARS = 320


def maybe_reword(m: AlertMessage, min_temp_c: float, client=None,
                 model_id: str | None = None) -> AlertMessage:
    model_id = model_id or os.environ.get("BEDROCK_MODEL_ID")
    if not model_id:
        return m
    try:
        if client is None:
            import boto3  # available in the Lambda runtime
            client = boto3.client("bedrock-runtime")
        resp = client.converse(
            modelId=model_id,
            messages=[{"role": "user", "content": [{"text": PROMPT[m.lang].format(text=m.text)}]}],
            inferenceConfig={"maxTokens": 200, "temperature": 0.3},
        )
        text = resp["output"]["message"]["content"][0]["text"].strip()
    except Exception as e:  # noqa: BLE001 - any Bedrock problem means: use the template
        print(f'{{"event": "bedrock_fallback", "reason": "{type(e).__name__}"}}')
        return m
    temp = format_temp(min_temp_c).replace(" °C", "")
    if not text or len(text) > MAX_CHARS or temp not in text.replace("-", "\u2212"):
        print('{"event": "bedrock_fallback", "reason": "rejected_output"}')
        return m
    return m.with_lead(text, "bedrock")
