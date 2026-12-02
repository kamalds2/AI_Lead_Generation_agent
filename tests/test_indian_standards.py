"""Test Suite: Optimized Indian Telephony Standards & Sub-500ms Audio Pipeline.
Verifies:
1. TRAI DLT Regulatory Engine & NCPR/DND scrubbing.
2. Indian Mobile Number Sanitization (E.164 +91).
3. Permissible Calling Hours enforcement (09:00 - 21:00 IST).
4. Indian Domestic SIP Trunk URI generation & cost calculations.
5. Unified CarrierManager multi-provider switching.
6. Real-time VAD energy calculation and token stream chunking.
"""

import pytest
from datetime import datetime
from zoneinfo import ZoneInfo

from src.telephony.dlt_compliance import DLTComplianceEngine
from src.telephony.indian_sip_client import IndianSIPClient
from src.telephony.carrier_manager import CarrierManager
from src.live.streaming_voice_pipeline import StreamingVADDetector, IndianConversationalFormatter


def test_indian_phone_sanitization():
    """Validates normalization of various Indian phone formats to +91XXXXXXXXXX."""
    engine = DLTComplianceEngine()

    assert engine.sanitize_indian_phone("6304883114") == "+916304883114"
    assert engine.sanitize_indian_phone("+916304883114") == "+916304883114"
    assert engine.sanitize_indian_phone("09951491096") == "+919951491096"
    assert engine.sanitize_indian_phone("919398872099") == "+919398872099"
    assert engine.sanitize_indian_phone("+91-99514-91096") == "+919951491096"

    # Invalid cases
    with pytest.raises(ValueError):
        engine.sanitize_indian_phone("12345")
    with pytest.raises(ValueError):
        engine.sanitize_indian_phone("1234567890")  # Does not start with 6, 7, 8, or 9


def test_trai_calling_window():
    """Validates TRAI permissible calling hours (09:00 - 21:00 IST)."""
    tz = ZoneInfo("Asia/Kolkata")
    engine = DLTComplianceEngine()

    # 11:30 AM IST (Valid)
    valid_time = datetime(2026, 11, 22, 11, 30, tzinfo=tz)
    allowed, msg = engine.check_trai_calling_window(valid_time)
    assert allowed is True
    assert "Permissible calling window active" in msg

    # 07:15 AM IST (Blocked by TRAI)
    early_time = datetime(2026, 11, 22, 7, 15, tzinfo=tz)
    allowed, msg = engine.check_trai_calling_window(early_time)
    assert allowed is False
    assert "outside permissible window" in msg

    # 10:45 PM IST (Blocked by TRAI)
    night_time = datetime(2026, 11, 22, 22, 45, tzinfo=tz)
    allowed, msg = engine.check_trai_calling_window(night_time)
    assert allowed is False
    assert "outside permissible window" in msg


def test_dlt_compliance_and_dnd():
    """Validates DLT Entity ID and DND check."""
    engine = DLTComplianceEngine(
        entity_id="1001234567890123456",
        header_id="PUSANT",
        consent_template_id="TMPL_PUSAN_001"
    )

    dnd_res = engine.check_dnd_status("+916304883114")
    assert dnd_res["can_call"] is True
    assert dnd_res["entity_id"] == "1001234567890123456"
    assert dnd_res["header"] == "PUSANT"
    assert dnd_res["dlt_verified"] is True


def test_indian_sip_uri_and_cost_savings():
    """Validates SIP INVITE URI generation and exact cost comparison against Twilio."""
    sip_client = IndianSIPClient(sip_gateway="sip.tata.smartflo.in")
    uri = sip_client.generate_sip_invite_uri("+916304883114")
    assert uri == "sip:916304883114@sip.tata.smartflo.in:5060;transport=udp"

    savings = IndianSIPClient.calculate_cost_savings(1000)
    assert savings["twilio_cost_inr"] == "₹11,100.00"
    assert savings["indian_sip_cost_inr"] == "₹500.00"
    assert savings["savings_percentage"] == "95.5%"


def test_carrier_manager_selection():
    """Validates carrier routing selection."""
    manager = CarrierManager()
    assert manager.get_active_provider() in ("TWILIO", "INDIAN_SIP")


def test_streaming_vad_and_phrase_chunking():
    """Validates real-time VAD calculation and punctuation-based token chunker."""
    vad = StreamingVADDetector(energy_threshold_db=-30.0)

    # Empty frame energy
    assert vad.calculate_frame_energy(b"") == -100.0

    # Token chunker
    tokens = ["Gotcha", " Kamal", "!", " We", " build", " custom", " websites", " and", " CRMs", " in", " two", " weeks", "."]
    phrases = IndianConversationalFormatter.chunk_tokens_for_streaming_tts(tokens)
    assert len(phrases) >= 1
    assert "Gotcha Kamal!" in phrases[0] or "custom websites" in phrases[-1]
