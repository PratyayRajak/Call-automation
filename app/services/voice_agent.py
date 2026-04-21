from __future__ import annotations

from typing import Any, Dict

_INITIAL_GREETING = (
    "Hi, this is Aria from Ambitio. "
    "We help students get into top universities abroad. "
    "Is this a good time for a quick two minute conversation?"
)


def ensure_call_state(resources, call_sid: str, customer_name: str = ""):
    if call_sid not in resources.call_states:
        resources.call_states[call_sid] = {
            "call_sid": call_sid,
            "customer_name": customer_name,
            "conversation_history": [],
            "current_state": "GREET",
        }
    return resources.call_states[call_sid]


async def generate_initial_agent_reply(resources, call_sid: str):
    state = ensure_call_state(resources, call_sid)
    return {
        "reply_text": _INITIAL_GREETING,
        "should_close": False,
        "stage": "GREET",
        "call_state": state,
    }


async def generate_agent_reply(resources, call_sid: str, user_text: str):
    state = ensure_call_state(resources, call_sid)

    # Replace later with LangGraph call
    reply = f"Got it. You mentioned {user_text}. Which country are you targeting?"

    return {
        "reply_text": reply,
        "should_close": False,
        "stage": "NEXT",
        "call_state": state,
    }