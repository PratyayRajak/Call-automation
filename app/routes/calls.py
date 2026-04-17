from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

from app.core.runtime import resources
from app.models.schemas import RelevanceEvaluationRequest
from app.services.call_logs import (
    clear_call_logs,
    get_call_log_by_sid,
    list_call_logs,
    update_call_log_relevance,
)
from app.services.llm_relevance import (
    evaluate_conversation_relevance,
    evaluate_conversation_relevance_fallback,
)
from app.services.twilio_status import track_status_event
from app.utils.reusable import utc_now_iso

router = APIRouter()


@router.post("/twilio/status-callback")
async def twilio_status_callback(request: Request):
    form_data = await request.form()
    call_sid = str(form_data.get("CallSid", "")).strip()
    call_status = str(form_data.get("CallStatus", "")).strip().lower()

    if call_sid and call_status:
        track_status_event(resources.call_status_cache, call_sid, call_status, source="webhook")

    return Response(status_code=204)


@router.get("/call-logs")
def get_call_logs(limit: int = 200):
    logs = list_call_logs(resources.settings.call_log_db_path, limit=limit)
    return {
        "count": len(logs),
        "logs": logs,
    }


@router.delete("/call-logs")
def delete_call_logs():
    deleted_count = clear_call_logs(resources.settings.call_log_db_path)
    return {
        "status": "ok",
        "deleted_count": deleted_count,
    }


@router.post("/call-logs/evaluate-relevance")
async def evaluate_relevance(request: RelevanceEvaluationRequest):
    call_sid = request.call_sid.strip()
    if not call_sid:
        raise HTTPException(status_code=400, detail="call_sid is required.")

    agent_goal = request.agent_goal.strip()
    if not agent_goal:
        raise HTTPException(status_code=400, detail="agent_goal is required.")

    call_log = get_call_log_by_sid(resources.settings.call_log_db_path, call_sid)
    if not call_log:
        raise HTTPException(status_code=404, detail="Call log not found for call_sid.")

    cached_goal = str(call_log.get("relevance_goal") or "").strip()
    if (
        not request.force_refresh
        and str(call_log.get("relevance_label") or "").strip()
        and str(call_log.get("relevance_evaluated_at") or "").strip()
        and cached_goal == agent_goal
    ):
        return {
            "status": "ok",
            "cached": True,
            "call_log": call_log,
        }

    fallback_used = False
    try:
        relevance_result = await evaluate_conversation_relevance(
            resources.settings.groq_api_key,
            agent_goal=agent_goal,
            conversation_summary=call_log.get("conversation_summary") or "",
            conversation_transcript=call_log.get("conversation_transcript") or "",
            model_name=resources.settings.groq_model,
        )
    except Exception as error:
        fallback_used = True
        relevance_result = evaluate_conversation_relevance_fallback(
            agent_goal=agent_goal,
            conversation_summary=call_log.get("conversation_summary") or "",
            conversation_transcript=call_log.get("conversation_transcript") or "",
            error_context=error,
        )

    update_call_log_relevance(
        resources.settings.call_log_db_path,
        call_sid,
        {
            "relevance_label": relevance_result.get("relevance_label") or "Not Relevant",
            "relevance_score": relevance_result.get("relevance_score"),
            "relevance_reason": relevance_result.get("relevance_reason")
            or "No reason returned by model.",
            "relevance_goal": agent_goal,
            "relevance_model": relevance_result.get("relevance_model") or "groq",
            "relevance_evaluated_at": utc_now_iso(),
        },
    )

    updated_log = get_call_log_by_sid(resources.settings.call_log_db_path, call_sid)
    if not updated_log:
        raise HTTPException(status_code=500, detail="Failed to load updated call log.")

    return {
        "status": "ok",
        "cached": False,
        "fallback_used": fallback_used,
        "call_log": updated_log,
    }
