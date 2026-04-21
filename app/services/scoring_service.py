"""
app/services/scoring_service.py
---------------------------------
Post-call lead scoring and intent classification.

Runs after the call ends using:
  A) Rule-based signal extraction (keywords in transcript)
  B) LLM (Groq) scoring → returns structured JSON with intent, score, action

Output is saved as results/{phone}_{timestamp}.json

High-intent leads (score >= 70) trigger console HOT LEAD alert.
Low-intent leads (score < 40) are appended to nurture_list.csv.
"""

import json
import re
import os
import asyncio
import httpx
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from agent.states import (
    CallState,
    HIGH_INTENT_KEYWORDS,
    LOW_INTENT_SIGNALS,
    NEED_MORE_INFO_SIGNALS,
)
from agent.prompts import LEAD_SCORING_PROMPT
from automation.nurture import append_to_nurture_list


# Where per-call JSON result files are stored
RESULTS_DIR = Path(__file__).resolve().parents[2] / "results"
RESULTS_DIR.mkdir(exist_ok=True)


# ─────────────────────────────────────────────
# Step A: Rule-based intent signal extraction
# ─────────────────────────────────────────────

def extract_intent_signals(transcript: str) -> dict:
    """
    Scans the transcript for keyword-based intent signals.
    Returns counts for each signal type.
    """
    low = transcript.lower()

    high_matches = [kw for kw in HIGH_INTENT_KEYWORDS if kw in low]
    low_matches  = [kw for kw in LOW_INTENT_SIGNALS    if kw in low]
    info_matches = [kw for kw in NEED_MORE_INFO_SIGNALS if kw in low]

    return {
        "high_intent_keywords": high_matches,
        "low_intent_signals":   low_matches,
        "need_more_info":       info_matches,
    }


# ─────────────────────────────────────────────
# Step B: LLM lead scoring via Groq
# ─────────────────────────────────────────────

async def score_lead_with_llm(
    groq_api_key: str,
    call_state: CallState,
    transcript: str,
    model: str = "llama-3.1-8b-instant",
) -> dict:
    """
    Sends transcript + CallState to Groq for structured lead scoring.
    Returns the parsed JSON result dict.
    Falls back to rule-based score if LLM call fails.
    """
    # Format call state for the prompt
    state_text = json.dumps({
        "program":   call_state.get("program", "unknown"),
        "country":   call_state.get("country", "unknown"),
        "timeline":  call_state.get("timeline", "unknown"),
        "test_score": call_state.get("test_score", "unknown"),
        "budget":    call_state.get("budget", "unknown"),
    }, indent=2)

    prompt = LEAD_SCORING_PROMPT.format(
        call_state=state_text,
        transcript=transcript or "(no transcript)",
    )

    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {groq_api_key}",
        "Content-Type":  "application/json",
    }
    payload = {
        "model":       model,
        "temperature": 0.1,
        "max_tokens":  500,
        "messages":    [{"role": "user", "content": prompt}],
    }

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(15.0)) as client:
            resp = await client.post(url, json=payload, headers=headers)
            resp.raise_for_status()

        raw = resp.json()["choices"][0]["message"]["content"].strip()
        # Strip markdown fences
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
        # Extract JSON object
        match = re.search(r"\{[\s\S]*\}", raw)
        if match:
            return json.loads(match.group(0))

    except Exception as e:
        print(f"[Scoring] LLM call failed: {e} — using rule-based fallback.")

    # ── Rule-based fallback ──
    signals = extract_intent_signals(transcript)
    high_count = len(signals["high_intent_keywords"])
    low_count  = len(signals["low_intent_signals"])

    if high_count >= 2:
        intent = "High"
        score  = min(90, 60 + high_count * 5)
        action = "Assign counsellor immediately"
    elif low_count >= 2:
        intent = "Low"
        score  = max(10, 30 - low_count * 5)
        action = "Drop — not a fit"
    else:
        intent = "Need More Info"
        score  = 45
        action = "Send nurture email sequence"

    return {
        "intent":        intent,
        "lead_score":    score,
        "score_reason":  "Rule-based scoring (LLM unavailable).",
        "extracted_profile": {
            "program":   call_state.get("program", "unknown"),
            "country":   call_state.get("country", "unknown"),
            "timeline":  call_state.get("timeline", "unknown"),
            "test_score": call_state.get("test_score", "unknown"),
            "budget":    call_state.get("budget", "unknown"),
        },
        "recommended_action": action,
        "call_summary":  "Automated summary unavailable — LLM scoring failed.",
    }


# ─────────────────────────────────────────────
# Main entry point called after each call
# ─────────────────────────────────────────────

async def run_post_call_scoring(
    groq_api_key: str,
    phone_number: str,
    call_state: CallState,
    transcript: str,
    call_duration: int = 0,
) -> dict:
    """
    Full post-call pipeline:
      1. Extract intent signals (rule-based)
      2. Score with LLM
      3. Save JSON to results/
      4. Trigger automations (HOT LEAD alert / nurture CSV)

    Returns the full scoring result dict.
    """
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    safe_phone = re.sub(r"[^\d+]", "", phone_number)

    # Step A: Rule-based signals
    signals = extract_intent_signals(transcript)

    # Step B: LLM scoring
    scoring = await score_lead_with_llm(groq_api_key, call_state, transcript)

    # Build full result document
    result = {
        "phone_number":        phone_number,
        "timestamp":           timestamp,
        "call_duration_sec":   call_duration,
        "intent":              scoring.get("intent", "Need More Info"),
        "lead_score":          scoring.get("lead_score", 0),
        "score_reason":        scoring.get("score_reason", ""),
        "extracted_profile":   scoring.get("extracted_profile", {}),
        "recommended_action":  scoring.get("recommended_action", ""),
        "call_summary":        scoring.get("call_summary", ""),
        "intent_signals":      signals,
        "transcript":          transcript,
    }

    # Save JSON to results/
    filename = RESULTS_DIR / f"{safe_phone}_{timestamp}.json"
    try:
        with open(filename, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2, ensure_ascii=False)
        print(f"[Scoring] Saved result → {filename}")
    except Exception as e:
        print(f"[Scoring] Failed to save result file: {e}")

    lead_score = result["lead_score"]
    intent     = result["intent"]

    # ── Automation triggers ──
    if lead_score >= 70:
        # HOT LEAD — Slack-style console alert + email (mock)
        print(
            f"\n🔥 [HOT LEAD] {phone_number} scored {lead_score}/100. "
            f"Action: {result['recommended_action']}\n"
            f"Summary: {result['call_summary']}\n"
        )
        from automation.email_trigger import send_hot_lead_alert
        await send_hot_lead_alert(phone_number, lead_score, result)

    elif lead_score < 40:
        # LOW INTENT — append to nurture CSV
        try:
            append_to_nurture_list(
                phone=phone_number,
                program=call_state.get("program", ""),
                country=call_state.get("country", ""),
                score=lead_score,
            )
        except Exception as e:
            print(f"[Scoring] Nurture list append failed: {e}")

    return result
