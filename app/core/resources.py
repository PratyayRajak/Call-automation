import asyncio
from typing import Any, Dict, List

from twilio.rest import Client

from app.core.config import Settings


class AppResources:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.twilio_client = Client(settings.twilio_sid, settings.twilio_token)
        self.call_status_cache: Dict[str, List[Dict[str, Any]]] = {}
        self.conversation_cache: Dict[str, Dict[str, Any]] = {}
        self.automation_jobs: Dict[str, Dict[str, Any]] = {}
        self.automation_tasks: Dict[str, asyncio.Task] = {}
        self.automation_lock = asyncio.Lock()
