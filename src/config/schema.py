"""Pydantic schemas for Campaign Configuration, Leads, and Dynamic Tools.
Enforces strict type safety and schema validation across multi-tenant clients.
"""

from __future__ import annotations
from typing import Dict, List, Optional, Any, Union
from pydantic import BaseModel, Field, field_validator


class AgentPersona(BaseModel):
    name: str = Field(..., description="Name of the AI agent representative")
    role: Optional[str] = Field(default="Advisor", description="Role or title of the agent")
    tone: str = Field(default="warm, conversational, concise", description="Tone and demeanor")
    speaking_style: str = Field(
        default="Keep answers under 2 sentences. Use natural conversational acknowledgments.",
        description="Explicit guidelines for turn-taking, brevity, and pacing"
    )
    voice_name: Optional[str] = Field(
        default="Puck",
        description="Neural voice identifier (e.g., 'Puck', 'Charon', 'Aoede', 'Kore', 'Fenrir' for Gemini; 'Polly.Kajal-Neural' or 'Polly.Aditi' for Twilio)"
    )
    voice_gender: Optional[str] = Field(default="male", description="'male' or 'female'")
    voice_accent: Optional[str] = Field(default="en-IN", description="Language/accent locale (e.g. 'en-IN', 'en-US', 'en-GB')")


class OrganizationConfig(BaseModel):
    id: str = Field(..., description="Unique organization identifier (tenant ID)")
    name: str = Field(..., description="Organization or company name")
    goal_type: str = Field(
        default="lead_qualification",
        description="Core campaign objective (e.g. service_consultation, sales_demo, survey)"
    )
    agent_persona: AgentPersona


class ConversationFlow(BaseModel):
    opening_hook: str = Field(
        ...,
        description="Greeting and hook template, supports {{lead_name}}, {{city}}, {{company_name}} variables"
    )
    core_pitch: str = Field(
        ...,
        description="Core 1-2 sentence value proposition template with variables"
    )
    objection_handling: Dict[str, str] = Field(
        default_factory=dict,
        description="Mapping of objection triggers (e.g. busy, cost, competitor) to quick counter-responses"
    )
    closing_cta: str = Field(
        default="I can reserve a quick 10-minute slot for you. Does tomorrow morning or afternoon work best?",
        description="Call to action for closing or booking a meeting"
    )


class DataExtractionField(BaseModel):
    field_name: str = Field(..., description="Key identifier for the extracted parameter")
    required: bool = Field(default=False, description="Whether this field is mandatory for qualification")
    type: str = Field(
        ...,
        description="Data type: 'enum', 'number', 'string', 'boolean', 'datetime'"
    )
    enum_values: Optional[List[str]] = Field(
        default=None,
        description="Allowed options if type is enum"
    )
    description: Optional[str] = Field(
        default="",
        description="Explanation of what to ask and extract for the LLM tool definition"
    )

    @field_validator("type")
    @classmethod
    def validate_type(cls, v: str) -> str:
        clean_v = v.lower().split("[")[0].strip()
        allowed = {"enum", "number", "string", "boolean", "datetime", "int", "float"}
        if clean_v not in allowed:
            raise ValueError(f"Unsupported field type '{v}'. Allowed types: {allowed}")
        return clean_v


class PostCallActionRule(BaseModel):
    condition: Optional[str] = Field(
        default=None,
        description="Boolean condition expression evaluated against extracted data (e.g. 'bill >= 3000')"
    )
    next_step: str = Field(
        ...,
        description="Action key: 'trigger_webhook_and_sms', 'schedule_retry', 'log_disqualified', etc."
    )
    webhook_url: Optional[str] = Field(default=None, description="Client CRM webhook URL")
    send_sms_confirmation: Optional[bool] = Field(default=False)
    retry_delay_minutes: Optional[int] = Field(default=180)
    max_retries: Optional[int] = Field(default=3)
    reason: Optional[str] = Field(default=None)


class PostCallActions(BaseModel):
    on_qualified: Optional[PostCallActionRule] = None
    on_disqualified: Optional[PostCallActionRule] = None
    on_voicemail_or_busy: Optional[PostCallActionRule] = None


class GoldenDialogue(BaseModel):
    user_query: str = Field(..., description="Sample customer question, objection, or intent")
    ideal_response: str = Field(..., description="Ideal natural human response without bot tropes or name repetition")
    intent: Optional[str] = Field(default="general", description="Categorization of the dialogue")


class CampaignConfig(BaseModel):
    campaign_id: str = Field(..., description="Unique campaign identifier")
    organization: OrganizationConfig
    conversation_flow: ConversationFlow
    data_extraction_schema: List[DataExtractionField] = Field(
        default_factory=list,
        description="List of fields the agent must extract during the call"
    )
    post_call_actions: PostCallActions
    golden_dialogues: List[GoldenDialogue] = Field(
        default_factory=list,
        description="Few-shot dialogue transcripts for Layer 1 human training"
    )


class LeadRecord(BaseModel):
    lead_id: str
    campaign_id: str
    name: str
    phone_number: str
    city: Optional[str] = ""
    company_name: Optional[str] = ""
    notes: Optional[str] = ""
    call_status: str = "pending"  # pending, in_progress, completed, failed, busy, retry_scheduled
    retry_count: int = 0
    lead_metadata: Dict[str, Any] = Field(default_factory=dict)
