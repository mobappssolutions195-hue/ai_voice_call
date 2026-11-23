# Real Browser Demo Recording Walkthrough

**Resolution:** 1280x720 HD  
**Duration:** 01:25 (85.3s, ~2133 frames @ 25.0 fps)  
**Codec:** Universal H.264 (avc1) / MP4  
**Method:** Playwright Browser Screen Recording (`record_video: 1280x720`) on live application  
**File:** `demo_recording/demo_walkthrough.mp4`

---

## Recorded Walkthrough Steps

| Step | Timestamp | Flow / Action | On-Screen Live Result |
|------|-----------|---------------|-----------------------|
| **Step 1** | `00:00` | **Platform Owner Console** | Login as Platform Owner -> Console showing multi-tenant health, quotas & billing |
| **Step 2** | `00:07` | **Bank Admin Reports & Analytics + CSV Export** | Login as Bank Admin -> Comprehensive analytics KPIs, charts & CSV export |
| **Step 3** | `00:17` | **Bank Agent Workspace & Live Queue** | Login as Bank Agent -> Omnichannel contact center workspace & ticket panel |
| **Step 4** | `00:22` | **Role-Based Route Guard (Access Denied)** | Agent attempts direct access to /platform-owner -> Access denied & redirected |
| **Step 5** | `00:27` | **Voice Call Simulation - Grounded In-KB Answer** | Customer calls -> Asks branch opening hours -> AI answers grounded from KB |
| **Step 6** | `00:39` | **AI Guardrail - Escalation & Auto-Ticket Creation** | Out-of-KB inquiry -> AI refuses to invent, escalates & creates case in agent queue |
| **Step 7** | `00:51` | **Embeddable Web Chatbot Widget** | Customer visits web portal -> Interacts with embedded AI assistant widget |
| **Step 8** | `01:01` | **Outbound Campaign Dispatch & Compliance** | Admin launches outbound campaign -> One dialed, opted-out contact strictly skipped |
| **Step 9** | `01:12` | **Strict Multi-Tenant Data Isolation** | Login as Clinic Admin -> Only Clinic data & queues visible; Bank data completely isolated |

---

### Verification of Recorded Live Elements
1. **No Fake Overlays or Mock Data**: All metrics, call outcomes, ticket categories, and database IDs come directly from the running FastAPI + SQLite service and real `seed.py` entities.
2. **Role Route Enforcement**: Immediate 403 / alert and redirect when the Bank Agent role attempts to load `/platform-owner` directly.
3. **AI Guardrails**: High confidence answer for verified knowledge base opening hours; automatic low confidence (<0.70) refusal, escalation, and ticket generation for 'weather in Paris'.
4. **Outbound Compliance**: Opted-out contact is strictly skipped with status badge verification.
5. **Multi-Tenant Isolation**: HealthFirst Clinic Admin sees only Clinic tickets, departments, and queue items.