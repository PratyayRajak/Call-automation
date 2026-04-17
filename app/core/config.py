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
    groq_api_key: str
    groq_model: str
    agent_id: str
    base_url: str


def _required_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def load_settings() -> Settings:
    base_url = _required_env("BASE_URL").rstrip("/")

    return Settings(
        base_dir=BASE_DIR,
        static_dir=BASE_DIR / "static",
        templates_dir=BASE_DIR / "templates",
        call_log_db_path=BASE_DIR / "call_logs.db",
        twilio_sid=_required_env("TWILIO_ACCOUNT_SID"),
        twilio_token=_required_env("TWILIO_AUTH_TOKEN"),
        twilio_phone=_required_env("TWILIO_PHONE"),
        eleven_api_key=_required_env("ELEVENLABS_API_KEY"),
        groq_api_key=os.getenv("GROQ_API_KEY", "").strip(),
        groq_model=os.getenv("GROQ_MODEL", "llama-3.1-8b-instant").strip() or "llama-3.1-8b-instant",
        agent_id=_required_env("AGENT_ID"),
        base_url=base_url,
    )


settings = load_settings()
