import asyncio
from urllib.parse import quote

from app.core.resources import AppResources
from app.services.call_logs import (
    get_retry_count,
    save_call_log,
    update_call_log_relevance,
)
from app.services.conversation_insights import DEFAULT_AGENT_NAME, pop_conversation_payload
from app.services.llm_relevance import (
    evaluate_conversation_relevance,
    evaluate_conversation_relevance_fallback,
)
from app.services.twilio_status import track_status_event, wait_for_final_call_status
from app.utils.reusable import is_valid_phone, sanitize_name, utc_now_iso


def classify_final_category(raw_status: str, duration: int | None, error_code: str = "") -> str:
    status = (raw_status or "").lower().strip()

    if status == "completed":
        return "Answered"

    if status in {"busy", "canceled", "declined"}:
        return "Rejected"

    if status in {"no-answer", "timeout"}:
        return "Not Answered"

    if status in {"failed", "invalid", "carrier-error"} or error_code:
        return "Failed"

    if status in {"queued", "ringing", "in-progress"} and (duration is None or duration == 0):
        return "Not Answered"

    return "Failed"


def map_final_category_to_contact_status(final_category: str) -> str:
    mapping = {
        "Answered": "answered",
        "Rejected": "rejected",
        "Not Answered": "not-answered",
        "Failed": "failed",
        "Skipped": "skipped",
    }
    return mapping.get(final_category, "failed")


def _empty_conversation_payload(summary_text: str = "No conversation transcript captured for this call."):
    return {
        "conversation_id": "",
        "agent_name": DEFAULT_AGENT_NAME,
        "conversation_summary": summary_text,
        "conversation_transcript": "",
        "conversation_turns": [],
    }


async def _auto_evaluate_and_persist_relevance(
    resources: AppResources,
    call_sid: str,
    agent_goal: str,
    conversation_summary: str,
    conversation_transcript: str,
):
    normalized_sid = str(call_sid or "").strip()
    normalized_goal = str(agent_goal or "").strip()

    if not normalized_sid or not normalized_goal:
        return {}

    summary_text = str(conversation_summary or "").strip()
    transcript_text = str(conversation_transcript or "").strip()

    if not summary_text and not transcript_text:
        return {}

    summary_lower = summary_text.lower()
    if ("no conversation transcript captured" in summary_lower or "call failed before transcript" in summary_lower) and not transcript_text:
        return {}

    fallback_used = False
    try:
        relevance_result = await evaluate_conversation_relevance(
            resources.settings.groq_api_key,
            agent_goal=normalized_goal,
            conversation_summary=summary_text,
            conversation_transcript=transcript_text,
            model_name=resources.settings.groq_model,
        )
    except Exception as error:
        fallback_used = True
        relevance_result = evaluate_conversation_relevance_fallback(
            agent_goal=normalized_goal,
            conversation_summary=summary_text,
            conversation_transcript=transcript_text,
            error_context=error,
        )

    relevance_payload = {
        "relevance_label": relevance_result.get("relevance_label") or "Not Relevant",
        "relevance_score": relevance_result.get("relevance_score"),
        "relevance_reason": relevance_result.get("relevance_reason")
        or "No reason returned by evaluator.",
        "relevance_goal": normalized_goal,
        "relevance_model": relevance_result.get("relevance_model") or "unknown",
        "relevance_evaluated_at": utc_now_iso(),
    }

    update_call_log_relevance(resources.settings.call_log_db_path, normalized_sid, relevance_payload)
    relevance_payload["relevance_fallback_used"] = fallback_used
    return relevance_payload


