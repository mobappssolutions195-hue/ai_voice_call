# Multi-Tenant AI Voice Call Centre & Customer Support Platform

[![Tests](https://img.shields.io/badge/tests-56%20passed-success)](https://github.com/)
[![Python](https://img.shields.io/badge/python-3.10-blue)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/framework-FastAPI%200.110+-009688)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/database-PostgreSQL%2016%20%2B%20pgvector-336791)](https://github.com/pgvector/pgvector)
[![Docker](https://img.shields.io/badge/docker-ready-2496ed)](https://www.docker.com/)

An enterprise-ready, multi-tenant AI Call Centre and Omnichannel Customer Support platform built with **FastAPI**, **PostgreSQL with pgvector**, **SQLAlchemy 2.0**, **Alembic**, **Pydantic v2**, **WebSockets**, and **Docker Compose**.

> **Note:** Demo uses a deterministic mock AI/telephony/WhatsApp adapter. Live integrations are Phase 2.

---

## 1. System Architecture

```mermaid
flowchart TD
    subgraph Clients ["Client Interaction Layer"]
        Softphone["Browser Voice Softphone (/demo/call)\nWeb Speech STT / TTS"]
        Widget["Embeddable Chat Widget\n<script src='/widget.js'>"]
        AgentUI["Agent & Supervisor Workspace\n(/agent-workspace, WebSockets)"]
        AdminUI["Platform Owner Console\n(/platform-owner)"]
        ReportsUI["Analytics & Printable View\n(/reports, /reports/printable)"]
        ExtTel["External Telephony (Twilio / SIP)"]
    end

    subgraph SecurityLayer ["Security & Tenant Context Engine"]
        JWTGuard["JWT Role Guard (platform_owner, org_admin, supervisor, agent)"]
        TenantContext["ContextVar Tenant Enforcement\n(Scoped Query Engine)"]
    end

    subgraph CoreServices ["Application Core & Domain Layer"]
        AIService["AI Agent Orchestration & RAG\n(Confidence Scoring & Guardrails)"]
        VoiceService["Voice Simulation & Turn Engine\n(< 2s Latency, Silence, Barge-in)"]
        TicketService["Ticketing & SLA Engine\n(ORG-YYYY-000123, Audit Trail)"]
        QueueService["Unified Queue & Agent Presence\n(WebSockets Feed)"]
        CampaignService["Outbound Campaigns & DNC\n(Opt-Out Safeguards)"]
        BillingService["Platform Admin & Invoicing\n(Quotas & System Health)"]
        ReportService["Operational Analytics\n(Date Filters & CSV Export)"]
    end

    subgraph Adapters ["Pluggable Adapter Interfaces"]
        LLMAdp["LLM Adapter\n(Deterministic Mock / Live LLM)"]
        TelAdp["Telephony Adapter\n(MockTelephony / Twilio SIP Trunk)"]
        WAdp["WhatsApp Adapter\n(MockWhatsApp / Meta Cloud API)"]
    end

    subgraph Storage ["PostgreSQL with pgvector"]
        DB[("PostgreSQL 16 Engine")]
        VectorStore[("pgvector Embeddings Table\n(1536-dim Cosine Similarity)")]
        TenantTables[("All Tables Enforce organisation_id\n(TenantMixin)")]
    end

    Clients --> SecurityLayer
    SecurityLayer --> CoreServices
    CoreServices --> Adapters
    CoreServices --> Storage
```

---

## 2. Key Architectural Guarantees

1. **Strict Multi-Tenant Isolation**:
   * Every business model inherits from `TenantMixin` and enforces an indexed foreign key to `organisations.id`.
   * Tenant identity is extracted and verified exclusively from cryptographically signed JWT tokens (or via `X-Organisation-ID` for the platform owner).
   * Cross-tenant query attempts are automatically rejected with `403 Forbidden` or `404 Not Found`.
2. **Four-Tier Role-Based Access Control (RBAC)**:
   * `platform_owner`: Global operator. Onboards tenants, manages concurrency/AI minutes limits, toggles status, inspects system health, and audits billing.
   * `org_admin`: Tenant administrator. Manages knowledge base documents, user staff accounts, and operational reporting.
   * `supervisor`: Team lead. Monitors live queues, active call transfers, ticket escalations, and campaign progress.
   * `agent`: Customer care staff. Operates the softphone, accepts live transferred calls, chats with customers, and updates tickets.
3. **Grounded AI Guardrails & Strict Retrieval**:
   * AI answers only from the approved knowledge base and escalates when confidence is low (demo uses a mock AI adapter).
   * The AI answers questions strictly from the organization's approved knowledge base chunks.
   * Prohibited intent detection: Explicitly refuses demands for unauthorized discounts, verbal price promises, or unapproved policy waivers.
   * Confidence thresholding: If semantic similarity is below $0.75$, the agent marks `LOW_CONFIDENCE`, avoids inventing facts, and automatically triggers live human escalation with ticket creation.
4. **Pluggable Adapter Interfaces**:
   * Demo uses a deterministic mock AI/telephony/WhatsApp adapter. Live integrations are Phase 2.
   * Clean abstract base classes (`LLMAdapter`, `TelephonyAdapter`, `WhatsAppAdapter`) with deterministic mock implementations ready for zero-cost, out-of-the-box demo execution without third-party API dependencies.

---

## 3. One-Command Quickstart (Docker Compose)

### Prerequisites
* Docker and Docker Compose v2+ installed.

### 1. Launch Platform
```bash
docker compose up --build
```
This automatically:
1. Starts PostgreSQL 16 with the `pgvector` extension enabled.
2. Applies Alembic migrations (`alembic upgrade head`).
3. Runs `seed.py` to populate multi-tenant demo data, approved knowledge bases, sample tickets, and billing records.
4. Starts FastAPI on `http://localhost:8000`.

### 2. Open the Interactive Client Demo Launchpad
Open your browser and navigate to:
* **Demo Portal:** [http://localhost:8000/demo](http://localhost:8000/demo) (or [http://localhost:8000](http://localhost:8000))
* **Swagger API Docs:** [http://localhost:8000/docs](http://localhost:8000/docs)

---

## 4. Pre-Seeded Demo Accounts

The database comes pre-populated with two distinct business tenants and all four RBAC roles:

| Role | Email | Password | Tenant / Scope |
|---|---|---|---|
| **Platform Owner** | `owner@callcentre.platform` | `OwnerPass123!` | Global Platform Operator |
| **Org Admin (Bank)** | `admin@meridianbank.com` | `AdminPass123!` | Meridian Trust Bank |
| **Supervisor (Bank)** | `supervisor@meridianbank.com` | `SuperPass123!` | Meridian Trust Bank |
| **Agent 1 (Bank)** | `agent.john@meridianbank.com` | `AgentPass123!` | Meridian Trust Bank (Customer Care) |
| **Agent 2 (Bank)** | `agent.lisa@meridianbank.com` | `AgentPass123!` | Meridian Trust Bank (Fraud & Security) |
| **Org Admin (Clinic)** | `admin@healthfirst.com` | `AdminPass123!` | HealthFirst Medical Clinic |
| **Supervisor (Clinic)**| `supervisor@healthfirst.com` | `SuperPass123!` | HealthFirst Medical Clinic |
| **Agent 1 (Clinic)** | `agent.sarah@healthfirst.com` | `AgentPass123!` | HealthFirst Medical Clinic (Appointments) |
| **Agent 2 (Clinic)** | `agent.david@healthfirst.com` | `AgentPass123!` | HealthFirst Medical Clinic (Triage) |

---

## 5. Scope of Work Roadmap (Demo vs. Phase 2 Production)

The matrix below maps every capability specified in the client Scope of Work to what is implemented in the **Current Demo** versus what is planned for **Phase 2 Production**:

| Module / Scope Item | Current Client Demo Implementation | Phase 2 Production Roadmap |
|---|---|---|
| **Multi-Tenant Isolation** | Strict `organisation_id` on all tables, ContextVar middleware, JWT scoping, cross-tenant leak proof. | Dynamic schema-per-tenant option, multi-region database sharding. |
| **Role-Based Access Control** | 4 Roles (`platform_owner`, `org_admin`, `supervisor`, `agent`) with strict dependency guards. | SSO integration (SAML 2.0 / Okta / Azure AD), granular custom permission builder. |
| **Knowledge Base (RAG)** | Categories, Draft $\rightarrow$ Reviewed $\rightarrow$ Published workflow, versioning, 1536-dim vector retrieval, `UnansweredQuestion` logs. | Automated web scraping crawlers, OCR for image/scanned PDFs, real-time sync with Confluence/Notion. |
| **Voice Call Engine** | In-browser softphone (Web Speech STT/TTS), latency $< 2s$, silence & unclear handling, barge-in, `MockTelephonyAdapter`. | Direct Twilio SIP Trunking, WebRTC audio streaming, Opus codec packet optimization, noise cancellation. |
| **AI Conversational Guardrails** | Confidence threshold ($< 0.75$), prohibited intent detection (discount/fee waiver refusal), strict retrieval verification. | Real-time sentiment analysis, PII redaction on voice streams, dynamic multi-language switching. |
| **Ticketing & SLA Engine** | Unique reference (`ORG-YYYY-000123`), priority SLAs (2h/8h/24h/48h), SLA breach flags, repeat customer linking, immutable audit trail. | Bidirectional connectors to Salesforce Service Cloud, Zendesk, and Jira Service Management. |
| **Agent Workspace** | Real-time queue over WebSockets, caller dossier, live transcript, ticket editor, warm department transfer. | Omni-channel softphone with physical SIP desk phone pairing, supervisor call whisper & barge-in. |
| **Embeddable Chat Widget** | Single `<script src="/widget.js" data-org="slug">`, dynamic tenant branding, shared KB, escalation badges. | Mobile SDKs (iOS Swift & Android Kotlin), custom CSS theme builder in admin console. |
| **Outbound Campaigns** | Voice & WhatsApp template campaigns, calling hours (09:00 - 18:00), daily limits, retry progression, **strict opt-out guarantee** (`tenant_opt_outs`). | Meta WhatsApp Cloud API production webhook sync, dynamic outbound predictive dialer. |
| **Operational Reporting** | Date filters, KPI cards, visual charts (calls donut, complaints bar, omnichannel breakdown), CSV exports, printable executive audit sheet. | Scheduled automated email delivery, custom SQL query builder, Snowflake / BigQuery data warehouse export. |
| **Platform Owner Console** | Tenant roster, one-click suspend/activate, concurrency/minutes quotas, billing invoices ledger (`BillingRecord`), system health diagnostics. | Stripe / Chargebee automated billing integration, usage-based tiered auto-invoicing, webhook dispatchers. |

---

## 6. Required Third-Party Production Accounts

To transition the platform from the self-contained Demo (which uses pluggable mock adapters) to live production, the following third-party provider accounts and credentials will be required:

### 1. Twilio / SIP Telephony Provider
* **Account Type:** Twilio Programmable Voice or Carrier SIP Trunking.
* **Credentials Needed:**
  * `TWILIO_ACCOUNT_SID`: Account identifier.
  * `TWILIO_AUTH_TOKEN`: Secret key for API requests.
  * `TWILIO_PHONE_NUMBER`: Inbound E.164 phone number assigned to the tenant.
  * `TWILIO_SIP_DOMAIN`: SIP trunk URI for PBX routing.
* **Capabilities Powered:** Inbound DID routing, PSTN dial-out, live call recording, and dual-channel audio streaming over WebSockets.

### 2. Meta WhatsApp Business API
* **Account Type:** Meta Business Manager with WhatsApp Business Account (WABA).
* **Credentials Needed:**
  * `WHATSAPP_PHONE_NUMBER_ID`: Unique phone number ID registered in Meta Developer Portal.
  * `WHATSAPP_BUSINESS_ACCOUNT_ID`: Business account container ID.
  * `WHATSAPP_SYSTEM_USER_TOKEN`: Permanent Bearer token with `whatsapp_business_messaging` and `whatsapp_business_management` permissions.
  * `WHATSAPP_WEBHOOK_VERIFY_TOKEN`: Webhook verification secret.
* **Capabilities Powered:** Automated template dispatches (`appointment_reminder_v1`, `urgent_alert_v1`), inbound 24-hour service messaging, and delivery receipt tracking.

### 3. AI / LLM Model Platform (e.g. OpenAI / Anthropic / Google Cloud)
* **Account Type:** Enterprise AI API Provider Account.
* **Credentials Needed:**
  * `LLM_API_KEY`: API authentication key.
  * `EMBEDDINGS_API_ENDPOINT`: 1536-dimensional semantic vector embeddings endpoint.
  * `AUDIO_STREAM_API_ENDPOINT`: Low-latency audio streaming endpoint for live voice conversations.
* **Capabilities Powered:** Vector embeddings generation, zero-shot intent categorization, and conversational speech synthesis.

### 4. Production Cloud Infrastructure
* **Managed Database:** AWS RDS for PostgreSQL 16 (or Supabase / Neon / GCP Cloud SQL) with the `pgvector` extension enabled.
* **Redis Cache:** Redis 7+ (AWS ElastiCache or GCP Cloud Memorystore) for WebSocket channel pub/sub across auto-scaled container pods.
* **Object Storage:** AWS S3 or Google Cloud Storage for immutable storage of call audio recordings and uploaded knowledge base PDF documents.

---

## 7. Reset the Database

The database schema is strictly managed via Alembic migrations (`001` through `005`). To reset the database safely and reproducibly across environments:

### Option A: Docker Compose (Clean Volume Reset)
To destroy existing volumes, rebuild containers, run migrations, and reseed demo data:
```bash
docker compose down -v
docker compose up --build
```

### Option B: Local PostgreSQL
To drop all existing tables, apply migrations 001 to 005, and seed demo organisations:
```bash
export DATABASE_URL="postgresql://callcentre_user:callcentre_pass@localhost:5433/callcentre_db"
export PLATFORM_OWNER_EMAIL="owner@callcentre.platform"
export PLATFORM_OWNER_PASSWORD="OwnerPass123!"
export DEMO_MODE="true"

# Interactive prompt (type "yes")
python scripts/reset_db.py

# Or skip prompt directly:
python scripts/reset_db.py --yes
```

### Option C: SQLite (Local Development / Testing)
To reset an SQLite file database:
```bash
export DATABASE_URL="sqlite:///./callcentre.db"
export PLATFORM_OWNER_EMAIL="owner@callcentre.platform"
export PLATFORM_OWNER_PASSWORD="OwnerPass123!"
export DEMO_MODE="true"

python scripts/reset_db.py --yes
```

---

## 8. Not Included in This Demo

The following enterprise capabilities are scoped for **Phase 2 Production Hardening** and are not included in this client demo:

* **2FA (Two-Factor Authentication)**: Multi-factor SMS/TOTP challenge on staff and admin login.
* **IVR & Holiday Routing**: Interactive voice multi-level DTMF menu trees and holiday/after-hours automated voicemail routing.
* **WhatsApp Inbound Shared Inbox**: Two-way customer agent messaging inbox for incoming WhatsApp conversations.
* **Data-Retention Rules**: Automated lifecycle policies purging call recordings, chat logs, and closed tickets after retention windows.
* **Backup & Recovery**: Automated point-in-time recovery (PITR), cross-region database replication, and automated snapshot failover.
* **Encryption at Rest**: Customer-managed KMS keys for full disk and table-space database encryption.

---

## 8. Automated Test Suite

Run the full pytest suite locally:
```bash
pytest tests/ -v
```
All **56 automated tests** verify:
* Strict cross-tenant isolation and anti-spoofing guards across all tables.
* Role-based access control rules for all 4 roles (`platform_owner`, `org_admin`, `supervisor`, `agent`).
* Grounded RAG accuracy, vector chunking, and strict retrieval guardrails.
* Ticket state transitions, priority SLAs (2h/8h/24h/48h), and immutable audit logs.
* AI auto-ticket creation on complaints and repeat customer linking without case duplication.
* TelephonyAdapter interface (MockTelephony / Twilio / SIP) and Call lifecycle outcomes (`ai_resolved`, `transferred`, `abandoned`, `voicemail`).
* Silence and unclear speech polite reprompts.
* Escalation department queues and automated follow-up ticket generation when no agent is available.
* Unified queue, agent call/chat acceptance, department transfers, agent presence status, and customer context panels.
* Real-time WebSocket feed (`/api/v1/workspace/ws`) with tenant isolation and heartbeat ping/pong.
* Single-script embeddable chat widget (`/widget.js`) with dynamic branding and escalation.
* Outbound campaigns with calling hours, daily limits, retry progression, WhatsApp templates, and strict opt-out compliance.
* Operational reports with date filtering, CSV exports (calls, tickets, summary), and printable executive view.
* Platform Owner administration console with tenant management, concurrency/AI minutes limits, billing records lifecycle, system health, and visual dashboard charts.

---

## 9. Interactive Demo Interfaces Summary

* **Demo Launchpad Portal:** `http://localhost:8000/demo` (or `http://localhost:8000`)
* **Platform Owner Console:** `http://localhost:8000/platform-owner`
* **Simulated Voice Softphone:** `http://localhost:8000/demo/call`
* **Agent & Supervisor Workspace:** `http://localhost:8000/agent-workspace`
* **Embeddable Chat Widget Demo:** `http://localhost:8000/demo/widget`
* **Operational Analytics & Reports:** `http://localhost:8000/reports`
* **Printable Executive Audit Report:** `http://localhost:8000/reports/printable`
* **Interactive API Documentation:** `http://localhost:8000/docs`
