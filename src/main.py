"""AI Voice Lead Generation Platform - Main Entrypoint & Server.
Provides:
1. REST API for Campaign & Lead management
2. WebSocket bridge for Telephony Media Streams (Twilio / Exotel)
3. Interactive CLI simulator for agent demonstration and testing
"""

from __future__ import annotations
import os
import sys
os.environ["DISABLE_SQLALCHEMY_CEXT"] = "1"
import asyncio
import json
from pathlib import Path
from typing import Dict, Any, List

# Ensure project root is in sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from src.config.schema import CampaignConfig, LeadRecord
from src.engine.orchestrator import CallOrchestrator
from src.engine.lead_loader import LeadLoader
from src.database.db import init_db
from src.telephony.stream_handler import TelephonyStreamSession
from src.telephony.audio_transcoder import AudioTranscoder
from src.live.gemini_live_client import GeminiLiveSession
from src.engine.hydrator import HydrationEngine
from src.engine.call_state import CallState

from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield

app = FastAPI(
    title="AI Voice Lead Generation Platform",
    description="Multi-Tenant, Config-Driven Outbound Voice Agent powered by Gemini 3.8 Live",
    version="1.0.0",
    lifespan=lifespan,
)


from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Response, Request

# Active call session memory for live telephone calls
live_telephony_sessions: Dict[str, GeminiLiveSession] = {}


def get_active_campaign():
    campaign_file = os.getenv("ACTIVE_CAMPAIGN_FILE", "config/pusan_it_services_campaign.json")
    if not os.path.exists(campaign_file):
        campaign_file = "config/sample_solar_campaign.json"
    campaign = CallOrchestrator.load_campaign_from_file(campaign_file)
    return campaign, campaign_file


def get_configured_voice() -> str:
    campaign, _ = get_active_campaign()
    default_voice = getattr(campaign.organization.agent_persona, "voice_name", "Google.en-IN-Wavenet-B")
    return os.getenv("AGENT_VOICE", default_voice or "Google.en-IN-Wavenet-B")


def get_respond_url(request: Request) -> str:
    public_base = os.getenv("PUBLIC_TUNNEL_URL", "").strip().rstrip("/")
    if public_base:
        return f"{public_base}/twiml-respond"
    forwarded_host = request.headers.get("x-forwarded-host")
    host = forwarded_host or request.headers.get("host") or "localhost:8000"
    forwarded_proto = request.headers.get("x-forwarded-proto")
    scheme = forwarded_proto or ("https" if ("trycloudflare" in host or "ngrok" in host) else "http")
    return f"{scheme}://{host}/twiml-respond"


def build_gather_twiml(text: str, voice: str, respond_url: str) -> str:
    """Builds Twilio Gather XML with carrier-grade noise suppression, 1s fast turnaround, and domain hints."""
    hints = "Pusan, website, CRM, landing page, mobile app, software, development, sales, productivity, demo, meeting, Sunday, Monday, 28th, 11 AM, yes, sure, book, slot, bye, ok, thanks"
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Gather input="speech dtmf" action="{respond_url}" method="POST" timeout="4" speechTimeout="1" speechModel="phone_call" hints="{hints}" language="en-IN" bargeIn="true" actionOnEmptyResult="true">
        <Say voice="{voice}" language="en-IN">{text}</Say>
    </Gather>
    <Redirect method="POST">{respond_url}</Redirect>
