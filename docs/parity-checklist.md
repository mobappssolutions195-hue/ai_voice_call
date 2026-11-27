# Helix Base44 Parity Checklist

Updated after each step (Steps 4–9).

| Route | Page | Sidebar Item(s) | Key Buttons / Actions | Columns / Key Sections | Role Access | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `/` | Landing (`landing.html`) | — | `Enter the demo workspace`, `Standard sign in` | Hero (`Every call answered. Every tenant kept apart.`) | Public (`DEMO_MODE=true`) | **Done** |
| `/app` | Demo Identity Switcher (`demo_switcher.html`) | — | Persona cards, `Continue`, `Email sign in` | CityCare Hospital (4), QuickBank (4) | Public (`DEMO_MODE=true`, no `platform_owner`) | **Done** |
| `/dashboard` | Dashboard | `Dashboard` (OVERVIEW / LIVE) | Quick links, `Queue monitor` | 8 KPI cards, `Recent conversations`, `Latest tickets` | `org_admin`, `supervisor` | **Done** (Step 6) |
| `/reports` | Reports | `Reports` (OVERVIEW / RECORDS) | Date filter, CSV export, Printable report | Base44 4 KPIs + 7-day chart + 4 breakdowns for `org_admin`; existing view preserved for `supervisor`/`platform_owner` | `org_admin`, `supervisor` | **Done** (Step 7 `org_admin`) |
| `/queues` | Supervisor Monitor | `Queue monitor` (OVERVIEW / LIVE) | `Run SLA sweep`, `Take over`, `Save policy`, `Reschedule` (appointment slot for `org_admin`) | Calls, Waiting convs, Escalated/breached (`▲ Xm over` danger cards for `org_admin`), Agents, SLA targets | `org_admin`, `supervisor` | **Done** (Step 6 + Step 7 `org_admin` reschedule) |
| `/softphone` | Softphone | `Softphone` (WORKSPACE) | `Taking calls` / `Off duty` toggle | Waiting for a human, Calls in progress | `agent` | **Done** (Step 6, untouched staff flow) |
| `/tickets` & `/tickets/:id` | Tickets & Detail | `Tickets` (SUPPORT / RECORDS) | Status tabs (8), Priority/Category/`Breached only` filters, Add note, Reassign | `Reference`, `Subject`, `Customer`, `Category`, `Priority`, `Status`, `Owner`, `SLA` | `org_admin`, `supervisor`, `agent` | **Done** (Step 6) |
| `/customers` | Customers | `Customers` (SUPPORT / RECORDS) | `New customer`, `Edit` (`org_admin`), search, `AVAILABLE`/`BLOCKED` toggle | `Customer` (avatar), `Phone`, `Language`, `Consent`, `Tickets`, `Notes` | `org_admin`, `supervisor`, `agent` | **Done** (Step 6 + Step 7 `org_admin` edit) |
| `/calls` | Call History | `Call history` (SUPPORT / RECORDS) | Outcome filter | `Started`, `Customer`, `Channel`, `Outcome`, `Duration`, `AI min`, `Recording`, `Agent`, `Ticket` | `org_admin`, `supervisor` | **Done** (Step 6) |
| `/chat` | Web Chatbot | `Web chatbot` (CHANNELS) | `New session`, `Start a chat session`, links to AI behaviour & KB | Grounded chat session, guarantees | `org_admin` | **Done** (Step 7) |
| `/widget` | Web Widget | `Web widget` (CHANNELS) | `Save settings`, `Copy`, live preview test, team reply | Settings form, Embed snippet, Live preview, Website conversations | `org_admin` | **Done** (Step 7) |
| `/whatsapp` | WhatsApp Inbox | `WhatsApp` / `WhatsApp inbox` | `Hand back to AI`, Approved template selector, `Deliver` (webhook simulator) | 24h window badge (`template only` / `24h window open`), Threads, Messages, Simulator | `org_admin`, `agent` | **Done** (Step 7 `org_admin` + inbox) |
| `/templates` | Templates & Consent | `Templates & consent` (CHANNELS) | `New template`, `Approve`, `Opt out`/`Opt in` | Message templates, per-number voice/WhatsApp consent | `org_admin` | **Done** (Step 7) |
| `/campaigns` | Campaigns | `Campaigns` (CHANNELS) | `New campaign`, `Contacts`, `Report`, `Run` | Base44 campaign cards, script preview, stats, contact chips | `org_admin` | **Done** (Step 7) |
| `/knowledge` | Knowledge Base | `Knowledge base` (CONFIGURE) | `Upload document`, `New answer`, `Publish`/`Unpublish`, `Edit`, `Delete`, `Answer it`, `Dismiss` | Published/Draft KB items, Unanswered questions | `org_admin` | **Done** (Step 7) |
| `/routing` | Call Routing | `Call routing` (CONFIGURE) | Add/toggle/delete queue, Add/delete IVR, Add/delete holiday, Save voicemail | Queues, IVR `0`–`3`, Holidays, Voicemail, How a call is routed | `org_admin` | **Done** (Step 7) |
| `/ai-behaviour` | AI Behaviour | `AI behaviour` (CONFIGURE) | `Save changes`, `Run tests` | Greeting, tone, thresholds, sensitive keywords, retention, Grounding rules, Escalation triggers, Engine self-test | `org_admin` | **Done** (Step 7) |
| `/team` | Team | `Team` (CONFIGURE) | `Add member`, `Edit`, availability dropdown | Members, roles, availability, open tickets, 2FA policy, Role permissions | `org_admin` | **Done** (Step 7) |
| `/audit` | Audit Log | `Audit log` (CONFIGURE) | Chronological view (`N entries`) | `When`, `Action`, `Actor`, `Entity`, `Detail` | `org_admin` | **Done** (Step 7) |
| `/platform-owner` | Platform Owner Console | Platform Owner nav | Existing superadmin console | Keep as is | `platform_owner` | **Keep As Is** |
