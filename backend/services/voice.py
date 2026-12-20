"""Voice notes: Amazon Polly reads the alert, the MP3 is kept in S3 (D-16).

The same text always gives the same S3 key, so a message is synthesised once
and reused. Callers get a presigned URL (the bucket stays private); Twilio and
the web demo can fetch it until it expires.
"""

from __future__ import annotations

import hashlib
import os

VOICE = {"hi": ("Kajal", "hi-IN"), "en": ("Kajal", "en-IN")}  # neural; Kajal speaks both
URL_SECONDS = 3600


def audio_key(text: str, lang: str) -> str:
    digest = hashlib.sha256(f"{lang}\n{text}".encode("utf-8")).hexdigest()[:20]
    return f"audio/{lang}/{digest}.mp3"


def _s3_client():
    import boto3  # available in the Lambda runtime
    from botocore.config import Config
    region = os.environ.get("AWS_REGION", "ap-south-1")
    # Regional endpoint: a link signed for ap-south-1 fails on the global s3.amazonaws.com.
    return boto3.client("s3", region_name=region,
                        endpoint_url=f"https://s3.{region}.amazonaws.com",
                        config=Config(signature_version="s3v4",
                                      s3={"addressing_style": "virtual"}))


def presigned_url(key: str, bucket: str | None = None, s3=None) -> str:
    """A fetchable link to an MP3 already in the bucket."""
    bucket = bucket or os.environ["AUDIO_BUCKET"]
    s3 = s3 or _s3_client()
    return s3.generate_presigned_url("get_object", Params={"Bucket": bucket, "Key": key},
                                     ExpiresIn=URL_SECONDS)


def voice_note_url(text: str, lang: str, bucket: str | None = None,
                   polly=None, s3=None) -> str:
    """Presigned URL of the MP3 for `text`, synthesising it on first use."""
    bucket = bucket or os.environ["AUDIO_BUCKET"]
    if polly is None or s3 is None:
        import boto3  # available in the Lambda runtime
        polly = polly or boto3.client("polly")
        s3 = s3 or _s3_client()
    key = audio_key(text, lang)
    try:
        s3.head_object(Bucket=bucket, Key=key)
    except s3.exceptions.ClientError:
        voice_id, language_code = VOICE[lang]
        audio = polly.synthesize_speech(Text=text, VoiceId=voice_id, LanguageCode=language_code,
                                        Engine="neural", OutputFormat="mp3")["AudioStream"].read()
        s3.put_object(Bucket=bucket, Key=key, Body=audio, ContentType="audio/mpeg")
    return s3.generate_presigned_url("get_object", Params={"Bucket": bucket, "Key": key},
                                     ExpiresIn=URL_SECONDS)
