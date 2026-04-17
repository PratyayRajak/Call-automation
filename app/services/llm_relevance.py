import json
import re
from typing import Any, Dict

import httpx

DEFAULT_GROQ_MODEL = "llama-3.1-8b-instant"

_STOP_WORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "has",
    "have",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "that",
    "the",
    "to",
    "was",
    "were",
    "with",
    "you",
    "your",
}


def _extract_text_payload(response_json: Dict[str, Any]) -> str:
    choices = response_json.get("choices") or []
    if not choices:
        return ""

    first_choice = choices[0] or {}
    message = first_choice.get("message") or {}
    content = message.get("content")
    if isinstance(content, str):
        return content

    if isinstance(content, list):
        text_chunks: list[str] = []
        for item in content:
            if isinstance(item, dict):
                text = item.get("text")
                if text:
                    text_chunks.append(str(text))
            elif isinstance(item, str):
                text_chunks.append(item)

        if text_chunks:
            return "\n".join(text_chunks)

    # Keep compatibility with older payload formats.
    candidates = response_json.get("candidates") or []
    if not candidates:
        return ""

    first_candidate = candidates[0] or {}
    candidate_content = first_candidate.get("content") or {}
    parts = candidate_content.get("parts") or []
    if not parts:
        return ""

    first_part = parts[0] or {}
    return str(first_part.get("text") or "")


def _parse_json_text(text: str) -> Dict[str, Any]:
    value = str(text or "").strip()
    if not value:
        return {}

    try:
        return json.loads(value)
    except json.JSONDecodeError:
        pass

    match = re.search(r"\{[\s\S]*\}", value)
    if not match:
        return {}

    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return {}


def _normalize_label(value: str) -> str:
    normalized = str(value or "").strip().lower()
    if normalized in {"relevant", "yes", "true"}:
        return "Relevant"
    if normalized in {"not relevant", "not_relevant", "no", "false", "irrelevant"}:
        return "Not Relevant"
    return "Not Relevant"


def _normalize_score(value: Any) -> float:
    try:
        score = float(value)
    except (TypeError, ValueError):
        return 0.0

    if score < 0:
        return 0.0

    if score > 100:
        return 100.0

    return round(score, 2)


def _tokenize(value: str) -> set[str]:
    tokens = re.findall(r"[a-zA-Z0-9']+", str(value or "").lower())
    return {
        token
        for token in tokens
        if len(token) >= 3 and token not in _STOP_WORDS
    }


def _short_error_message(error: Exception | str) -> str:
    text = str(error or "").replace("\n", " ").strip()
    if not text:
        return "unknown error"
    if len(text) > 200:
        return f"{text[:197]}..."
    return text


def evaluate_conversation_relevance_fallback(
    agent_goal: str,
    conversation_summary: str,
    conversation_transcript: str,
    error_context: Exception | str | None = None,
) -> Dict[str, Any]:
    goal_text = str(agent_goal or "").strip()
    summary_text = str(conversation_summary or "").strip()
    transcript_text = str(conversation_transcript or "").strip()

    if not goal_text:
        return {
            "relevance_label": "Not Relevant",
            "relevance_score": 0.0,
            "relevance_reason": "Auto-evaluation skipped because agent goal is empty.",
            "relevance_model": "heuristic-fallback",
            "raw_model_text": "",
        }

    if not summary_text and not transcript_text:
        return {
            "relevance_label": "Not Relevant",
            "relevance_score": 0.0,
            "relevance_reason": "Conversation text was empty, so relevance was marked not relevant.",
            "relevance_model": "heuristic-fallback",
            "raw_model_text": "",
        }

    goal_tokens = _tokenize(goal_text)
    conversation_tokens = _tokenize(f"{summary_text} {transcript_text}")

    if not goal_tokens:
        overlap_ratio = 0.0
        overlap_tokens: set[str] = set()
    else:
        overlap_tokens = goal_tokens.intersection(conversation_tokens)
        overlap_ratio = len(overlap_tokens) / len(goal_tokens)

    is_relevant = overlap_ratio >= 0.2 or len(overlap_tokens) >= 3

    if is_relevant:
        base_score = 60 + overlap_ratio * 40
        score = round(min(95.0, max(55.0, base_score)), 2)
        label = "Relevant"
    else:
        base_score = overlap_ratio * 45
        score = round(min(49.0, max(5.0, base_score)), 2)
        label = "Not Relevant"

    overlap_preview = ", ".join(sorted(list(overlap_tokens))[:6])
    if not overlap_preview:
        overlap_preview = "no strong keyword overlap"

    reason = (
        f"Heuristic evaluation based on goal/transcript keyword overlap: {overlap_preview}."
    )

    if error_context:
        reason = (
            f"{reason} Groq was unavailable ({_short_error_message(error_context)}), "
            "so fallback scoring was used."
        )

    return {
        "relevance_label": label,
        "relevance_score": score,
        "relevance_reason": reason,
        "relevance_model": "heuristic-fallback",
        "raw_model_text": "",
    }


async def evaluate_conversation_relevance(
    groq_api_key: str,
    agent_goal: str,
    conversation_summary: str,
    conversation_transcript: str,
    model_name: str = DEFAULT_GROQ_MODEL,
) -> Dict[str, Any]:
    api_key = str(groq_api_key or "").strip()
    if not api_key:
        raise RuntimeError("GROQ_API_KEY is not configured on backend.")

    goal_text = str(agent_goal or "").strip()
    summary_text = str(conversation_summary or "").strip()
    transcript_text = str(conversation_transcript or "").strip()

    if not goal_text:
        raise RuntimeError("Agent goal text is required for relevance evaluation.")

    if not summary_text and not transcript_text:
        raise RuntimeError("Conversation summary/transcript is empty. Cannot evaluate relevance.")

    prompt = f"""
You are evaluating call relevance.
Given the sales agent goal and the actual conversation, decide whether the conversation is relevant to the goal.

Return ONLY valid JSON with this schema:
{{
  "relevance_label": "Relevant" or "Not Relevant",
  "relevance_score": number between 0 and 100,
  "relevance_reason": "short clear reason"
}}

Sales Agent Goal:
{goal_text}

Conversation Summary:
{summary_text or "N/A"}

Conversation Transcript:
{transcript_text or "N/A"}
""".strip()

    request_payload = {
        "model": model_name,
        "temperature": 0.1,
        "max_tokens": 220,
        "messages": [
            {
                "role": "system",
                "content": "You evaluate whether a call conversation aligns with the provided sales goal. Always output JSON only.",
            },
            {
                "role": "user",
                "content": prompt,
            },
        ],
    }

    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    timeout = httpx.Timeout(40.0, connect=15.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.post(url, json=request_payload, headers=headers)

    if response.status_code >= 400:
        try:
            error_payload = response.json()
        except json.JSONDecodeError:
            error_payload = {"error": response.text}
        raise RuntimeError(f"Groq API error: {error_payload}")

    response_json = response.json()
    model_text = _extract_text_payload(response_json)
    parsed = _parse_json_text(model_text)

    relevance_label = _normalize_label(parsed.get("relevance_label"))
    relevance_score = _normalize_score(parsed.get("relevance_score"))
    relevance_reason = str(parsed.get("relevance_reason") or "No reason returned by model.").strip()

    return {
        "relevance_label": relevance_label,
        "relevance_score": relevance_score,
        "relevance_reason": relevance_reason,
        "relevance_model": model_name,
        "raw_model_text": model_text,
    }
