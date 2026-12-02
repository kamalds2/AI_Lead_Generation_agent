"""Phase 2 Verification Test Suite.
Validates:
1. Variable Interpolation in ConversationFlow (Opening hook, core pitch, objections)
2. Graceful Fallbacks for missing lead attributes
3. Dynamic Gemini Tool Schema Generation from custom client schemas (Solar vs SaaS)
4. Runtime Master System Instruction compilation with strict human guardrails
"""

import json
from pathlib import Path
import pytest

from src.config.schema import CampaignConfig, LeadRecord
from src.engine.hydrator import HydrationEngine
from src.engine.tool_builder import ToolBuilder


@pytest.fixture
def solar_campaign() -> CampaignConfig:
    with open("config/sample_solar_campaign.json", "r", encoding="utf-8") as f:
        return CampaignConfig.model_validate(json.load(f))


@pytest.fixture
def saas_campaign() -> CampaignConfig:
    with open("config/sample_saas_campaign.json", "r", encoding="utf-8") as f:
        return CampaignConfig.model_validate(json.load(f))


def test_variable_interpolation_success():
    """Verify that {{lead_name}}, {{city}}, and custom attributes are properly resolved."""
    template = "Hi {{lead_name}}, calling from {{company}} in {{city}} regarding {{topic}}."
    context = {
        "lead_name": "Kamal",
        "company": "Apex Solar",
        "city": "Hyderabad",
        "topic": "clean energy",
    }
    resolved = HydrationEngine.interpolate_text(template, context)
    assert resolved == "Hi Kamal, calling from Apex Solar in Hyderabad regarding clean energy."


def test_variable_interpolation_missing_fallbacks():
    """Verify that missing variables gracefully fall back to sensible defaults without crashing."""
    template = "Hi {{lead_name}}, we help homeowners in {{city}}."
    context = {}  # Empty context
    resolved = HydrationEngine.interpolate_text(template, context)
    assert "there" in resolved
    assert "your area" in resolved


def test_dynamic_tools_generation_solar(solar_campaign):
    """Verify dynamic OpenAPI function generation for the Solar campaign."""
    tools = ToolBuilder.build_gemini_tools(solar_campaign)
    tool_names = [t["name"] for t in tools]

    assert "record_lead_field" in tool_names
    assert "check_available_slots" in tool_names
    assert "book_appointment_slot" in tool_names

    # Check that solar fields are declared in the tool enum
    record_tool = next(t for t in tools if t["name"] == "record_lead_field")
    properties = record_tool["parameters"]["properties"]
    allowed_fields = properties["field_name"]["enum"]

    assert "property_type" in allowed_fields
    assert "avg_monthly_bill" in allowed_fields
    assert "roof_ownership" in allowed_fields


def test_dynamic_tools_generation_saas(saas_campaign):
    """Verify dynamic OpenAPI function generation for the B2B SaaS campaign."""
    tools = ToolBuilder.build_gemini_tools(saas_campaign)
    record_tool = next(t for t in tools if t["name"] == "record_lead_field")
    allowed_fields = record_tool["parameters"]["properties"]["field_name"]["enum"]

    # Check SaaS-specific schema fields
    assert "monthly_ticket_volume" in allowed_fields
    assert "primary_helpdesk" in allowed_fields
    # Verify Solar fields are NOT in SaaS tool definition (Tenant isolation)
    assert "roof_ownership" not in allowed_fields


def test_master_system_instruction_compilation(solar_campaign):
    """Verify that runtime compiled instructions contain all persona, pitch, and guardrail rules."""
    lead = LeadRecord(
        lead_id="lead_vip_001",
        campaign_id=solar_campaign.campaign_id,
        name="Kamal",
        phone_number="+919951491096",
        city="Hyderabad",
        company_name="Business Enterprise",
        notes="High power bill",
        lead_metadata={"city": "Hyderabad"},
    )

    system_instruction, tools, meta = HydrationEngine.build_call_session(solar_campaign, lead)

    # 1. Verify personalized opening
    assert "Kamal" in meta["initial_greeting"]

    # 2. Verify strict behavioral guardrails are embedded
    assert "HUMAN PACING & BREVITY" in system_instruction
    assert "1 or 2" in system_instruction
    assert "ACTIVE LISTENING" in system_instruction
    assert "NEVER announce to the lead" in system_instruction
    assert "INSTANT STOP ON INTERRUPTION" in system_instruction

    # 3. Verify lead context is embedded
    assert "Kamal" in system_instruction
    assert "Hyderabad" in system_instruction


def test_pusan_campaign_golden_dialogues():
    """Verify that Pusan campaign loads 10 golden dialogues matching real customer objections."""
    with open("config/pusan_it_services_campaign.json", "r", encoding="utf-8") as f:
        campaign = CampaignConfig.model_validate(json.load(f))

    assert len(campaign.golden_dialogues) == 10
    intents = [d.intent for d in campaign.golden_dialogues]
    assert "clarify_company_identity_not_internship" in intents
    assert "discuss_with_team_or_manager" in intents
    assert "available_meeting_slots_range" in intents
    assert "limited_slots_inquiry" in intents
    assert "teams_or_whatsapp_followup" in intents

    lead = LeadRecord(
        lead_id="lead_vip_001",
        campaign_id=campaign.campaign_id,
        name="Kamal",
        phone_number="+919398872099",
        city="Hyderabad",
    )
    system_instruction, _, _ = HydrationEngine.build_call_session(campaign, lead)
    assert "# FEW-SHOT GOLDEN HUMAN CONVERSATION EXAMPLES (LAYER 1 TRAINING)" in system_instruction
    assert "Not an internship! We are Pusan IT Services." in system_instruction
    assert "starting tomorrow, Friday Nov 27th" in system_instruction
