"""Phase 3 Verification Test Suite: Telephony Audio & Media Stream Bridge.
Validates:
1. Bidirectional Audio Transcoding (8kHz μ-law <-> 16kHz/24kHz PCM)
2. Sub-millisecond transcoding latency benchmark (< 10ms per chunk)
3. Twilio / Exotel Media Stream WebSocket event framing
4. Instant Barge-in Interruption & Buffer Clearing protocol
"""

import base64
import json
import time
import struct
import pytest

from src.telephony.audio_transcoder import AudioTranscoder
from src.telephony.stream_handler import TelephonyStreamSession


def test_mulaw_to_pcm16_transcoding():
    """Verify that 8 kHz μ-law telephony payload is properly upsampled to 16 kHz 16-bit PCM."""
    # 20ms of telephony audio at 8kHz = 160 bytes of μ-law
    sample_mulaw = bytes([0xFF] * 160)

    pcm_16k = AudioTranscoder.mulaw_8k_to_pcm_16k(sample_mulaw)

    # 16 kHz 16-bit (2 bytes per sample) for 20ms = 320 samples = 640 bytes
    assert len(pcm_16k) == 640, f"Expected 640 bytes of 16kHz PCM, got {len(pcm_16k)}"

    # Verify unpackable as 16-bit signed integers
    samples = struct.unpack(f"<{len(pcm_16k)//2}h", pcm_16k)
    assert len(samples) == 320


def test_pcm24_to_mulaw_transcoding():
    """Verify that 24 kHz Gemini Live output is downsampled to 8 kHz μ-law for telephony."""
    # 20ms of audio at 24kHz, 16-bit = 480 samples = 960 bytes
    sample_pcm24 = struct.pack("<480h", *([1000] * 480))

    mulaw_8k = AudioTranscoder.pcm_24k_to_mulaw_8k(sample_pcm24)

    # Downsampled 3x -> 480 / 3 = 160 bytes of μ-law
    assert len(mulaw_8k) == 160, f"Expected 160 bytes of 8kHz μ-law, got {len(mulaw_8k)}"


def test_transcoding_latency_benchmark():
    """Verify that audio transcoding executes in < 5ms (critical for sub-800ms real-time voice)."""
    payload_mulaw = bytes([0x7F] * 160)

    start = time.perf_counter()
    for _ in range(100):
        _ = AudioTranscoder.mulaw_8k_to_pcm_16k(payload_mulaw)
    elapsed_ms = (time.perf_counter() - start) * 10  # Average per iteration in ms

    # Transcoding MUST take under 2ms per 20ms frame
    assert elapsed_ms < 2.0, f"Transcoding too slow: {elapsed_ms:.3f}ms per frame"


def test_telephony_stream_session_media_events():
    """Verify Twilio media stream packaging and base64 encoding."""
    session = TelephonyStreamSession(stream_sid="MZ12345", call_sid="CA67890")

    # Inbound media processing
    raw_mulaw = bytes([0xAA] * 160)
    b64_in = base64.b64encode(raw_mulaw).decode("utf-8")
    pcm_out = session.process_inbound_telephony_media(b64_in)
    assert len(pcm_out) == 640

    # Outbound media formatting
    pcm_24k_chunk = struct.pack("<480h", *([500] * 480))
    media_event_json = session.format_outbound_telephony_media(pcm_24k_chunk)

    event_data = json.loads(media_event_json)
    assert event_data["event"] == "media"
    assert event_data["streamSid"] == "MZ12345"
    assert "payload" in event_data["media"]

    # Verify decoded payload is 160 bytes
    decoded_mulaw = base64.b64decode(event_data["media"]["payload"])
    assert len(decoded_mulaw) == 160


def test_barge_in_buffer_clear_event():
    """Verify instant Twilio buffer clear generation for natural human interruption."""
    session = TelephonyStreamSession(stream_sid="MZ99999", call_sid="CA11111")
    clear_msg = session.format_barge_in_clear()

    data = json.loads(clear_msg)
    assert data["event"] == "clear"
    assert data["streamSid"] == "MZ99999"
