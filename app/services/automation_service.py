import asyncio
import uuid
from typing import Any, Dict

from app.core.resources import AppResources
from app.models.schemas import AutomationStartRequest, ContactPayload
from app.services.call_service import execute_tracked_call, map_final_category_to_contact_status
from app.utils.reusable import utc_now_iso


def _contact_to_dict(contact: ContactPayload) -> Dict[str, Any]:
    if hasattr(contact, "model_dump"):
        return contact.model_dump()
    return contact.dict()


def _default_summary() -> Dict[str, int]:
    return {
        "Answered": 0,
        "Rejected": 0,
        "Not Answered": 0,
        "Failed": 0,
        "Skipped": 0,
    }


def _public_job_view(job: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "job_id": job["job_id"],
        "status": job["status"],
        "total_contacts": job["total_contacts"],
        "processed_contacts": job["processed_contacts"],
        "current_index": job["current_index"],
        "stop_requested": job["stop_requested"],
        "started_at": job["started_at"],
        "finished_at": job["finished_at"],
        "summary": dict(job["summary"]),
        "results": [dict(item) for item in job["results"]],
        "error_message": job["error_message"],
    }


async def _delay_with_stop(job: Dict[str, Any], delay_seconds: int):
    total_ms = int(max(delay_seconds, 0) * 1000)
    elapsed = 0

    while elapsed < total_ms:
        if job["stop_requested"]:
            break

        wait_ms = min(300, total_ms - elapsed)
        await asyncio.sleep(wait_ms / 1000)
        elapsed += wait_ms


async def _run_automation_job(resources: AppResources, job_id: str):
    async with resources.automation_lock:
        job = resources.automation_jobs.get(job_id)

    if not job:
        return

    try:
        contacts = job["contacts"]
        total_contacts = len(contacts)

        for index, contact in enumerate(contacts):
            if job["stop_requested"]:
                job["status"] = "stopped"
                break

            job["current_index"] = index + 1

            payload, _ = await execute_tracked_call(
                resources,
                number=contact["phone"],
                name=contact["name"],
                description=contact.get("description", ""),
                agent_goal=job.get("sales_agent_goal", ""),
                force_retry=job["force_retry"],
                max_wait_seconds=job["max_wait_seconds"],
            )

            final_category = payload.get("final_category", "Failed")
            contact_status = payload.get("contact_status") or map_final_category_to_contact_status(final_category)

            result_item = {
                "result_id": uuid.uuid4().hex,
                "contact_id": contact.get("id", ""),
                "name": contact["name"],
                "description": contact.get("description", ""),
                "phone": contact["phone"],
                "sid": payload.get("sid", ""),
                "agent_name": payload.get("agent_name", "Customer Support"),
                "conversation_id": payload.get("conversation_id", ""),
                "conversation_summary": payload.get("conversation_summary", ""),
                "conversation_transcript": payload.get("conversation_transcript", ""),
                "relevance_label": payload.get("relevance_label", ""),
                "relevance_score": payload.get("relevance_score"),
                "relevance_reason": payload.get("relevance_reason", ""),
                "relevance_goal": payload.get("relevance_goal", ""),
                "relevance_model": payload.get("relevance_model", ""),
                "relevance_evaluated_at": payload.get("relevance_evaluated_at", ""),
                "raw_twilio_status": payload.get("raw_twilio_status", "unknown"),
                "final_category": final_category,
                "status": contact_status,
                "duration": payload.get("duration", 0),
                "retry_count": payload.get("retry_count", 0),
                "message": payload.get("message", ""),
                "start_time": payload.get("start_time", ""),
                "end_time": payload.get("end_time", ""),
                "timestamp": utc_now_iso(),
            }

            job["results"].append(result_item)
            job["processed_contacts"] += 1

            if final_category not in job["summary"]:
                job["summary"][final_category] = 0
            job["summary"][final_category] += 1

            if index < total_contacts - 1 and not job["stop_requested"]:
                await _delay_with_stop(job, job["call_delay_seconds"])

        if job["status"] == "running":
            job["status"] = "completed" if not job["stop_requested"] else "stopped"

    except asyncio.CancelledError:
        if job["status"] == "running":
            job["status"] = "stopped"
        if not job["error_message"]:
            job["error_message"] = "Automation was stopped by user."
    except Exception as error:
        job["status"] = "failed"
        job["error_message"] = str(error)

    finally:
        job["finished_at"] = utc_now_iso()
        resources.automation_tasks.pop(job_id, None)


async def start_automation_job(resources: AppResources, request_data: AutomationStartRequest):
    contacts = [_contact_to_dict(contact) for contact in request_data.contacts]

    job_id = uuid.uuid4().hex
    now = utc_now_iso()
    job = {
        "job_id": job_id,
        "status": "running",
        "total_contacts": len(contacts),
        "processed_contacts": 0,
        "current_index": 0,
        "stop_requested": False,
        "started_at": now,
        "finished_at": None,
        "summary": _default_summary(),
        "results": [],
        "error_message": "",
        "contacts": contacts,
        "sales_agent_goal": request_data.sales_agent_goal,
        "call_delay_seconds": request_data.call_delay_seconds,
        "force_retry": request_data.force_retry,
        "max_wait_seconds": request_data.max_wait_seconds,
    }

    async with resources.automation_lock:
        resources.automation_jobs[job_id] = job
        task = asyncio.create_task(_run_automation_job(resources, job_id))
        resources.automation_tasks[job_id] = task

    return _public_job_view(job)


async def get_automation_job(resources: AppResources, job_id: str):
    async with resources.automation_lock:
        job = resources.automation_jobs.get(job_id)

    if not job:
        return None

    return _public_job_view(job)


async def request_stop_automation_job(resources: AppResources, job_id: str):
    async with resources.automation_lock:
        job = resources.automation_jobs.get(job_id)
        task = resources.automation_tasks.get(job_id)

    if not job:
        return None

    if job["status"] == "running":
        job["stop_requested"] = True
        job["status"] = "stopped"
        if not job["finished_at"]:
            job["finished_at"] = utc_now_iso()

        if task and not task.done():
            task.cancel()

    return _public_job_view(job)


async def list_automation_jobs(resources: AppResources, limit: int = 20):
    safe_limit = max(1, min(int(limit), 100))

    async with resources.automation_lock:
        jobs = list(resources.automation_jobs.values())

    jobs = sorted(jobs, key=lambda item: item["started_at"], reverse=True)
    return [_public_job_view(job) for job in jobs[:safe_limit]]
