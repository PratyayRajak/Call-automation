from typing import List

from pydantic import BaseModel, Field


class ContactPayload(BaseModel):
    id: str = ""
    name: str
    description: str = ""
    phone: str


class AutomationStartRequest(BaseModel):
    contacts: List[ContactPayload]
    sales_agent_goal: str = ""
    call_delay_seconds: int = Field(default=15, ge=0, le=300)
    force_retry: bool = False
    max_wait_seconds: int = Field(default=240, ge=30, le=900)


class RelevanceEvaluationRequest(BaseModel):
    call_sid: str
    agent_goal: str
    force_refresh: bool = False
