import asyncio
from typing import Any, Dict, List
from twilio.rest import Client
from app.core.config import Settings


class AppResources:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.twilio_client = Client(
            settings.twilio_sid,
            settings.twilio_token,
        )

        self.call_status_cache: Dict[str, List[Dict[str, Any]]] = {}
        self.conversation_cache: Dict[str, Dict[str, Any]] = {}

        self.automation_jobs: Dict[str, Dict[str, Any]] = {}
        self.automation_tasks: Dict[str, asyncio.Task] = {}
        self.automation_lock = asyncio.Lock()

        self.call_states: Dict[str, Any] = {}

        self.rag_service = None
        self.lead_graph = None

    def init_new_pipeline(self):
        try:
            from app.services.rag_service import RAGService

            rag = RAGService()
            rag.initialize()
            self.rag_service = rag
            print("[Resources] RAG service ready.")

        except Exception as e:
            import traceback
            print(f"[Resources] RAG init failed: {e}")
            traceback.print_exc()

        if self.settings.groq_api_key:
            try:
                from agent.graph import build_graph

                self.lead_graph = build_graph(
                    groq_api_key=self.settings.groq_api_key,
                    rag_service=self.rag_service,
                )
                print("[Resources] LangGraph lead agent ready.")

            except Exception as e:
                import traceback
                print(f"[Resources] LangGraph build failed: {e}")
                traceback.print_exc()
        else:
            print("[Resources] GROQ_API_KEY missing.")