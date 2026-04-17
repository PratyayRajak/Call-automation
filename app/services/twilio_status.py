import asyncio
from typing import Any, Dict, List

from app.utils.reusable import datetime_to_iso, safe_int, utc_now_iso

FINAL_TWILIO_STATUSES = {"completed", "busy", "no-answer", "canceled", "failed"}


def track_status_event(
    cache: Dict[str, List[Dict[str, Any]]],
    call_sid: str,
    status: str,
    source: str = "api",
    timestamp: str | None = None,
):
    if not call_sid or not status:
        return

    normalized_status = status.lower().strip()
    timeline = cache.setdefault(call_sid, [])

    if timeline and timeline[-1]["status"] == normalized_status:
        return

    timeline.append(
        {
            "status": normalized_status,
            "source": source,
            "timestamp": timestamp or utc_now_iso(),
        }
    )


def get_timeline_snapshot(cache: Dict[str, List[Dict[str, Any]]], call_sid: str) -> List[Dict[str, Any]]:
    timeline = cache.get(call_sid, [])
    return [dict(item) for item in timeline]


async def wait_for_final_call_status(
    twilio_client,
    cache: Dict[str, List[Dict[str, Any]]],
    call_sid: str,
    max_wait_seconds: int = 240,
):
    start_monotonic = asyncio.get_running_loop().time()
    last_call = None

    while True:
        elapsed = asyncio.get_running_loop().time() - start_monotonic
        if elapsed >= max_wait_seconds:
            track_status_event(cache, call_sid, "timeout", source="system")
            break

        try:
            twilio_call = await asyncio.wait_for(
                asyncio.to_thread(twilio_client.calls(call_sid).fetch),
                timeout=20,
            )
            last_call = twilio_call
            current_status = (twilio_call.status or "").lower().strip()
            if current_status:
                track_status_event(cache, call_sid, current_status, source="api")

            if current_status in FINAL_TWILIO_STATUSES:
                break
        except asyncio.TimeoutError:
            track_status_event(cache, call_sid, "status-fetch-timeout", source="system")
        except Exception as fetch_error:
            print(f"[Twilio] Status fetch error for {call_sid}: {fetch_error}")

        await asyncio.sleep(3)

    timeline = get_timeline_snapshot(cache, call_sid)
    raw_status = timeline[-1]["status"] if timeline else "unknown"

    duration = safe_int(getattr(last_call, "duration", None)) if last_call else None
    start_time = datetime_to_iso(getattr(last_call, "start_time", None)) if last_call else None
    end_time = datetime_to_iso(getattr(last_call, "end_time", None)) if last_call else None
    error_code = str(getattr(last_call, "error_code", "") or "") if last_call else ""
    error_message = str(getattr(last_call, "error_message", "") or "") if last_call else ""

    if not start_time:
        start_time = timeline[0]["timestamp"] if timeline else utc_now_iso()

    if not end_time:
        end_time = utc_now_iso()

    return {
        "raw_status": raw_status,
        "duration": duration,
        "start_time": start_time,
        "end_time": end_time,
        "timeline": timeline,
        "error_code": error_code,
        "error_message": error_message,
    }
