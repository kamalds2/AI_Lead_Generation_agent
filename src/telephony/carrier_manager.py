"""Unified Carrier Abstraction & Telephony Manager.
Allows dynamic, zero-downtime switching between:
1. INDIAN_SIP (Exotel, Tata Tele, Airtel IQ, Ozonetel at ₹0.50/min)
2. TWILIO (Twilio Carrier at ~$0.132/min)
"""

from __future__ import annotations
import os
from typing import Dict, Any, Optional
from src.telephony.indian_sip_client import IndianSIPClient
from src.telephony.twilio_client import TwilioVoiceClient
from src.telephony.dlt_compliance import DLTComplianceEngine


class CarrierManager:
    """Dispatches calls across configured cloud telephony providers."""

    def __init__(self):
        self.provider = os.getenv("TELEPHONY_PROVIDER", "TWILIO").upper()
        self.compliance = DLTComplianceEngine()

        self._indian_sip = IndianSIPClient()
        self._twilio: Optional[TwilioVoiceClient] = None

        if self.provider == "TWILIO":
            try:
                self._twilio = TwilioVoiceClient()
            except Exception as e:
                print(f"[CarrierManager] Twilio init notice: {e}")

    def get_active_provider(self) -> str:
        return self.provider

    async def dispatch_call(
        self,
        to_phone: str,
        webhook_url: str,
        lead_name: str = "Kamal",
    ) -> Dict[str, Any]:
        """Dispatches an outbound call using the active carrier."""
        clean_phone = self.compliance.sanitize_indian_phone(to_phone)

        # Route to Indian SIP if configured
        if self.provider in ("INDIAN_SIP", "EXOTEL", "TATA_TELE"):
            print(f"[CarrierManager] Routing call via Indian Domestic SIP ({self.provider})...")
            return await self._indian_sip.initiate_outbound_call(
                to_phone=clean_phone,
                webhook_stream_url=webhook_url,
                lead_name=lead_name,
            )

        # Fallback to Twilio
        print(f"[CarrierManager] Routing call via Twilio Carrier...")
        if not self._twilio:
            self._twilio = TwilioVoiceClient()

        from twilio.rest import Client
        sid = os.getenv("TWILIO_ACCOUNT_SID")
        token = os.getenv("TWILIO_AUTH_TOKEN")
        from_number = os.getenv("TWILIO_PHONE_NUMBER")

        client = Client(sid, token)
        call = client.calls.create(
            to=clean_phone,
            from_=from_number,
            url=webhook_url,
        )

        return {
            "status": "dispatched",
            "call_id": call.sid,
            "provider": "Twilio (International Route)",
            "target_phone": clean_phone,
            "lead_name": lead_name,
            "caller_id": from_number,
            "rate_per_min": "~₹11.10 ($0.132)",
            "webhook_url": webhook_url,
        }
