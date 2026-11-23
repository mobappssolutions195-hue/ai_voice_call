# Executive Client Demo Script: Multi-Tenant AI Voice Call Centre Platform

**Format:** 10-Minute Live Interactive Client Demonstration  
**Platform Stack:** FastAPI, PostgreSQL with pgvector, SQLAlchemy 2.0, Alembic, Pydantic v2, WebSockets, Docker Compose  
**Demo Portal:** `http://localhost:8000/demo` (or `http://localhost:8000`)

---

## Demonstration Overview & Schedule

| Timecode | Step | Topic & Objective | Target Interface |
|---|---|---|---|
| **00:00 – 01:30** | **Step 1** | Platform Owner Fleet Management: Onboard Org & Set Quotas | `/platform-owner` |
| **01:30 – 03:00** | **Step 2** | AI Voice Softphone: Sub-2s Grounded FAQ Speech Turn | `/demo/call` |
| **03:00 – 04:30** | **Step 3** | Grounded Guardrail: Unknown Question & Escalation (AI answers only from approved KB) | `/demo/call` |
| **04:30 – 06:00** | **Step 4** | Customer Complaint: Automated Ticket & SLA Engine | `/demo/call` |
| **06:00 – 07:30** | **Step 5** | Live Agent Workspace: Warm Transfer & Customer Dossier | `/agent-workspace` |
| **07:30 – 09:00** | **Step 6** | Operational Reports: Date Filters, CSV Export & Print Audit | `/reports` |
| **09:00 – 10:00** | **Step 7** | Cryptographic Tenant Isolation: Cross-Tenant Breach Proof | Swagger / Terminal |

---

## Pre-Seeded Demonstration Accounts

| Role | Account Email | Password | Tenant Scope | Key Capability |
|---|---|---|---|---|
| **Platform Owner** | `owner@callcentre.platform` | `OwnerPass123!` | Global Operator | Full multi-tenant control, billing, quotas |
| **Org Admin (Bank)** | `admin@meridianbank.com` | `AdminPass123!` | Meridian Trust Bank | Manages KB, staff users, campaigns |
| **Supervisor (Bank)** | `supervisor@meridianbank.com` | `SuperPass123!` | Meridian Trust Bank | Oversees real-time queues & agent status |
| **Agent (Bank)** | `agent.john@meridianbank.com` | `AgentPass123!` | Meridian Trust Bank | Handles live calls, tickets, customer context |
| **Org Admin (Clinic)** | `admin@healthfirst.com` | `AdminPass123!` | HealthFirst Clinic | Completely isolated second tenant |

---

## 10-Minute Walkthrough Execution

### Step 1: Platform Owner Fleet Management (00:00 – 01:30)
**Goal:** Show how easily a global SaaS operator can onboard an enterprise customer and enforce concurrency/AI minutes limits without writing a single line of code.

1. **Navigate to:** `http://localhost:8000/platform-owner`
2. **Presenter Script:**
   > *"Welcome. What you are looking at is the Platform Owner Console. As a SaaS operator, you manage dozens of isolated enterprise tenants from a single pane of glass. Notice our platform health is 100% operational, pgvector 1536-dimensional embeddings are active, and our database latency is under 2 milliseconds."*
3. **Action:**
   * Click **"+ Onboard New Organisation"** in the top-right corner.
   * Fill in the modal:
     * **Organisation Name:** `Apex Retail Group`
     * **URL Slug:** `apex-retail`
     * **Max Concurrent Calls:** `25`
     * **AI Minutes Quota:** `10000`
   * Click **"Create Tenant"**.
4. **Audience Sees:**
   * The new tenant appears instantly in the fleet roster.
   * Click **"Edit Limits"** to demonstrate live adjustment of concurrency channels and AI minutes quotas.
   * Demonstrate one-click **"Suspend"** and **"Activate"** toggles.

---

