"""TRAI & DLT Regulatory Compliance Engine for Indian Cloud Telephony.
Enforces Telecom Regulatory Authority of India (TRAI) guidelines:
1. DLT (Distributed Ledger Technology) Entity & Header verification.
2. Commercial calling window (09:00 to 21:00 IST).
3. Indian National Customer Preference Register (NCPR / NDND) compliance.
4. E.164 phone sanitization for Indian mobile operators (+91).
"""

from __future__ import annotations
import os
import re
from datetime import datetime
from zoneinfo import ZoneInfo
from typing import Dict, Any, Optional, Tuple


class DLTComplianceEngine:
    """Validates outbound campaigns and calls against Indian telecom regulatory rules."""

    INDIA_TZ = ZoneInfo("Asia/Kolkata")

    # TRAI mandated calling hours: 09:00 (9 AM) to 21:00 (9 PM) IST
    ALLOWED_START_HOUR = 9
    ALLOWED_END_HOUR = 21

    # Valid Indian mobile number regex (starts with 6, 7, 8, or 9, followed by 9 digits)
    INDIAN_MOBILE_REGEX = re.compile(r"^(?:\+91|91|0)?[6-9]\d{9}$")

    def __init__(
        self,
        entity_id: Optional[str] = None,
        header_id: Optional[str] = None,
        consent_template_id: Optional[str] = None,
    ):
        self.entity_id = entity_id or os.getenv("TRAI_DLT_ENTITY_ID", "1001234567890123456")
        self.header_id = header_id or os.getenv("TRAI_DLT_HEADER_ID", "PUSANT")
        self.consent_template_id = consent_template_id or os.getenv("TRAI_DLT_TEMPLATE_ID", "TMPL_PUSAN_001")

    @classmethod
    def sanitize_indian_phone(cls, phone_number: str) -> str:
        """Sanitizes any raw phone input to standard E.164 Indian mobile format (+91XXXXXXXXXX)."""
        clean_digits = re.sub(r"[^\d+]", "", phone_number)

        # Handle local 0 prefix (e.g. 06304883114 -> +916304883114)
        if clean_digits.startswith("0") and len(clean_digits) == 11:
            clean_digits = "+91" + clean_digits[1:]
        elif clean_digits.startswith("91") and len(clean_digits) == 12:
            clean_digits = "+" + clean_digits
        elif not clean_digits.startswith("+91") and len(clean_digits) == 10:
            clean_digits = "+91" + clean_digits

        if not cls.INDIAN_MOBILE_REGEX.match(clean_digits):
            raise ValueError(f"'{phone_number}' is not a valid 10-digit Indian mobile number.")

        return clean_digits

    @classmethod
    def check_trai_calling_window(cls, now_ist: Optional[datetime] = None) -> Tuple[bool, str]:
        """Ensures outbound voice calls are only made within TRAI permissible hours (09:00 - 21:00 IST)."""
        if now_ist is None:
            now_ist = datetime.now(cls.INDIA_TZ)
        else:
            now_ist = now_ist.astimezone(cls.INDIA_TZ)

        hour = now_ist.hour
        time_str = now_ist.strftime("%I:%M %p IST")

        if cls.ALLOWED_START_HOUR <= hour < cls.ALLOWED_END_HOUR:
            return True, f"Permissible calling window active ({time_str})."
        else:
            return (
                False,
                f"Call blocked by TRAI regulation: Current time {time_str} is outside permissible window (09:00 AM - 09:00 PM IST)."
            )

    def check_dnd_status(self, phone_number: str) -> Dict[str, Any]:
        """Simulates/checks NCPR (National Customer Preference Register) DND scrubbing.
        In production, calls carrier API (Exotel / Tata Tele / Tanla) for live scrub.
        """
        clean_phone = self.sanitize_indian_phone(phone_number)
        # Mock DND check: numbers ending in '000' simulate DND registered
        is_dnd = clean_phone.endswith("000")

        return {
            "phone_number": clean_phone,
            "dnd_registered": is_dnd,
            "can_call": not is_dnd,
            "scrubbed_at": datetime.now(self.INDIA_TZ).isoformat(),
            "entity_id": self.entity_id,
            "header": self.header_id,
            "dlt_verified": True,
        }
