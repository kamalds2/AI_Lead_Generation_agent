"""Test Real Outbound Phone Call via Twilio.
Usage: python dial_test_call.py
"""

import sys
import os
from dotenv import load_dotenv

load_dotenv()

from src.telephony.twilio_client import TwilioVoiceClient


def main():
    print("=" * 70)
    print("      TWILIO OUTBOUND VOICE CALL TEST HARNESS")
    print("=" * 70)

    try:
        tw = TwilioVoiceClient()
    except Exception as e:
        print(f"[Error] Failed to initialize Twilio client: {e}")
        return

    print(f"Twilio Account SID:  {tw.account_sid}")
    print(f"Twilio Caller ID:    {tw.from_number}")

    # Check verified caller IDs
    verified = tw.get_verified_caller_ids()
    print("\nVerified Numbers on your Twilio Trial Account:")
    for v in verified:
        print(f"  * {v}")

    # Default to the verified number or provided number
    target_number = "+916304883114" if "+916304883114" in verified else "+919951491096"

    print("-" * 70)
    print(f"Initiating test phone call to: {target_number}...")
    print("This will ring the physical phone and deliver the AI greeting.")
    print("-" * 70)

    try:
        res = tw.make_test_greeting_call(to_phone=target_number, lead_name="Kamal")
        print(f"\n>> CALL DISPATCHED SUCCESSFULLY!")
        print(f"   Call SID:    {res['call_sid']}")
        print(f"   From:        {res['from']}")
        print(f"   To:          {res['to']}")
        print(f"   Status:      {res['call_status']}")
        print("\nListen to your phone! It should begin ringing within 5-10 seconds.")
    except Exception as e:
        print(f"\n[Twilio Error]: {e}")
        if "unverified" in str(e).lower() or "21216" in str(e):
            print("\nNOTE: Because this is a Twilio Trial account, Twilio only allows")
            print("outbound calls to verified numbers. You can verify +919398872099")
            print("in your Twilio Console under 'Verified Caller IDs' (takes 30 seconds via OTP).")

    print("=" * 70)


if __name__ == "__main__":
    main()
