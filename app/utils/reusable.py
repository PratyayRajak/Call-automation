import base64
import audioop
import re
from datetime import datetime, timezone


def sanitize_name(name: str) -> str:
    sanitized = re.sub(r"[^\w\s.\-]", "", str(name or ""))
    return sanitized[:50].strip()


def is_valid_phone(number: str) -> bool:
    return bool(re.match(r"^\+[1-9]\d{7,14}$", str(number or "").strip()))


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def safe_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def datetime_to_iso(value):
    if not value:
        return None

    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat()

    return str(value)


def twilio_ulaw_to_eleven_pcm16(audio_b64: str, state):
    ulaw_audio = base64.b64decode(audio_b64)
    pcm_8k = audioop.ulaw2lin(ulaw_audio, 2)
    pcm_16k, state = audioop.ratecv(pcm_8k, 2, 1, 8000, 16000, state)
    return base64.b64encode(pcm_16k).decode("ascii"), state


def eleven_pcm16_to_twilio_ulaw(audio_b64: str, state):
    pcm_16k = base64.b64decode(audio_b64)
    pcm_8k, state = audioop.ratecv(pcm_16k, 2, 1, 16000, 8000, state)
    ulaw_audio = audioop.lin2ulaw(pcm_8k, 2)
    return base64.b64encode(ulaw_audio).decode("ascii"), state