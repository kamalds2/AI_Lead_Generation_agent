"""Interactive Outbound AI Lead Call Demonstration.
Run automated test with:  python run_demo.py
Run LIVE interactive chat: python run_demo.py --interactive
"""

import sys
import os
import asyncio
from pathlib import Path

# Ensure project root is in sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.config.schema import LeadRecord
from src.engine.orchestrator import CallOrchestrator
from src.engine.hydrator import HydrationEngine
from src.engine.call_state import CallState
from src.live.gemini_live_client import GeminiLiveSession
from src.post_call.rule_evaluator import RuleEvaluator
from src.post_call.export_logger import ExportLogger
from src.database.db import init_db, DatabaseRepository


async def run_simulation(interactive: bool = False):
    print("=" * 75)
    print("  AI VOICE LEAD GENERATION AGENT - OUTBOUND SIMULATION")
    print("=" * 75)

    # 1. Initialize Database
    await init_db()

    # 2. Load Campaign Config (Solar Consultation)
    cfg_path = Path("config/sample_solar_campaign.json")
    campaign = CallOrchestrator.load_campaign_from_file(cfg_path)

    # 3. Target Lead Profile (Your details)
    lead = LeadRecord(
        lead_id="lead_vip_001",
        campaign_id=campaign.campaign_id,
        name="Kamal",
        phone_number="+919951491096",
        city="Hyderabad",
        company_name="Business Enterprise",
        notes="Evaluating commercial rooftop solar & storage",
        lead_metadata={"city": "Hyderabad", "company_name": "Business Enterprise"},
    )

    print(f"\n[OUTBOUND CALL INITIATED]")
    print(f"Company:  {campaign.organization.name}")
    print(f"Agent:    {campaign.organization.agent_persona.name} ({campaign.organization.agent_persona.role})")
    print(f"Customer: {lead.name} ({lead.phone_number}) from {lead.city}")
    print("-" * 75)

    system_instruction, tools, meta = HydrationEngine.build_call_session(campaign, lead)
    call_state = CallState(
        lead_id=lead.lead_id,
        campaign_id=campaign.campaign_id,
        org_id=campaign.organization.id,
        lead_name=lead.name,
        phone_number=lead.phone_number,
    )

    session = GeminiLiveSession(
        system_instruction=system_instruction,
        tools=tools,
        call_state=call_state,
    )

    # Opening Greeting
    opening = meta["initial_greeting"]
    call_state.record_turn("agent", opening)

    print(f"\n[CALL STARTED]")
    print(f"  [AGENT]: {opening}")

    if interactive:
        print("\n(Type your responses live. Type 'exit' or 'bye' to hang up)\n")
        while True:
            try:
                user_input = input("  [USER ]: ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not user_input or user_input.lower() in ("exit", "bye", "hangup", "quit"):
                print(f"  [AGENT]: Thank you for your time {lead.name}, have a wonderful day ahead! Goodbye!")
                break

            turn = await session.run_conversational_turn(user_input)
            print(f"  [AGENT]: {turn['agent_reply']}")

            if call_state.stage == "CONFIRMED" and call_state.booked_slot:
                # One courtesy turn then close
                pass

    else:
        # Scripted natural progression
        user_dialog = [
            "Yes, I have 30 seconds. What is this call regarding?",
            "I have a commercial building in Hyderabad, and our monthly electricity bill is around 18500 rupees.",
            "This Friday at 11:30 AM works best for me.",
        ]

        for utterance in user_dialog:
            print(f"  [USER ]: {utterance}")
            turn = await session.run_conversational_turn(utterance)
            print(f"  [AGENT]: {turn['agent_reply']}")

    # Finalize Call
    call_state.finalize_call(status="completed")

    # Qualification evaluation
    qualification_result, action_meta = RuleEvaluator.evaluate_call(
        campaign=campaign,
        extracted_data=call_state.extracted_data,
        call_status=call_state.call_status,
    )

    webhook_status = "queued_for_delivery" if qualification_result == "qualified" else "skipped"

    # Export to reports
    ExportLogger.export_to_csv([{
        "lead_id": lead.lead_id,
        "campaign_id": campaign.campaign_id,
        "lead_name": lead.name,
        "phone_number": lead.phone_number,
        "call_status": call_state.call_status,
        "qualification_result": qualification_result,
        "duration_sec": call_state.duration_sec,
        "booked_slot": call_state.booked_slot,
        "extracted_data": call_state.extracted_data,
    }])

    print("\n" + "-" * 75)
    print(f"Extracted Data:         {call_state.extracted_data}")
    print(f"Booked Appointment:     {call_state.booked_slot}")
    print(f"Qualification Status:   {qualification_result.upper()}")
    print(f"CRM Webhook Delivery:   {webhook_status}")
    print("=" * 75)
    print("  CALL RECORD SAVED TO DATABASE & lead_call_reports.csv")
    print("=" * 75)


if __name__ == "__main__":
    is_interactive = "--interactive" in sys.argv or "-i" in sys.argv
    asyncio.run(run_simulation(interactive=is_interactive))
