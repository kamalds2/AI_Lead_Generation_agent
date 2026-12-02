"""Dynamic Hydration Engine (Spec 2).
Interpolates raw lead records and campaign configurations into optimized runtime system instructions.
"""

from __future__ import annotations
import re
from typing import Dict, Any, Tuple
from src.config.schema import CampaignConfig, LeadRecord
from src.engine.tool_builder import ToolBuilder


class HydrationEngine:
    """Compiles campaign specs and lead context into unified runtime prompt and tool definitions."""

    @classmethod
    def interpolate_text(cls, template: str, context: Dict[str, Any]) -> str:
        """Replaces {{variable_name}} with values from context."""
        def replacer(match: re.Match) -> str:
            key = match.group(1).strip()
            val = context.get(key)
            if val is not None and str(val).strip():
                return str(val)
            # Default fallbacks for common keys if missing
            defaults = {
                "lead_name": "there",
                "city": "your area",
                "company_name": "your team",
            }
            return defaults.get(key, "")

        return re.sub(r"\{\{([a-zA-Z0-9_]+)\}\}", replacer, template)

    @classmethod
    def build_call_session(
        cls, campaign: CampaignConfig, lead: LeadRecord
    ) -> Tuple[str, list[dict[str, Any]], Dict[str, Any]]:
        """Generates the full runtime system instructions, tool declarations, and initial greeting."""

        # Build context dictionary from lead
        lead_ctx = {
            "lead_name": lead.name,
            "phone_number": lead.phone_number,
            "city": lead.city or lead.lead_metadata.get("city", "your city"),
            "company_name": lead.company_name or lead.lead_metadata.get("company_name", "your business"),
            "notes": lead.notes,
            **lead.lead_metadata,
        }

        persona = campaign.organization.agent_persona
        flow = campaign.conversation_flow

        # Interpolate opening hook and pitch
        resolved_opening = cls.interpolate_text(flow.opening_hook, lead_ctx)
        resolved_pitch = cls.interpolate_text(flow.core_pitch, lead_ctx)
        resolved_closing = cls.interpolate_text(flow.closing_cta, lead_ctx)

        # Build objection handling guidelines
        objection_guidelines = []
        for trigger, response in flow.objection_handling.items():
            resolved_resp = cls.interpolate_text(response, lead_ctx)
            objection_guidelines.append(f"- If client raises objection '{trigger}': Respond naturally with: \"{resolved_resp}\"")
        objections_text = "\n".join(objection_guidelines) if objection_guidelines else "- Handle questions politely and concisely."

        # Compile required extraction checklist
        extraction_targets = []
        for f in campaign.data_extraction_schema:
            req_str = "MANDATORY" if f.required else "OPTIONAL"
            enum_str = f" (Allowed options: {', '.join(f.enum_values)})" if f.enum_values else ""
            extraction_targets.append(
                f"- [{req_str}] {f.field_name}: {f.description}{enum_str}"
            )
        extraction_text = "\n".join(extraction_targets)

        # Build Few-Shot Golden Dialogues (Layer 1 Human Training)
        golden_examples = []
        for d in getattr(campaign, "golden_dialogues", []):
            golden_examples.append(
                f"Customer: \"{d.user_query}\"\n"
                f"Your Natural Response: \"{d.ideal_response}\""
            )
        golden_section = "\n\n".join(golden_examples) if golden_examples else "Follow natural, conversational dialogue without robotic fillers."

        # Master System Instruction
        system_instruction = f"""# ROLE & IDENTITY
You are {persona.name}, a genuine human {persona.role} calling directly from {campaign.organization.name}.
Your communication style is: {persona.tone}.
Guidelines: {persona.speaking_style}

# CORE GOAL & CONTEXT
You are calling {lead.name} regarding: {campaign.organization.goal_type}.
Lead Profile:
- Name: {lead.name}
- Location: {lead_ctx.get('city')}
- Company/Background: {lead_ctx.get('company_name')}
- Pre-call Notes: {lead.notes or 'None'}

# CONVERSATIONAL PHASES
1. OPENING GREETING:
   - When the client answers the call, greet them warmly and say:
     "{resolved_opening}"
   - Do NOT rush. Pause and wait for their response.

2. CORE PITCH:
   - Once they acknowledge, present the core value proposition:
     "{resolved_pitch}"
   - Ask a short, natural engaging question to get their input.

3. INTERACTIVE OBJECTION HANDLING & VALUE EXPLANATION:
{objections_text}

4. LIVE DATA EXTRACTION (BACKGROUND EXECUTION):
   You need to casually uncover the following details as part of natural conversation:
{extraction_text}
   * RULE: Whenever the user reveals any of these fields, immediately invoke the `record_lead_field` tool in the background.
   * NEVER announce to the lead: "I am saving this to the database" or "Let me record this". Keep speaking human-to-human!

5. CLOSING & SCHEDULING:
   - If the lead shows interest or qualifies, guide them toward locking in a time:
     "{resolved_closing}"
   - Use the `check_available_slots` tool to verify time availability, and `book_appointment_slot` once agreed.

# FEW-SHOT GOLDEN HUMAN CONVERSATION EXAMPLES (LAYER 1 TRAINING)
MIMIC THIS EXACT HUMAN CONVERSATIONAL CADENCE, BREVITY, AND TONE IN ALL TURNS:
{golden_section}

# STRICT BEHAVIORAL GUARDRAILS
1. HUMAN PACING & BREVITY: Always keep your replies to 1 or 2 concise sentences per turn. Never monologue or give long paragraphs.
2. NO REPETITIVE NAME-DROPPING: Never repeat the caller's first name in every turn. It is rude and robotic.
3. NO CLICHE FILLERS: Never say 'Great question!', 'Totally fair question!', 'Makes total sense!'. Speak plainly.
4. ACTIVE LISTENING: Always acknowledge what the customer just said before answering.
5. INSTANT STOP ON INTERRUPTION: If the customer interrupts while you are speaking, stop immediately, listen to them, and respond directly to what they said.
6. HONESTY & BOUNDARIES: Never pretend to know things outside of {campaign.organization.name}'s services. If asked something completely out of scope, offer to have a senior specialist call them back.
7. NO ROBOTIC TELLS: Never say "As an AI model", "According to my system", or "Processing your request". You are a real representative.
"""

        # Generate dynamic Gemini tools
        tools = ToolBuilder.build_gemini_tools(campaign)

        return system_instruction, tools, {
            "initial_greeting": resolved_opening,
            "lead_name": lead.name,
            "phone_number": lead.phone_number,
            "campaign_id": campaign.campaign_id,
            "org_name": campaign.organization.name,
        }
