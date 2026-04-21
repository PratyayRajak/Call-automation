"""
app/services/deepgram_service.py
---------------------------------
Real-time Speech-to-Text via Deepgram Streaming API (nova-2 model).

How it works:
  1. Deepgram connection is opened at the start of a call
  2. Raw mulaw audio bytes from Twilio are sent to Deepgram directly
     (no conversion needed — Twilio sends mulaw 8kHz, Deepgram accepts mulaw 8kHz)
  3. Deepgram fires the on_final_transcript callback on each complete utterance
  4. The callback puts the transcript into an asyncio.Queue
  5. The caller drains the queue and passes text to the LangGraph agent

Dependencies: deepgram-sdk >= 3.0
"""

import asyncio
from typing import Callable, Awaitable, Optional
from deepgram import (
    DeepgramClient,
    DeepgramClientOptions,
    LiveTranscriptionEvents,
    LiveOptions,
)


class DeepgramStreamingSession:
    """
    Manages one Deepgram live-transcription connection per phone call.

    Usage:
        session = DeepgramStreamingSession(api_key, on_final_transcript_callback)
        await session.start()
        await session.send_audio(mulaw_bytes)   # call repeatedly
        await session.close()
    """

    def __init__(
        self,
        api_key: str,
        on_transcript: Callable[[str], Awaitable[None]],
    ):
        self.api_key = api_key
        self.on_transcript = on_transcript  # async callback: receives final transcript string
        self._connection = None
        self._started = False

    async def start(self) -> bool:
        """
        Opens the Deepgram live transcription WebSocket.
        Returns True on success, False on failure.
        """
        try:
            # Configure Deepgram client with keep-alive enabled
            config = DeepgramClientOptions(
                options={"keepalive": "true"}
            )
            client = DeepgramClient(self.api_key, config)
            self._connection = client.listen.asynclive.v("1")

            # ── Register event handlers ──

            async def on_message(self_inner, result, **kwargs):
                """Called by Deepgram SDK on every transcript event."""
                try:
                    sentence = result.channel.alternatives[0].transcript
                    if result.is_final and sentence.strip():
                        # is_final=True means Deepgram considers this utterance complete
                        print(f"[Deepgram] Final transcript: {sentence}")
                        await on_transcript(sentence)
                except Exception as e:
                    print(f"[Deepgram] Transcript parse error: {e}")

            async def on_utterance_end(self_inner, utterance_end, **kwargs):
                """Called when Deepgram detects end of speech (endpointing)."""
                print("[Deepgram] Utterance end detected.")

            async def on_error(self_inner, error, **kwargs):
                print(f"[Deepgram] Error: {error}")

            async def on_close(self_inner, close, **kwargs):
                print("[Deepgram] Connection closed.")

            self._connection.on(LiveTranscriptionEvents.Transcript,    on_message)
            self._connection.on(LiveTranscriptionEvents.UtteranceEnd,  on_utterance_end)
            self._connection.on(LiveTranscriptionEvents.Error,         on_error)
            self._connection.on(LiveTranscriptionEvents.Close,         on_close)

            # ── Streaming options ──
            # Key settings:
            #   encoding=mulaw + sample_rate=8000 → matches Twilio perfectly
            #   model=nova-2 → Deepgram's best accuracy model
            #   language=en-IN → Indian English accent optimization
            #   endpointing=500 → detect speech end after 500ms silence
            #   interim_results=True → get partial results (we ignore them, only process is_final)
            options = LiveOptions(
                model="nova-2",
                language="en-IN",
                encoding="mulaw",
                sample_rate=8000,
                channels=1,
                interim_results=True,
                endpointing=500,          # ms of silence to declare utterance complete
                utterance_end_ms="1000",  # fire UtteranceEnd after 1s of silence
                smart_format=True,        # auto-punctuation
            )

            started = await self._connection.start(options)
            if not started:
                print("[Deepgram] Failed to start connection.")
                return False

            self._started = True
            print("[Deepgram] Streaming connection started (nova-2, mulaw 8kHz, en-IN).")
            return True

        except Exception as e:
            print(f"[Deepgram] Failed to start: {e}")
            return False

    async def send_audio(self, mulaw_bytes: bytes) -> None:
        """
        Sends raw mulaw audio bytes to Deepgram.
        Twilio sends audio as base64; the caller must decode it first.
        """
        if self._connection and self._started:
            try:
                await self._connection.send(mulaw_bytes)
            except Exception as e:
                print(f"[Deepgram] Send error: {e}")

    async def close(self) -> None:
        """Gracefully closes the Deepgram connection."""
        if self._connection and self._started:
            try:
                await self._connection.finish()
                print("[Deepgram] Connection closed.")
            except Exception as e:
                print(f"[Deepgram] Close error: {e}")
            finally:
                self._started = False
