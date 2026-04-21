"""
app/routes/lead_agent.py
------------------------
HTTP routes for the LangGraph lead agent pipeline.

Endpoints:
  GET  /agent/status          — check if LangGraph agent is ready
  GET  /agent/calls           — list all scored call results
  GET  /agent/calls/{call_id} — get single call result
  POST /agent/score           — manually trigger lead scoring on a transcript
"""

from __future__ import annotations

import json
import pathlib
from typing import Any, Dict, List

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.core.runtime import resources

router = APIRouter(prefix="/agent", tags=["lead-agent"])


# ─────────────────────────────────────────────────────────────
# Request / Response models
# ─────────────────────────────────────────────────────────────

class ScoreRequest(BaseModel):
    call_sid: str
    transcript: str
    program: str | None = None
    country: str | None = None
    timeline: str | None = None
    test_score: str | None = None
    budget: str | None = None


# ─────────────────────────────────────────────────────────────
# Routes
# ─────────────────────────────────────────────────────────────

@router.get("/status")
async def agent_status() -> Dict[str, Any]:
    """
    Returns the current health of the LangGraph pipeline.
    Use this to confirm the agent initialized correctly at startup.
    """
    graph_ready = resources.lead_graph is not None
    rag_ready = resources.rag_service is not None

    active_calls = 0
    if hasattr(resources, "call_states"):
        active_calls = len(resources.call_states)

    return {
        "graph_ready": graph_ready,
        "rag_ready": rag_ready,
        "active_calls": active_calls,
        "groq_configured": bool(resources.settings.groq_api_key),
        "status": "ready" if graph_ready else "unavailable",
    }


@router.get("/calls")
async def list_call_results() -> List[Dict[str, Any]]:
    """
    Returns all scored call result JSONs from the results/ directory,
    sorted by most recent first.
    """
    results_dir = pathlib.Path(resources.settings.results_dir)
    files = sorted(results_dir.glob("*.json"), reverse=True)

    results = []
    for f in files:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            data["_file"] = f.name
            results.append(data)
        except Exception:
            continue

    return results


@router.get("/calls/{call_id}")
async def get_call_result(call_id: str) -> Dict[str, Any]:
    """
    Returns a single call result by call_id (prefix match on filename).
    """
    results_dir = pathlib.Path(resources.settings.results_dir)
    matches = list(results_dir.glob(f"*{call_id}*.json"))

    if not matches:
        raise HTTPException(status_code=404, detail=f"No result found for call_id={call_id}")

    try:
        return json.loads(matches[0].read_text(encoding="utf-8"))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/score")
async def score_call(req: ScoreRequest) -> Dict[str, Any]:
    """
    Manually trigger lead scoring for a transcript.
    Useful for testing the scoring pipeline without a live call.
    """
    if not resources.lead_graph:
        raise HTTPException(
            status_code=503,
            detail="LangGraph agent not initialized. Check GROQ_API_KEY in .env",
        )

    try:
        from agent.states import CallState
        from app.services.scoring_service import score_lead_from_transcript

        call_state = CallState(
            program=req.program,
            country=req.country,
            timeline=req.timeline,
            test_score=req.test_score,
            budget=req.budget,
            objection_handled=False,
            conversation_history=[],
            current_state="CLOSE",
        )

        result = await score_lead_from_transcript(
            resources=resources,
            call_sid=req.call_sid,
            transcript=req.transcript,
            call_state=call_state,
        )
        return result

    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))