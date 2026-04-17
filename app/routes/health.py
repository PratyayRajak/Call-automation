from fastapi import APIRouter

from app.core.runtime import resources

router = APIRouter()


@router.get("/health")
def health():
    running_jobs = sum(1 for job in resources.automation_jobs.values() if job.get("status") == "running")

    return {
        "status": "running",
        "base_url": resources.settings.base_url,
        "agent_id": resources.settings.agent_id,
        "twilio_phone": resources.settings.twilio_phone,
        "running_automation_jobs": running_jobs,
    }
