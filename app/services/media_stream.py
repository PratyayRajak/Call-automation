from __future__ import annotations

import json
import asyncio
from fastapi import WebSocket, WebSocketDisconnect

from app.services.voice_agent import (
    ensure_call_state,
    generate_initial_agent_reply,
    generate_agent_reply,
)

from app.services.elevenlabs_service import ElevenLabsTTSService


async def _send_audio(twilio_ws, stream_sid, text, resources):
    try:
        if not text.strip():
            return

        print(f"[TTS] Speaking: {text}")

        tts = ElevenLabsTTSService(
            api_key=resources.settings.eleven_api_key,
            voice_id=resources.settings.eleven_voice_id,
        )

        msg = await tts.synthesize_and_build_twilio_msg(
            text=text,
            stream_sid=stream_sid,
        )

        if msg:
            await twilio_ws.send_text(json.dumps(msg))
            print("[TTS] Sent to Twilio")

    except Exception as e:
        print("[TTS ERROR]", e)


async def handle_media_stream(twilio_ws: WebSocket, resources):
    await twilio_ws.accept()

    print("[MediaStream] Connected")

    stream_sid = ""
    call_sid = ""
    packet_count = 0

    try:
        async for raw in twilio_ws.iter_text():

            data = json.loads(raw)
            event = data.get("event")

            # =================================================
            # START
            # =================================================
            if event == "start":
                stream_sid = data["start"]["streamSid"]
                call_sid = data["start"]["callSid"]

                print("[START]", call_sid)

                ensure_call_state(resources, call_sid)

                await asyncio.sleep(1)   # IMPORTANT

                result = await generate_initial_agent_reply(
                    resources,
                    call_sid,
                )

                await _send_audio(
                    twilio_ws,
                    stream_sid,
                    result["reply_text"],
                    resources,
                )

            # =================================================
            # MEDIA
            # =================================================
            elif event == "media":

                packet_count += 1

                # simulate reply every 150 packets (~3 sec)
                if packet_count == 150:

                    print("[Caller detected speaking]")

                    result = await generate_agent_reply(
                        resources,
                        call_sid,
                        "I want to study in Canada",
                    )

                    await _send_audio(
                        twilio_ws,
                        stream_sid,
                        result["reply_text"],
                        resources,
                    )

            # =================================================
            # STOP
            # =================================================
            elif event == "stop":
                print("[STOP]")
                break

    except WebSocketDisconnect:
        print("[Disconnected]")