</Response>"""


@app.api_route("/twiml", methods=["GET", "POST"])
async def get_twiml_initial(request: Request):
    """Initial greeting when customer answers the phone. Listens for their reply using carrier speech recognition."""
    respond_url = get_respond_url(request)
    voice = get_configured_voice()
    
    target_phone = os.getenv("TARGET_PHONE", "+916304883114")
    if request.method == "POST":
        try:
            form = await request.form()
            target_phone = form.get("To") or form.get("Called") or target_phone
        except Exception:
            pass

    print(f"\n[Twilio Inbound /twiml] Webhook called. Respond URL: {respond_url}, Voice: {voice}, Target: {target_phone}")

    # Initialize Gemini Live Session for this active campaign and phone call
    campaign, campaign_path = get_active_campaign()
    print(f"[Twilio Inbound /twiml] Loaded Campaign: '{campaign.organization.name}' ({campaign_path})")

    lead = LeadRecord(
        lead_id="lead_vip_001",
        campaign_id=campaign.campaign_id,
        name="Kamal",
        phone_number=target_phone,
        city="Hyderabad",
    )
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
    session_id = f"call_{target_phone}"
    live_telephony_sessions[session_id] = session

    greeting = meta["initial_greeting"]
    print(f"[Twilio Inbound /twiml] Greeting: {greeting}")

    xml_content = build_gather_twiml(greeting, voice, respond_url)
    return Response(content=xml_content, media_type="application/xml")


@app.api_route("/twiml-respond", methods=["GET", "POST"])
async def handle_twiml_turn(request: Request):
    """Processes customer's spoken words via Gemini AI and speaks back over the live telephone line."""
    respond_url = get_respond_url(request)
    voice = get_configured_voice()

    form = await request.form()
    user_speech = form.get("SpeechResult", "").strip()
    digits = form.get("Digits", "").strip()
    target_phone = form.get("To") or form.get("Called") or os.getenv("TARGET_PHONE", "+916304883114")
    print(f"\n[Twilio Turn] Target={target_phone}, Received SpeechResult='{user_speech}', Digits='{digits}'")

    session_id = f"call_{target_phone}"
    session = live_telephony_sessions.get(session_id)

    if not session:
        # Rehydrate if session expired
        campaign, _ = get_active_campaign()
        lead = LeadRecord(
            lead_id="lead_vip_001",
            campaign_id=campaign.campaign_id,
            name="Kamal",
            phone_number=target_phone,
            city="Hyderabad",
        )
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
        live_telephony_sessions[session_id] = session

    if not user_speech:
        silence_count = getattr(session.call_state, "silence_count", 0) + 1
        session.call_state.silence_count = silence_count
        print(f"[Twilio Turn] Silence/Unclear audio detected (count={silence_count})")

        if silence_count == 1:
            prompt = "Hi, are you there? Just checking if you can hear me okay."
        elif silence_count == 2:
            prompt = "Just wanted to see if you have any questions on how Pusan can help with websites or CRMs."
        else:
            prompt = "Thank you so much for your time. Have a wonderful day ahead! Goodbye."

        if silence_count <= 2:
            xml_content = build_gather_twiml(prompt, voice, respond_url)
        else:
            xml_content = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Say voice="{voice}" language="en-IN">{prompt}</Say>
    <Hangup/>
</Response>"""
        return Response(content=xml_content, media_type="application/xml")

    # Reset silence count when user speaks
    session.call_state.silence_count = 0

    # Run conversational turn with Gemini AI brain
    result = await session.run_conversational_turn(user_speech)
    agent_reply = result["agent_reply"]
    print(f"[Twilio Turn] Agent Reply: '{agent_reply}'")

    # Check if call should conclude
    user_speech_lower = user_speech.lower()
    is_user_exit = any(w in user_speech_lower for w in ["bye", "goodbye", "thank you", "thanks", "ok bye", "okay bye", "not interested", "dont call", "stop calling", "leave it", "done"])
    is_booked_and_ack = session.call_state.booked_slot is not None and any(w in user_speech_lower for w in ["ok", "okay", "fine", "cool", "alright", "sure", "done", "yes", "yeah", "bye", "see you", "take care"])
    is_agent_farewell = any(w in agent_reply.lower() for w in ["talk to you then", "talk to you soon", "take care", "goodbye", "have a wonderful day", "have a great day"])

    if is_user_exit or is_booked_and_ack or is_agent_farewell:
        print(f"[Twilio Turn] Call concluding gracefully. UserExit={is_user_exit}, BookedAck={is_booked_and_ack}, AgentFarewell={is_agent_farewell}")
        xml_content = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Say voice="{voice}" language="en-IN">{agent_reply}</Say>
    <Hangup/>
</Response>"""
    else:
        xml_content = build_gather_twiml(agent_reply, voice, respond_url)

    return Response(content=xml_content, media_type="application/xml")