async def execute_tracked_call(
    resources: AppResources,
    number: str,
    name: str,
    description: str = "",
    agent_goal: str = "",
    force_retry: bool = False,
    max_wait_seconds: int = 240,
):
    normalized_number = number.strip()
    safe_name = sanitize_name(name)
    normalized_description = description.strip()

    if not is_valid_phone(normalized_number):
        conversation_data = _empty_conversation_payload("Call was not initiated due to invalid phone number.")
        return {
            "status": "error",
            "message": "Invalid phone number. Use E.164 format, e.g. +919876543210",
            "final_category": "Failed",
            "contact_status": "failed",
            "raw_twilio_status": "failed",
            "duration": 0,
            "retry_count": 0,
            "timeline": [],
            "sid": "",
            "name": safe_name,
            "number": normalized_number,
            "description": normalized_description,
            "start_time": utc_now_iso(),
            "end_time": utc_now_iso(),
            "agent_name": conversation_data["agent_name"],
            "conversation_id": conversation_data["conversation_id"],
            "conversation_summary": conversation_data["conversation_summary"],
            "conversation_transcript": conversation_data["conversation_transcript"],
        }, 400

    if not safe_name:
        conversation_data = _empty_conversation_payload("Call was not initiated due to invalid contact name.")
        return {
            "status": "error",
            "message": "Invalid name provided.",
            "final_category": "Failed",
            "contact_status": "failed",
            "raw_twilio_status": "failed",
            "duration": 0,
            "retry_count": 0,
            "timeline": [],
            "sid": "",
            "name": safe_name,
            "number": normalized_number,
            "description": normalized_description,
            "start_time": utc_now_iso(),
            "end_time": utc_now_iso(),
            "agent_name": conversation_data["agent_name"],
            "conversation_id": conversation_data["conversation_id"],
            "conversation_summary": conversation_data["conversation_summary"],
            "conversation_transcript": conversation_data["conversation_transcript"],
        }, 400

    retry_count = get_retry_count(resources.settings.call_log_db_path, normalized_number)
    max_calls_per_day = max(1, int(resources.settings.max_calls_per_number_per_day))

    if retry_count >= max_calls_per_day:
        skipped_at = utc_now_iso()
        conversation_data = _empty_conversation_payload(
            f"Call was skipped because this number already reached the daily limit of {max_calls_per_day} calls."
        )
        skip_entry = {
            "name": safe_name,
            "phone": normalized_number,
            "call_sid": "",
            "start_time": skipped_at,
            "end_time": skipped_at,
            "duration": 0,
            "raw_twilio_status": "skipped-daily-limit",
            "final_category": "Skipped",
            "retry_count": retry_count,
            "event_timestamp": skipped_at,
            "status_timeline": [
                {
                    "status": "skipped-daily-limit",
                    "source": "system",
                    "timestamp": skipped_at,
                }
            ],
            "agent_name": conversation_data["agent_name"],
            "conversation_id": conversation_data["conversation_id"],
            "conversation_summary": conversation_data["conversation_summary"],
            "conversation_transcript": conversation_data["conversation_transcript"],
            "notes": f"Skipped because daily call limit ({max_calls_per_day}) was reached",
        }
        save_call_log(resources.settings.call_log_db_path, skip_entry)

        return {
            "status": "skipped",
            "message": f"Skipped: daily call limit reached ({max_calls_per_day}).",
            "sid": "",
            "number": normalized_number,
            "name": safe_name,
            "description": normalized_description,
            "raw_twilio_status": "skipped-daily-limit",
            "final_category": "Skipped",
            "contact_status": "skipped",
            "retry_count": retry_count,
            "start_time": skipped_at,
            "end_time": skipped_at,
            "duration": 0,
            "timeline": skip_entry["status_timeline"],
            "agent_name": conversation_data["agent_name"],
            "conversation_id": conversation_data["conversation_id"],
            "conversation_summary": conversation_data["conversation_summary"],
            "conversation_transcript": conversation_data["conversation_transcript"],
        }, 200

    call_sid = ""
    try:
        call = await asyncio.wait_for(
            asyncio.to_thread(
                resources.twilio_client.calls.create,
                to=normalized_number,
                from_=resources.settings.twilio_phone,
                url=f"{resources.settings.base_url}/voice?name={quote(safe_name)}",
                status_callback=f"{resources.settings.base_url}/twilio/status-callback",
                status_callback_method="POST",
                status_callback_event=["initiated", "ringing", "answered", "completed"],
            ),
            timeout=30,
        )

        call_sid = call.sid
        track_status_event(resources.call_status_cache, call_sid, "queued", source="api")

        status_result = await wait_for_final_call_status(
            resources.twilio_client,
            resources.call_status_cache,
            call_sid,
            max_wait_seconds,
        )

        final_category = classify_final_category(
            status_result["raw_status"],
            status_result["duration"],
            status_result["error_code"],
        )
        contact_status = map_final_category_to_contact_status(final_category)
        conversation_data = pop_conversation_payload(
            resources.conversation_cache,
            call_sid,
            customer_name=safe_name,
        )

        log_entry = {
            "name": safe_name,
            "phone": normalized_number,
            "call_sid": call_sid,
            "start_time": status_result["start_time"],
            "end_time": status_result["end_time"],
            "duration": status_result["duration"],
            "raw_twilio_status": status_result["raw_status"],
            "final_category": final_category,
            "retry_count": retry_count,
            "event_timestamp": utc_now_iso(),
            "status_timeline": status_result["timeline"],
            "agent_name": conversation_data["agent_name"],
            "conversation_id": conversation_data["conversation_id"],
            "conversation_summary": conversation_data["conversation_summary"],
            "conversation_transcript": conversation_data["conversation_transcript"],
            "notes": status_result["error_message"],
        }
        save_call_log(resources.settings.call_log_db_path, log_entry)

        relevance_payload = await _auto_evaluate_and_persist_relevance(
            resources,
            call_sid=call_sid,
            agent_goal=agent_goal,
            conversation_summary=conversation_data["conversation_summary"],
            conversation_transcript=conversation_data["conversation_transcript"],
        )

        resources.call_status_cache.pop(call_sid, None)

        return {
            "status": "ok",
            "message": f"Call finished with status '{status_result['raw_status']}'.",
            "sid": call_sid,
            "number": normalized_number,
            "name": safe_name,
            "description": normalized_description,
            "raw_twilio_status": status_result["raw_status"],
            "final_category": final_category,
            "contact_status": contact_status,
            "retry_count": retry_count,
            "start_time": status_result["start_time"],
            "end_time": status_result["end_time"],
            "duration": status_result["duration"],
            "timeline": status_result["timeline"],
            "agent_name": conversation_data["agent_name"],
            "conversation_id": conversation_data["conversation_id"],
            "conversation_summary": conversation_data["conversation_summary"],
            "conversation_transcript": conversation_data["conversation_transcript"],
            "relevance_label": relevance_payload.get("relevance_label", ""),
            "relevance_score": relevance_payload.get("relevance_score"),
            "relevance_reason": relevance_payload.get("relevance_reason", ""),
            "relevance_goal": relevance_payload.get("relevance_goal", ""),
            "relevance_model": relevance_payload.get("relevance_model", ""),
            "relevance_evaluated_at": relevance_payload.get("relevance_evaluated_at", ""),
        }, 200

    except Exception as error:
        print(f"[Twilio] Tracked call failed: {error}")

        failed_at = utc_now_iso()
        if call_sid:
            conversation_data = pop_conversation_payload(
                resources.conversation_cache,
                call_sid,
                customer_name=safe_name,
            )
        else:
            conversation_data = _empty_conversation_payload(
                "Call failed before transcript could be captured."
            )

        error_entry = {
            "name": safe_name,
            "phone": normalized_number,
            "call_sid": call_sid,
            "start_time": failed_at,
            "end_time": failed_at,
            "duration": 0,
            "raw_twilio_status": "failed",
            "final_category": "Failed",
            "retry_count": retry_count,
            "event_timestamp": failed_at,
            "status_timeline": [
                {
                    "status": "failed",
                    "source": "system",
                    "timestamp": failed_at,
                }
            ],
            "agent_name": conversation_data["agent_name"],
            "conversation_id": conversation_data["conversation_id"],
            "conversation_summary": conversation_data["conversation_summary"],
            "conversation_transcript": conversation_data["conversation_transcript"],
            "notes": str(error),
        }
        save_call_log(resources.settings.call_log_db_path, error_entry)

        if call_sid:
            resources.call_status_cache.pop(call_sid, None)

        return {
            "status": "error",
            "message": str(error),
            "sid": call_sid,
            "number": normalized_number,
            "name": safe_name,
            "description": normalized_description,
            "raw_twilio_status": "failed",
            "final_category": "Failed",
            "contact_status": "failed",
            "retry_count": retry_count,
            "start_time": failed_at,
            "end_time": failed_at,
            "duration": 0,
            "timeline": error_entry["status_timeline"],
            "agent_name": conversation_data["agent_name"],
            "conversation_id": conversation_data["conversation_id"],
            "conversation_summary": conversation_data["conversation_summary"],
            "conversation_transcript": conversation_data["conversation_transcript"],
        }, 500
