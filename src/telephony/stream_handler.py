"""Telephony WebSocket Media Stream Session Manager.
Handles Twilio / Exotel audio events, base64 decoding/encoding, and buffer clearing on barge-in.
"""

from __future__ import annotations
import base64
import json
from typing import Dict, Any, Optional, Callable
from src.telephony.audio_transcoder import AudioTranscoder


class TelephonyStreamSession:
    """Manages the media stream lifecycle for a single phone call."""

    def __init__(self, stream_sid: str, call_sid: str):
        self.stream_sid = stream_sid
        self.call_sid = call_sid
        self.is_active = True
        self.transcoder = AudioTranscoder()

    def process_inbound_telephony_media(self, raw_base64_payload: str) -> bytes:
        """Decodes Twilio 8kHz μ-law base64 chunk and upsamples to 16kHz PCM for Gemini."""
        mulaw_bytes = base64.b64decode(raw_base64_payload)
        pcm_16k = self.transcoder.mulaw_8k_to_pcm_16k(mulaw_bytes)
        return pcm_16k

    def format_outbound_telephony_media(self, pcm_24k_chunk: bytes) -> str:
        """Converts Gemini 24kHz PCM chunk down to 8kHz μ-law and packages into Twilio media event."""
        mulaw_8k = self.transcoder.pcm_24k_to_mulaw_8k(pcm_24k_chunk)
        b64_payload = base64.b64encode(mulaw_8k).decode("utf-8")
        event = {
            "event": "media",
            "streamSid": self.stream_sid,
            "media": {
                "payload": b64_payload
            }
        }
        return json.dumps(event)

    def format_barge_in_clear(self) -> str:
        """Generates Twilio 'clear' event to flush any audio playing on the user's phone buffer."""
        event = {
            "event": "clear",
            "streamSid": self.stream_sid
        }
        return json.dumps(event)

    def format_mark_event(self, mark_name: str) -> str:
        """Sends a mark event to synchronize speech completion."""
        event = {
            "event": "mark",
            "streamSid": self.stream_sid,
            "mark": {
                "name": mark_name
            }
        }
        return json.dumps(event)
