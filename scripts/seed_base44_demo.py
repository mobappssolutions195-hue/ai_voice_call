#!/usr/bin/env python3
"""
Idempotent seed script for Base44 demo organisations:
- CityCare Hospital (slug: citycare-hospital)
- QuickBank (slug: quickbank)

Rules:
- Never modifies or deletes existing organisations (e.g. Meridian Trust Bank, HealthFirst Medical Clinic).
- Never touches platform_owner.
- Sets show_in_demo_switcher=True ONLY for CityCare Hospital and QuickBank.
- Clean, domain-consistent data; running twice creates 0 duplicate rows.
"""
import os
import sys
import uuid
from datetime import datetime, timezone, timedelta

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from sqlalchemy.orm import Session
from app.core.database import SessionLocal
from app.core.security import get_password_hash
from app.models.organisation import Organisation, OrganisationStatus
from app.models.department import Department
from app.models.user import User, UserRole, AgentPresenceStatus
from app.models.customer import Customer, CustomerConsentStatus
from app.models.routing import RoutingQueue, IVROption
from app.models.knowledge_base import KBCategory, FAQItem, UnansweredQuestion, KBWorkflowStatus
from app.models.ticket import Ticket, TicketComment, TicketAuditLog, TicketStatus, TicketPriority, IssueCategory
from app.models.call import CallSession, CallDirection, CallStatus, CallOutcome
from app.models.chat import ChatSession, ChatMessage, ChatSessionStatus, MessageSender
from app.models.whatsapp_template import WhatsAppTemplate
from app.models.campaign import Campaign, CampaignContact, TenantOptOut, CampaignStatus, ChannelType, ContactStatus


def _get_or_create_org(db: Session, cfg: dict) -> Organisation:
    org = db.query(Organisation).filter(Organisation.slug == cfg["slug"]).first()
    if org:
        if not org.show_in_demo_switcher:
            org.show_in_demo_switcher = True
        return org
    org = Organisation(
        id=str(uuid.uuid4()),
        name=cfg["name"],
        slug=cfg["slug"],
        status=OrganisationStatus.ACTIVE.value,
        is_active=True,
        show_in_demo_switcher=True,
        timezone="Asia/Kolkata",
        branding=cfg["widget_settings"],
        business_hours={"mon_sat": cfg["hours"]},
        phone_numbers=[cfg["phone"]],
        languages=["English", "Hindi"],
        ai_voice_id="aura-asteria-en",
        enabled_channels=["voice", "chat", "whatsapp", "campaigns"],
        call_settings={
            "greeting_text": cfg["ai_behaviour"]["greeting"],
            "recording_enabled": True,
            "transfer_number": cfg["phone"],
            "max_call_duration_seconds": 900,
            "silence_timeout_seconds": 10,
            "language_default": "en",
        },
        holidays=cfg["holidays"],
        sla_policy={
            "urgent": 30,
            "high": 120,
            "normal": 480,
            "low": 1440,
            "auto_escalate_breached": True,
        },
        ai_behaviour=cfg["ai_behaviour"],
        voicemail_message=cfg["voicemail_message"],
    )
    db.add(org)
    db.flush()
    return org


