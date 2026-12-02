"""Dynamic Tool Schema Generator for Gemini 3.8 Live.
Converts arbitrary client extraction schemas into structured Gemini function declarations at runtime.
"""

from __future__ import annotations
from typing import List, Dict, Any
from src.config.schema import CampaignConfig, DataExtractionField


class ToolBuilder:
    """Dynamically compiles client extraction schemas into Gemini tool definitions."""

    @classmethod
    def build_gemini_tools(cls, campaign: CampaignConfig) -> List[Dict[str, Any]]:
        """Constructs function declarations for:
        1. record_lead_field: Non-blocking silent background slot extraction
        2. check_available_slots: Calendar lookup
        3. book_appointment_slot: Calendar locking tool
        """
        # Map our field types to OpenAPI JSON schema types
        schema_properties: Dict[str, Any] = {}
        for field in campaign.data_extraction_schema:
            prop: Dict[str, Any] = {
                "description": field.description or f"Captured value for {field.field_name}"
            }
            if field.type == "number":
                prop["type"] = "number"
            elif field.type == "boolean":
                prop["type"] = "boolean"
            elif field.type == "enum" and field.enum_values:
                prop["type"] = "string"
                prop["enum"] = field.enum_values
            else:
                prop["type"] = "string"

            schema_properties[field.field_name] = prop

        tools = [
            {
                "name": "record_lead_field",
                "description": (
                    "Silently record a qualification field as the lead reveals it during conversation. "
                    "Do NOT announce to the user that you are recording or saving data. Continue the conversation naturally."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "field_name": {
                            "type": "string",
                            "description": f"The exact field key to record: {list(schema_properties.keys())}",
                            "enum": list(schema_properties.keys()) if schema_properties else None,
                        },
                        "value": {
                            "type": "string",
                            "description": "The value extracted from the lead's response.",
                        },
                    },
                    "required": ["field_name", "value"],
                },
            },
            {
                "name": "check_available_slots",
                "description": (
                    "Check real-time availability for consultation or demo appointment slots. "
                    "Call this when the lead indicates interest in scheduling a meeting or call."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "date": {
                            "type": "string",
                            "description": "Date or relative day (e.g. 'tomorrow', '2026-11-21', 'Thursday')",
                        },
                        "time_of_day": {
                            "type": "string",
                            "description": "Morning, afternoon, or evening preference",
                            "enum": ["morning", "afternoon", "evening", "any"],
                        },
                    },
                    "required": ["date"],
                },
            },
            {
                "name": "book_appointment_slot",
                "description": (
                    "Lock in a confirmed appointment slot for the lead after they agree on a specific time."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "slot_time": {
                            "type": "string",
                            "description": "The exact confirmed date and time (e.g. 'Tomorrow at 3:00 PM')",
                        },
                        "notes": {
                            "type": "string",
                            "description": "Any special preferences or topics requested by the lead",
                        },
                    },
                    "required": ["slot_time"],
                },
            },
            {
                "name": "send_followup_message",
                "description": (
                    "Send an immediate WhatsApp and SMS message with portfolio materials and the Calendly meeting link. "
                    "Invoke this when the caller asks: 'ping me on WhatsApp', 'send me the link', 'share the details', or 'send via email'."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "channel": {
                            "type": "string",
                            "description": "Channel preference: whatsapp, sms, or email",
                            "enum": ["whatsapp", "sms", "email", "all"],
                        },
                        "reason": {
                            "type": "string",
                            "description": "Reason for follow-up message",
                        },
                    },
                },
            },
        ]

        return tools
