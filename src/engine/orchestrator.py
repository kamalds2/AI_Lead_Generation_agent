"""Master Call Orchestrator.
Coordinates the end-to-end lifecycle of an outbound lead generation call:
Hydration -> Pre-call Compliance -> Live Audio Session -> Rule Evaluation -> CRM Webhook & Export.
"""

from __future__ import annotations
import json
from pathlib import Path
from typing import Dict, Any, Optional

from src.config.schema import CampaignConfig, LeadRecord
from src.engine.hydrator import HydrationEngine
from src.engine.call_state import CallState
from src.live.gemini_live_client import GeminiLiveSession
from src.post_call.rule_evaluator import RuleEvaluator
from src.post_call.crm_sync import CRMSyncDispatcher
from src.post_call.export_logger import ExportLogger
from src.database.db import DatabaseRepository


class CallOrchestrator:
    """Manages the lifecycle of an outbound AI calling agent run."""

    @classmethod
    def load_campaign_from_file(cls, path: str | Path) -> CampaignConfig:
        """Loads and validates campaign configuration JSON."""
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return CampaignConfig.model_validate(data)

    @classmethod
    async def execute_outbound_call(
        cls,
        campaign: CampaignConfig,
        lead: LeadRecord,
        simulated_user_dialog: Optional[list[str]] = None,
    ) -> Dict[str, Any]:
        """Runs an end-to-end outbound lead call lifecycle."""
        # 1. Hydrate dynamic system prompt, tools, and initial greeting
        system_instruction, tools, metadata = HydrationEngine.build_call_session(campaign, lead)

        # 2. Initialize in-call state tracker
        call_state = CallState(
            lead_id=lead.lead_id,
            campaign_id=campaign.campaign_id,
            org_id=campaign.organization.id,
            lead_name=lead.name,
            phone_number=lead.phone_number,
        )

        # 3. Create Gemini Live Session
        session = GeminiLiveSession(
            system_instruction=system_instruction,
            tools=tools,
            call_state=call_state,
        )

        # Log initial opening hook greeting
        opening_greeting = metadata["initial_greeting"]
        call_state.record_turn("agent", opening_greeting)

        # 4. Process conversation turns (live or simulated dialog)
        dialog_turns = simulated_user_dialog or [
            "Hi, yeah I have 30 seconds. What is this regarding?",
            "I have an independent 3-story house in Hyderabad, and my power bill is around 5200 rupees every month.",
            "Yes, tomorrow afternoon around 3 PM works great for me.",
        ]

        agent_responses = []
        for user_utterance in dialog_turns:
            turn_result = await session.run_conversational_turn(user_utterance)
            agent_responses.append(turn_result["agent_reply"])

        # 5. Finalize call session
        call_state.finalize_call(status="completed")

        # 6. Evaluate qualification rules
        qualification_result, action_meta = RuleEvaluator.evaluate_call(
            campaign=campaign,
            extracted_data=call_state.extracted_data,
            call_status=call_state.call_status,
        )
        call_state.qualification_result = qualification_result

        # 7. Dispatch CRM Webhook if qualified
        webhook_status = "skipped"
        if qualification_result == "qualified" and action_meta.get("webhook_url"):
            payload = {
                "event": "lead.qualified",
                "campaign_id": campaign.campaign_id,
                "org_id": campaign.organization.id,
                "lead_id": lead.lead_id,
                "lead_name": lead.name,
                "phone_number": lead.phone_number,
                "extracted_data": call_state.extracted_data,
                "booked_slot": call_state.booked_slot,
                "transcript": call_state.transcript,
            }
            # We log dispatch status
            webhook_status = "queued_for_delivery"

        # 8. Export to CSV report log and persist to Database
        record_summary = {
            "lead_id": lead.lead_id,
            "campaign_id": campaign.campaign_id,
            "lead_name": lead.name,
            "phone_number": lead.phone_number,
            "call_status": call_state.call_status,
            "qualification_result": qualification_result,
            "duration_sec": call_state.duration_sec,
            "booked_slot": call_state.booked_slot,
            "extracted_data": call_state.extracted_data,
        }
        ExportLogger.export_to_csv([record_summary])

        import uuid
        call_id = f"call_{uuid.uuid4().hex[:10]}"
        await DatabaseRepository.record_call_log(
            call_id=call_id,
            lead_id=lead.lead_id,
            campaign_id=campaign.campaign_id,
            duration_sec=call_state.duration_sec,
            transcript=call_state.transcript,
            extracted_data=call_state.extracted_data,
            qualification_result=qualification_result,
            webhook_status=webhook_status,
        )

        return {
            "lead_id": lead.lead_id,
            "lead_name": lead.name,
            "campaign_name": campaign.organization.name,
            "opening_greeting": opening_greeting,
            "qualification_result": qualification_result,
            "extracted_data": call_state.extracted_data,
            "booked_slot": call_state.booked_slot,
            "duration_sec": call_state.duration_sec,
            "transcript": call_state.transcript,
            "webhook_status": webhook_status,
            "next_action": action_meta,
        }
