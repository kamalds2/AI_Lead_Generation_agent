"""Phase 1 Verification Test Suite.
Validates:
1. Campaign Configuration Schema (Valid vs Invalid configs)
2. Lead CSV Ingestion, E.164 phone sanitization, and 09:30-18:30 window validation
3. Multi-Tenant Database Schema creation and CRUD operations
"""

import os
import json
import asyncio
from pathlib import Path
import pytest
from pydantic import ValidationError

from src.config.schema import CampaignConfig, LeadRecord
from src.engine.lead_loader import LeadLoader
from src.database.db import init_db, DatabaseRepository, get_db_connection


def test_valid_solar_campaign_schema():
    """Verify that the Solar Campaign JSON strictly conforms to the CampaignConfig schema."""
    cfg_path = Path("config/sample_solar_campaign.json")
    assert cfg_path.exists(), "Solar campaign config file missing"

    with open(cfg_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Validate against Pydantic schema
    campaign = CampaignConfig.model_validate(data)
    assert campaign.campaign_id == "camp_solar_001"
    assert campaign.organization.name == "Apex Solar Solutions"
    assert campaign.organization.agent_persona.name == "Aarav"
    assert len(campaign.data_extraction_schema) >= 3
    assert campaign.post_call_actions.on_qualified is not None


def test_invalid_campaign_schema_rejection():
    """Verify that malformed campaign JSONs are rejected with clear validation errors."""
    invalid_data = {
        "campaign_id": "bad_campaign",
        "organization": {
            "id": "org_bad",
            "name": "Broken Co"
            # Missing agent_persona
        },
        "conversation_flow": {
            # Missing opening_hook and core_pitch
        },
        "post_call_actions": {}
    }

    with pytest.raises(ValidationError):
        CampaignConfig.model_validate(invalid_data)


def test_lead_phone_sanitization():
    """Verify that raw phone numbers from CSVs are cleaned into E.164 format."""
    # Test 10-digit Indian number without country code
    assert LeadLoader.clean_phone_number("9876543210") == "+919876543210"

    # Test number with spaces, dashes, parentheses
    assert LeadLoader.clean_phone_number("+91 (987) 654-3210") == "+919876543210"

    # Test international number
    assert LeadLoader.clean_phone_number("+1 415 555 2671") == "+14155552671"


def test_lead_calling_window_check():
    """Verify the 09:30 - 18:30 regulatory outbound calling window check."""
    is_valid, msg = LeadLoader.is_within_calling_window("Asia/Kolkata")
    assert isinstance(is_valid, bool)
    assert isinstance(msg, str)
    assert "calling window" in msg or "allowable hours" in msg


def test_lead_csv_parsing():
    """Verify loading and parsing of sample_leads.csv."""
    csv_path = Path("data/sample_leads.csv")
    assert csv_path.exists(), "sample_leads.csv missing"

    leads = LeadLoader.parse_csv(csv_path)
    assert len(leads) >= 5

    # Check lead record attributes
    lead_ids = [l.lead_id for l in leads]
    assert "lead_vip_001" in lead_ids
    assert "lead_101" in lead_ids

    vip_lead = next(l for l in leads if l.lead_id == "lead_vip_001")
    assert vip_lead.name == "Kamal"
    assert vip_lead.phone_number == "+919951491096"
    assert vip_lead.city == "Hyderabad"
    assert "city" in vip_lead.lead_metadata


@pytest.mark.asyncio
async def test_database_initialization_and_crud():
    """Verify database schema creation and multi-tenant CRUD persistence."""
    await init_db()

    # Verify tables exist in SQLite
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = {row[0] for row in cursor.fetchall()}
    conn.close()

    assert "organizations" in tables
    assert "campaigns" in tables
    assert "leads" in tables
    assert "call_logs" in tables

    # Insert an organization and campaign
    test_org_id = "org_test_suite"
    await DatabaseRepository.upsert_organization(
        org_id=test_org_id,
        name="Test Solar Corp",
        webhook_secret="test_secret_123"
    )

    await DatabaseRepository.upsert_campaign(
        campaign_id="camp_test_001",
        org_id=test_org_id,
        name="Test Campaign",
        goal_type="consultation",
        config={"test": True}
    )

    # Insert a call log
    await DatabaseRepository.record_call_log(
        call_id="call_test_999",
        lead_id="lead_101",
        campaign_id="camp_test_001",
        duration_sec=45,
        transcript=[{"speaker": "agent", "text": "Hello"}],
        extracted_data={"bill": 4000},
        qualification_result="qualified",
        webhook_status="success"
    )

    # Verify inserted record
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT qualification_result FROM call_logs WHERE id='call_test_999'")
    row = cursor.fetchone()
    conn.close()

    assert row is not None
    assert row["qualification_result"] == "qualified"
