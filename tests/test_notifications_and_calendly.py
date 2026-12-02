"""Unit Tests for Live Calendly Slot Ingestion and Multi-Channel Notification Dispatcher."""

import pytest
from src.integrations.calendly_client import CalendlyClient
from src.integrations.notification_dispatcher import NotificationDispatcher
from src.engine.call_state import CallState


@pytest.mark.asyncio
async def test_calendly_live_availability_summary():
    """Verify CalendlyClient live API returns structured dates and human summary."""
    summary = await CalendlyClient.get_live_availability_summary(days_ahead=14)
    assert summary["has_slots"] is True
    assert "starting" in summary["human_summary"].lower()
    assert summary["earliest_date"] is not None
    assert len(summary["dates"]) > 0


@pytest.mark.asyncio
async def test_notification_dispatcher_simulation_fallback():
    """Verify that email/sms/whatsapp dispatch returns clean status dictionaries without exceptions."""
    result = await NotificationDispatcher.dispatch_booking_confirmation(
        lead_name="Kamal",
        phone_number="+916304883114",
        booked_slot="Friday, Nov 27 at 11:00 AM",
        meeting_link="https://calendly.com/kamalkumar-doddi/new-meeting",
        email="test@example.com",
        org_name="Pusan IT Services",
    )
    assert "sms" in result
    assert "whatsapp" in result
    assert "email" in result


def test_call_state_tool_execution_with_notifications():
    """Verify CallState books slot and updates extracted data properly."""
    state = CallState(
        lead_id="test_lead",
        campaign_id="camp_001",
        org_id="org_001",
        lead_name="Kamal",
        phone_number="+916304883114",
    )
    res = state.execute_tool("book_appointment_slot", {"slot_time": "Friday, Nov 27 at 11:00 AM"})
    assert res["status"] == "confirmed"
    assert state.booked_slot is not None
    assert state.booked_slot["slot_time"] == "Friday, Nov 27 at 11:00 AM"

    # Verify send_followup_message tool
    followup_res = state.execute_tool("send_followup_message", {"channel": "whatsapp"})
    assert followup_res["status"] == "sent"
