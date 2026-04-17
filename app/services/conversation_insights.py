from typing import Any, Dict, List

from app.utils.reusable import utc_now_iso

DEFAULT_AGENT_NAME = "Customer Support"


def _clean_text(value: str) -> str:
    return " ".join(str(value or "").strip().split())


def _truncate(value: str, limit: int = 140) -> str:
    text = _clean_text(value)
    if len(text) <= limit:
        return text
    return f"{text[:limit - 3]}..."


def _summary_from_turns(turns: List[Dict[str, Any]], customer_name: str = "") -> str:
    if not turns:
        return "No conversation transcript captured for this call."

    user_turns = [turn for turn in turns if turn.get("speaker") == "User" and turn.get("text")]
    agent_turns = [turn for turn in turns if turn.get("speaker") == "Agent" and turn.get("text")]

    summary_parts = []
    if customer_name:
        summary_parts.append(f"Conversation with {customer_name}.")

    summary_parts.append(
        f"Captured {len(turns)} transcript lines ({len(user_turns)} user, {len(agent_turns)} agent)."
    )

    if user_turns:
        summary_parts.append(f"Customer intent: {_truncate(user_turns[0]['text'])}")

    if agent_turns:
        summary_parts.append(f"Agent response: {_truncate(agent_turns[-1]['text'])}")

    return " ".join(summary_parts)


def _transcript_from_turns(turns: List[Dict[str, Any]]) -> str:
    if not turns:
        return ""

    return "\n".join(
        f"{turn.get('speaker', 'Unknown')}: {_clean_text(turn.get('text', ''))}"
        for turn in turns
        if _clean_text(turn.get("text", ""))
    )


def ensure_conversation_record(
    cache: Dict[str, Dict[str, Any]],
    call_sid: str,
    customer_name: str = "",
    agent_name: str = DEFAULT_AGENT_NAME,
):
    if not call_sid:
        return None

    record = cache.setdefault(
        call_sid,
        {
            "call_sid": call_sid,
            "conversation_id": "",
            "agent_name": agent_name,
            "customer_name": "",
            "turns": [],
            "created_at": utc_now_iso(),
            "updated_at": utc_now_iso(),
        },
    )

    if customer_name:
        record["customer_name"] = _clean_text(customer_name)

    if agent_name:
        record["agent_name"] = _clean_text(agent_name)

    return record


def set_conversation_id(cache: Dict[str, Dict[str, Any]], call_sid: str, conversation_id: str):
    if not call_sid or not conversation_id:
        return

    record = ensure_conversation_record(cache, call_sid)
    if record is None:
        return

    record["conversation_id"] = _clean_text(conversation_id)
    record["updated_at"] = utc_now_iso()


def append_conversation_turn(
    cache: Dict[str, Dict[str, Any]],
    call_sid: str,
    speaker: str,
    text: str,
):
    cleaned_text = _clean_text(text)
    if not call_sid or not cleaned_text:
        return

    record = ensure_conversation_record(cache, call_sid)
    if record is None:
        return

    record["turns"].append(
        {
            "speaker": _clean_text(speaker) or "Unknown",
            "text": cleaned_text,
            "timestamp": utc_now_iso(),
        }
    )
    record["updated_at"] = utc_now_iso()


def conversation_payload(
    cache: Dict[str, Dict[str, Any]],
    call_sid: str,
    customer_name: str = "",
) -> Dict[str, Any]:
    record = cache.get(call_sid)

    if not record:
        return {
            "conversation_id": "",
            "agent_name": DEFAULT_AGENT_NAME,
            "conversation_summary": "No conversation transcript captured for this call.",
            "conversation_transcript": "",
            "conversation_turns": [],
        }

    turns = list(record.get("turns", []))
    safe_customer_name = _clean_text(customer_name or record.get("customer_name", ""))

    return {
        "conversation_id": record.get("conversation_id", ""),
        "agent_name": record.get("agent_name", DEFAULT_AGENT_NAME) or DEFAULT_AGENT_NAME,
        "conversation_summary": _summary_from_turns(turns, safe_customer_name),
        "conversation_transcript": _transcript_from_turns(turns),
        "conversation_turns": turns,
    }


def pop_conversation_payload(
    cache: Dict[str, Dict[str, Any]],
    call_sid: str,
    customer_name: str = "",
) -> Dict[str, Any]:
    payload = conversation_payload(cache, call_sid, customer_name=customer_name)
    cache.pop(call_sid, None)
    return payload
