"""
app/services/elevenlabs_service.py
------------------------------------
ElevenLabs Text-to-Speech (TTS) for the new Option B pipeline.

This is TTS-ONLY — we are NOT using the ElevenLabs Conversational Agent here.
The LangGraph agent generates the response text; this service converts it to audio.

Audio format: ulaw_8000
  - ElevenLabs returns raw mulaw 8kHz bytes
  - This matches Twilio's format exactly → zero conversion needed
  - Use model eleven_turbo_v2_5 for lowest latency (~200-400ms)

Note: The existing media_stream.py still uses the ElevenLabs Agent for
the old pipeline. This file is only used by the new /media-stream-v2 endpoint.
"""

import base64
import httpx
from typing import Optional


class ElevenLabsTTSService:
    """
    Converts text to mulaw audio for Twilio using ElevenLabs TTS API.

    Usage:
        tts = ElevenLabsTTSService(api_key, voice_id)
        mulaw_b64 = await tts.synthesize("Hello, this is Aria from Ambitio.")
        # Send mulaw_b64 directly in Twilio media message
    """

    # Fastest ElevenLabs model (low latency, good quality)
    DEFAULT_MODEL = "eleven_turbo_v2_5"

    def __init__(self, api_key: str, voice_id: str, model: str = DEFAULT_MODEL):
        self.api_key  = api_key
        self.voice_id = voice_id
        self.model    = model

    async def synthesize(self, text: str) -> Optional[str]:
        """
        Converts `text` to speech and returns base64-encoded mulaw audio.

        Returns:
            base64 string of mulaw 8kHz audio (ready to send to Twilio)
            None if synthesis failed
        """
        if not text or not text.strip():
            return None

        url = (
            f"https://api.elevenlabs.io/v1/text-to-speech/{self.voice_id}"
            f"?output_format=ulaw_8000"  # mulaw 8kHz — perfect for Twilio
        )
        headers = {
            "xi-api-key":    self.api_key,
            "Content-Type":  "application/json",
        }
        body = {
            "text":     text.strip(),
            "model_id": self.model,
            "voice_settings": {
                "stability":        0.5,
                "similarity_boost": 0.75,
                "speed":            1.0,   # normal speed for voice calls
            },
        }

        try:
            # 10-second timeout — ElevenLabs turbo model should respond in < 500ms
            async with httpx.AsyncClient(timeout=httpx.Timeout(10.0, connect=5.0)) as client:
                response = await client.post(url, json=body, headers=headers)

            if response.status_code != 200:
                print(f"[ElevenLabs TTS] HTTP {response.status_code}: {response.text[:200]}")
                return None

            # Response body is raw mulaw bytes — base64 encode for Twilio media message
            mulaw_bytes = response.content
            mulaw_b64   = base64.b64encode(mulaw_bytes).decode("ascii")
            print(f"[ElevenLabs TTS] Synthesized {len(mulaw_bytes)} mulaw bytes for: '{text[:60]}'")
            return mulaw_b64

        except httpx.TimeoutException:
            print("[ElevenLabs TTS] Timeout — response took too long.")
            return None
        except Exception as e:
            print(f"[ElevenLabs TTS] Error: {e}")
            return None

    async def synthesize_and_build_twilio_msg(self, text: str, stream_sid: str) -> Optional[dict]:
        """
        Convenience: synthesize text and return a ready-to-send Twilio media dict.

        Returns the dict to JSON-serialise and send over the Twilio WebSocket, or None.
        """
        mulaw_b64 = await self.synthesize(text)
        if not mulaw_b64:
            return None

        return {
            "event":     "media",
            "streamSid": stream_sid,
            "media":     {"payload": mulaw_b64},
        }
