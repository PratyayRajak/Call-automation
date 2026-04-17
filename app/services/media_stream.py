import asyncio
import json

import websockets
from fastapi import WebSocket, WebSocketDisconnect

from app.core.resources import AppResources
from app.services.conversation_insights import (
    append_conversation_turn,
    ensure_conversation_record,
    set_conversation_id,
)
from app.utils.reusable import eleven_pcm16_to_twilio_ulaw, twilio_ulaw_to_eleven_pcm16


async def handle_media_stream(twilio_ws: WebSocket, resources: AppResources):
    await twilio_ws.accept()
    print("[MediaStream] Twilio connected.")

    stream_sid = None
    call_sid = ""
    customer_name = "Customer"
    twilio_to_eleven_state = None
    eleven_to_twilio_state = None

    eleven_url = (
        f"wss://api.elevenlabs.io/v1/convai/conversation"
        f"?agent_id={resources.settings.agent_id}"
    )

    eleven_headers = {
        "xi-api-key": resources.settings.eleven_api_key,
    }

    try:
        async with websockets.connect(eleven_url, additional_headers=eleven_headers) as eleven_ws:
            print("[MediaStream] Connected to ElevenLabs Agent.")

            async def twilio_to_eleven():
                nonlocal stream_sid, call_sid, customer_name, twilio_to_eleven_state

                async for message in twilio_ws.iter_text():
                    data = json.loads(message)
                    event = data.get("event")

                    if event == "start":
                        stream_sid = data["start"]["streamSid"]
                        call_sid = str(data["start"].get("callSid", "")).strip()
                        params = data["start"].get("customParameters", {})
                        customer_name = params.get("customerName", "Customer")

                        if call_sid:
                            ensure_conversation_record(
                                resources.conversation_cache,
                                call_sid,
                                customer_name=customer_name,
                            )

                        print(
                            f"[MediaStream] Stream started. SID={stream_sid}, CallSID={call_sid}, Name={customer_name}"
                        )

                        init_msg = {
                            "type": "conversation_initiation_client_data",
                            "dynamic_variables": {
                                "customer_name": customer_name,
                            },
                        }
                        await eleven_ws.send(json.dumps(init_msg))

                    elif event == "media":
                        audio_payload = data.get("media", {}).get("payload")
                        if not audio_payload:
                            continue

                        try:
                            converted_audio, twilio_to_eleven_state = twilio_ulaw_to_eleven_pcm16(
                                audio_payload,
                                twilio_to_eleven_state,
                            )
                        except Exception as conversion_error:
                            print(
                                "[MediaStream] Twilio->Eleven conversion error: "
                                f"{conversion_error}"
                            )
                            continue

                        await eleven_ws.send(json.dumps({"user_audio_chunk": converted_audio}))

                    elif event == "stop":
                        print("[MediaStream] Twilio stream stopped.")
                        break

            async def eleven_to_twilio():
                nonlocal eleven_to_twilio_state

                async for message in eleven_ws:
                    data = json.loads(message)
                    msg_type = data.get("type")

                    if msg_type == "audio":
                        audio_chunk = data.get("audio_event", {}).get("audio_base_64", "")
                        if audio_chunk and stream_sid:
                            try:
                                twilio_audio, eleven_to_twilio_state = eleven_pcm16_to_twilio_ulaw(
                                    audio_chunk,
                                    eleven_to_twilio_state,
                                )
                            except Exception as conversion_error:
                                print(
                                    "[MediaStream] Eleven->Twilio conversion error: "
                                    f"{conversion_error}"
                                )
                                continue

                            twilio_msg = {
                                "event": "media",
                                "streamSid": stream_sid,
                                "media": {"payload": twilio_audio},
                            }
                            await twilio_ws.send_text(json.dumps(twilio_msg))

                    elif msg_type == "interruption":
                        if stream_sid:
                            await twilio_ws.send_text(
                                json.dumps({"event": "clear", "streamSid": stream_sid})
                            )

                    elif msg_type == "ping":
                        await eleven_ws.send(
                            json.dumps(
                                {
                                    "type": "pong",
                                    "event_id": data.get("ping_event", {}).get("event_id"),
                                }
                            )
                        )

                    elif msg_type == "conversation_initiation_metadata":
                        conversation_id = (
                            data.get("conversation_initiation_metadata_event", {})
                            .get("conversation_id", "")
                        )
                        if call_sid and conversation_id:
                            set_conversation_id(resources.conversation_cache, call_sid, conversation_id)

                        print("[ElevenLabs] Conversation initiated:", data)

                    elif msg_type == "agent_response":
                        transcript = data.get("agent_response_event", {}).get("agent_response", "")
                        if call_sid:
                            append_conversation_turn(resources.conversation_cache, call_sid, "Agent", transcript)
                        print(f"[Agent] {transcript}")

                    elif msg_type == "user_transcript":
                        transcript = data.get("user_transcription_event", {}).get("user_transcript", "")
                        if call_sid:
                            append_conversation_turn(resources.conversation_cache, call_sid, "User", transcript)
                        print(f"[User] {transcript}")

            await asyncio.gather(twilio_to_eleven(), eleven_to_twilio())

    except WebSocketDisconnect:
        print("[MediaStream] Twilio WebSocket disconnected.")
    except Exception as error:
        print(f"[MediaStream] Error: {error}")