@app.websocket("/media-stream")
async def handle_twilio_media_stream(websocket: WebSocket):
    """Twilio bidirectional WebSocket media stream handler."""
    await websocket.accept()

    campaign = CallOrchestrator.load_campaign_from_file("config/sample_solar_campaign.json")
    lead = LeadRecord(
        lead_id="lead_vip_001",
        campaign_id=campaign.campaign_id,
        name="Kamal",
        phone_number="+919951491096",
        city="Hyderabad",
    )

    system_instruction, tools, meta = HydrationEngine.build_call_session(campaign, lead)
    call_state = CallState(
        lead_id=lead.lead_id,
        campaign_id=campaign.campaign_id,
        org_id=campaign.organization.id,
        lead_name=lead.name,
        phone_number=lead.phone_number,
    )
    live_session = GeminiLiveSession(
        system_instruction=system_instruction,
        tools=tools,
        call_state=call_state,
    )

    stream_session: TelephonyStreamSession | None = None

    try:
        while True:
            raw_msg = await websocket.receive_text()
            data = json.loads(raw_msg)
            event_type = data.get("event")

            if event_type == "start":
                stream_sid = data["start"]["streamSid"]
                call_sid = data["start"]["callSid"]
                stream_session = TelephonyStreamSession(stream_sid, call_sid)

            elif event_type == "media":
                # Inbound audio payload from caller
                payload = data["media"]["payload"]
                if stream_session:
                    pcm_16k = stream_session.process_inbound_telephony_media(payload)
                    # Forward to Gemini live session

            elif event_type == "stop":
                break

    except WebSocketDisconnect:
        pass


