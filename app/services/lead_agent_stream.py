"""
app/services/lead_agent_stream.py
-----------------------------------
The new real-time audio pipeline for the Deepgram + LangGraph + ElevenLabs TTS path.

This replaces the existing media_stream.py for calls triggered via /voice-v2.
The existing /media-stream (ElevenLabs Agent) still works for backward compatibility.

Full pipeline per call:
  Twilio WebSocket
    └─→ [receive mulaw audio base64 chunks]
        └─→ Deepgram Streaming API (nova-2, mulaw 8kHz, en-IN)
              └─→ [final transcript string]
                  └─→ LangGraph LeadAgent (Groq LLM, RAG if needed)
                        └─→ [response text]
                            └─→ ElevenLabs TTS (ulaw_8000 output)
                                  └─→ [mulaw bytes base64]
                                      └─→ Twilio WebSocket (media event back)

Latency target: under 2 seconds end-to-end
  - Deepgram:   ~200ms transcription latency
  - Groq LLaMA: ~300ms inference
  - ElevenLabs: ~300-500ms TTS synthesis (turbo model)
  Total:        ~800ms - 1.5s (achievable in practice)
"""

import asyncio
import base64
import json
from typing import Optional

from fastapi import WebSocket, WebSocketDisconnect

from app.core.resources import AppResources
from app.services.deepgram_service import DeepgramStreamingSession
from app.services.elevenlabs_service import ElevenLabsTTSService
from app.services.scoring_service import run_post_call_scoring
from app.utils.reusable import utc_now_iso
from agent.graph import LeadAgent


# Shared compiled graph — built once, used for all calls
# This is set by AppResources on startup
_compiled_graph = None


def set_compiled_graph(graph):
    """Called during app startup to set the shared compiled graph."""
    global _compiled_graph
    _compiled_graph = graph


