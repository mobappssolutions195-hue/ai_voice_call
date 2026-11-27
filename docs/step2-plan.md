# Step 2 Implementation Plan: Helix (Aligning Antigravity FastAPI to Base44)

**Date:** 2026-11-25  
**Inputs:** [step1-analysis.md](file:///home/mobapps/2026_All_Project/MVP(5&6&20nov)/20nov/docs/step1-analysis.md) (approved), [SCOPE_OF_WORK.pdf](file:///home/mobapps/2026_All_Project/MVP(5&6&20nov)/20nov/docs/SCOPE_OF_WORK.pdf)  
**Mode:** Plan only — **no code changes made**.

---

## 1. Core Architectural Decisions (Summary)

1. **Modify, do not rebuild:** Keep FastAPI (`app/`), SQLAlchemy + Alembic (`alembic/`), `app/static/` HTML + vanilla JS, and existing passing services/adapters.
2. **Superadmin (`platform_owner`) stays untouched:** Keep `/platform/login`, `/platform-owner`, `/platform/organisations/{org_id}`, `/api/v1/admin/*`, and `platform_owner` RBAC exactly as they are. `platform_owner` **never** appears in `/app` and is **rejected** by `POST /api/v1/auth/demo-login`.
3. **Org Admin, Supervisor, Agent follow Base44:** Menus, landing routes, pages, permissions, and seeded data match Base44—while **fixing Base44 bugs**:
   - Enforce RBAC on **both** backend endpoints and frontend routes (e.g., `supervisor` opening `/knowledge` directly is blocked).
   - Write **clean, consistent seeds** (e.g., no QuickBank card-blocked text in CityCare Hospital's WhatsApp thread; consistent `avg_handle` calculation).
4. **Organisations & Demo Switcher (`/app`):**
   - Seed **CityCare Hospital** and **QuickBank** with their 8 Base44 personas and clean domain data.
   - Keep existing seeded orgs (`Meridian Trust Bank`, `HealthFirst Medical Clinic`, etc.) in the database, but add `is_demo_persona` / `show_in_demo_switcher` filtering so they stay hidden from `/app`.
   - No telecom org for now; adding any new org works via configuration/admin onboarding without code changes (`SCOPE_OF_WORK.pdf` §2.1 & §9).
   - `/app` is public when `DEMO_MODE=true`; clicking a persona calls `POST /api/v1/auth/demo-login` which issues a normal HS256 JWT. `/login` and `/c/{org_slug}/login` remain intact.
5. **Voice & WhatsApp remain on Mock Adapters for now:** Matching Base44's simulated behaviour. Real telephony/WhatsApp integration is deferred to a later step (provider options & required credentials listed in Section 7).

---

## 2. `SCOPE_OF_WORK.pdf` Module Mapping

| Scope § | Module | Base44 Behaviour | Current Antigravity | Target Plan (Steps 3–9) |
| :--- | :--- | :--- | :--- | :--- |
| **§2.1** | Multi-Tenant Platform | 2 orgs, strict isolation | `TenantMixin`, `scoped_query`, `platform_owner` onboarding | Keep isolation + config-only org creation; add `show_in_demo_switcher` flag |
| **§2.2** | Telephone Call Mgmt | Simulated `CallSession`s, queues, IVR `0`–`3`, holidays, voicemail | `MockTelephonyAdapter`, `Department`, JSON `call_settings`/`holidays` | Add `routing_queues` & `ivr_options` tables + `/routing` & `/calls` UIs |
| **§2.3** | AI Voice Agent | KB-grounded Q&A, escalation after N failures, unanswered logging | `MockLLMAdapter`, `ai_service.py`, `simulated_call.html` | Keep mock adapter; add `/ai-behaviour` config & `Engine self-test` |
| **§2.4** | Knowledge Base Mgmt | Published/Draft Q&A + docs + `Unanswered` (`Answer it`/`Dismiss`) | `KBCategory`, `Document`, `FAQItem`, `UnansweredQuestion` | Split into `/knowledge` page matching Base44 2-panel + `Answer it` flow |
| **§2.5** | Ticketing & Complaints | 7 statuses, SLA targets + breach sweep, audit trail, notes | `Ticket`, `TicketComment`, `TicketAuditLog` | Add per-org SLA policy + `Run SLA sweep`; split into `/tickets` & `/tickets/:id` |
| **§2.6** | Human Agent & Escalation | `/queues` monitor, `/softphone` (`Taking calls`/`Off duty`), `Take over` | `agent_workspace.html` + `/workspace/ws` | Split into `/queues` (supervisor/admin) & `/softphone` (agent landing) |
| **§2.7** | Web Chatbot | `/chat` session launcher + `/widget` config, embed snippet, threads | `widget.js`, `widget_demo.html`, `/api/v1/chat/widget/*` | Add `/chat` & `/widget` pages; fix preview iframe (`X-Frame-Options`/same-origin) |
| **§2.8** | WhatsApp AI & Shared Inbox | `/whatsapp` 24h window + `CLOUD API WEBHOOK SIMULATOR`; `/templates` + consent | `MockWhatsAppAdapter`, `TenantOptOut` (no inbox/templates UI) | Add `whatsapp_templates` & channel consent; build `/whatsapp` & `/templates` |
| **§2.9** | Outbound Campaigns | `/campaigns` linked to approved templates, limits, retries, opt-out | `Campaign`, `CampaignContact`, `TenantOptOut`, `campaigns.html` | Align `campaigns.html` with Base44 fields & template-linked flow |
| **§2.10** | Platform Owner Console | Not in Base44 | `platform_owner.html`, `company_details.html`, `/api/v1/admin/*` | **Keep as is** (no changes) |
| **§2.11** | Reporting & Analytics | `/reports` (containment, resolution, 7-day chart, 4 breakdowns) | `reports_dashboard.html`, `printable_report.html`, CSV exports | Align `/reports` cards/charts to Base44; keep CSV exports & light printable report |
| **§4** | Security & Data Protection | Audit log, retention days, 2FA policy indicators | JWT, rate limiter, `AuditLog`, `OrganisationAuditLog` | Expose org-scoped `/audit` for `org_admin`; enforce route+API RBAC |

---

## 3. Design System & Theme Plan

### 3.1 Shared Token File (`app/static/helix-theme.css`)
Create one shared stylesheet `app/static/helix-theme.css` imported by **all** HTML pages (except the isolated embeddable `widget.js` shadow/container, which uses per-organisation `branding.primary_color`). No page may hardcode colors.

### 3.2 Dark Theme (Default — Exact Base44 Match, Unchanged)
- `:root` / `:root[data-theme="dark"]`:
  - `--background: hsl(224 24% 6%);` (`#0c0e13`)
  - `--header-bg: rgba(12, 14, 19, 0.8);` (`backdrop-filter: blur(24px)`)
  - `--card: hsl(224 22% 9%);` (`rgb(18, 21, 28)`)
  - `--card-elevated: hsl(224 20% 12%);`
  - `--foreground: hsl(40 20% 96%);` (`rgb(247, 245, 243)`)
  - `--muted-foreground: hsl(220 10% 64%);` (`rgb(154, 160, 172)`)
  - `--primary: hsl(162 68% 45%);` (`rgb(37, 193, 146)`)
  - `--primary-foreground: hsl(224 30% 6%);` (`rgb(11, 13, 20)`)
  - `--border: hsl(222 16% 18%);` (`rgb(39, 43, 53)`)
  - `--input: hsl(222 16% 20%);` (`rgb(43, 48, 59)`)
  - `--radius: 0.75rem;` (`12px`), `--radius-card: 1rem;` (`16px`)
  - Fonts: `--font-display: "Instrument Serif", Georgia, "Times New Roman", serif;` (`-0.025em` tracking), `--font-sans: Inter, ui-sans-serif, system-ui, sans-serif;` (loaded via Google Fonts / local fallback).

### 3.3 Proposed Light Theme (`:root[data-theme="light"]`) — *Awaiting User Approval*
*(Extra feature, not in Base44; uses the exact same CSS custom properties)*:
- `--background`: `hsl(220 20% 98%)` (`#f8f9fb`)
- `--header-bg`: `rgba(248, 249, 251, 0.85)` (`backdrop-filter: blur(24px)`)
- `--card`: `hsl(0 0% 100%)` (`#ffffff`)
- `--card-elevated`: `hsl(220 16% 95%)` (`#f0f2f6`)
- `--foreground`: `hsl(224 24% 10%)` (`#141720`)
- `--muted-foreground`: `hsl(220 10% 42%)` (`#606776`)
- `--primary`: `hsl(162 72% 34%)` (`#189670` — deeper teal for ≥ 4.5:1 WCAG AA contrast on white)
- `--primary-foreground`: `hsl(0 0% 100%)` (`#ffffff`)
- `--border`: `hsl(220 14% 86%)` (`#d6dae2`)
- `--input`: `hsl(220 14% 90%)` (`#e2e5eb`)

### 3.4 Semantic Status/Badge Tokens & Readability Checks
Define semantic tokens for both themes: `--status-success`, `--status-warning`, `--status-danger` (for `SLA breached`, `URGENT`, `ESCALATED`, `BLOCKED`, `OPTED OUT`), `--status-info` (`NORMAL`, `ASSIGNED`).
- **Toggle placement:** Sidebar footer & top header (`Toggle colour theme` button), persisted in `localStorage.getItem('helix_theme')` (defaults to `'dark'`). Applied in `<head>` before paint to avoid FOUC.
- **Readability checks required in Step 8:**
  - **Charts (`/reports`):** Chart.js / SVG axis labels, gridlines, and tooltips read `--foreground`, `--muted-foreground`, and `--border` dynamically on theme change.
  - **Tables & Modals:** Row hover (`--card-elevated`), table borders (`--border`), and modal backdrops stay legible in both themes.
  - **Badges:** `SLA breached`, `URGENT`/`HIGH`/`NORMAL`/`LOW`, `ESCALATED`/`RESOLVED`/`CLOSED` maintain ≥ 4.5:1 contrast in both themes.
  - **Embeddable Widget (`/widget.js`):** Keeps per-org `branding.primary_color` (e.g., `#0f766e` for CityCare, `#1d4ed8` for QuickBank) inside its isolated container/Shadow DOM, independent of the dashboard theme.
  - **Printable Reports (`/reports/printable`):** `@media print` and printable layout always force light background (`#ffffff` / `#141720`).

---

## 4. Page-by-Page UI Corrections & Component Plan

### 4.1 Splitting `agent_workspace.html` into Dedicated Routes
Currently `app/static/agent_workspace.html` (3,229 lines) bundles dashboard, queues, softphone, tickets, KB, routing/settings, and team into one SPA via `switchView()`. We will split it into dedicated HTML pages served by `app/main.py` matching Base44's exact routes, all sharing `helix-theme.css` + `helix-shell.js` (sidebar, header, theme toggle, auth guard):

| Route | HTML File | Status | Key Corrections vs. Current Antigravity |
| :--- | :--- | :--- | :--- |
| `/` | `app/static/landing.html` | **Create** | Dark Helix hero (`"Every call answered. Every tenant kept apart."`) + `"Enter the demo workspace"` -> `/app` (when `DEMO_MODE=true`) or `/login`. |
| `/app` | `app/static/demo_switcher.html` | **Create** | `"Who are you signing in as?"` 2-org persona cards; 1-click `POST /api/v1/auth/demo-login`. |
| `/dashboard` | `app/static/dashboard.html` | **Create** | 8 KPI cards, `Recent conversations`, `Latest tickets`, quick links (extracted & aligned from `agent_workspace.html`). |
| `/reports` | `app/static/reports_dashboard.html` | **Modify** | Align KPIs (`Containment`, `Resolution`, `Avg. handle`, `Conversations`), 7-day chart, and 4 breakdown cards (`By channel`, `Call outcomes`, `Ticket status`, `Ticket category`); add date filters, abandoned/unanswered calls, outbound calls, campaign outcomes, recurring issues, and KB gaps; keep CSV export & printable link. |
| `/queues` | `app/static/queues.html` | **Create** | `Supervisor monitor`: `Run SLA sweep`, live calls, waiting conversations (`Take over`), escalated/breached reassign & route dropdowns, agent availability, `SLA targets` policy form. |
| `/softphone` | `app/static/softphone.html` | **Create** | Agent landing page: `Taking calls`/`Off duty` toggle, `Waiting for a human` (`agents available`, `lines`), `Calls in progress`, plus embedded demo dialler link (`/demo/call`). |
| `/tickets` & `/tickets/:id` | `app/static/tickets.html` & `ticket_detail.html` | **Create** | 8 status tabs (`All`, `New`, `Open`, `Assigned`, `Pending customer`, `Escalated`, `Resolved`, `Closed`), search, Priority/Category/`Breached only` filters; detail view with SLA banner, channel history, audit trail, notes, assignment form. |
| `/customers` | `app/static/customers.html` | **Create** | `New customer` modal, search, columns (`Customer`, `Phone`, `Language`, `Consent`, `Tickets`, `Notes`), `AVAILABLE`/`BLOCKED` toggle. |
| `/calls` | `app/static/calls.html` | **Create** | Call history table (`Started`, `Customer`, `Channel`, `Outcome`, `Duration`, `AI min`, `Recording`, `Agent`, `Ticket`) + Outcome filter. |
| `/chat` | `app/static/chat.html` | **Create** | Web chatbot launcher (`New session`), guarantees list, links to `/ai-behaviour` & `/knowledge`. |
| `/widget` | `app/static/widget_settings.html` | **Create** | Widget settings form (`Display name`, `Colour`, `Allowed website`, `Welcome message`, `Widget enabled`), embed snippet + copy, working same-origin `Live preview` iframe, `Website conversations` threads + team reply. |
| `/whatsapp` | `app/static/whatsapp.html` | **Create** | 24-hour window-enforced inbox, `Hand back to AI`, approved template selector, `CLOUD API WEBHOOK SIMULATOR` panel. |
| `/templates` | `app/static/templates.html` | **Create** | Approved WhatsApp utility templates (`New template`) + per-number `voice`/`whatsapp` opt-in/opt-out registry. |
| `/campaigns` | `app/static/campaigns.html` | **Modify** | Align with Base44 (`New campaign`, template selector, `Contacts`, `Report`, `Run`, daily limit, retries). |
| `/knowledge` | `app/static/knowledge.html` | **Create** | `Upload document`, `New answer`, Published/Draft filter, version badge + `Unanswered questions` (`Answer it` / `Dismiss`). |
| `/routing` | `app/static/routing.html` | **Create** | Active queues (dept, SLA) + add form, IVR DTMF options (`0`–`3`) + add form, holidays + add form, voicemail message form. |
| `/ai-behaviour` | `app/static/ai_behaviour.html` | **Create** | Greeting, tone, escalate-after-N-failures, sensitive keywords, use-customer-history switch, retention days, outbound limit, calling hours, `Engine self-test`. |
| `/team` | `app/static/team.html` | **Create** | `Add member`, availability dropdown, open ticket count, 2FA policy badge, `Edit`, role permissions summary. |
| `/audit` | `app/static/audit.html` | **Create** | Org-scoped append-only audit log (`When`, `Action`, `Actor`, `Entity`, `Detail`). |
| `/platform-owner`, `/platform/login`, `/platform/organisations/{id}` | Existing HTML files | **Reuse** | Keep untouched; optionally include `helix-theme.css` tokens only if non-breaking (or leave superadmin styling untouched per Decision 2). |

### 4.2 Components to Reuse / Modify / Create
- **Reuse:** `app/static/widget.js` (embeddable widget), `app/static/simulated_call.html` (softphone/AI voice simulator), `app/static/printable_report.html`, `app/static/platform_*.html`.
- **Modify:** `app/static/auth.js` (add `helix-shell.js` integration or extend `ROUTE_RULES`, `ROLE_HOME`, and Base44-grouped sidebar renderer), `app/static/reports_dashboard.html`, `app/static/campaigns.html`, `app/main.py` (add HTML routes for all dedicated pages).
- **Create:** `app/static/helix-theme.css`, `app/static/helix-shell.js` (theme toggle, Base44 sidebar sections `OVERVIEW`/`SUPPORT`/`CHANNELS`/`CONFIGURE` / `LIVE`/`RECORDS` / `WORKSPACE`, mobile drawer, `Switch workspace` footer), plus the dedicated HTML pages above.

---

## 5. Database & Alembic Migration Plan

### 5.1 Pre-Migration Safety & Superadmin Preservation
1. **Backup step (before any migration/seed):**
   - PostgreSQL: `pg_dump -Fc "$DATABASE_URL" -f "backups/pre_step3_$(date +%Y%m%d_%H%M%S).dump"`
   - SQLite (if used locally): `cp callcentre.db "backups/callcentre_pre_step3_$(date +%Y%m%d_%H%M%S).db"`
2. **Preserve Superadmin (`platform_owner`):**
   - `seed.py` uses idempotent upsert (`get by email` -> skip/preserve password & role if exists), and Alembic migrations only add tables/columns without modifying `users` rows where `role = 'platform_owner'`.

### 5.2 Schema Changes & New Tables (All tenant tables include `organisation_id` FK -> `organisations.id`, indexed, non-null)

1. **`customers` (New table — `app/models/customer.py`):**
   - `id` (UUID PK), `organisation_id` (FK), `full_name` (String), `email` (String, nullable), `phone` (String, indexed), `language` (String, default `"English"`), `consent_status` (Enum: `AVAILABLE`, `BLOCKED`, default `AVAILABLE`), `notes` (Text, nullable), `created_at`, `updated_at`.
   - Relationships: `tickets` (`Ticket.customer_id` nullable FK), `call_sessions` (`CallSession.customer_id` nullable FK), `chat_sessions` (`ChatSession.customer_id` nullable FK).
2. **`whatsapp_templates` (New table — `app/models/whatsapp_template.py`):**
   - `id` (UUID PK), `organisation_id` (FK), `name` (String), `category` (String, e.g. `UTILITY`), `status` (String, e.g. `APPROVED`, `PENDING`, `REJECTED`), `body` (Text), `language` (String, default `"en"`), `created_at`, `updated_at`.
3. **`channel_consents` (New table or extend `tenant_opt_outs` — `app/models/campaign.py`):**
   - `id` (UUID PK), `organisation_id` (FK), `customer_id` (FK, nullable), `phone` (String, indexed), `channel` (Enum: `voice`, `whatsapp`), `opted_in` (Boolean, default `True`), `updated_by` (UUID FK -> `users.id`, nullable), `created_at`, `updated_at`. *(Unique on `(organisation_id, phone, channel)`).*
4. **`routing_queues` (New table — `app/models/routing.py`):**
   - `id` (UUID PK), `organisation_id` (FK), `name` (String), `department_id` (FK -> `departments.id`, nullable), `sla_minutes` (Integer, default `15`), `is_active` (Boolean, default `True`), `created_at`, `updated_at`.
5. **`ivr_options` (New table — `app/models/routing.py`):**
   - `id` (UUID PK), `organisation_id` (FK), `digit` (String(2)), `label` (String), `target_type` (String: `ai_assistant` / `queue` / `voicemail`), `target_queue_id` (FK -> `routing_queues.id`, nullable), `created_at`, `updated_at`.
6. **`organisations` (Alter existing table — `app/models/organisation.py`):**
   - `show_in_demo_switcher` (Boolean, default `False`, server_default `false`) — `True` only for `CityCare Hospital` & `QuickBank`.
   - `sla_policy` (JSON, default `{urgent: 30, high: 120, normal: 480, low: 1440, auto_escalate_breached: true}`).
   - `ai_behaviour` (JSON, default `{greeting, tone, escalate_after_failures: 2, fallback_message, sensitive_keywords: [], use_customer_history: true, recording_retention_days: 30, daily_outbound_limit: 400, calling_hours_start, calling_hours_end}`).
   - `voicemail_message` (Text, nullable).
   - `widget_settings` (JSON, or standardize existing `branding` JSON: `{display_name, color, allowed_website, welcome_message, enabled}`).
7. **`chat_sessions` & `campaigns` (Alter existing tables):**
   - `chat_sessions`: add `channel` (`web` / `whatsapp`), `last_customer_message_at` (DateTime, for 24h window enforcement), `assigned_agent_id` (FK -> `users.id`, nullable), `ticket_id` (FK -> `tickets.id`, nullable).
   - `campaigns`: add `template_id` (FK -> `whatsapp_templates.id`, nullable).

### 5.3 Alembic Migration Order (on top of `007_user_channels_perms`)
1. **`008_customers_and_links`:** Create `customers` table; add nullable `customer_id` FK to `tickets`, `call_sessions`, `chat_sessions`.
2. **`009_whatsapp_templates_consents_routing`:** Create `whatsapp_templates`, `channel_consents`, `routing_queues`, `ivr_options`; add `channel`, `last_customer_message_at`, `assigned_agent_id`, `ticket_id` to `chat_sessions`; add `template_id` to `campaigns`.
3. **`010_org_demo_sla_ai_widget_fields`:** Add `show_in_demo_switcher`, `sla_policy`, `ai_behaviour`, `voicemail_message` to `organisations`.

---

## 6. API, Auth & RBAC Plan

### 6.1 Auth & Demo Switcher Endpoints
- `GET /api/v1/public/demo-personas` (public, returns `404`/`403` if `DEMO_MODE=false`): Returns organisations where `show_in_demo_switcher=True` and their non-`platform_owner` users (`id`, `full_name`, `title`/subtitle, `role`, `org_name`, `org_slug`).
- `POST /api/v1/auth/demo-login` (public, gated by `DEMO_MODE=true`): Accepts `{ user_id }`; looks up user, **explicitly rejects `platform_owner` (`403`)**, verifies org is active, and issues a standard HS256 JWT (`create_access_token`) identical to `POST /api/v1/auth/login`.
- `GET /api/v1/me/navigation`: Updated to return Base44's exact grouped navigation per role (`org_admin`: 16 items, `supervisor`: 6 items, `agent`: 4 items; `platform_owner` unchanged).

### 6.2 New / Updated Tenant-Scoped Endpoints
- **Customers (`/api/v1/customers`):** `GET /` (search, list with ticket counts), `POST /`, `PATCH /{id}`.
- **WhatsApp Inbox (`/api/v1/whatsapp`):** `GET /threads`, `POST /threads/{id}/reply` (enforces 24h window: freeform allowed <24h, template required ≥24h), `POST /threads/{id}/handback-ai`, `POST /simulate-inbound` (Cloud API webhook simulator).
- **Templates & Consent (`/api/v1/templates`, `/api/v1/consents`):** `GET/POST /templates`, `GET /consents`, `POST /consents/toggle`.
- **Routing & IVR (`/api/v1/routing`):** `GET/POST/PATCH /queues`, `GET/POST/DELETE /ivr`, `PUT /voicemail`, `GET/POST/DELETE /holidays`.
- **SLA Policy, Follow-Up & Sweep (`/api/v1/queues/sla-policy`, `/api/v1/queues/sla-sweep`):** Read/update `sla_policy`, run breach sweep & auto-escalate, `POST /conversations/{id}/take-over`. Failed live transfers must auto-create a follow-up ticket (`follow_up_ticket_created=True`) and tickets support configurable `follow_up_deadline` / `sla_due_date` tracking (`SCOPE_OF_WORK.pdf` §2.5 & §2.6).
- **AI Behaviour (`/api/v1/ai/behaviour`, `/api/v1/ai/self-test`):** Read/update `ai_behaviour`, run grounded KB self-test.
- **Org Audit Log (`/api/v1/audit`):** Read tenant-scoped `OrganisationAuditLog` / `AuditLog` (`org_admin` only).
- **Widget Settings (`/api/v1/chat/widget/settings`):** Read/update org widget settings + list website conversations (`GET /api/v1/chat/widget/threads`).

### 6.3 Role-Wise Route & API Permission Matrix

| Route / Endpoint Group | `platform_owner` | `org_admin` | `supervisor` | `agent` |
| :--- | :--- | :--- | :--- | :--- |
| `/platform-owner`, `/platform/login`, `/api/v1/admin/*` | **Allow (Keep as is)** | Deny (403) | Deny (403) | Deny (403) |
| `/app`, `POST /api/v1/auth/demo-login` | **Deny (403)** | Allow (`DEMO_MODE`) | Allow (`DEMO_MODE`) | Allow (`DEMO_MODE`) |
| `/dashboard`, `GET /api/v1/reports/summary` | Allow | **Allow (Landing)** | Allow | Deny (403) |
| `/queues`, `/api/v1/queues/*` (SLA sweep/policy, takeover) | Allow | Allow | **Allow (Landing)** | Deny (403) |
| `/softphone`, `/api/v1/workspace/agent-status`, `/demo/call` | Allow | *(not in sidebar)* | *(not in sidebar)* | **Allow (Landing)** |
| `/tickets`, `/tickets/:id`, `/api/v1/tickets/*` | Allow | Allow | Allow | Allow |
| `/customers`, `/api/v1/customers/*` | Allow | Allow | Allow | Allow |
| `/calls`, `/api/v1/voice/calls` | Allow | Allow | Allow | Deny (403) |
| `/reports`, `/api/v1/reports/*` | Allow | Allow | Allow | Deny (403) |
| `/whatsapp`, `/api/v1/whatsapp/*` | Allow | Allow | Deny (403) | Allow |
| `/chat`, `/widget`, `/templates`, `/campaigns` | Allow | Allow | Deny (403) | Deny (403) |
| `/knowledge`, `/routing`, `/ai-behaviour`, `/team`, `/audit` | Allow | Allow | **Deny (403)** | **Deny (403)** |

---

## 7. Production Deployment & Real Telephony / WhatsApp Roadmap (Post-Step 9 Phase)

- **Production Mode:** Production runs with `DEMO_MODE=false` (disabling `/app` and `POST /api/v1/auth/demo-login`) and serves a single configured organisation (or multi-tenant via `/c/{slug}/login` & `/platform/login`) without code changes (`SCOPE_OF_WORK.pdf` §9).
- **Security Controls (`SCOPE_OF_WORK.pdf` §4):**
  - **Real 2FA for privileged users:** Implement TOTP-based 2FA enforcement for `platform_owner`, `org_admin`, and `supervisor` roles.
  - **Retention enforcement:** Scheduled/automated purge or archival of call recordings and transcripts past `ai_behaviour.recording_retention_days`.
  - **Secrets & Encryption:** Store API keys/tokens in environment/secret manager (never committed to git); enforce TLS in transit and KMS/disk encryption at rest in production.
- **Real Telephony & WhatsApp Integration (Separate Phase After Step 9):**
  Voice and WhatsApp stay on `MockTelephonyAdapter` and `MockWhatsAppAdapter` during Steps 3–9. For production cutover after Step 9:
- **Telephony / SIP / AI Voice Providers:**
  - *Options:* **Twilio Programmable Voice + Media Streams** (already stubbed in `app/adapters/telephony/twilio.py`), **Exotel** (popular for Indian `+91` numbers), or **Plivo / Telnyx**.
  - *Access needed from user:* Account SID / Auth Token (or API key), purchased DID/toll-free phone number(s), webhook public HTTPS URL, and LLM/STT/TTS keys (e.g., OpenAI Realtime / Deepgram + ElevenLabs) if replacing `MockLLMAdapter`.
- **WhatsApp Business Platform Providers:**
  - *Options:* **Meta WhatsApp Cloud API** (already stubbed in `app/adapters/whatsapp/cloud_api.py`), **Twilio WhatsApp**, or **Gupshup**.
  - *Access needed from user:* Meta Business Portfolio verification, WhatsApp Business Account (WABA) ID, Phone Number ID, permanent System User Access Token, Webhook Verify Token, and pre-approved Meta utility templates.

---

## 8. Pytest Fix & Testing Strategy

1. **Fix broken `pytest` setup:**
   - Recreate/repair `.venv` (or update `venv` shebangs / create fresh `.venv` with `/usr/bin/python3` or `uv`) so `./venv/bin/pytest` runs cleanly.
   - Update `tests/conftest.py` lines 7 & 25 to use a writable temp path (`tempfile.gettempdir()`) instead of `./test_pytest.db` so `pytest` works even in read-only workspace sandboxes.
2. **Testing Layers:**
   - **Unit & API Tests (`pytest`):**
     - `test_demo_auth.py`: `DEMO_MODE=false` blocks `/api/v1/auth/demo-login`; `DEMO_MODE=true` issues valid JWT for the 8 personas; `platform_owner` is rejected (`403`).
     - `test_rbac_matrix.py`: Every role (`org_admin`, `supervisor`, `agent`, `platform_owner`) tested against every endpoint in Section 6.3 (verifying `supervisor` gets `403` on `/api/v1/kb/*`, `/api/v1/routing/*`, etc.).
     - `test_tenant_isolation.py`: Cross-tenant isolation for `customers`, `whatsapp_templates`, `channel_consents`, `routing_queues`, `ivr_options`, `tickets`, `kb`, `calls`, `audit`.
     - `test_whatsapp_24h_and_sla.py`: 24-hour window enforcement + SLA breach sweep.
   - **Browser / UI & Theme Tests (Playwright + Chrome DevTools):**
     - Route guard checks (direct URL `/knowledge` as `supervisor` redirects/blocks).
     - Dark & Light theme contrast/readability checks on `/app`, `/dashboard`, `/reports`, `/tickets`, `/queues`, `/whatsapp`, `/widget`, and `/reports/printable`.
     - Tablet (`768px`) and Mobile (`375px`) overflow checks (fixing the minor horizontal overflow seen in Base44).

---

## 9. Concrete Work Breakdown (Steps 3 to 9)

| Step | Scope | Dependencies | Key Deliverables |
| :--- | :--- | :--- | :--- |
| **Step 3** | **DB Backup, Pytest Fix, Migrations & Clean Seed** | Approval of Step 2 | DB backup; fix `venv` + `tests/conftest.py`; Alembic `008`–`010`; clean `CityCare Hospital` & `QuickBank` seed (`show_in_demo_switcher=True`), existing orgs hidden; `platform_owner` preserved. |
| **Step 4** | **Auth, `/app` Demo Switcher & RBAC Enforcement** | Step 3 | `GET /api/v1/public/demo-personas`, `POST /api/v1/auth/demo-login`, updated `GET /api/v1/me/navigation`, `landing.html` (`/`), `demo_switcher.html` (`/app`), strict `auth.js` `ROUTE_RULES` + backend RBAC tests. |
| **Step 5** | **Shared Design System (`helix-theme.css` + `helix-shell.js`)** | Step 4 | Base44 dark tokens (default) + approved light theme (`:root[data-theme="light"]`), `localStorage` toggle, responsive sidebar/drawer, `Switch workspace` footer. |
| **Step 6** | **Core Agent & Supervisor Pages** | Steps 3, 5 | Backend APIs + dedicated HTML pages for `/dashboard`, `/queues` (SLA sweep & policy), `/softphone`, `/tickets`, `/tickets/:id`, `/customers`, `/calls`. |
| **Step 7** | **Channels, Knowledge & Config Pages** | Steps 3, 5 | Backend APIs + dedicated HTML pages for `/chat`, `/widget` (working preview + threads), `/whatsapp` (24h window + webhook simulator), `/templates` (templates + per-number consent), `/campaigns`, `/knowledge`, `/routing`, `/ai-behaviour`, `/team`, `/audit`. |
| **Step 8** | **Reports, Theme & Responsive Polish** | Steps 5, 6, 7 | Align `/reports` charts/breakdowns + add date filters, abandoned/unanswered calls, outbound calls, campaign outcomes, recurring issues, KB gaps (keep CSV + printable); verify dark/light contrast; fix tablet/mobile overflow. |
| **Step 9** | **Full End-to-End Verification & SOW §6 Acceptance** | Steps 3–8 | Full `pytest` suite (tenant isolation, RBAC matrix, **SOW §6 acceptance tests**: unknown-question escalation, failed-transfer auto-ticket, report-vs-raw-data reconciliation, 10 concurrent calls test, backup + restore test) + Playwright walkthrough + `platform_owner` regression check. |

### Risks & Mitigations
- **Risk 1: Splitting `agent_workspace.html` breaks existing WebSocket/softphone flows.** *Mitigation:* Keep `/api/v1/workspace/ws` and `simulated_call.html` intact; extract shared JS helpers cleanly and test `/softphone` + `/queues` in Step 6.
- **Risk 2: Light theme contrast issues on Chart.js or status badges.** *Mitigation:* Use CSS variables for all chart/badge colors and verify both themes in Step 8.
- **Risk 3: `seed.py` accidentally mutates `platform_owner` or existing orgs.** *Mitigation:* Backup DB first in Step 3; use non-destructive upsert that only adds/updates `CityCare Hospital` and `QuickBank` and never deletes existing orgs or modifies `platform_owner`.

---

## 10. Items Flagged for Your Approval

1. **Proposed Light Theme Palette** (Section 3.3 — `#f8f9fb` background, `#ffffff` card, `#141720` foreground, `#189670` primary teal).
2. **Database & Seed Strategy** (Section 5 — Alembic `008`–`010`, hiding existing orgs from `/app` via `show_in_demo_switcher=False`, seeding clean `CityCare Hospital` & `QuickBank` data).
3. **Demo Mode Gating** (`DEMO_MODE=true` enables `/app` & `POST /api/v1/auth/demo-login`; `DEMO_MODE=false` disables them and leaves `/login` + `/platform/login`).

**Stopping here for your review and approval before Step 3.**