@app.get("/phone", response_class=HTMLResponse)
def phone_web_ui():
    """Interactive browser-based Human-AI Voice Phone Call UI with live speech and Calendly integration."""
    return """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>AI Voice Agent - Live Phone Simulator</title>
    <style>
        body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #0f172a; color: #f8fafc; display: flex; justify-content: center; align-items: center; min-height: 100vh; margin: 0; }
        .phone-card { background: #1e293b; border-radius: 28px; width: 420px; box-shadow: 0 25px 50px -12px rgba(0, 0, 0, 0.5); padding: 32px 24px; border: 1px solid #334155; }
        .caller-header { text-align: center; margin-bottom: 24px; }
        .avatar { width: 80px; height: 80px; border-radius: 50%; background: linear-gradient(135deg, #3b82f6, #8b5cf6); margin: 0 auto 16px; display: flex; align-items: center; justify-content: center; font-size: 32px; box-shadow: 0 0 25px rgba(59, 130, 246, 0.5); }
        .caller-name { font-size: 22px; font-weight: 700; margin: 0; }
        .caller-role { color: #94a3b8; font-size: 14px; margin-top: 4px; }
        .call-status { display: inline-block; padding: 4px 12px; border-radius: 999px; font-size: 12px; font-weight: 600; margin-top: 12px; background: #059669; color: #ecfdf5; }
        .transcript-box { background: #0f172a; border-radius: 16px; height: 260px; overflow-y: auto; padding: 16px; font-size: 14px; margin-bottom: 20px; border: 1px solid #1e293b; display: flex; flex-direction: column; gap: 10px; }
        .msg { padding: 10px 14px; border-radius: 14px; max-width: 82%; line-height: 1.4; }
        .msg-agent { background: #334155; align-self: flex-start; border-bottom-left-radius: 2px; }
        .msg-user { background: #2563eb; align-self: flex-end; border-bottom-right-radius: 2px; }
        .controls { display: flex; gap: 12px; }
        .input-bar { flex: 1; padding: 12px 16px; border-radius: 999px; border: 1px solid #475569; background: #0f172a; color: white; outline: none; font-size: 14px; }
        .btn-send { background: #3b82f6; border: none; border-radius: 999px; padding: 0 20px; color: white; font-weight: 600; cursor: pointer; transition: 0.2s; }
        .btn-send:hover { background: #2563eb; }
        .btn-mic { background: #ef4444; border: none; width: 44px; height: 44px; border-radius: 50%; color: white; cursor: pointer; display: flex; align-items: center; justify-content: center; font-size: 18px; }
        .info-pill { background: #1e1b4b; border: 1px solid #4338ca; border-radius: 10px; padding: 10px 14px; margin-top: 16px; font-size: 12px; color: #c7d2fe; line-height: 1.5; }
    </style>
</head>
<body>
    <div class="phone-card">
        <div class="caller-header">
            <div class="avatar">👨‍💼</div>
            <h2 class="caller-name">Aarav</h2>
            <div class="caller-role">Solar Energy Advisor • Apex Solar Solutions</div>
            <div class="call-status" id="statusPill">Call Connected • Listening</div>
        </div>

        <div class="transcript-box" id="chatBox">
            <div class="msg msg-agent">Hi Kamal, this is Aarav from Apex Solar Solutions. Do you have 30 seconds?</div>
        </div>

        <div class="controls">
            <input type="text" id="userInput" class="input-bar" placeholder="Speak or type your reply..." onkeydown="if(event.key==='Enter') sendReply()">
            <button class="btn-mic" id="micBtn" onclick="toggleSpeech()" title="Click to speak into microphone">🎙️</button>
            <button class="btn-send" onclick="sendReply()">Reply</button>
        </div>

        <div style="margin-top: 16px; padding: 12px; background: #0f172a; border-radius: 12px; border: 1px solid #334155;">
            <div style="font-size: 11px; font-weight: 700; color: #94a3b8; text-transform: uppercase; margin-bottom: 8px;">Voice Customization (Change Agent Voice)</div>
            <div style="display: flex; gap: 8px; margin-bottom: 8px;">
                <select id="voiceSelect" style="flex: 1; padding: 6px 10px; border-radius: 8px; background: #1e293b; color: white; border: 1px solid #475569; font-size: 12px; outline: none;"></select>
            </div>
            <div style="display: flex; gap: 12px; font-size: 11px; color: #94a3b8;">
                <label style="flex: 1;">Speed: <input type="range" id="rateSlider" min="0.8" max="1.3" step="0.05" value="1.0" style="width: 100%;"></label>
                <label style="flex: 1;">Pitch: <input type="range" id="pitchSlider" min="0.7" max="1.3" step="0.05" value="1.0" style="width: 100%;"></label>
            </div>
        </div>

        <div class="info-pill" id="infoPill">
            📅 Linked to your Calendly: <a href="https://calendly.com/kamalkumar-doddi/new-meeting" target="_blank" style="color: #60a5fa;">kamalkumar-doddi/new-meeting</a>
        </div>
    </div>

    <script>
        const chatBox = document.getElementById('chatBox');
        const userInput = document.getElementById('userInput');
        const micBtn = document.getElementById('micBtn');
        const voiceSelect = document.getElementById('voiceSelect');
        const rateSlider = document.getElementById('rateSlider');
        const pitchSlider = document.getElementById('pitchSlider');

        let availableVoices = [];

        function loadVoices() {
            if ('speechSynthesis' in window) {
                availableVoices = window.speechSynthesis.getVoices();
                voiceSelect.innerHTML = '';
                availableVoices.forEach((v, i) => {
                    const opt = document.createElement('option');
                    opt.value = i;
                    opt.innerText = `${v.name} (${v.lang})`;
                    // Default to Indian English or natural voice if available
                    if (v.lang.includes('IN') || v.name.includes('India') || v.name.includes('Natural')) {
                        opt.selected = true;
                    }
                    voiceSelect.appendChild(opt);
                });
            }
        }

        if ('speechSynthesis' in window) {
            window.speechSynthesis.onvoiceschanged = loadVoices;
            loadVoices();
        }

        // Speech synthesis (Aarav speaking aloud)
        function speakAgent(text) {
            if ('speechSynthesis' in window) {
                window.speechSynthesis.cancel();
                const utter = new SpeechSynthesisUtterance(text);
                if (availableVoices.length > 0 && voiceSelect.value) {
                    utter.voice = availableVoices[voiceSelect.value];
                }
                utter.rate = parseFloat(rateSlider.value);
                utter.pitch = parseFloat(pitchSlider.value);
                window.speechSynthesis.speak(utter);
            }
        }

        // Speak opening greeting on page load
        window.onload = () => {
            speakAgent("Hi Kamal, this is Aarav from Apex Solar Solutions. Do you have 30 seconds?");
        };

        // Speech recognition (You talking to Aarav)
        let recognition = null;
        let isRecording = false;
        if ('webkitSpeechRecognition' in window || 'SpeechRecognition' in window) {
            const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
            recognition = new SpeechRec();
            recognition.continuous = false;
            recognition.interimResults = false;
            recognition.lang = 'en-IN';

            recognition.onresult = (e) => {
                const transcript = e.results[0][0].transcript;
                userInput.value = transcript;
                sendReply();
            };

            recognition.onend = () => {
                isRecording = false;
                micBtn.style.background = '#ef4444';
            };
        }

        function toggleSpeech() {
            if (!recognition) {
                alert("Speech recognition not supported in this browser. Please type below or use Chrome/Edge!");
                return;
            }
            if (!isRecording) {
                recognition.start();
                isRecording = true;
                micBtn.style.background = '#10b981';
            } else {
                recognition.stop();
                isRecording = false;
                micBtn.style.background = '#ef4444';
            }
        }

        async function sendReply() {
            const text = userInput.value.trim();
            if (!text) return;

            // Append User Msg
            const uDiv = document.createElement('div');
            uDiv.className = 'msg msg-user';
            uDiv.innerText = text;
            chatBox.appendChild(uDiv);
            userInput.value = '';
            chatBox.scrollTop = chatBox.scrollHeight;

            // Call API
            try {
                const res = await fetch('/api/calls/simulate', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({
                        campaign_path: 'config/sample_solar_campaign.json',
                        lead_id: 'lead_vip_001',
                        phone_number: '+919951491096',
                        name: 'Kamal',
                        city: 'Hyderabad',
                        user_utterances: [text]
                    })
                });
                const data = await res.json();
                const lastTurn = data.transcript[data.transcript.length - 1];
                const replyText = lastTurn ? lastTurn.text : "Got it, Kamal!";

                const aDiv = document.createElement('div');
                aDiv.className = 'msg msg-agent';
                aDiv.innerText = replyText;
                chatBox.appendChild(aDiv);
                chatBox.scrollTop = chatBox.scrollHeight;

                speakAgent(replyText);

                if (data.booked_slot) {
                    document.getElementById('infoPill').innerHTML = `✅ <b>Meeting Booked on Calendly!</b><br>Slot: ${data.booked_slot.slot_time}<br><a href="${data.booked_slot.meeting_link}" target="_blank" style="color:#38bdf8;">View Confirmation Link</a>`;
                }
            } catch (err) {
                console.error(err);
            }
        }
    </script>
</body>
</html>"""