def _seed_org_data(db: Session, cfg: dict) -> None:
    now = datetime.now(timezone.utc)
    org = _get_or_create_org(db, cfg)
    pw_hash = get_password_hash("DemoPass123!")

    # 1. Departments
    dept_map = {}
    for dname, ddesc in cfg["departments"]:
        dept = db.query(Department).filter(
            Department.organisation_id == org.id, Department.name == dname
        ).first()
        if not dept:
            dept = Department(id=str(uuid.uuid4()), organisation_id=org.id, name=dname, description=ddesc)
            db.add(dept)
            db.flush()
        dept_map[dname] = dept

    # 2. Personas (4 per org)
    user_map = {}
    for u in cfg["users"]:
        user = db.query(User).filter(User.email == u["email"]).first()
        if not user:
            user = User(
                id=str(uuid.uuid4()),
                email=u["email"],
                hashed_password=pw_hash,
                full_name=u["full_name"],
                role=u["role"],
                is_active=True,
                must_change_password=False,
                presence_status=u["presence"],
                work_channels=["voice", "chat", "whatsapp"],
                permissions={"title": u["title"]},
                organisation_id=org.id,
                department_id=dept_map[u["dept"]].id,
            )
            db.add(user)
            db.flush()
        user_map[u["full_name"]] = user

    # 3. Routing Queues & IVR Options (0-3)
    queue_map = {}
    for qname, dname, sla in cfg["queues"]:
        q = db.query(RoutingQueue).filter(
            RoutingQueue.organisation_id == org.id, RoutingQueue.name == qname
        ).first()
        if not q:
            q = RoutingQueue(
                id=str(uuid.uuid4()),
                organisation_id=org.id,
                name=qname,
                department_id=dept_map[dname].id,
                sla_minutes=sla,
                is_active=True,
            )
            db.add(q)
            db.flush()
        queue_map[qname] = q

    for digit, label, target_type, target_q in cfg["ivr"]:
        ivr = db.query(IVROption).filter(
            IVROption.organisation_id == org.id, IVROption.digit == digit
        ).first()
        if not ivr:
            db.add(IVROption(
                id=str(uuid.uuid4()),
                organisation_id=org.id,
                digit=digit,
                label=label,
                target_type=target_type,
                target_queue_id=queue_map[target_q].id if target_q else None,
            ))

    # 4. Customers
    cust_map = {}
    for c in cfg["customers"]:
        cust = db.query(Customer).filter(
            Customer.organisation_id == org.id, Customer.phone == c["phone"]
        ).first()
        if not cust:
            cust = Customer(
                id=str(uuid.uuid4()),
                organisation_id=org.id,
                full_name=c["full_name"],
                email=c["email"],
                phone=c["phone"],
                language=c["language"],
                consent_status=c["consent"],
                notes=c["notes"],
            )
            db.add(cust)
            db.flush()
        cust_map[c["full_name"]] = cust

    # 5. KB Categories, FAQs (Published + Draft), Unanswered Questions
    cat_map = {}
    for cname in cfg["kb_categories"]:
        cat = db.query(KBCategory).filter(
            KBCategory.organisation_id == org.id, KBCategory.name == cname
        ).first()
        if not cat:
            cat_slug = cname.lower().replace(" ", "-")
            cat = KBCategory(id=str(uuid.uuid4()), organisation_id=org.id, name=cname, slug=cat_slug, description=f"{cname} knowledge")
            db.add(cat)
            db.flush()
        cat_map[cname] = cat

    from app.models.knowledge_base import DocumentChunk
    from app.services.kb_service import KnowledgeBaseService
    for q_text, ans_text, cname, status in cfg["faqs"]:
        faq = db.query(FAQItem).filter(
            FAQItem.organisation_id == org.id, FAQItem.question == q_text
        ).first()
        if not faq:
            faq = FAQItem(
                id=str(uuid.uuid4()),
                organisation_id=org.id,
                category_id=cat_map[cname].id,
                category=cname,
                question=q_text,
                answer=ans_text,
                status=status,
                is_published=(status == KBWorkflowStatus.PUBLISHED.value),
            )
            db.add(faq)
            db.flush()
        elif status == KBWorkflowStatus.PUBLISHED.value and not faq.is_published:
            faq.is_published = True
        if faq.is_published:
            has_chunk = db.query(DocumentChunk).filter(DocumentChunk.faq_id == faq.id, DocumentChunk.is_active == True).first()
            if not has_chunk:
                KnowledgeBaseService._embed_faq_chunk(db, faq)

    for uq_text, uq_channel in cfg["unanswered"]:
        uq = db.query(UnansweredQuestion).filter(
            UnansweredQuestion.organisation_id == org.id, UnansweredQuestion.question == uq_text
        ).first()
        if not uq:
            db.add(UnansweredQuestion(
                id=str(uuid.uuid4()),
                organisation_id=org.id,
                question=uq_text,
                channel=uq_channel,
                status="unresolved",
            ))

    # 6. Tickets across all 7 statuses (with SLA-breached escalated tickets)
    ticket_map = {}
    for t in cfg["tickets"]:
        tkt = db.query(Ticket).filter(
            Ticket.organisation_id == org.id, Ticket.ticket_number == t["number"]
        ).first()
        if not tkt:
            cust = cust_map[t["customer"]]
            agent = user_map[t["agent"]]
            breached = t.get("breached", False)
            tkt = Ticket(
                id=str(uuid.uuid4()),
                organisation_id=org.id,
                ticket_number=t["number"],
                customer_id=cust.id,
                customer_name=cust.full_name,
                customer_phone=cust.phone,
                customer_email=cust.email,
                category=t["category"],
                priority=t["priority"],
                status=t["status"],
                subject=t["subject"],
                description=t["description"],
                assigned_to_id=agent.id,
                department_id=dept_map[t["dept"]].id,
                sla_due_date=(now - timedelta(hours=4)) if breached else (now + timedelta(hours=8)),
                is_escalated=(t["status"] == TicketStatus.ESCALATED.value or breached),
                escalation_reason="SLA breached — auto-escalated" if breached else None,
                escalated_at=(now - timedelta(hours=2)) if breached else None,
                source_channel=t["channel"],
            )
            db.add(tkt)
            db.flush()
            db.add(TicketComment(
                id=str(uuid.uuid4()),
                organisation_id=org.id,
                ticket_id=tkt.id,
                author_id=agent.id,
                author_name=agent.full_name,
                content=f"Initial triage logged for {t['number']}.",
                is_internal=True,
            ))
            db.add(TicketAuditLog(
                id=str(uuid.uuid4()),
                organisation_id=org.id,
                ticket_id=tkt.id,
                actor_id=agent.id,
                actor_name=agent.full_name,
                action="ticket.created",
                new_value=t["status"],
            ))
        ticket_map[t["number"]] = tkt

    # 7. Call Sessions (consistent durations for clean avg_handle)
    for cs in cfg["calls"]:
        existing_cs = db.query(CallSession).filter(CallSession.call_sid == cs["sid"]).first()
        if not existing_cs:
            cust = cust_map[cs["customer"]]
            agent = user_map[cs["agent"]] if cs.get("agent") else None
            tkt = ticket_map.get(cs.get("ticket"))
            db.add(CallSession(
                id=str(uuid.uuid4()),
                organisation_id=org.id,
                call_sid=cs["sid"],
                direction=CallDirection.INBOUND.value,
                caller_number=cust.phone,
                customer_id=cust.id,
                customer_name=cust.full_name,
                callee_number=cfg["phone"],
                status=CallStatus.COMPLETED.value,
                outcome=cs["outcome"],
                ai_handled=(cs["outcome"] == CallOutcome.AI_RESOLVED.value),
                department_id=dept_map[cs["dept"]].id,
                transferred_to_agent_id=agent.id if agent else None,
                ticket_id=tkt.id if tkt else None,
                ticket_number=tkt.ticket_number if tkt else None,
                duration_seconds=cs["duration"],
                ai_latency_ms=1180.0,
                transcript_summary=cs["summary"],
                full_transcript=cs["transcript"],
            ))

    # 8. Web Chat & WhatsApp Threads (domain-consistent)
    for ch in cfg["chats"]:
        existing_ch = db.query(ChatSession).filter(ChatSession.session_token == ch["token"]).first()
        if not existing_ch:
            cust = cust_map[ch["customer"]]
            agent = user_map[ch["agent"]] if ch.get("agent") else None
            tkt = ticket_map.get(ch.get("ticket"))
            sess = ChatSession(
                id=str(uuid.uuid4()),
                organisation_id=org.id,
                session_token=ch["token"],
                customer_id=cust.id,
                customer_name=cust.full_name,
                customer_phone=cust.phone,
                channel=ch["channel"],
                status=ch["status"],
                department_id=dept_map[ch["dept"]].id,
                assigned_agent_id=agent.id if agent else None,
                is_queued=(ch["status"] == ChatSessionStatus.ESCALATED.value),
                queue_entered_at=(now - timedelta(minutes=25)) if ch["status"] == ChatSessionStatus.ESCALATED.value else None,
                last_customer_message_at=now - timedelta(minutes=15),
                ticket_id=tkt.id if tkt else None,
                ticket_number=tkt.ticket_number if tkt else None,
            )
            db.add(sess)
            db.flush()
            for sender, msg_text in ch["messages"]:
                db.add(ChatMessage(
                    id=str(uuid.uuid4()),
                    organisation_id=org.id,
                    session_id=sess.id,
                    sender=sender,
                    content=msg_text,
                    confidence_score=0.92 if sender == MessageSender.AI.value else None,
                ))

    # 9. Approved WhatsApp Templates
    tpl_map = {}
    for tpl in cfg["templates"]:
        existing_tpl = db.query(WhatsAppTemplate).filter(
            WhatsAppTemplate.organisation_id == org.id, WhatsAppTemplate.name == tpl["name"]
        ).first()
        if not existing_tpl:
            existing_tpl = WhatsAppTemplate(
                id=str(uuid.uuid4()),
                organisation_id=org.id,
                name=tpl["name"],
                category="UTILITY",
                status="APPROVED",
                body=tpl["body"],
                language="en",
            )
            db.add(existing_tpl)
            db.flush()
        tpl_map[tpl["name"]] = existing_tpl

    # 10. Per-channel Consent Records (single source of truth: tenant_opt_outs)
    for cname, cust in cust_map.items():
        opted_in = cust.consent_status == CustomerConsentStatus.AVAILABLE.value
        for channel in ("voice", "whatsapp"):
            existing_opt = db.query(TenantOptOut).filter(
                TenantOptOut.organisation_id == org.id,
                TenantOptOut.phone_number == cust.phone,
                TenantOptOut.channel == channel,
            ).first()
            if not existing_opt:
                db.add(TenantOptOut(
                    id=str(uuid.uuid4()),
                    organisation_id=org.id,
                    phone_number=cust.phone,
                    channel=channel,
                    opted_in=opted_in,
                    customer_id=cust.id,
                    reason="Seeded consent preference" if opted_in else "Customer opted out",
                ))

    # 11. One Draft Campaign per org
    camp_cfg = cfg["campaign"]
    existing_camp = db.query(Campaign).filter(
        Campaign.organisation_id == org.id, Campaign.name == camp_cfg["name"]
    ).first()
    if not existing_camp:
        tpl = tpl_map[camp_cfg["template_name"]]
        camp = Campaign(
            id=str(uuid.uuid4()),
            organisation_id=org.id,
            name=camp_cfg["name"],
            channel=ChannelType.WHATSAPP.value,
            status=CampaignStatus.DRAFT.value,
            script_template=tpl.body,
            whatsapp_template_name=tpl.name,
            template_id=tpl.id,
            calling_hours_start=cfg["ai_behaviour"]["calling_hours_start"],
            calling_hours_end=cfg["ai_behaviour"]["calling_hours_end"],
            timezone="Asia/Kolkata",
            max_retries=2,
            retry_interval_minutes=60,
            daily_limit=200,
            total_contacts=len(cust_map),
        )
        db.add(camp)
        db.flush()
        for cust in cust_map.values():
            db.add(CampaignContact(
                id=str(uuid.uuid4()),
                organisation_id=org.id,
                campaign_id=camp.id,
                phone_number=cust.phone,
                contact_name=cust.full_name,
                email=cust.email,
                has_opted_out=(cust.consent_status == CustomerConsentStatus.BLOCKED.value),
                consent_given=(cust.consent_status == CustomerConsentStatus.AVAILABLE.value),
                status=ContactStatus.PENDING.value,
            ))


