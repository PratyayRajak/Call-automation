from fastapi import APIRouter, WebSocket
from fastapi.responses import Response

from app.core.runtime import resources
from app.services.media_stream import handle_media_stream
from app.utils.reusable import sanitize_name

router = APIRouter()


@router.post("/voice")
@router.get("/voice")
def voice(name: str = "Customer"):
    safe_name = sanitize_name(name)

    ws_url = resources.settings.base_url.replace("https://", "wss://").replace("http://", "ws://")

    twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Connect>
        <Stream url="{ws_url}/media-stream">
            <Parameter name="customerName" value="{safe_name}"/>
        </Stream>
    </Connect>
</Response>"""

    return Response(content=twiml, media_type="application/xml")


@router.websocket("/media-stream")
async def media_stream(twilio_ws: WebSocket):
    await handle_media_stream(twilio_ws, resources)