class DispatchRequest(BaseModel):
    campaign_path: str
    lead_id: str
    phone_number: str
    name: str
    city: str = ""
    company_name: str = ""
    user_utterances: List[str] = []


@app.post("/api/calls/simulate")
async def simulate_call(req: DispatchRequest):
    """Simulates an outbound AI lead call with dynamic variable hydration and tool execution."""
    campaign_file = Path(req.campaign_path)
    if not campaign_file.exists():
        raise HTTPException(status_code=404, detail=f"Campaign file not found: {req.campaign_path}")

    campaign = CallOrchestrator.load_campaign_from_file(campaign_file)
    lead = LeadRecord(
        lead_id=req.lead_id,
        campaign_id=campaign.campaign_id,
        name=req.name,
        phone_number=req.phone_number,
        city=req.city,
        company_name=req.company_name,
        lead_metadata={"city": req.city, "company_name": req.company_name},
    )

    result = await CallOrchestrator.execute_outbound_call(
        campaign=campaign,
        lead=lead,
        simulated_user_dialog=req.user_utterances if req.user_utterances else None,
    )
    return result


async def run_cli_simulation():
    """Runs a live CLI demonstration showing multi-tenant switching between Solar Solutions and SaaS."""
    await init_db()
    print("=" * 80)
    print("   AI VOICE LEAD GENERATION ENGINE - MULTI-TENANT SIMULATION")
    print("=" * 80)

    # 1. Test Client 1: Apex Solar Solutions
    solar_cfg = Path("config/sample_solar_campaign.json")
    solar_campaign = CallOrchestrator.load_campaign_from_file(solar_cfg)

    solar_lead = LeadRecord(
        lead_id="lead_101",
        campaign_id=solar_campaign.campaign_id,
        name="Vikram Sharma",
        phone_number="+919876543210",
        city="Hyderabad",
        company_name="Self",
        notes="Owns 3-story independent house",
        lead_metadata={"city": "Hyderabad"},
    )

    print(f"\n[CLIENT 1] Dialing: {solar_lead.name} ({solar_lead.phone_number})")
    print(f"Company: {solar_campaign.organization.name} | Agent: {solar_campaign.organization.agent_persona.name}")
    print("-" * 80)

    solar_dialog = [
        "Yeah hello, Vikram here. Who is this?",
        "Okay, I do have 30 seconds. What do you have?",
        "I have an independent 3-story house in Jubilee Hills, and our AC bill is around 5500 rupees every month.",
        "That sounds interesting. Tomorrow afternoon around 3 PM works best for me.",
    ]

    solar_res = await CallOrchestrator.execute_outbound_call(
        campaign=solar_campaign, lead=solar_lead, simulated_user_dialog=solar_dialog
    )

    print(f"\n>> GREETING: {solar_res['opening_greeting']}")
    for turn in solar_res["transcript"]:
        print(f"  [{turn['speaker'].upper()}]: {turn['text']}")

    print(f"\n>> EXTRACTED DATA: {solar_res['extracted_data']}")
    print(f">> BOOKED APPOINTMENT: {solar_res['booked_slot']}")
    print(f">> QUALIFICATION STATUS: {solar_res['qualification_result']}")
    print(f">> WEBHOOK DISPATCH: {solar_res['webhook_status']}")

    # 2. Test Client 2: CloudScale AI (SaaS Demo Booking) - Proving zero-code multi-tenant switching
    print("\n" + "=" * 80)
    print("   SWITCHING TENANT -> B2B SAAS CLIENT (ZERO AGENT CODE CHANGES)")
    print("=" * 80)

    saas_cfg = Path("config/sample_saas_campaign.json")
    saas_campaign = CallOrchestrator.load_campaign_from_file(saas_cfg)

    saas_lead = LeadRecord(
        lead_id="lead_201",
        campaign_id=saas_campaign.campaign_id,
        name="Priya Nair",
        phone_number="+919876543213",
        city="Mumbai",
        company_name="FinTech Solutions",
        notes="VP of Operations",
        lead_metadata={"city": "Mumbai", "company_name": "FinTech Solutions"},
    )

    print(f"\n[CLIENT 2] Dialing: {saas_lead.name} at {saas_lead.company_name}")
    print(f"Company: {saas_campaign.organization.name} | Agent: {saas_campaign.organization.agent_persona.name}")
    print("-" * 80)

    saas_dialog = [
        "Hello, Priya speaking.",
        "Sure, I have half a minute. Go ahead.",
        "We are currently on Zendesk and we handle about 3500 tickets every month.",
        "Yes, tomorrow at 3 PM sounds fine for a walkthrough.",
    ]

    saas_res = await CallOrchestrator.execute_outbound_call(
        campaign=saas_campaign, lead=saas_lead, simulated_user_dialog=saas_dialog
    )

    print(f"\n>> GREETING: {saas_res['opening_greeting']}")
    for turn in saas_res["transcript"]:
        print(f"  [{turn['speaker'].upper()}]: {turn['text']}")

    print(f"\n>> EXTRACTED DATA: {saas_res['extracted_data']}")
    print(f">> BOOKED APPOINTMENT: {saas_res['booked_slot']}")
    print(f">> QUALIFICATION STATUS: {saas_res['qualification_result']}")
    print(f">> WEBHOOK DISPATCH: {saas_res['webhook_status']}")
    print("=" * 80)
    print("   SIMULATION COMPLETE: BOTH TENANTS EXECUTED VIA CONFIG STATE MACHINE")
    print("=" * 80)


if __name__ == "__main__":
    asyncio.run(run_cli_simulation())