CITYCARE_CONFIG = {
    "name": "CityCare Hospital",
    "slug": "citycare-hospital",
    "phone": "+91 80 4100 1000",
    "hours": "08:00-20:00",
    "holidays": [{"name": "Republic Day", "date": "2026-01-26"}],
    "widget_settings": {
        "display_name": "CityCare Hospital",
        "primary_color": "#0f766e",
        "allowed_website": "https://citycare.demo",
        "welcome_message": "Welcome to CityCare Hospital. How can we assist with appointments, reports, or billing today?",
        "enabled": True,
    },
    "ai_behaviour": {
        "greeting": "Welcome to CityCare Hospital. I can help with appointments, lab reports, and billing.",
        "tone": "Friendly",
        "escalate_after_failures": 2,
        "fallback_message": "I will connect you with a CityCare patient support specialist.",
        "sensitive_keywords": ["emergency", "chest pain", "bleeding", "accident", "suicide"],
        "use_customer_history": True,
        "recording_retention_days": 30,
        "daily_outbound_limit": 400,
        "calling_hours_start": "08:00",
        "calling_hours_end": "20:00",
    },
    "voicemail_message": "Thank you for calling CityCare Hospital. Our front office is currently closed. Please leave your name and number.",
    "departments": [
        ("Front office", "Appointments and patient desk"),
        ("Finance", "Billing and cashless insurance"),
        ("Emergency", "Urgent clinical triage"),
    ],
    "users": [
        {"email": "ananya.rao@citycare.demo", "full_name": "Dr. Ananya Rao", "role": UserRole.ORG_ADMIN.value, "title": "Head of patient experience", "dept": "Front office", "presence": AgentPresenceStatus.OFFLINE.value},
        {"email": "vikram.shetty@citycare.demo", "full_name": "Vikram Shetty", "role": UserRole.SUPERVISOR.value, "title": "Front office supervisor", "dept": "Front office", "presence": AgentPresenceStatus.OFFLINE.value},
        {"email": "priya.nair@citycare.demo", "full_name": "Priya Nair", "role": UserRole.AGENT.value, "title": "Patient support agent", "dept": "Front office", "presence": AgentPresenceStatus.AVAILABLE.value},
        {"email": "rahul.menon@citycare.demo", "full_name": "Rahul Menon", "role": UserRole.AGENT.value, "title": "Patient support agent", "dept": "Finance", "presence": AgentPresenceStatus.AVAILABLE.value},
    ],
    "queues": [
        ("Appointments", "Front office", 10),
        ("Billing & insurance", "Finance", 30),
        ("Emergency desk", "Emergency", 3),
    ],
    "ivr": [
        ("0", "Talk to the AI assistant", "ai_assistant", None),
        ("1", "Appointments", "queue", "Appointments"),
        ("2", "Lab reports & billing", "queue", "Billing & insurance"),
        ("3", "Emergency desk", "queue", "Emergency desk"),
    ],
    "customers": [
        {"full_name": "Meera Iyer", "email": "meera.iyer@example.com", "phone": "+91 98111 11001", "language": "English", "consent": "AVAILABLE", "notes": "Cardiology outpatient."},
        {"full_name": "Arjun Kapoor", "email": "arjun.kapoor@example.com", "phone": "+91 98111 11002", "language": "English", "consent": "AVAILABLE", "notes": "Cancelled MRI refund pending."},
        {"full_name": "Sunita Devi", "email": "sunita.devi@example.com", "phone": "+91 98111 11003", "language": "Hindi", "consent": "AVAILABLE", "notes": "Requested discharge summary."},
        {"full_name": "Farhan Ali", "email": "farhan.ali@example.com", "phone": "+91 98111 11004", "language": "English", "consent": "AVAILABLE", "notes": "Duplicate consultation billing."},
        {"full_name": "Kavya Reddy", "email": "kavya.reddy@example.com", "phone": "+91 98111 11005", "language": "English", "consent": "BLOCKED", "notes": "Opted out of outbound reminders."},
        {"full_name": "Rohit Sharma", "email": "rohit.sharma@example.com", "phone": "+91 98111 11006", "language": "English", "consent": "AVAILABLE", "notes": "Annual health checkup inquiry."},
    ],
    "kb_categories": ["Appointments", "OPD", "Lab Reports", "Billing", "Packages"],
    "faqs": [
        ("How do I reschedule an appointment?", "You can reschedule up to 4 hours before your slot via our web chat or by calling +91 80 4100 1000.", "Appointments", KBWorkflowStatus.PUBLISHED.value),
        ("What are the OPD timings?", "Outpatient departments are open Monday to Saturday from 8:00 AM to 8:00 PM.", "OPD", KBWorkflowStatus.PUBLISHED.value),
        ("When will my lab report be ready?", "Routine blood test reports are ready within 6 hours; MRI and CT reports take 24 hours.", "Lab Reports", KBWorkflowStatus.PUBLISHED.value),
        ("Do you accept cashless insurance?", "Yes, CityCare Hospital supports cashless claims with all major TPA and health insurers.", "Billing", KBWorkflowStatus.PUBLISHED.value),
        ("What does the annual health checkup cost?", "Draft package pricing is under review for Q4.", "Packages", KBWorkflowStatus.DRAFT.value),
    ],
    "unanswered": [
        ("Do you offer home blood sample collection on Sundays?", "voice"),
        ("Can I get a wheelchair at Gate 2?", "web"),
    ],
    "tickets": [
        {"number": "TKT-CCH-1001", "customer": "Meera Iyer", "agent": "Priya Nair", "dept": "Front office", "category": "Appointments", "priority": TicketPriority.MEDIUM.value, "status": TicketStatus.ESCALATED.value, "breached": True, "channel": "whatsapp", "subject": "Reschedule tomorrow's cardiology appointment", "description": "Patient wants to move 10:00 AM slot to afternoon."},
        {"number": "TKT-CCH-1002", "customer": "Arjun Kapoor", "agent": "Rahul Menon", "dept": "Finance", "category": "Billing", "priority": TicketPriority.HIGH.value, "status": TicketStatus.ESCALATED.value, "breached": True, "channel": "voice", "subject": "Refund not received for cancelled scan", "description": "Cancelled MRI 5 days ago; refund pending."},
        {"number": "TKT-CCH-1003", "customer": "Sunita Devi", "agent": "Priya Nair", "dept": "Front office", "category": "Records", "priority": TicketPriority.LOW.value, "status": TicketStatus.RESOLVED.value, "breached": False, "channel": "whatsapp", "subject": "Discharge summary copy requested", "description": "Sent PDF discharge summary to registered email."},
        {"number": "TKT-CCH-1004", "customer": "Farhan Ali", "agent": "Rahul Menon", "dept": "Finance", "category": "Billing", "priority": TicketPriority.URGENT.value, "status": TicketStatus.CLOSED.value, "breached": False, "channel": "voice", "subject": "Duplicate charge on consultation", "description": "Duplicate POS charge reversed."},
        {"number": "TKT-CCH-1005", "customer": "Rohit Sharma", "agent": "Priya Nair", "dept": "Front office", "category": "Appointments", "priority": TicketPriority.MEDIUM.value, "status": TicketStatus.NEW.value, "breached": False, "channel": "web", "subject": "New appointment for executive checkup", "description": "Requested Saturday morning slot."},
        {"number": "TKT-CCH-1006", "customer": "Meera Iyer", "agent": "Priya Nair", "dept": "Front office", "category": "Lab Reports", "priority": TicketPriority.MEDIUM.value, "status": TicketStatus.OPEN.value, "breached": False, "channel": "web", "subject": "ECG report portal access", "description": "Needs link to download ECG report."},
        {"number": "TKT-CCH-1007", "customer": "Arjun Kapoor", "agent": "Rahul Menon", "dept": "Finance", "category": "Billing", "priority": TicketPriority.HIGH.value, "status": TicketStatus.ASSIGNED.value, "breached": False, "channel": "voice", "subject": "Insurance pre-auth status check", "description": "Assigned to Finance billing desk."},
        {"number": "TKT-CCH-1008", "customer": "Sunita Devi", "agent": "Priya Nair", "dept": "Front office", "category": "Complaint", "priority": TicketPriority.LOW.value, "status": TicketStatus.PENDING_CUSTOMER.value, "breached": False, "channel": "whatsapp", "subject": "Pharmacy bill GST breakdown", "description": "Waiting for patient to confirm invoice number."},
    ],
    "calls": [
        {"sid": "CCH-CALL-001", "customer": "Arjun Kapoor", "agent": "Rahul Menon", "dept": "Finance", "ticket": "TKT-CCH-1002", "outcome": CallOutcome.TRANSFERRED.value, "duration": 240, "summary": "Caller inquired about MRI refund status.", "transcript": "Customer: Where is my MRI refund? AI: Connecting you to Finance."},
        {"sid": "CCH-CALL-002", "customer": "Rohit Sharma", "agent": None, "dept": "Front office", "ticket": None, "outcome": CallOutcome.AI_RESOLVED.value, "duration": 120, "summary": "Answered OPD timings via KB.", "transcript": "Customer: What are OPD timings? AI: 8 AM to 8 PM Monday to Saturday."},
    ],
    "chats": [
        {"token": "cch-wa-meera", "customer": "Meera Iyer", "agent": "Priya Nair", "dept": "Front office", "ticket": "TKT-CCH-1001", "channel": "whatsapp", "status": ChatSessionStatus.ESCALATED.value, "messages": [("customer", "Hi, I need to reschedule my cardiology appointment tomorrow morning."), ("ai", "Connecting you to our Front office team to reschedule your slot.")]},
        {"token": "cch-web-rohit", "customer": "Rohit Sharma", "agent": None, "dept": "Front office", "ticket": "TKT-CCH-1005", "channel": "web", "status": ChatSessionStatus.ACTIVE.value, "messages": [("customer", "Do you accept cashless insurance?"), ("ai", "Yes, CityCare Hospital supports cashless claims with all major TPA and health insurers.")]},
    ],
    "templates": [
        {"name": "appointment_reminder", "body": "Hello {{name}}, this is a reminder for your CityCare Hospital appointment on {{date}}."},
        {"name": "report_ready", "body": "Hi {{name}}, your CityCare Hospital lab report is now ready for download."},
    ],
    "campaign": {"name": "CityCare Hospital · appointment_reminder", "template_name": "appointment_reminder"},
}


