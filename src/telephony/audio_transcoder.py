"""Audio Codec Transcoder (Spec 3).
Handles bidirectional conversion between:
- Telephony Stream: 8 kHz, 8-bit G.711 μ-law (PCMU)
- Gemini Live Audio: 16 kHz, 16-bit little-endian PCM (Inbound to Gemini)
- Gemini Live Audio Output: 24 kHz, 16-bit little-endian PCM -> 8 kHz μ-law (Outbound to Phone)
"""

from __future__ import annotations
import struct
from typing import List

# Precomputed G.711 μ-law decompression lookup table (256 entries -> 16-bit signed PCM)
_MULAW_TO_LINEAR: List[int] = []
for i in range(256):
    u = ~i & 0xFF
    t = ((u & 0x0F) << 3) + 0x84
    t <<= (u & 0x70) >> 4
    sample = (0x84 - t) if (u & 0x80) else (t - 0x84)
    _MULAW_TO_LINEAR.append(sample)


def linear_to_mulaw(sample: int) -> int:
    """Encodes a single 16-bit linear PCM sample into 8-bit μ-law."""
    BIAS = 0x84
    CLIP = 32635

    sign = 0x80 if sample < 0 else 0x00
    if sample < 0:
        sample = -sample
    if sample > CLIP:
        sample = CLIP

    sample += BIAS
    exponent = 7
    mask = 0x4000
    while (sample & mask) == 0 and exponent > 0:
        exponent -= 1
        mask >>= 1

    mantissa = (sample >> (exponent + 3)) & 0x0F
    ulaw_byte = ~(sign | (exponent << 4) | mantissa) & 0xFF
    return ulaw_byte


class AudioTranscoder:
    """Real-time telephony audio stream converter."""

    @classmethod
    def mulaw_8k_to_pcm_16k(cls, mulaw_bytes: bytes) -> bytes:
        """Converts 8 kHz μ-law telephony payload to 16 kHz 16-bit little-endian PCM.
        Doubles the sample rate (linear interpolation) for Gemini Live compatibility.
        """
        if not mulaw_bytes:
            return b""

        # Decode μ-law to 8 kHz 16-bit samples
        samples_8k = [_MULAW_TO_LINEAR[b] for b in mulaw_bytes]

        # Upsample 8 kHz -> 16 kHz (2x interpolation)
        samples_16k = []
        for i in range(len(samples_8k)):
            s_curr = samples_8k[i]
            s_next = samples_8k[i + 1] if i + 1 < len(samples_8k) else s_curr
            s_mid = (s_curr + s_next) // 2
            samples_16k.append(s_curr)
            samples_16k.append(s_mid)

        # Pack into 16-bit little-endian binary
        return struct.pack(f"<{len(samples_16k)}h", *samples_16k)

    @classmethod
    def pcm_24k_to_mulaw_8k(cls, pcm_bytes: bytes) -> bytes:
        """Downsamples 24 kHz 16-bit PCM (Gemini Live output) down to 8 kHz μ-law (Telephony).
        Takes 1 out of every 3 samples (3x decimation) and encodes to μ-law.
        """
        if not pcm_bytes:
            return b""

        num_samples = len(pcm_bytes) // 2
        samples_24k = struct.unpack(f"<{num_samples}h", pcm_bytes[: num_samples * 2])

        # Downsample 24 kHz -> 8 kHz (take every 3rd sample)
        mulaw_out = bytearray()
        for i in range(0, len(samples_24k), 3):
            mulaw_out.append(linear_to_mulaw(samples_24k[i]))

        return bytes(mulaw_out)