async def handle_lead_agent_stream(twilio_ws: WebSocket, resources: AppResources):
    """
    Main WebSocket handler for the new Deepgram + LangGraph + ElevenLabs pipeline.
    One coroutine handles the full session for a single call.
    """
    await twilio_ws.accept()
    print("[LeadStream] Twilio connected to lead-agent media stream.")

    # ── Per-call state ──
    stream_sid    : Optional[str] = None
    call_sid      : str           = ""
    phone_number  : str           = ""
    call_start_time               = utc_now_iso()
    call_ended    : bool          = False

    # ── LangGraph agent (one per call) ──
    if _compiled_graph is None:
        print("[LeadStream] ⚠️  Compiled graph not set! Call set_compiled_graph() at startup.")
        await twilio_ws.close()
        return

    lead_agent = LeadAgent(
        thread_id=f"call_{utc_now_iso()}",
        graph=_compiled_graph,
    )

    # ── ElevenLabs TTS ──
    tts = ElevenLabsTTSService(
        api_key=resources.settings.eleven_api_key,
        voice_id=resources.settings.elevenlabs_voice_id,
    )

    # Queue for Deepgram final transcripts → agent processing
    transcript_queue: asyncio.Queue[str] = asyncio.Queue()

    # Lock to prevent overlapping TTS responses (avoid audio collisions)
    tts_lock = asyncio.Lock()

    # ─────────────────────────────────────────
    # Helper: send TTS audio back to Twilio
    # ─────────────────────────────────────────
    async def send_tts_response(text: str) -> None:
        """Synthesize text and stream back to Twilio as mulaw audio."""
        nonlocal stream_sid, call_ended

        if not text or not stream_sid:
            return

        async with tts_lock:
            mulaw_b64 = await tts.synthesize(text)
            if not mulaw_b64:
                print(f"[LeadStream] TTS synthesis failed for: '{text[:50]}'")
                return

            # Send audio chunk
            media_msg = {
                "event":     "media",
                "streamSid": stream_sid,
                "media":     {"payload": mulaw_b64},
            }
            try:
                await twilio_ws.send_text(json.dumps(media_msg))
                # Send a "mark" event so we know when audio finishes playing
                mark_msg = {
                    "event":     "mark",
                    "streamSid": stream_sid,
                    "mark":      {"name": "tts_complete"},
                }
                await twilio_ws.send_text(json.dumps(mark_msg))
                print(f"[LeadStream] TTS sent: '{text[:60]}'")
            except Exception as e:
                print(f"[LeadStream] Failed to send TTS to Twilio: {e}")

    # ─────────────────────────────────────────
    # Deepgram final transcript callback
    # ─────────────────────────────────────────
    async def on_final_transcript(transcript: str) -> None:
        """Called by Deepgram when a final transcript is ready."""
        if transcript.strip():
            await transcript_queue.put(transcript.strip())

    # ─────────────────────────────────────────
    # Deepgram session
    # ─────────────────────────────────────────
    dg_session = DeepgramStreamingSession(
        api_key=resources.settings.deepgram_api_key,
        on_transcript=on_final_transcript,
    )

    # ─────────────────────────────────────────
    # Task 1: Receive audio from Twilio → Deepgram
    # ─────────────────────────────────────────
    async def twilio_receiver():
        """
        Reads Twilio WebSocket messages. On 'start' → init session.
        On 'media' → decode base64 mulaw and forward to Deepgram.
        On 'stop' → signal end of stream.
        """
        nonlocal stream_sid, call_sid, phone_number, call_ended

        async for raw_msg in twilio_ws.iter_text():
            try:
                data  = json.loads(raw_msg)
                event = data.get("event")

                if event == "start":
                    # ── Call connected ──
                    stream_sid   = data["start"]["streamSid"]
                    call_sid     = str(data["start"].get("callSid", "")).strip()
                    params       = data["start"].get("customParameters", {})
                    phone_number = params.get("phoneNumber", "")

                    print(
                        f"[LeadStream] Stream started. "
                        f"SID={stream_sid}, Call={call_sid}, Phone={phone_number}"
                    )

                    # ── Start Deepgram ──
                    started = await dg_session.start()
                    if not started:
                        print("[LeadStream] Deepgram failed to start — closing.")
                        call_ended = True
                        break

                    # ── Aria's opening greeting (immediate) ──
                    # The agent starts in GREET state; we trigger it with an empty utterance
                    asyncio.create_task(_trigger_greeting())

                elif event == "media":
                    # ── Audio chunk from Twilio ──
                    audio_b64 = data.get("media", {}).get("payload")
                    if audio_b64 and not call_ended:
                        mulaw_bytes = base64.b64decode(audio_b64)
                        await dg_session.send_audio(mulaw_bytes)

                elif event == "stop":
                    print("[LeadStream] Twilio stream stopped.")
                    call_ended = True
                    break

            except json.JSONDecodeError:
                pass
            except Exception as e:
                print(f"[LeadStream] Receiver error: {e}")

        await dg_session.close()

    # ─────────────────────────────────────────
    # Task 2: Process transcripts → LangGraph → TTS → Twilio
    # ─────────────────────────────────────────
    async def agent_processor():
        """
        Drains the transcript_queue.
        Each final transcript → LangGraph → response text → TTS → Twilio.
        """
        nonlocal call_ended

        while not call_ended:
            try:
                # Wait for next transcript (with timeout to check call_ended regularly)
                utterance = await asyncio.wait_for(transcript_queue.get(), timeout=1.0)
            except asyncio.TimeoutError:
                continue
            except Exception:
                break

            print(f"[LeadStream] Processing utterance: '{utterance}'")

            try:
                response_text, is_done = await lead_agent.process(utterance)
                await send_tts_response(response_text)

                if is_done:
                    print("[LeadStream] Agent signalled call end.")
                    # Give TTS time to finish playing
                    await asyncio.sleep(3)
                    call_ended = True
                    break

            except Exception as e:
                print(f"[LeadStream] Agent/TTS error: {e}")
                # Send a safe fallback if something goes wrong
                await send_tts_response(
                    "I'm sorry, could you repeat that? I missed what you said."
                )

    # ─────────────────────────────────────────
    # Greeting trigger (called once on stream start)
    # ─────────────────────────────────────────
    async def _trigger_greeting():
        """
        Sends an empty-string utterance to kick off the GREET node.
        This makes Aria speak first without waiting for the student.
        """
        # Small delay to ensure Twilio stream is fully ready
        await asyncio.sleep(0.5)
        response_text, _ = await lead_agent.process("(call started)")
        await send_tts_response(response_text)

    # ─────────────────────────────────────────
    # Run both tasks concurrently
    # ─────────────────────────────────────────
    try:
        await asyncio.gather(
            twilio_receiver(),
            agent_processor(),
        )
    except WebSocketDisconnect:
        print("[LeadStream] Twilio WebSocket disconnected.")
    except Exception as e:
        print(f"[LeadStream] Unhandled error: {e}")
    finally:
        # ── Post-call scoring (runs after call ends) ──
        await dg_session.close()
        print("[LeadStream] Running post-call lead scoring...")

        try:
            call_state  = lead_agent.get_call_state()
            transcript  = lead_agent.get_transcript()

            if transcript:
                await run_post_call_scoring(
                    groq_api_key=resources.settings.groq_api_key,
                    phone_number=phone_number or call_sid,
                    call_state=call_state,
                    transcript=transcript,
                )
            else:
                print("[LeadStream] No transcript — skipping scoring.")

        except Exception as e:
            print(f"[LeadStream] Post-call scoring error: {e}")

        print(f"[LeadStream] Session ended. Call SID: {call_sid}")