QUICKBANK_CONFIG = {
    "name": "QuickBank",
    "slug": "quickbank",
    "phone": "+91 80 4200 2000",
    "hours": "09:30-18:00",
    "holidays": [{"name": "Diwali", "date": "2026-11-08"}],
    "widget_settings": {
        "display_name": "QuickBank",
        "primary_color": "#1d4ed8",
        "allowed_website": "https://quickbank.demo",
        "welcome_message": "Welcome to QuickBank. I can help with cards, UPI limits, deposits and branch services. How may I assist you today?",
        "enabled": True,
    },
    "ai_behaviour": {
        "greeting": "Welcome to QuickBank. I can help with cards, UPI limits, deposits and branch services. How may I assist you today?",
        "tone": "Friendly",
        "escalate_after_failures": 2,
        "fallback_message": "Let me transfer you to a QuickBank specialist.",
        "sensitive_keywords": ["fraud", "unauthorised", "stolen", "legal notice", "ombudsman"],
        "use_customer_history": True,
        "recording_retention_days": 45,
        "daily_outbound_limit": 250,
        "calling_hours_start": "09:30",
        "calling_hours_end": "18:00",
    },
    "voicemail_message": "Thank you for calling QuickBank. We are closed right now. Please leave your name and number after the tone and we will call you back.",
    "departments": [
        ("Retail operations", "Cards and UPI support"),
        ("Branch banking", "Deposits and branch accounts"),
        ("Risk", "Fraud and disputed transactions"),
    ],
    "users": [
        {"email": "nikhil.bansal@quickbank.demo", "full_name": "Nikhil Bansal", "role": UserRole.ORG_ADMIN.value, "title": "Head of contact centre", "dept": "Retail operations", "presence": AgentPresenceStatus.OFFLINE.value},
        {"email": "shreya.deshmukh@quickbank.demo", "full_name": "Shreya Deshmukh", "role": UserRole.SUPERVISOR.value, "title": "Operations supervisor", "dept": "Retail operations", "presence": AgentPresenceStatus.OFFLINE.value},
        {"email": "divya.pillai@quickbank.demo", "full_name": "Divya Pillai", "role": UserRole.AGENT.value, "title": "Deposits agent", "dept": "Branch banking", "presence": AgentPresenceStatus.BUSY.value},
        {"email": "imran.qureshi@quickbank.demo", "full_name": "Imran Qureshi", "role": UserRole.AGENT.value, "title": "Card support agent", "dept": "Retail operations", "presence": AgentPresenceStatus.AVAILABLE.value},
    ],
    "queues": [
        ("Cards & UPI", "Retail operations", 8),
        ("Deposits", "Branch banking", 20),
        ("Fraud desk", "Risk", 5),
    ],
    "ivr": [
        ("0", "Talk to the assistant", "ai_assistant", None),
        ("1", "Cards & UPI", "queue", "Cards & UPI"),
        ("2", "Deposits", "queue", "Deposits"),
        ("3", "Fraud desk", "queue", "Fraud desk"),
    ],
    "customers": [
        {"full_name": "Ramesh Gupta", "email": "ramesh.gupta@example.com", "phone": "+91 99001 22331", "language": "Hinglish", "consent": "AVAILABLE", "notes": "Salary account, 6 years."},
        {"full_name": "Aisha Khan", "email": "aisha.khan@example.com", "phone": "+91 99001 22332", "language": "English", "consent": "AVAILABLE", "notes": "Home loan customer."},
        {"full_name": "Deepak Joshi", "email": "deepak.joshi@example.com", "phone": "+91 99001 22333", "language": "English", "consent": "AVAILABLE", "notes": "Senior citizen, FD renewal due."},
        {"full_name": "Neha Kulkarni", "email": "neha.kulkarni@example.com", "phone": "+91 99001 22334", "language": "Hinglish", "consent": "BLOCKED", "notes": "Opted out of promotional calls."},
        {"full_name": "Sanjay Verma", "email": "sanjay.verma@example.com", "phone": "+91 99001 22335", "language": "English", "consent": "AVAILABLE", "notes": "Reported a fraudulent SMS."},
        {"full_name": "Pooja Bhat", "email": "pooja.bhat@example.com", "phone": "+91 99001 22336", "language": "English", "consent": "AVAILABLE", "notes": "Business current account."},
    ],
    "kb_categories": ["Cards", "UPI", "Deposits", "Branches", "Loans"],
    "faqs": [
        ("How do I block a lost card?", "Open the QuickBank app -> Cards -> Freeze/Block Card, or call +91 80 4200 2000 immediately.", "Cards", KBWorkflowStatus.PUBLISHED.value),
        ("What are the UPI transfer limits?", "Standard UPI transfers are capped at ₹1,00,000 per day across 20 transactions.", "UPI", KBWorkflowStatus.PUBLISHED.value),
        ("What interest rate do fixed deposits earn?", "QuickBank fixed deposits earn between 6.50% and 7.25% p.a. depending on tenure.", "Deposits", KBWorkflowStatus.PUBLISHED.value),
        ("What are the branch timings?", "QuickBank branches are open Monday to Friday 9:30 AM to 4:30 PM, and 1st/3rd Saturdays.", "Branches", KBWorkflowStatus.PUBLISHED.value),
        ("Is there a charge for a duplicate loan statement?", "Draft fee schedule under compliance review.", "Loans", KBWorkflowStatus.DRAFT.value),
    ],
    "unanswered": [
        ("Can I increase my international debit card POS limit?", "whatsapp"),
        ("How do I link my NRE account to UPI?", "web"),
    ],
    "tickets": [
        {"number": "TKT-QB-1001", "customer": "Ramesh Gupta", "agent": "Imran Qureshi", "dept": "Retail operations", "category": "Cards", "priority": TicketPriority.HIGH.value, "status": TicketStatus.ESCALATED.value, "breached": True, "channel": "whatsapp", "subject": "Card blocked after travel, need replacement", "description": "Card frozen during international travel."},
        {"number": "TKT-QB-1002", "customer": "Aisha Khan", "agent": "Divya Pillai", "dept": "Retail operations", "category": "UPI", "priority": TicketPriority.MEDIUM.value, "status": TicketStatus.ESCALATED.value, "breached": True, "channel": "web", "subject": "UPI limit reset not applied", "description": "Daily limit still capped at 25k."},
        {"number": "TKT-QB-1003", "customer": "Deepak Joshi", "agent": "Imran Qureshi", "dept": "Branch banking", "category": "Deposits", "priority": TicketPriority.LOW.value, "status": TicketStatus.RESOLVED.value, "breached": False, "channel": "voice", "subject": "FD renewal advice requested", "description": "Provided senior citizen 7.5% rate sheet."},
        {"number": "TKT-QB-1004", "customer": "Neha Kulkarni", "agent": "Divya Pillai", "dept": "Risk", "category": "Fraud", "priority": TicketPriority.URGENT.value, "status": TicketStatus.CLOSED.value, "breached": False, "channel": "voice", "subject": "Suspicious debit reported", "description": "Card hotlisted and dispute closed."},
        {"number": "TKT-QB-1005", "customer": "Sanjay Verma", "agent": "Imran Qureshi", "dept": "Risk", "category": "Fraud", "priority": TicketPriority.HIGH.value, "status": TicketStatus.NEW.value, "breached": False, "channel": "whatsapp", "subject": "Phishing SMS alert verification", "description": "Customer forwarded suspicious SMS link."},
        {"number": "TKT-QB-1006", "customer": "Pooja Bhat", "agent": "Divya Pillai", "dept": "Branch banking", "category": "Deposits", "priority": TicketPriority.MEDIUM.value, "status": TicketStatus.OPEN.value, "breached": False, "channel": "web", "subject": "Current account sweep-in setup", "description": "Needs auto-sweep threshold configured."},
        {"number": "TKT-QB-1007", "customer": "Ramesh Gupta", "agent": "Imran Qureshi", "dept": "Retail operations", "category": "Cards", "priority": TicketPriority.MEDIUM.value, "status": TicketStatus.ASSIGNED.value, "breached": False, "channel": "voice", "subject": "Replacement card courier tracking", "description": "Assigned to Cards & UPI team."},
        {"number": "TKT-QB-1008", "customer": "Aisha Khan", "agent": "Divya Pillai", "dept": "Branch banking", "category": "Deposits", "priority": TicketPriority.LOW.value, "status": TicketStatus.PENDING_CUSTOMER.value, "breached": False, "channel": "whatsapp", "subject": "Home loan interest certificate", "description": "Awaiting financial year confirmation."},
    ],
    "calls": [
        {"sid": "QB-CALL-001", "customer": "Deepak Joshi", "agent": "Imran Qureshi", "dept": "Branch banking", "ticket": "TKT-QB-1003", "outcome": CallOutcome.TRANSFERRED.value, "duration": 180, "summary": "Discussed senior citizen FD renewal rates.", "transcript": "Customer: What is my FD renewal rate? AI: Connecting to Deposits."},
        {"sid": "QB-CALL-002", "customer": "Pooja Bhat", "agent": None, "dept": "Retail operations", "ticket": None, "outcome": CallOutcome.AI_RESOLVED.value, "duration": 150, "summary": "Answered UPI daily limit via KB.", "transcript": "Customer: What is the UPI limit? AI: Standard limit is ₹1,00,000 per day."},
    ],
    "chats": [
        {"token": "qb-wa-ramesh", "customer": "Ramesh Gupta", "agent": "Imran Qureshi", "dept": "Retail operations", "ticket": "TKT-QB-1001", "channel": "whatsapp", "status": ChatSessionStatus.ESCALATED.value, "messages": [("customer", "Hi, my card was blocked while I was travelling."), ("ai", "I am escalating your request to our Cards & UPI team right away.")]},
        {"token": "qb-web-pooja", "customer": "Pooja Bhat", "agent": None, "dept": "Branch banking", "ticket": "TKT-QB-1006", "channel": "web", "status": ChatSessionStatus.ACTIVE.value, "messages": [("customer", "What are your branch timings?"), ("ai", "QuickBank branches are open Monday to Friday 9:30 AM to 4:30 PM.")]},
    ],
    "templates": [
        {"name": "card_blocked", "body": "Hello {{name}}, your card ending {{last4}} has been blocked. A replacement is on its way."},
        {"name": "fd_maturity", "body": "Hi {{name}}, your fixed deposit matures on {{date}}. Reply RENEW to continue at the current rate."},
    ],
    "campaign": {"name": "QuickBank · fd_maturity", "template_name": "fd_maturity"},
}


def seed_base44_demo_organisations(db: Session) -> None:
    """Idempotently seed CityCare Hospital and QuickBank without touching existing orgs or platform_owner."""
    _seed_org_data(db, CITYCARE_CONFIG)
    _seed_org_data(db, QUICKBANK_CONFIG)
    db.commit()


if __name__ == "__main__":
    db = SessionLocal()
    try:
        seed_base44_demo_organisations(db)
        print("Base44 demo organisations seeded idempotently.")
    finally:
        db.close()
