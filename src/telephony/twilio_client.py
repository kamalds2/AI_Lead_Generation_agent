"""Twilio Telephony Dispatcher & Voice Stream Bridge.
Handles:
1. Direct Voice Calls with inline TwiML (Instant physical phone testing without tunnels)
2. Bidirectional Audio Media Stream Dispatch (<Connect><Stream>) for real-time AI conversation
3. Account verification & Verified Caller ID checking
"""

from __future__ import annotations
import os
from typing import Dict, Any, List, Optional
from dotenv import load_dotenv

load_dotenv()

from twilio.rest import Client


class TwilioVoiceClient:
    """Manages outbound phone calls and media stream handshakes via Twilio."""

    def __init__(self):
        self.account_sid = os.getenv("TWILIO_ACCOUNT_SID")
        self.auth_token = os.getenv("TWILIO_AUTH_TOKEN")
        self.from_number = os.getenv("TWILIO_PHONE_NUMBER")

        if not self.account_sid or not self.auth_token:
            raise ValueError("Missing TWILIO_ACCOUNT_SID or TWILIO_AUTH_TOKEN in .env")

        self.client = Client(self.account_sid, self.auth_token)

    def get_verified_caller_ids(self) -> List[str]:
        """Returns list of verified phone numbers that this Twilio account can dial."""
        try:
            verified = self.client.outgoing_caller_ids.list()
            return [v.phone_number for v in verified]
        except Exception:
            return []

    def make_test_greeting_call(
        self,
        to_phone: str,
        lead_name: str = "Kamal",
        voice_name: str = "Polly.Kajal-Neural",
        voice_language: str = "en-IN",
    ) -> Dict[str, Any]:
        """Places a direct phone call to verify telephony connectivity.
        Supports customizable neural voices:
        - Polly.Kajal-Neural (Indian English Female - Natural)
        - Polly.Aditi (Indian English Female - Standard)
        - Polly.Matthew-Neural (US English Male - Conversational)
        - Polly.Arthur-Neural (UK English Male)
        """
        twiml_payload = (
            f'<Response>'
            f'<Pause length="1"/>'
            f'<Say voice="{voice_name}" language="{voice_language}">'
            f'Hi {lead_name}! This is your AI sales representative calling regarding your property in Hyderabad. '
            f'We help property owners cut their monthly electricity bills by up to 70 percent with zero upfront solar installation and government subsidies. '
            f'Our automated scheduling engine is now linked to your Calendly calendar at calendly.com slash kamalkumar-doddi slash new-meeting. '
            f'Thank you so much for testing the AI voice lead generation platform. Have a wonderful day ahead, goodbye!'
            f'</Say>'
            f'</Response>'
        )

        call = self.client.calls.create(
            to=to_phone,
            from_=self.from_number,
            twiml=twiml_payload
        )

        return {
            "status": "initiated",
            "call_sid": call.sid,
            "to": to_phone,
            "from": self.from_number,
            "call_status": call.status,
        }

    def dispatch_media_stream_call(self, to_phone: str, public_domain: str, lead_id: str) -> Dict[str, Any]:
        """Initiates an outbound call that bridges the phone line into our WebSocket server via TwiML <Stream>."""
        ws_url = f"wss://{public_domain}/media-stream"

        twiml_payload = (
            f'<Response>'
            f'<Connect>'
            f'<Stream url="{ws_url}">'
            f'<Parameter name="lead_id" value="{lead_id}"/>'
            f'</Stream>'
            f'</Connect>'
            f'</Response>'
        )

        call = self.client.calls.create(
            to=to_phone,
            from_=self.from_number,
            twiml=twiml_payload
        )

        return {
            "status": "stream_initiated",
            "call_sid": call.sid,
            "ws_url": ws_url,
            "to": to_phone,
            "from": self.from_number,
            "call_status": call.status,
        }