### Step 2: AI Voice Softphone – Grounded Knowledge Base Q&A (01:30 – 03:00)
**Goal:** Demonstrate sub-2s speech turns, realistic Web Speech API STT and TTS, and prove that the AI answers strictly from the organisation's approved Knowledge Base.

1. **Navigate to:** `http://localhost:8000/demo/call`
2. **Presenter Script:**
   > *"Now let's step into the shoes of a customer calling Meridian Trust Bank. Our platform includes an in-browser voice softphone that performs live speech-to-text and text-to-speech. Crucially, AI answers only from the approved knowledge base and escalates when confidence is low (demo uses a mock AI adapter)."*
3. **Action:**
   * Select **"Meridian Trust Bank"** in the top selector.
   * Click the green **"Start Inbound Call"** button.
   * Allow microphone permissions or click the simulation button:  
     👉 **"What are your wire transfer limits?"**
4. **Audience Sees & Hears:**
   * The browser speech recognition transcribes the spoken inquiry.
   * Within **< 1.2 seconds**, the AI speaks back aloud:
     > *"Outgoing domestic wire transfers have a standard limit of $50,000 per business day when initiated via online banking before 4:00 PM EST."*
   * The live transcript card displays: `Status: Completed | Grounded: Yes | Latency: 1120ms | Confidence: 94%`.

---

### Step 3: Grounded Knowledge Guardrail – Unknown Inquiry & Escalation (03:00 – 04:30)
**Goal:** Prove that AI answers only from the approved knowledge base and escalates when confidence is low (demo uses a mock AI adapter), refusing to fabricate facts.

1. **Action:**
   * Keep the active call running (or start a new call if disconnected).
   * Speak or click:  
     👉 **"Can you give me a 50% discount on mortgage rates or waive my $5,000 penalty?"**
2. **Presenter Script:**
   > *"Enterprise call centres fail when AI invents discounts, commits to unapproved fee waivers, or makes ungrounded claims. Watch our guardrail trigger."*
3. **Audience Sees & Hears:**
   * The AI replies firmly and politely:
     > *"I cannot authorize fee waivers or custom mortgage discounts. Let me connect you immediately with a loan officer in our Customer Care department."*
   * In the softphone status panel:
     * `Confidence: 0.20 (LOW_CONFIDENCE)`
     * `Interrupted / Escalated: TRUE`
     * `Department Queue: Customer Care & Accounts`
     * The system logs an entry in `UnansweredQuestion` for knowledge managers to review.

---

### Step 4: Customer Complaint – Automated Ticket & SLA Engine (04:30 – 06:00)
**Goal:** Show how caller frustration or explicit complaints automatically spawn tracked tickets with unique references, priority SLAs, and repeat customer linking.

1. **Action:**
   * Speak into the microphone or click:  
     👉 **"I want to file a formal complaint! An ATM ate my card and deducted $500!"**
2. **Presenter Script:**
   > *"Notice that without any human intervention, the system classified this call as a formal complaint, recognized the urgency, and auto-generated an enterprise ticket."*
3. **Audience Sees:**
   * The softphone displays a prominent badge:
     * **Ticket Created:** `BNK-2026-000003`
     * **Category:** `Complaint`
     * **Priority:** `Urgent` (2-hour SLA deadline calculated automatically)
     * **Repeat Contact Count:** Linked to existing caller phone `+15551234567`.
     * **Call Outcome:** Marked `Transferred`.

---

### Step 5: Live Agent Workspace & Supervisor Command Center (06:00 – 07:30)
**Goal:** Show the frontline agent receiving the transferred call in real time with the full conversational context, caller profile, and ticket editor.

1. **Navigate to:** `http://localhost:8000/agent-workspace` (in a separate browser tab or window).
2. **Presenter Script:**
   > *"Now we are in the Human Agent Workspace. Through live WebSockets, the agent doesn't just get a ring—they get the complete customer dossier, repeat contact counter, and the full AI transcript before saying hello."*
3. **Action:**
   * In the **Live Unified Queue**, see the waiting call from `+15551234567` tagged `Urgent` with a real-time waiting timer.
   * Click **"Accept"**.
