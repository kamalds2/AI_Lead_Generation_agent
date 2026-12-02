# Multi-Tenant AI Voice Lead Generation Platform

A production-grade, config-driven Outbound AI Voice Agent engine powered by **Gemini 3.8 Live (Bidirectional Native Speech-to-Speech)**, **Telephony Media Stream Integration (Twilio / Exotel)**, and **Event-Driven CRM Automation**.

---

## 🌟 Key Architecture Highlights

1. **Config-Driven State Machine (Zero-Code Multi-Tenant Onboarding)**
   - To onboard a new business client, you **never rewrite the AI agent code**.
   - Simply drop a declarative `campaign_config.json` defining the agent persona, conversation flow, extraction targets, and qualification rules.
2. **Sub-800ms Bidirectional Audio (Native Speech-to-Speech)**
   - Eliminates traditional cascaded latency ($\text{STT} \rightarrow \text{LLM} \rightarrow \text{TTS}$).
   - Employs **Gemini 3.8 Live** for native hearing, reasoning, multilingual speech synthesis, and real-time **barge-in interruption**.
3. **Silent Background Extraction & Real-Time Slot Booking**
   - **Non-blocking background tools** (`record_lead_field`) silently extract lead variables (budget, property type, ticket volume) as they talk without breaking conversational rhythm.
   - **Interactive calendar tools** (`check_available_slots`, `book_appointment_slot`) lock in meetings on the fly.
4. **Deterministic Qualification & Cryptographic CRM Sync**
   - Evaluates custom campaign conditions (e.g. `avg_monthly_bill >= 3000 AND property_type != 'apartment'`).
   - Dispatches HMAC-SHA256 signed payloads to client webhooks and syncs with CSV/Excel/Database logs.
5. **Telecom & Regulatory Guardrails**
   - Enforces legal outbound telemarketing windows (09:30–18:30 local time) and DND scrubbing.

---

## 📂 Project Structure

```
AI Lead Generation Agent/
├── config/
│   ├── sample_solar_campaign.json      # Client 1: Solar Lead Consultation Config
│   └── sample_saas_campaign.json       # Client 2: B2B SaaS Demo Booking Config
├── data/
│   ├── sample_leads.csv                # Raw leads contact dataset
│   ├── lead_call_reports.csv           # Real-time CSV export log of completed calls
│   └── ai_lead_platform.db             # SQLite/PostgreSQL multi-tenant database
├── src/
│   ├── config/
│   │   └── schema.py                   # Pydantic schemas for Campaigns, Personas, Leads
│   ├── database/
│   │   ├── models.py                   # SQLAlchemy ORM multi-tenant models (Spec 1)
│   │   └── db.py                       # SQLite / Async database repository & schema init
│   ├── engine/
│   │   ├── hydrator.py                 # Dynamic Prompt & Variable Interpolation (Spec 2)
│   │   ├── tool_builder.py             # Runtime Gemini tool declaration generator
│   │   ├── call_state.py               # In-call state tracker, diarized transcript, tools
│   │   ├── lead_loader.py              # CSV lead parser & 09:30-18:30 window validator
│   │   └── orchestrator.py             # Master Call Orchestrator lifecycle coordinator
│   ├── telephony/
│   │   ├── audio_transcoder.py         # 8kHz μ-law <-> 16kHz/24kHz PCM transcoder (Spec 3)
│   │   └── stream_handler.py           # Twilio/Exotel WebSocket media stream manager
│   ├── live/
│   │   └── gemini_live_client.py       # Gemini 3.8 Live API connector & session handler
│   ├── post_call/
│   │   ├── rule_evaluator.py           # AST-based deterministic qualification engine (Spec 5)
│   │   ├── crm_sync.py                 # HMAC-SHA256 signed webhook dispatcher
│   │   └── export_logger.py            # CSV / Excel reporting logger
│   └── main.py                         # FastAPI server & CLI simulator
├── requirements.txt                    # Project dependencies
└── README.md                           # Documentation & run instructions
```

---

## 🚀 Quickstart & How to Run

### 1. Run the Multi-Tenant Simulation (CLI)

Run the end-to-end demonstration showcasing how the engine executes two completely different clients (Solar Consultation vs. B2B SaaS) without modifying a single line of agent code:

```bash
.\.venv\Scripts\python.exe src\main.py
```

### 2. Start the REST API & WebSocket Telephony Bridge

Start the FastAPI application:

```bash
.\.venv\Scripts\python.exe -m uvicorn src.main:app --reload --port 8000
```

- **Health Check**: `GET http://localhost:8000/`
- **Simulate Call Endpoint**: `POST http://localhost:8000/api/calls/simulate`
- **Interactive Swagger Docs**: `http://localhost:8000/docs`

---

## 🧩 How to Onboard a New Client

To deploy this engine for a brand-new client (e.g., Real Estate, Insurance, Fitness):
1. Create a new JSON file under `config/your_client_campaign.json`
2. Specify:
   - `organization.agent_persona`: Agent name, role, tone, and speaking style
   - `conversation_flow`: Opening hook, core pitch, and objection handling
   - `data_extraction_schema`: The exact fields the agent needs to uncover
   - `post_call_actions.on_qualified`: The conditional logic and client CRM webhook URL
3. Add the leads to `data/sample_leads.csv` and trigger the orchestrator!
