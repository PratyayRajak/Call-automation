import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    base_dir: Path
    static_dir: Path
    templates_dir: Path
    call_log_db_path: Path
    twilio_sid: str
    twilio_token: str
    twilio_phone: str
    eleven_api_key: str
    eleven_voice_id: str      # ElevenLabs voice ID for TTS-only pipeline
    groq_api_key: str
    groq_model: str
    agent_id: str                  # ElevenLabs Conversational Agent ID (old pipeline)
    deepgram_api_key: str          # Deepgram streaming STT API key
    base_url: str
    max_calls_per_number_per_day: int


def _required_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def load_settings() -> Settings:
    base_url = _required_env("BASE_URL").rstrip("/")
    max_calls_raw = os.getenv("MAX_CALLS_PER_NUMBER_PER_DAY", "15").strip()
    try:
        max_calls_per_number_per_day = max(1, int(max_calls_raw))
    except ValueError:
        max_calls_per_number_per_day = 15

    return Settings(
        base_dir=BASE_DIR,
        static_dir=BASE_DIR / "static",
        templates_dir=BASE_DIR / "templates",
        call_log_db_path=BASE_DIR / "call_logs.db",
        twilio_sid=_required_env("TWILIO_ACCOUNT_SID"),
        twilio_token=_required_env("TWILIO_AUTH_TOKEN"),
        twilio_phone=_required_env("TWILIO_PHONE"),
        eleven_api_key=_required_env("ELEVENLABS_API_KEY"),
        eleven_voice_id=os.getenv("ELEVENLABS_VOICE_ID", "").strip(),
        groq_api_key=os.getenv("GROQ_API_KEY", "").strip(),
        groq_model=os.getenv("GROQ_MODEL", "llama-3.1-8b-instant").strip() or "llama-3.1-8b-instant",
        agent_id=os.getenv("AGENT_ID", "").strip(),   # optional for old pipeline
        deepgram_api_key=os.getenv("DEEPGRAM_API_KEY", "").strip(),
        base_url=base_url,
        max_calls_per_number_per_day=max_calls_per_number_per_day,
    )


settings = load_settings()