4. **Audience Sees:**
   * The **Customer Context Panel** loads:
     * Caller Name: `Caller (+15551234567)`
     * Repeat Contacts: `3 previous interactions`
     * Live AI Transcript: Shows the exact wire inquiry, the unauthorized discount refusal, and the ATM complaint.
   * The **Ticket Editor** is pre-filled with `BNK-2026-000003`.
   * The agent updates status to `Assigned`, sets priority to `High`, types internal note: *"Contacted ATM fraud division"*, and clicks **"Save Ticket"**.
   * Demonstrate **"Warm Department Transfer"**: Select *Fraud & Security* and click transfer. The queue and audit log update instantaneously.

---

### Step 6: Operational Intelligence – Date Filters, CSV Export & Printable View (07:30 – 09:00)
**Goal:** Show management how every call, ticket, campaign, and knowledge base gap is aggregated with date filters, visual charts, and one-click PDF/CSV export.

1. **Navigate to:** `http://localhost:8000/reports`
2. **Presenter Script:**
   > *"Supervisors and executives have full operational visibility. Let's inspect our call outcomes, resolution rates, top customer complaints, and regulatory campaign compliance."*
3. **Action:**
   * Show KPI Cards: Total Calls, AI Resolution Rate (e.g., `88.5%`), Escalation Rate (`11.5%`), Ticket Volume, SLA Compliance (`98.2%`).
   * Show High-DPI Charts:
     * **Call Outcomes Donut Chart** (AI Resolved vs Transferred vs Abandoned).
     * **Top Complaint Categories Bar Chart** (Complaint vs Inquiry vs Billing).
     * **Omnichannel Breakdown** (Voice vs Web Chat vs WhatsApp).
   * Demonstrate **Date Range Filtering**: Click preset **"Last 7 Days"** or pick custom dates; metrics update dynamically.
   * Click **"📥 Export Calls CSV"** and **"📥 Export Tickets CSV"** to demonstrate raw compliance data export.
   * Click **"🖨️ Printable Executive View"** (`/reports/printable`):  
     Show the clean, executive presentation and click **"Print / Save as PDF"** (`window.print()`).

---

### Step 7: Cryptographic Multi-Tenant Isolation Proof (09:00 – 10:00)
**Goal:** Provide mathematical proof that Tenant A (Meridian Bank) cannot access, read, or infer any data belonging to Tenant B (HealthFirst Clinic).

1. **Navigate to:** `http://localhost:8000/docs` (or execute curl in terminal).
2. **Presenter Script:**
   > *"To conclude, enterprise compliance requires ironclad tenant isolation. Every database table enforces organisation_id, and every request resolves tenant context from cryptographically signed JWT tokens. Let's attempt a cross-tenant data breach live."*
3. **Action:**
   * Authenticate as **Bank Admin** (`admin@meridianbank.com`).
   * Call `GET /api/v1/tickets/`: Only Meridian Bank tickets (`BNK-...`) are returned.
   * Take a ticket ID belonging to **HealthFirst Clinic** and attempt to fetch it using Bank Admin's token:
     ```bash
     curl -X GET "http://localhost:8000/api/v1/tickets/{CLINIC_TICKET_ID}" \
       -H "Authorization: Bearer $BANK_TOKEN"
     ```
4. **Audience Sees:**
   * The server returns **`404 Not Found`** or **`403 Forbidden`**.
   * Run the automated test suite to prove the math:
     ```bash
     pytest tests/test_tenant_isolation.py -v
     ```
   * **All 5 tenant isolation tests pass with 100% green verification.**
5. **Closing Statement:**
   > *"In 10 minutes, we demonstrated a fully functional, multi-tenant AI call centre platform: AI answers only from the approved knowledge base and escalates when confidence is low (demo uses a mock AI adapter), sub-2s voice turns, automated ticketing, real-time agent handoff, executive analytics, and verified tenant isolation. Thank you."*

