from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.core.runtime import resources
from app.models.schemas import AutomationStartRequest
from app.services.automation_service import (
    get_automation_job,
    list_automation_jobs,
    request_stop_automation_job,
    start_automation_job,
)

router = APIRouter()


@router.post("/automation/start")
async def automation_start(payload: AutomationStartRequest):
    if not payload.contacts:
        return JSONResponse(
            {
                "status": "error",
                "message": "At least one contact is required to start automation.",
            },
            status_code=400,
        )

    job = await start_automation_job(resources, payload)
    return {
        "status": "started",
        **job,
    }


@router.get("/automation/{job_id}")
async def automation_status(job_id: str):
    job = await get_automation_job(resources, job_id)
    if not job:
        return JSONResponse(
            {
                "status": "error",
                "message": "Automation job not found.",
            },
            status_code=404,
        )

    return {
        "status": "ok",
        **job,
    }


@router.post("/automation/{job_id}/stop")
async def automation_stop(job_id: str):
    job = await request_stop_automation_job(resources, job_id)
    if not job:
        return JSONResponse(
            {
                "status": "error",
                "message": "Automation job not found.",
            },
            status_code=404,
        )

    return {
        "status": "stop-requested",
        **job,
    }


@router.get("/automation")
async def automation_list(limit: int = 20):
    jobs = await list_automation_jobs(resources, limit=limit)
    return {
        "count": len(jobs),
        "jobs": jobs,
    }
