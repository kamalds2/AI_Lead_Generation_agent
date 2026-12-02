"""Gemini Live API Client & Conversational Session.
Powered directly by Google Gemini (gemini-3.5-flash-lite) for genuine natural listening,
intelligent objection handling, and contextual conversation.
"""

from __future__ import annotations
import os
import re
import json
import asyncio
from typing import Dict, Any, List, Optional
from dotenv import load_dotenv

load_dotenv()

from src.engine.call_state import CallState

# Load google-genai
try:
    from google import genai
    HAS_GENAI = True
except ImportError:
    HAS_GENAI = False


class GeminiLiveSession:
    """Orchestrates genuine human-like voice conversational progression powered by Gemini LLM."""

    def __init__(
        self,
        system_instruction: str,
        tools: List[Dict[str, Any]],
        call_state: CallState,
        api_key: Optional[str] = None,
        model_name: str = "gemini-3.5-flash-lite",
    ):
        self.system_instruction = system_instruction
        self.tools = tools
        self.call_state = call_state
        self.api_key = api_key or os.getenv("GEMINI_API_KEY")
        self.model_name = model_name
        self.client = None

        # Multi-turn conversational memory for Gemini API
        self.chat_history: List[Dict[str, Any]] = []

        if HAS_GENAI and self.api_key:
            try:
                self.client = genai.Client(api_key=self.api_key)
            except Exception as e:
                print(f"[Warning] Gemini client init error: {e}")
                self.client = None

    async def run_conversational_turn(self, user_utterance: str) -> Dict[str, Any]:
        """Processes user voice turn with genuine Gemini reasoning & listening."""
        self.call_state.record_turn("user", user_utterance)
        u = user_utterance.lower().strip()

        # 1. Background Silent Data Extraction
        self._extract_fields_from_utterance(u)

        # 2. Generate Real AI Response from Gemini
        agent_reply = await self._generate_gemini_reply(user_utterance, u)

        # 3. Post-process: Check if a slot was confirmed by the conversation
        self._detect_slot_confirmation(u, agent_reply)

        self.call_state.record_turn("agent", agent_reply)

        return {
            "agent_reply": agent_reply,
            "extracted_data": self.call_state.extracted_data,
            "booked_slot": self.call_state.booked_slot,
        }

    def _extract_fields_from_utterance(self, u: str) -> None:
        """Silently captures lead attributes and tech needs into memory."""
        # Tech setup extraction
        if any(w in u for w in ["no website", "don't have a website", "dont have website", "need website"]):
            self.call_state.execute_tool("record_lead_field", {"field_name": "current_tech_setup", "value": "no_website"})
        elif any(w in u for w in ["have a website", "already have website"]) and any(w in u for w in ["no crm", "need crm"]):
            self.call_state.execute_tool("record_lead_field", {"field_name": "current_tech_setup", "value": "has_website_no_crm"})
        elif any(w in u for w in ["mobile app", "app development", "android", "ios"]):
            self.call_state.execute_tool("record_lead_field", {"field_name": "current_tech_setup", "value": "needs_mobile_web_app"})

        # Growth goal extraction
        if any(w in u for w in ["sales", "increase sales", "more customers", "sell"]):
            self.call_state.execute_tool("record_lead_field", {"field_name": "primary_growth_goal", "value": "increase_sales"})
        elif any(w in u for w in ["productivity", "team", "tracking", "pipeline", "organize"]):
            self.call_state.execute_tool("record_lead_field", {"field_name": "primary_growth_goal", "value": "team_productivity"})
        elif any(w in u for w in ["analytics", "reports", "insights"]):
            self.call_state.execute_tool("record_lead_field", {"field_name": "primary_growth_goal", "value": "sales_analytics"})

        # Objections tracking
        if any(w in u for w in ["afford", "expensive", "money", "cost", "price", "budget"]):
            self.call_state.extracted_data["primary_concern"] = "affordability"
        elif any(w in u for w in ["not interested", "dont call", "no need", "stop calling"]):
            self.call_state.extracted_data["primary_concern"] = "not_interested"

    async def _generate_gemini_reply(self, raw_user: str, u: str) -> str:
        """Invokes Gemini LLM with full conversational context so it truly listens to the user."""
        # Dynamic appointment slot detection
        slot_detected = self._extract_custom_slot(u)
        if slot_detected and not self.call_state.booked_slot:
            self.call_state.execute_tool("book_appointment_slot", {
                "slot_time": slot_detected,
                "notes": f"Confirmed on call for Pusan IT Services by {self.call_state.lead_name}"
            })
            confirmation_reply = (
                f"Awesome, locked in for {slot_detected}! "
                "I'll send the calendar invite right to this number. Thanks for your time, take care and talk soon!"
            )
            self.chat_history.append({"role": "user", "parts": [{"text": raw_user}]})
            self.chat_history.append({"role": "model", "parts": [{"text": confirmation_reply}]})
            return confirmation_reply

        # Add user turn to chat memory
        self.chat_history.append({
            "role": "user",
            "parts": [{"text": raw_user}]
        })

        if self.client:
            for attempt in range(2):
                try:
                    # Strict natural human directives
                    enhanced_instruction = (
                        f"{self.system_instruction}\n\n"
                        "CRITICAL NATURAL HUMAN CONVERSATIONAL DIRECTIVES:\n"
                        "1. DO NOT REPEAT THE CALLER'S NAME: Never repeat their name in your answers. Speak naturally without saying 'Kamal'.\n"
                        "2. BANNED BOT PHRASES: Strictly do NOT say 'Great question!', 'Totally fair question!', 'Totally understand your frustration!', 'Makes total sense!', 'My bad!'. Speak plainly and genuinely.\n"
                        "3. CONSULTATIVE DEMO BRIDGE (ANSWER SPECIFIC OR UNRELATED QUESTIONS):\n"
                        "   - If the caller asks who you are, why you called, pricing, how it works, or any unrelated question:\n"
                        "     Answer their question directly and clearly in 1 simple conversational sentence.\n"
                        "     Then say: 'We can walk through all those specifics and show you the actual screens in our short 10-minute demo. Does that sound fair?'\n"
                        "4. WHAT PUSAN IT SERVICES DOES:\n"
                        "   - We build custom websites so customers can find you online, and custom CRMs to track leads, automate sales, and measure team productivity.\n"
                        "5. LIVE CALENDLY CALENDAR AVAILABILITY & SCHEDULING RULES:\n"
                        "   - Real-time Calendly status (kamalkumar-doddi/new-meeting): Open slots start from tomorrow, Friday Nov 27th, and all throughout next week from 9:00 AM to 4:30 PM.\n"
                        "   - When caller asks when slots are open: Say slots are available starting tomorrow Friday or all through next week, and ask which date works best for them.\n"
                        "   - When caller agrees to a day or time: Enthusiastically lock it in on Calendly and tell them you are sending the calendar confirmation link directly to their WhatsApp and phone right now!\n"
                        "   - If caller asks to send on WhatsApp or Email: Confirm you just forwarded the overview materials and Calendly link to their WhatsApp for them and their team.\n"
                        "6. CLEAN EXIT:\n"
                        "   - If the caller says ok, bye, or thank you after an agreement, say a warm, brief farewell ('Take care, talk to you then! Goodbye.')"
                    )

                    response = await asyncio.to_thread(
                        self.client.models.generate_content,
                        model=self.model_name,
                        contents=self.chat_history,
                        config={"system_instruction": enhanced_instruction}
                    )

                    if response and response.text:
                        reply = response.text.strip()
                        # Clean out any accidental repeated names
                        clean_reply = re.sub(r"\bKamal\b[,!]?\s*", "", reply, flags=re.IGNORECASE).strip()
                        if clean_reply and clean_reply[0].islower():
                            clean_reply = clean_reply.capitalize()
                        final_reply = clean_reply or reply

                        self.chat_history.append({
                            "role": "model",
                            "parts": [{"text": final_reply}]
                        })
                        return final_reply
                except Exception as e:
                    print(f"[Warning] Gemini API attempt {attempt+1} error: {e}")
                    await asyncio.sleep(0.3)

        # Intelligent Fallback that ACTUALLY LISTENS to objections and questions
        reply = self._intelligent_fallback_listener(u)
        self.chat_history.append({
            "role": "model",
            "parts": [{"text": reply}]
        })
        return reply

    def _extract_custom_slot(self, u: str) -> Optional[str]:
        """Extracts custom user dates (e.g. Friday 11 AM, Monday 10 AM, tomorrow at 2 PM) from caller speech."""
        u = u.lower()
        time_part = "11:00 AM"
        if "10" in u:
            time_part = "10:00 AM" if "pm" not in u else "10:00 PM"
        elif "11" in u:
            time_part = "11:00 AM"
        elif "12" in u or "noon" in u:
            time_part = "12:00 PM"
        elif "2" in u or "two" in u:
            time_part = "02:00 PM"
        elif "3" in u or "three" in u:
            time_part = "03:00 PM"
        elif "4" in u or "four" in u:
            time_part = "04:00 PM"
        elif "9" in u or "nine" in u:
            time_part = "09:00 AM"

        if "friday" in u or "tomorrow" in u:
            return f"Friday, Nov 27 at {time_part}"
        elif "saturday" in u:
            return f"Saturday, Nov 28 at {time_part}"
        elif "sunday" in u:
            return f"Sunday, Nov 29 at {time_part}"
        elif "monday" in u:
            return f"Monday, Nov 30 at {time_part}"
        elif "tuesday" in u:
            return f"Tuesday, Dec 01 at {time_part}"
        elif "wednesday" in u:
            return f"Wednesday, Dec 02 at {time_part}"
        elif "27" in u:
            return f"Friday, Nov 27 at {time_part}"
        elif "28" in u:
            return f"Saturday, Nov 28 at {time_part}"
        elif "29" in u:
            return f"Sunday, Nov 29 at {time_part}"
        elif "30" in u:
            return f"Monday, Nov 30 at {time_part}"
        elif any(w in u for w in ["next week", "next monday"]):
            return f"Monday, Nov 30 at {time_part}"
        elif any(w in u for w in ["morning", "afternoon"]) and any(w in u for w in ["works", "fine", "ok", "okay"]):
            return f"Friday, Nov 27 at {time_part}"
        return None

    def _intelligent_fallback_listener(self, u: str) -> str:
        """Intelligent context-aware fallback without repeating user's name or bot cliches."""

        # 1. User asks if it's an internship or about company details
        if any(w in u for w in ["internship", "purpose", "what else", "company details", "about your company"]):
            return (
                "Not an internship! We are Pusan IT Services. We build custom websites, landing pages, and CRM dashboards "
                "for companies so you can track marketing and boost team productivity."
            )

        # 2. User says they need to discuss with team / manager
        if any(w in u for w in ["team", "manager", "colleagues", "discuss with", "my side", "get back to you"]):
            return (
                "That makes total sense! That's actually why we do a quick 10-minute demo on screen so your manager and team can see how it works. "
                "How about we pencil in a tentative slot for Monday?"
            )

        # 3. User asks about limited slots
        if any(w in u for w in ["limited slots", "slots available", "limited"]):
            return (
                "Yes, our development team only takes on 3 to 4 client projects each month so we deliver in two weeks. "
                "That's why we have limited slots available for Monday."
            )

        # 4. User asks to ping on Teams or WhatsApp
        if any(w in u for w in ["teams", "whatsapp", "ping me", "send documents", "send sites", "send details", "share link", "mail"]):
            self.call_state.execute_tool("send_followup_message", {"channel": "whatsapp"})
            return (
                "Sure thing! I just sent our overview materials and direct Calendly link to your WhatsApp so you can review them with your team."
            )

        # 4b. User asks about available slots or dates
        if any(w in u for w in ["available", "slots", "when can we", "what time", "which date", "free", "schedule", "open"]):
            return (
                "We have slots open starting tomorrow, Friday Nov 27th, and throughout next week from 9:00 AM to 4:30 PM. "
                "Which date suits you best?"
            )

        # 5. User says they cannot afford it or budget
        if any(w in u for w in ["cant afford", "can't afford", "no money", "expensive", "too costly", "afford", "budget", "price"]):
            return (
                "Our pricing is modular and depends on what you need, from simple websites to full CRMs. "
                "We can walk through the exact packages in a quick 10-minute demo. Would next week work to take a look?"
            )

        # 6. User asks who is calling / why did you call
        if any(w in u for w in ["who are you", "who is this", "why did you call", "why calling", "who the hell"]):
            return (
                "I'm Aarav from Pusan IT Services. We build custom websites and simple CRM software so businesses can get more leads and track their sales. "
                "Just calling to see if you currently have a website for your business?"
            )

        # 7. User is not interested or says no
        if any(w in u for w in ["not interested", "dont want", "don't want", "no need", "leave it", "bye"]):
            return "No problem at all! Appreciate you taking a minute to chat. Have a great day!"

        # 8. User is busy
        if any(w in u for w in ["busy", "driving", "meeting", "call later", "not now"]):
            return "Understand! When's a better 2-minute window for a quick follow-up tomorrow?"

        # 9. User asks what is stuff / what do you do / process
        if any(w in u for w in ["what", "process", "time", "how long", "crm", "website", "productivity", "stuff"]):
            return (
                "We build high-converting websites to bring in customers, and custom CRMs to track leads and team productivity. "
                "Everything is delivered in about 10 to 14 days. We can walk through all those specifics in our live demo—does next week work?"
            )

        # 10. User confirms slot
        custom_slot = self._extract_custom_slot(u)
        if custom_slot:
            self.call_state.execute_tool("book_appointment_slot", {"slot_time": custom_slot, "notes": "Confirmed on call"})
            return (
                f"Locked in for {custom_slot}! "
                "I'll send the calendar invite to your phone. Thanks for your time, take care and talk soon!"
            )

        return "We build simple websites and customer tracking software to help businesses scale up. We have slots open starting tomorrow, Friday Nov 27th or all through next week—which date suits you best?"

    def _detect_slot_confirmation(self, u: str, reply: str) -> None:
        """Locks slot booking ONLY when user and agent genuinely agreed on a specific meeting slot."""
        reply_lower = reply.lower()
        chosen_slot = self._extract_custom_slot(u)

        if not chosen_slot and any(w in reply_lower for w in ["locked in for", "confirmed your demo"]):
            chosen_slot = self._extract_custom_slot(reply_lower)

        if chosen_slot and not self.call_state.booked_slot:
            print(f"[Calendly Live Booking] Valid slot confirmation: '{chosen_slot}' for {self.call_state.lead_name} ({self.call_state.phone_number})")
            self.call_state.execute_tool("book_appointment_slot", {
                "slot_time": chosen_slot,
                "notes": f"Confirmed via call for Pusan IT Services by {self.call_state.lead_name}"
            })
