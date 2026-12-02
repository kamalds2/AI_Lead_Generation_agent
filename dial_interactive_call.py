"""Live Interactive Outbound Call Dispatcher.
Bridges phone calls into our bidirectional media stream via Cloudflare Tunnel.
Supports Indian Domestic SIP (Exotel / Tata Tele at ₹0.50/min) and Twilio Carrier.
"""

import os
import asyncio
from dotenv import load_dotenv

load_dotenv()

from src.telephony.carrier_manager import CarrierManager
from src.telephony.dlt_compliance import DLTComplianceEngine
from src.telephony.indian_sip_client import IndianSIPClient

PUBLIC_TUNNEL_URL = "https://collaborative-style-hitting-chi.trycloudflare.com"


async def main():
    print("=" * 70)
    print("   DISPATCHING LIVE INTERACTIVE CALL (OPTIMIZED INDIAN STANDARDS)")
    print("=" * 70)

    manager = CarrierManager()
    compliance = DLTComplianceEngine()
    provider = manager.get_active_provider()

    target_number = os.getenv("TARGET_PHONE", "+916304883114")
    sanitized_target = compliance.sanitize_indian_phone(target_number)

    # TRAI calling hours verification
    allowed, window_msg = compliance.check_trai_calling_window()
    print(f"Active Provider:       {provider}")
    print(f"TRAI Calling Window:   {window_msg}")
    print(f"Target Number:         {sanitized_target}")
    print(f"DLT Entity / Header:   {compliance.entity_id} / {compliance.header_id}")
    print(f"Public Stream URL:     {PUBLIC_TUNNEL_URL}/twiml")
    print("-" * 70)

    try:
        result = await manager.dispatch_call(
            to_phone=sanitized_target,
            webhook_url=f"{PUBLIC_TUNNEL_URL}/twiml",
            lead_name="Kamal",
        )
        print(f"\n>> SUCCESS! CALL DISPATCHED:")
        print(f"   Call ID:     {result.get('call_id')}")
        print(f"   Carrier:     {result.get('provider')}")
        print(f"   Rate:        {result.get('rate_per_min')}")
        print(f"   Target:      {sanitized_target}")
        print("\nYour phone should ring within 5 to 10 seconds.")
        print("When you answer, you will be connected to the live AI streaming pipeline!")
    except Exception as e:
        print(f"\n[Error Dispatching Call]: {e}")

    print("=" * 70)


if __name__ == "__main__":
    asyncio.run(main())
