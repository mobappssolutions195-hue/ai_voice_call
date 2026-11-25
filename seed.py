#!/usr/bin/env python3
"""
Seed script for Multi-Tenant AI Voice Call Centre Platform Demo.
Requirement:
- Platform Owner
- 2 Organisations: A Bank (Meridian Trust Bank) and a Clinic (HealthFirst Medical Clinic)
- Each organization contains:
    - Dedicated functional Departments
    - 1 Admin (org_admin)
    - 1 Supervisor (supervisor)
    - 2 Agents (agent)
    - Knowledge Base Categories
    - Approved Published Documents & Draft Documents (workflow demonstration)
    - Realistic Q&A / FAQs (embedded in pgvector)
    - Unanswered Questions (gap table)
    - Sample tickets & campaigns
"""

import sys
import os
import uuid
from datetime import datetime, timezone, timedelta

sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from app.core.config import settings
from app.core.database import SessionLocal, engine
from app.models.base import Base
from app.models.user import User, UserRole
from app.models.organisation import Organisation, OrganisationStatus
from app.models.department import Department
from app.models.knowledge_base import KBWorkflowStatus, FAQItem, Document
from app.models.audit import OrganisationAuditLog
from app.models.usage import UsageEvent
from app.models.alert import OrganisationAlert
from app.models.ticket import Ticket, IssueCategory, TicketPriority, TicketStatus
from app.models.call import CallSession, CallDirection, CallStatus, CallOutcome
from app.models.campaign import Campaign, ChannelType, CampaignStatus
from app.models.chat import ChatSession, ChatMessage, ChatSessionStatus, MessageSender
from app.schemas.organisation import OrganisationCreate
from app.schemas.user import UserCreate
from app.schemas.department import DepartmentCreate
from app.schemas.knowledge_base import (
    KBCategoryCreate,
    DocumentCreate,
    FAQItemCreate,
)
from app.schemas.ticket import TicketCreate
from app.schemas.campaign import CampaignCreate, ContactInput
from app.models.billing import BillingRecord, PaymentStatus
from app.services.organisation_service import OrganisationService
from app.services.department_service import DepartmentService
from app.services.auth_service import AuthService
from app.services.kb_service import KnowledgeBaseService
from app.services.retrieval_service import RetrievalService
from app.services.ticket_service import TicketService
from app.services.campaign_service import CampaignService


def ensure_core_faqs(db, org, org_type: str):
    # 1. Opening / Business Hours
    existing_hours = db.query(FAQItem).filter(
        FAQItem.organisation_id == org.id,
        (FAQItem.question.like("%opening hours%") | FAQItem.question.like("%business hours%"))
    ).first()
    if not existing_hours:
        if org_type == "bank":
            KnowledgeBaseService.create_faq(
                db,
                org.id,
                FAQItemCreate(
                    question="What are your branch business hours?",
                    answer="Meridian Trust Bank branch locations are open Monday through Friday from 9:00 AM to 5:00 PM EST, and Saturday from 9:00 AM to 1:00 PM EST. Online banking and automated phone services are available 24/7.",
                    category="General",
                    status=KBWorkflowStatus.PUBLISHED
                )
            )
        else:
            KnowledgeBaseService.create_faq(
                db,
                org.id,
                FAQItemCreate(
                    question="What are the clinic business hours?",
                    answer="HealthFirst Medical Clinic is open Monday through Friday from 8:00 AM to 6:00 PM EST, and Saturday from 9:00 AM to 2:00 PM EST. The clinic is closed on Sundays.",
                    category="Scheduling & Appointments",
                    status=KBWorkflowStatus.PUBLISHED
                )
            )
        print(f" Added 'business hours' FAQ for {org.name}.")

    # 2. Password Reset
    existing_pwd = db.query(FAQItem).filter(
        FAQItem.organisation_id == org.id,
        FAQItem.question.like("%password%")
    ).first()
    if not existing_pwd:
        if org_type == "bank":
            KnowledgeBaseService.create_faq(
                db,
                org.id,
                FAQItemCreate(
                    question="How do I reset my online banking password?",
                    answer="To reset your online banking password, click 'Forgot Password' on the login screen, enter your registered email address, and follow the one-time verification passcode sent to your phone. Bank staff will never ask for your password.",
                    category="Debit Cards & Security",
                    status=KBWorkflowStatus.PUBLISHED
                )
            )
        else:
            KnowledgeBaseService.create_faq(
                db,
                org.id,
                FAQItemCreate(
                    question="How do I reset my patient portal password?",
                    answer="To reset your patient portal password, select 'Reset Password' on the HealthFirst patient portal sign-in page. A secure password reset link will be sent to your registered email address within 5 minutes.",
                    category="Patient Records & Portal",
                    status=KBWorkflowStatus.PUBLISHED
                )
            )
        print(f" Added 'password reset' FAQ for {org.name}.")

    # 3. Lost Debit Card (Bank)
    if org_type == "bank":
        existing_card = db.query(FAQItem).filter(
            FAQItem.organisation_id == org.id,
            FAQItem.question.like("%lost%card%")
        ).first()
        if not existing_card:
            KnowledgeBaseService.create_faq(
                db,
                org.id,
                FAQItemCreate(
                    question="What should I do if I lost my debit card?",
                    answer="If you lost your debit card, you can freeze your card immediately 24/7 in the mobile app. Replacement contactless cards are issued free of charge and arrive within 3 to 5 business days.",
                    category="Debit Cards & Security",
                    status=KBWorkflowStatus.PUBLISHED
                )
            )
            print(f" Added 'lost card' FAQ for {org.name}.")


def ensure_opening_hours_faq(db, org, org_type: str):
    ensure_core_faqs(db, org, org_type)


def seed_demo_calls_and_tickets(db, org, org_type: str, depts: list, users: list):
    existing_calls = db.query(CallSession).filter(CallSession.organisation_id == org.id).count()
    existing_tickets = db.query(Ticket).filter(Ticket.organisation_id == org.id).count()
    now = datetime.now(timezone.utc)

    # 1. Seed 40 calls if < 35 calls exist
    if existing_calls < 35:
        if org_type == "bank":
            queries = [
                ("Domestic wire transfer cutoff inquiry", CallOutcome.AI_RESOLVED, 65, 820.0),
                ("Foreign debit card transaction fee check", CallOutcome.AI_RESOLVED, 55, 780.0),
                ("Branch opening hours inquiry", CallOutcome.AI_RESOLVED, 45, 710.0),
                ("Checking account overdraft protection inquiry", CallOutcome.AI_RESOLVED, 75, 890.0),
                ("Direct deposit routing number verification", CallOutcome.AI_RESOLVED, 50, 750.0),
                ("Certificate of deposit interest rate inquiry", CallOutcome.AI_RESOLVED, 70, 830.0),
                ("ATM daily withdrawal limit increase", CallOutcome.TRANSFERRED, 180, 1120.0),
                ("Suspicious overseas charge on debit card", CallOutcome.TRANSFERRED, 240, 1250.0),
                ("Stolen debit card replacement request", CallOutcome.TRANSFERRED, 210, 1180.0),
                ("Mortgage refinancing pre-qualification", CallOutcome.TRANSFERRED, 290, 1310.0),
                ("Commercial business loan application", CallOutcome.TRANSFERRED, 260, 1290.0),
                ("Abandoned call before queue connection", CallOutcome.ABANDONED, 15, 650.0),
                ("Caller hung up during greeting", CallOutcome.ABANDONED, 12, 620.0),
            ]
            customer_names = [
                "Arthur Pendelton", "Eleanor Vance", "Lucas Sinclair", "Dustin Henderson",
                "Nancy Wheeler", "Jonathan Byers", "Steve Harrington", "Robin Buckley",
                "Maxine Mayfield", "Billy Hargrove", "Jim Hopper", "Joyce Byers",
                "Karen Wheeler", "Murray Bauman", "Martin Brenner", "Sam Owens",
                "Dmitri Antonov", "Yuri Ismaylov", "Eddie Munson", "Chrissy Cunningham",
                "Jason Carver", "Fred Benson", "Patrick McKinney", "Angela Chen",
                "Victor Creel", "Henry Creel", "Wayne Munson", "Ted Wheeler",
                "Holly Wheeler", "Calvin Powell", "Phil Callahan", "Florence Kline",
                "Scott Clarke", "Claudia Henderson", "Donald Melvald", "Earl Sinclair",
                "Marsha Holland", "Lonnie Byers", "Gary Miller", "Bob Newby"
            ]
        else:
            queries = [
                ("Appointment cancellation policy inquiry", CallOutcome.AI_RESOLVED, 60, 810.0),
                ("Clinic opening hours and weekend schedule", CallOutcome.AI_RESOLVED, 45, 720.0),
                ("Routine prescription refill request procedure", CallOutcome.AI_RESOLVED, 65, 830.0),
                ("Telehealth video consultation technical requirements", CallOutcome.AI_RESOLVED, 50, 760.0),
                ("Flu vaccination walk-in availability", CallOutcome.AI_RESOLVED, 40, 690.0),
                ("Lab test results delivery timeline", CallOutcome.AI_RESOLVED, 55, 770.0),
                ("Severe chest pain urgent triage transfer", CallOutcome.TRANSFERRED, 195, 1210.0),
                ("Post-operative fever escalation to on-call physician", CallOutcome.TRANSFERRED, 250, 1280.0),
                ("Pediatric ear infection same-day urgent booking", CallOutcome.TRANSFERRED, 220, 1190.0),
                ("Allergic reaction medication emergency transfer", CallOutcome.TRANSFERRED, 280, 1340.0),
                ("Insurance pre-authorization specialist transfer", CallOutcome.TRANSFERRED, 240, 1230.0),
                ("Patient hung up during automated greeting", CallOutcome.ABANDONED, 18, 640.0),
                ("Abandoned call on hold line", CallOutcome.ABANDONED, 14, 610.0),
            ]
            customer_names = [
                "Robert Smith", "Sarah Connor", "John Matrix", "Douglas Quaid",
                "Ellen Ripley", "Dwayne Hicks", "Kyle Reese", "Marion Cobretti",
                "Harry Tasker", "Helen Tasker", "Jack Slater", "Danny Madigan",
                "Ben Richards", "Amber Mendez", "John Connor", "Miles Dyson",
                "Tarissa Dyson", "Janelle Voight", "Todd Voight", "Tim Newman",
                "Peter Silberman", "Hal Vukovich", "Ed Traxler", "Matt Buchanan",
                "Ginger Ventura", "Paul Kirby", "Amanda Kirby", "Billy Brennan",
                "Alan Grant", "Ellie Sattler", "Ian Malcolm", "John Hammond",
                "Ray Arnold", "Dennis Nedry", "Robert Muldoon", "Donald Gennaro",
                "Sarah Harding", "Nick Van Owen", "Kelly Malcolm", "Eddie Carr"
            ]

        outcomes_distribution = (
            [CallOutcome.AI_RESOLVED] * 26 +
            [CallOutcome.TRANSFERRED] * 10 +
            [CallOutcome.ABANDONED] * 4
        )

        total_seconds = 0
        for i in range(40):
            cust_name = customer_names[i % len(customer_names)]
            outcome = outcomes_distribution[i]
            matching_templates = [t for t in queries if t[1] == outcome]
            template = matching_templates[i % len(matching_templates)]
            topic, _, base_duration, base_latency = template

            day_offset = (30 * (40 - i)) // 40
            hour_offset = (i * 7) % 24
            min_offset = (i * 13) % 60
            call_time = now - timedelta(days=day_offset, hours=hour_offset, minutes=min_offset)

            status = CallStatus.COMPLETED.value
            transferred_agent_id = None
            if outcome == CallOutcome.TRANSFERRED:
                status = CallStatus.TRANSFERRED.value
                transferred_agent_id = users[i % len(users)].id if users else None
            elif outcome == CallOutcome.ABANDONED:
                status = CallStatus.BUSY.value if i % 2 == 0 else CallStatus.COMPLETED.value

            dept = depts[i % len(depts)] if depts else None
            duration = base_duration + ((i * 17) % 25) - 10
            latency = base_latency + ((i * 23) % 150) - 75
            total_seconds += duration

            call_session = CallSession(
                id=str(uuid.uuid4()),
                organisation_id=org.id,
                call_sid=f"CA-{org_type.upper()[:3]}-{i+1:04d}-{uuid.uuid4().hex[:6]}",
                direction=CallDirection.INBOUND.value if i % 8 != 0 else CallDirection.OUTBOUND.value,
                caller_number=f"+1555{100000 + i*137:06d}",
                customer_name=cust_name,
                callee_number=org.phone_numbers[0] if org.phone_numbers else "+18005550100",
                status=status,
                outcome=outcome.value,
                ai_handled=(outcome != CallOutcome.ABANDONED),
                department_id=dept.id if dept else None,
                department_queue_name=dept.name if dept else "Customer Support",
                transferred_to_agent_id=transferred_agent_id,
                duration_seconds=duration,
                ai_latency_ms=round(latency, 1),
                transcript_summary=f"Inquiry: {topic}. Resolution outcome: {outcome.value}.",
                full_transcript=f"[CALLER] Inquiry regarding {topic}.\n[AI] Assisted with approved policy documentation.",
                created_at=call_time,
                updated_at=call_time
            )
            db.add(call_session)

        org.ai_minutes_used = max(org.ai_minutes_used, total_seconds // 60)
        print(f" Seeded 40 realistic CallSession records for {org.name} (Outcome mix: 26 AI-Resolved, 10 Transferred, 4 Abandoned).")

    # 2. Seed 15 tickets if < 10 tickets exist
    if existing_tickets < 10:
        if org_type == "bank":
            ticket_templates = [
                ("Disputed international debit charge", IssueCategory.BILLING, TicketPriority.HIGH, TicketStatus.RESOLVED),
                ("Wire transfer trace request for escrow account", IssueCategory.INQUIRY, TicketPriority.MEDIUM, TicketStatus.RESOLVED),
                ("Commercial loan document re-submission", IssueCategory.GENERAL, TicketPriority.LOW, TicketStatus.RESOLVED),
                ("Debit card chip malfunction replacement", IssueCategory.TECHNICAL, TicketPriority.MEDIUM, TicketStatus.RESOLVED),
                ("Overdraft fee waiver request review", IssueCategory.COMPLAINT, TicketPriority.MEDIUM, TicketStatus.RESOLVED),
                ("Suspicious ATM skim attempt reported", IssueCategory.BILLING, TicketPriority.URGENT, TicketStatus.RESOLVED),
                ("Online banking biometric login lock", IssueCategory.TECHNICAL, TicketPriority.LOW, TicketStatus.CLOSED),
                ("Mortgage payoff quote statement", IssueCategory.INQUIRY, TicketPriority.LOW, TicketStatus.CLOSED),
                ("Business checking authorized signatory update", IssueCategory.GENERAL, TicketPriority.MEDIUM, TicketStatus.CLOSED),
                ("Unrecognized subscription charge dispute", IssueCategory.BILLING, TicketPriority.HIGH, TicketStatus.OPEN),
                ("Wire transfer beneficiary name mismatch", IssueCategory.INQUIRY, TicketPriority.HIGH, TicketStatus.OPEN),
                ("Mobile check deposit endorsement issue", IssueCategory.TECHNICAL, TicketPriority.MEDIUM, TicketStatus.OPEN),
                ("Escalated complaint regarding delayed wire", IssueCategory.COMPLAINT, TicketPriority.URGENT, TicketStatus.ASSIGNED),
                ("High net worth credit limit adjustment", IssueCategory.BILLING, TicketPriority.MEDIUM, TicketStatus.ASSIGNED),
                ("Suspected phishing SMS reported by client", IssueCategory.COMPLAINT, TicketPriority.HIGH, TicketStatus.ESCALATED),
            ]
        else:
            ticket_templates = [
                ("Specialist consultation insurance pre-auth", IssueCategory.INQUIRY, TicketPriority.MEDIUM, TicketStatus.RESOLVED),
                ("Prescription refill authorization follow-up", IssueCategory.INQUIRY, TicketPriority.HIGH, TicketStatus.RESOLVED),
                ("Late appointment cancellation fee dispute", IssueCategory.COMPLAINT, TicketPriority.LOW, TicketStatus.RESOLVED),
                ("Medical records transfer to new physician", IssueCategory.GENERAL, TicketPriority.LOW, TicketStatus.RESOLVED),
                ("Telehealth audio connection troubleshooting", IssueCategory.TECHNICAL, TicketPriority.LOW, TicketStatus.RESOLVED),
                ("Pediatric vaccination record copy request", IssueCategory.GENERAL, TicketPriority.LOW, TicketStatus.RESOLVED),
                ("Lab test results explanation request", IssueCategory.INQUIRY, TicketPriority.MEDIUM, TicketStatus.CLOSED),
                ("Billing statement itemization request", IssueCategory.BILLING, TicketPriority.LOW, TicketStatus.CLOSED),
                ("Pharmacy delivery delay inquiry", IssueCategory.GENERAL, TicketPriority.LOW, TicketStatus.CLOSED),
                ("Urgent dermatologist consultation waitlist", IssueCategory.INQUIRY, TicketPriority.HIGH, TicketStatus.OPEN),
                ("Post-procedure care instructions follow-up", IssueCategory.INQUIRY, TicketPriority.HIGH, TicketStatus.OPEN),
                ("Patient portal 2FA reset request", IssueCategory.TECHNICAL, TicketPriority.LOW, TicketStatus.OPEN),
                ("Billing dispute for out-of-network pathology", IssueCategory.BILLING, TicketPriority.HIGH, TicketStatus.ASSIGNED),
                ("Cardiology referral appointment scheduling", IssueCategory.GENERAL, TicketPriority.MEDIUM, TicketStatus.ASSIGNED),
                ("Severe adverse reaction report escalation", IssueCategory.COMPLAINT, TicketPriority.URGENT, TicketStatus.ESCALATED),
            ]

        for i, (subject, category, priority, status) in enumerate(ticket_templates):
            day_offset = (30 * (15 - i)) // 15
            created_time = now - timedelta(days=day_offset, hours=(i * 5) % 24, minutes=(i * 11) % 60)
            if i == 14:
                sla_due = created_time + timedelta(hours=4)
            else:
                sla_due = created_time + timedelta(hours=48)

            assigned_user = users[i % len(users)] if users else None
            dept = depts[i % len(depts)] if depts else None

            ticket = Ticket(
                id=str(uuid.uuid4()),
                organisation_id=org.id,
                ticket_number=f"{org_type.upper()[:3]}-2026-{1001 + i}",
                customer_name=f"Customer {chr(65 + i)}",
                customer_phone=f"+1555{200000 + i*231:06d}",
                customer_email=f"client{i+1}@{org.slug}.demo",
                category=category.value,
                priority=priority.value,
                status=status.value,
                subject=subject,
                description=f"Detailed log for {subject}. Handled via multi-channel contact center.",
                resolution_notes="Resolved in accordance with standard operating procedures." if status in [TicketStatus.RESOLVED, TicketStatus.CLOSED] else None,
                assigned_to_id=assigned_user.id if assigned_user else None,
                department_id=dept.id if dept else None,
                sla_due_date=sla_due,
                is_escalated=(status == TicketStatus.ESCALATED),
                escalation_reason="Supervisory review required." if status == TicketStatus.ESCALATED else None,
                source_channel="voice" if i % 3 != 0 else ("chat" if i % 2 == 0 else "whatsapp"),
                repeat_contact_count=1 if i % 4 != 0 else 2,
                created_at=created_time,
                updated_at=created_time
            )
            db.add(ticket)
        print(f" Seeded 15 realistic Ticket records for {org.name} (Mix of Resolved, Closed, Open, Assigned, Escalated).")


def seed_company_comprehensive_data(db, org, depts, staff_list):
    """
    Ensure every company gets:
    - 15+ calls (durations, statuses, transcripts)
    - 10+ tickets (mix of Open, In Progress, Resolved)
    - 5+ chats (with transcripts)
    - 2 campaigns
    - KB articles + 3 FAQs
    - 1 Billing record
    - Usage events
    - Audit logs
    - 1 Alert
    """
    now = datetime.now(timezone.utc)
    channels = org.enabled_channels or ["voice", "chat", "whatsapp", "campaigns"]

    # 1. Departments if empty
    if not depts:
        d1 = DepartmentService.create_department(db, org.id, DepartmentCreate(name="General Support", description="Standard customer inquiries"))
        d2 = DepartmentService.create_department(db, org.id, DepartmentCreate(name="Escalations & Billing", description="Complex issues and billing"))
        depts = [d1, d2]

    # 2. Staff: Ensure org_admin, supervisor, 2 agents exist with appropriate work_channels
    existing_users = db.query(User).filter(User.organisation_id == org.id).all()
    user_roles = {u.role: u for u in existing_users}

    prefix = org.slug.replace("-", "")[:4]
    if UserRole.ORG_ADMIN.value not in user_roles:
        admin_u = AuthService.create_user(
            db,
            UserCreate(
                email=f"admin@{org.slug}.com",
                password="DemoPass123!",
                full_name=f"{org.name} Admin",
                role=UserRole.ORG_ADMIN,
                organisation_id=org.id,
                department_id=depts[0].id,
                work_channels=[c for c in ["voice", "chat", "whatsapp"] if c in channels],
                permissions={"calls.recordings": True, "customers.export": True, "reports.export": True}
            )
        )
        existing_users.append(admin_u)

    if UserRole.SUPERVISOR.value not in user_roles:
        sup_u = AuthService.create_user(
            db,
            UserCreate(
                email=f"supervisor@{org.slug}.com",
                password="SuperPass123!",
                full_name=f"{org.name} Supervisor",
                role=UserRole.SUPERVISOR,
                organisation_id=org.id,
                department_id=depts[0].id,
                work_channels=[c for c in ["voice", "chat", "whatsapp"] if c in channels],
                permissions={"calls.recordings": True, "reports.export": True}
            )
        )
        existing_users.append(sup_u)

    agents = [u for u in existing_users if u.role == UserRole.AGENT.value]
    while len(agents) < 2:
        idx = len(agents) + 1
        agent_email = f"agent{idx}@{org.slug}.com"
        # Check if amina@sunriseclinic exists
        if org.slug == "sunrise-clinic" and idx == 1:
            agent_email = "amina@sunriseclinic.com"
        new_ag = AuthService.create_user(
            db,
            UserCreate(
                email=agent_email,
                password="DemoPass123!",
                full_name=f"{org.name} Agent {idx}",
                role=UserRole.AGENT,
                organisation_id=org.id,
                department_id=depts[idx % len(depts)].id,
                work_channels=[c for c in ["voice", "chat", "whatsapp"] if c in channels],
                permissions={"calls.recordings": True}
            )
        )
        agents.append(new_ag)
        existing_users.append(new_ag)

    # Update work_channels on existing users if empty
    for u in existing_users:
        if not u.work_channels:
            u.work_channels = [c for c in ["voice", "chat", "whatsapp"] if c in channels]
        if not u.permissions:
            if u.role == UserRole.ORG_ADMIN.value:
                u.permissions = {"calls.recordings": True, "customers.export": True, "reports.export": True}
            elif u.role == UserRole.SUPERVISOR.value:
                u.permissions = {"calls.recordings": True, "reports.export": True}
            else:
                u.permissions = {"calls.recordings": True}
    db.commit()

    # 3. 15+ Calls
    existing_calls = db.query(CallSession).filter(CallSession.organisation_id == org.id).count()
    if existing_calls < 15:
        topics = [
            "Inquiry on standard service rates and turnaround",
            "Customer requesting confirmation of account details",
            "Urgent support escalation regarding service interruption",
            "Billing breakdown question and fee clarification",
            "Follow-up call on open support inquiry",
            "Business hours and holiday operation check",
            "Payment verification and invoice request",
            "Service cancellation policy inquiry",
            "New registration and onboarding guidance",
            "Technical issue with customer portal login",
            "Product warranty and maintenance query",
            "Address update on customer file",
            "Supervisor review requested for refund request",
            "Inbound call resolved by AI assistant",
            "Customer inquiry regarding privacy policy",
            "Feedback on recent customer support experience"
        ]
        outcomes = [CallOutcome.AI_RESOLVED.value] * 10 + [CallOutcome.TRANSFERRED.value] * 4 + [CallOutcome.ABANDONED.value] * 2
        for i in range(16):
            c_time = now - timedelta(days=(i * 2) % 25, hours=i % 24, minutes=i * 7 % 60)
            target_agent = agents[i % len(agents)] if outcomes[i] == CallOutcome.TRANSFERRED.value else None
            call = CallSession(
                id=str(uuid.uuid4()),
                organisation_id=org.id,
                call_sid=f"CA-{org.slug.upper()[:4]}-{i+1:04d}-{uuid.uuid4().hex[:6]}",
                direction=CallDirection.INBOUND.value if i % 5 != 0 else CallDirection.OUTBOUND.value,
                caller_number=f"+155500{i+10:04d}",
                customer_name=f"Customer {i+1}",
                callee_number=org.phone_numbers[0] if org.phone_numbers else "+18005550100",
                status=CallStatus.COMPLETED.value if outcomes[i] != CallOutcome.ABANDONED.value else CallStatus.BUSY.value,
                outcome=outcomes[i],
                ai_handled=(outcomes[i] != CallOutcome.ABANDONED.value),
                department_id=depts[i % len(depts)].id,
                department_queue_name=depts[i % len(depts)].name,
                transferred_to_agent_id=target_agent.id if target_agent else None,
                duration_seconds=45 + (i * 15),
                transcript_summary=f"Call regarding: {topics[i % len(topics)]}",
                full_transcript=f"[CALLER] Hello, calling about {topics[i % len(topics)]}.\n[AI AGENT] Thank you for calling {org.name}. I would be delighted to assist you.",
                created_at=c_time,
                updated_at=c_time
            )
            db.add(call)

    # 4. 10+ Tickets
    existing_tickets = db.query(Ticket).filter(Ticket.organisation_id == org.id).count()
    if existing_tickets < 10:
        subjects = [
            "Customer inquiry regarding billing invoice discrepancy",
            "Support ticket: portal login difficulty",
            "Urgent: priority assistance required for account update",
            "Product inquiry: specifications and terms",
            "Disputed service fee waiver request",
            "Change of primary contact telephone number",
            "Feedback submission regarding service delivery",
            "Cancellation request review",
            "Feature enhancement and API integration inquiry",
            "Quarterly statement explanation request",
            "General inquiry about available packages"
        ]
        statuses = [TicketStatus.RESOLVED.value, TicketStatus.OPEN.value, TicketStatus.ASSIGNED.value, TicketStatus.CLOSED.value, TicketStatus.ESCALATED.value]
        priorities = [TicketPriority.LOW.value, TicketPriority.MEDIUM.value, TicketPriority.HIGH.value, TicketPriority.URGENT.value]
        categories = [IssueCategory.BILLING.value, IssueCategory.TECHNICAL.value, IssueCategory.INQUIRY.value, IssueCategory.COMPLAINT.value]
        for i in range(12):
            t_time = now - timedelta(days=(i * 2) % 20, hours=i % 18)
            assigned = agents[i % len(agents)]
            ticket = Ticket(
                id=str(uuid.uuid4()),
                organisation_id=org.id,
                ticket_number=f"TCK-{org.slug.upper()[:3]}-{1000 + i}",
                customer_name=f"Customer {i+1}",
                customer_phone=f"+155500{i+10:04d}",
                category=categories[i % len(categories)],
                priority=priorities[i % len(priorities)],
                status=statuses[i % len(statuses)],
                subject=subjects[i % len(subjects)],
                description=f"Detailed customer ticket record for {org.name}: {subjects[i % len(subjects)]}",
                assigned_to_id=assigned.id,
                department_id=depts[i % len(depts)].id,
                sla_due_date=t_time + timedelta(hours=24),
                created_at=t_time,
                updated_at=t_time
            )
            db.add(ticket)

    # 5. 5+ Chats
    existing_chats = db.query(ChatSession).filter(ChatSession.organisation_id == org.id).count()
    if existing_chats < 5:
        chat_channels = ["chat", "whatsapp"] if ("whatsapp" in channels and "chat" in channels) else (["whatsapp"] if "whatsapp" in channels else ["chat"])
        for i in range(6):
            c_time = now - timedelta(days=i % 10, hours=i * 2 % 24)
            ch = chat_channels[i % len(chat_channels)]
            assigned = agents[i % len(agents)]
            session_tok = f"sess_{org.slug[:4]}_{i+1}_{uuid.uuid4().hex[:6]}"
            chat_s = ChatSession(
                id=str(uuid.uuid4()),
                organisation_id=org.id,
                session_token=session_tok,
                customer_name=f"Chat User {i+1}",
                customer_phone=f"+155588{i+10:04d}",
                channel=ch,
                status=ChatSessionStatus.CLOSED.value if i % 2 == 0 else ChatSessionStatus.ACTIVE.value,
                department_id=depts[i % len(depts)].id,
                assigned_agent_id=assigned.id,
                created_at=c_time,
                updated_at=c_time
            )
            db.add(chat_s)
            db.flush()

            # Chat messages
            m1 = ChatMessage(
                id=str(uuid.uuid4()),
                organisation_id=org.id,
                session_id=chat_s.id,
                sender=MessageSender.CUSTOMER.value,
                content=f"Hello, I have a quick question about {org.name} services.",
                created_at=c_time
            )
            m2 = ChatMessage(
                id=str(uuid.uuid4()),
                organisation_id=org.id,
                session_id=chat_s.id,
                sender=MessageSender.AI.value,
                content=f"Welcome to {org.name}! I am happy to help you today. What can I check for you?",
                created_at=c_time + timedelta(seconds=2)
            )
            db.add_all([m1, m2])

    # 6. 2 Campaigns
    existing_camps = db.query(Campaign).filter(Campaign.organisation_id == org.id).count()
    if existing_camps < 2:
        camp1 = Campaign(
            id=str(uuid.uuid4()),
            organisation_id=org.id,
            name=f"{org.name} Customer Notification Campaign",
            channel=ChannelType.VOICE.value if "voice" in channels else ChannelType.WHATSAPP.value,
            status=CampaignStatus.COMPLETED.value,
            script_template=f"Hello {{name}}, this is an automated announcement from {org.name} regarding your account update.",
            total_contacts=25,
            completed_contacts=22,
            opted_out_contacts=1,
            created_at=now - timedelta(days=7),
            updated_at=now - timedelta(days=7)
        )
        camp2 = Campaign(
            id=str(uuid.uuid4()),
            organisation_id=org.id,
            name=f"{org.name} Service Satisfaction Survey",
            channel=ChannelType.WHATSAPP.value if "whatsapp" in channels else ChannelType.VOICE.value,
            status=CampaignStatus.RUNNING.value,
            script_template=f"Hi {{name}}, {org.name} would appreciate your brief rating on recent service quality.",
            total_contacts=50,
            completed_contacts=41,
            opted_out_contacts=2,
            created_at=now - timedelta(days=2),
            updated_at=now - timedelta(days=1)
        )
        db.add_all([camp1, camp2])

    # 7. KB Articles & 3 Starter FAQs
    existing_faqs = db.query(FAQItem).filter(FAQItem.organisation_id == org.id).count()
    if existing_faqs < 3:
        faqs_data = [
            (f"What are the standard business hours for {org.name}?", f"{org.name} is open Monday through Friday from 9:00 AM to 6:00 PM. Automated digital assistance is available 24/7."),
            (f"How can I contact customer support at {org.name}?", f"You can reach our team via telephone, live web chat on our portal, or through our verified WhatsApp channel."),
            (f"What should I do in case of an urgent inquiry?", f"For urgent requests, please contact our priority line or select the urgent priority flag in your support ticket.")
        ]
        for q, a in faqs_data:
            faq = FAQItem(
                id=str(uuid.uuid4()),
                organisation_id=org.id,
                question=q,
                answer=a,
                category="General",
                status=KBWorkflowStatus.PUBLISHED.value,
                created_at=now,
                updated_at=now
            )
            db.add(faq)

    existing_docs = db.query(Document).filter(Document.organisation_id == org.id).count()
    if existing_docs < 2:
        doc1 = Document(
            id=str(uuid.uuid4()),
            organisation_id=org.id,
            title=f"{org.name} Standard Operating Guidelines",
            category="Policies",
            content=f"Official operational guidelines and customer interaction procedures for {org.name}.",
            created_at=now - timedelta(days=5),
            updated_at=now - timedelta(days=5)
        )
        doc2 = Document(
            id=str(uuid.uuid4()),
            organisation_id=org.id,
            title=f"{org.name} SLA & Escalation Policy",
            category="Support",
            content="Urgent tickets must be addressed within 2 hours. High priority cases within 4 hours. Standard tickets within 24 hours.",
            created_at=now - timedelta(days=4),
            updated_at=now - timedelta(days=4)
        )
        db.add_all([doc1, doc2])

    # 8. Billing Record
    existing_bill = db.query(BillingRecord).filter(BillingRecord.organisation_id == org.id).count()
    if existing_bill < 1:
        bill = BillingRecord(
            organisation_id=org.id,
            invoice_number=f"INV-{org.slug.upper()[:4]}-202611-0001",
            billing_period="2026-11",
            ai_minutes_consumed=1250,
            ai_minutes_quota=org.ai_minutes_quota or 5000,
            calls_processed=120,
            tickets_logged=15,
            chat_sessions=45,
            base_fee=299.0,
            overage_fee=0.0,
            total_amount=299.0,
            currency="USD",
            payment_status=PaymentStatus.PAID.value,
            due_date=now + timedelta(days=15),
            paid_at=now
        )
        db.add(bill)

    # 9. Usage Events
    existing_usage = db.query(UsageEvent).filter(UsageEvent.organisation_id == org.id).count()
    if existing_usage < 5:
        for i in range(5):
            u_ev = UsageEvent(
                id=str(uuid.uuid4()),
                organisation_id=org.id,
                channel=channels[i % len(channels)],
                quantity=10.0 + (i * 5),
                unit="minutes" if channels[i % len(channels)] == "voice" else "messages",
                reference_id=f"ref_{org.slug[:4]}_{i+1}"
            )
            db.add(u_ev)

    # 10. Audit Logs
    existing_audit = db.query(OrganisationAuditLog).filter(OrganisationAuditLog.organisation_id == org.id).count()
    if existing_audit < 3:
        for i, act in enumerate(["organisation_created", "settings_updated", "staff_created"]):
            log = OrganisationAuditLog(
                id=str(uuid.uuid4()),
                organisation_id=org.id,
                action=act,
                actor_user_id=existing_users[0].id if existing_users else None,
                new_value={"status": "success", "event_index": i, "actor_email": existing_users[0].email if existing_users else "admin@callcentre.platform"}
            )
            db.add(log)

    # 11. 1 Alert
    existing_alert = db.query(OrganisationAlert).filter(OrganisationAlert.organisation_id == org.id).count()
    if existing_alert < 1:
        alert = OrganisationAlert(
            id=str(uuid.uuid4()),
            organisation_id=org.id,
            channel=channels[0],
            threshold_percent=80,
            current_usage=820.0,
            limit_value=1000.0,
            message=f"{org.name} reached 82% of monthly {channels[0]} allocation.",
            is_dismissed=False
        )
        db.add(alert)

    db.commit()


def seed_demo_organisations(db):
    """
    Seed demo organisations when DEMO_MODE=true:
    1. Sunrise Clinic (voice-only)
    2. QuickCart Store (chat+whatsapp)
    Ensures comprehensive data: 15+ calls, 10+ tickets, 5+ chats, 2 campaigns, KB + FAQs, billing, usage, audit, alert.
    """
    # 1. Sunrise Clinic
    sunrise = db.query(Organisation).filter(Organisation.slug == "sunrise-clinic").first()
    if not sunrise:
        sunrise = OrganisationService.create_organisation(
            db,
            OrganisationCreate(
                name="Sunrise Clinic",
                slug="sunrise-clinic",
                status=OrganisationStatus.ACTIVE.value,
                timezone="Asia/Kolkata",
                branding={
                    "logo_url": "https://sunriseclinic.demo/logo.png",
                    "primary_color": "#059669",
                    "greeting_message": "Thank you for calling Sunrise Clinic. How may we assist your healthcare needs today?"
                },
                business_hours={"mon_fri": "08:00-18:00", "sat": "09:00-13:00", "sun": "closed"},
                phone_numbers=["+18005550300"],
                languages=["en"],
                ai_voice_id="aura-asteria-en",
                max_concurrent_calls=10,
                ai_minutes_quota=2000,
                enabled_channels=["voice"],
                monthly_chat_messages_limit=0,
                monthly_whatsapp_limit=0,
                monthly_campaign_messages_limit=0,
                usage_overage_policy="block"
            )
        )
        dept_sunrise = DepartmentService.create_department(
            db, sunrise.id, DepartmentCreate(name="General Practice & Appointments", description="Clinic consultations and triage")
        )
        AuthService.create_user(
            db,
            UserCreate(
                email="priya@sunriseclinic.com",
                password="DemoPass123!",
                full_name="Priya Sharma",
                role=UserRole.ORG_ADMIN,
                organisation_id=sunrise.id,
                department_id=dept_sunrise.id,
                work_channels=["voice"],
                permissions={"calls.recordings": True, "customers.export": True, "reports.export": True}
            )
        )
        AuthService.create_user(
            db,
            UserCreate(
                email="amina@sunriseclinic.com",
                password="DemoPass123!",
                full_name="Amina Khan",
                role=UserRole.AGENT,
                organisation_id=sunrise.id,
                department_id=dept_sunrise.id,
                work_channels=["voice"],
                permissions={"calls.recordings": True}
            )
        )
    depts_s = db.query(Department).filter(Department.organisation_id == sunrise.id).all()
    seed_company_comprehensive_data(db, sunrise, depts_s, [])
    print(" Seeded Sunrise Clinic (slug: sunrise-clinic, voice-only).")

    # 2. QuickCart Store
    quickcart = db.query(Organisation).filter(Organisation.slug == "quickcart-store").first()
    if not quickcart:
        quickcart = OrganisationService.create_organisation(
            db,
            OrganisationCreate(
                name="QuickCart Store",
                slug="quickcart-store",
                status=OrganisationStatus.ACTIVE.value,
                timezone="Asia/Kolkata",
                branding={
                    "logo_url": "https://quickcart.demo/logo.png",
                    "primary_color": "#d97706",
                    "greeting_message": "Welcome to QuickCart Customer Support! How can we help with your order?"
                },
                business_hours={"mon_fri": "09:00-21:00", "sat_sun": "10:00-18:00"},
                phone_numbers=[],
                languages=["en"],
                ai_voice_id="aura-luna-en",
                max_concurrent_calls=1,
                ai_minutes_quota=500,
                enabled_channels=["chat", "whatsapp"],
                monthly_chat_messages_limit=3000,
                monthly_whatsapp_limit=2000,
                monthly_campaign_messages_limit=0,
                usage_overage_policy="block"
            )
        )
        dept_qc = DepartmentService.create_department(
            db, quickcart.id, DepartmentCreate(name="Order Inquiries & Returns", description="Online ecommerce order queries")
        )
        AuthService.create_user(
            db,
            UserCreate(
                email="rohan@quickcart.com",
                password="DemoPass123!",
                full_name="Rohan Verma",
                role=UserRole.ORG_ADMIN,
                organisation_id=quickcart.id,
                department_id=dept_qc.id,
                work_channels=["chat", "whatsapp"],
                permissions={"calls.recordings": True, "customers.export": True, "reports.export": True}
            )
        )
    depts_q = db.query(Department).filter(Department.organisation_id == quickcart.id).all()
    seed_company_comprehensive_data(db, quickcart, depts_q, [])
    print(" Seeded QuickCart Store (slug: quickcart-store, chat+whatsapp only).")


def run_seed():
    db = SessionLocal()

    try:
        is_demo = os.getenv("DEMO_MODE", "false").lower() in ("1", "true", "yes") or getattr(settings, "DEMO_MODE", False)
        owner_email = os.getenv("PLATFORM_OWNER_EMAIL", "owner@callcentre.platform").strip().lower()
        owner_password = os.getenv("PLATFORM_OWNER_PASSWORD", "OwnerPass123!")

        # Check if already seeded - maintain idempotency
        existing_owner = db.query(User).filter(
            (User.email == owner_email) | (User.role == UserRole.PLATFORM_OWNER.value)
        ).first()
        if existing_owner:
            print("Database already contains seed accounts. Ensuring realistic calls, tickets, and FAQs...")
            bank = db.query(Organisation).filter(Organisation.slug == "meridian-bank").first()
            clinic = db.query(Organisation).filter(Organisation.slug == "healthfirst-clinic").first()
            if bank:
                depts_b = db.query(Department).filter(Department.organisation_id == bank.id).all()
                users_b = db.query(User).filter(User.organisation_id == bank.id).all()
                ensure_core_faqs(db, bank, "bank")
                seed_demo_calls_and_tickets(db, bank, "bank", depts_b, users_b)
                seed_company_comprehensive_data(db, bank, depts_b, users_b)
            if clinic:
                depts_c = db.query(Department).filter(Department.organisation_id == clinic.id).all()
                users_c = db.query(User).filter(User.organisation_id == clinic.id).all()
                ensure_core_faqs(db, clinic, "clinic")
                seed_demo_calls_and_tickets(db, clinic, "clinic", depts_c, users_c)
                seed_company_comprehensive_data(db, clinic, depts_c, users_c)
            if is_demo:
                seed_demo_organisations(db)
            db.commit()
            print("Idempotent seed check complete.")
            return

        print("=== 1. Creating Platform Owner ===")
        AuthService.create_user(
            db,
            UserCreate(
                email=owner_email,
                password=owner_password,
                full_name="Global Platform Owner",
                role=UserRole.PLATFORM_OWNER,
                organisation_id=None
            )
        )
        print(f" Platform Owner created: {owner_email}")

        print("\n=== 2. Onboarding Tenant 1: Meridian Trust Bank ===")
        bank = OrganisationService.create_organisation(
            db,
            OrganisationCreate(
                name="Meridian Trust Bank",
                slug="meridian-bank",
                status=OrganisationStatus.ACTIVE.value,
                timezone="Asia/Kolkata",
                branding={
                    "logo_url": "https://meridianbank.demo/logo.png",
                    "primary_color": "#1e3a8a",
                    "company_tagline": "Secure Everyday Banking"
                },
                business_hours={"mon_fri": "09:00-17:00", "sat": "09:00-13:00", "sun": "closed"},
                phone_numbers=["+18005550100"],
                languages=["en", "es"],
                ai_voice_id="aura-orpheus-en",
                limits={
                    "max_concurrent_calls": 30,
                    "ai_minutes_quota": 15000
                },
                max_concurrent_calls=30,
                ai_minutes_quota=15000
            )
        )

        # Bank Departments
        dept_bank_care = DepartmentService.create_department(
            db, bank.id, DepartmentCreate(name="Customer Care & Accounts", description="General consumer banking inquiries")
        )
        dept_bank_fraud = DepartmentService.create_department(
            db, bank.id, DepartmentCreate(name="Fraud Prevention & Security", description="Card blocking and urgent fraud alerts")
        )
        dept_bank_loans = DepartmentService.create_department(
            db, bank.id, DepartmentCreate(name="Lending & Mortgages", description="Personal and home loan applications")
        )

        # Bank Staff: Admin, Supervisor, 2 Agents
        admin_b = AuthService.create_user(
            db,
            UserCreate(
                email="admin@meridianbank.com",
                password="AdminPass123!",
                full_name="Evelyn Carter (VP Operations)",
                role=UserRole.ORG_ADMIN,
                organisation_id=bank.id,
                department_id=dept_bank_care.id,
                work_channels=["voice", "chat", "whatsapp"],
                permissions={"calls.recordings": True, "customers.export": True, "reports.export": True}
            )
        )
        supervisor_b = AuthService.create_user(
            db,
            UserCreate(
                email="supervisor@meridianbank.com",
                password="SuperPass123!",
                full_name="Marcus Reed (Contact Centre Supervisor)",
                role=UserRole.SUPERVISOR,
                organisation_id=bank.id,
                department_id=dept_bank_care.id,
                work_channels=["voice", "chat", "whatsapp"],
                permissions={"calls.recordings": True, "reports.export": True}
            )
        )
        agent_b1 = AuthService.create_user(
            db,
            UserCreate(
                email="agent.john@meridianbank.com",
                password="AgentPass123!",
                full_name="John Miller (Account Specialist)",
                role=UserRole.AGENT,
                organisation_id=bank.id,
                department_id=dept_bank_care.id,
                work_channels=["voice", "chat", "whatsapp"],
                permissions={"calls.recordings": True}
            )
        )
        agent_b2 = AuthService.create_user(
            db,
            UserCreate(
                email="agent.lisa@meridianbank.com",
                password="AgentPass123!",
                full_name="Lisa Zhang (Fraud Analyst)",
                role=UserRole.AGENT,
                organisation_id=bank.id,
                department_id=dept_bank_fraud.id,
                work_channels=["voice", "chat", "whatsapp"],
                permissions={"calls.recordings": True}
            )
        )

        # Bank KB Categories
        cat_b_transfers = KnowledgeBaseService.create_category(
            db, bank.id, KBCategoryCreate(name="Transfers & Payments", description="Wire transfers, ACH limits, and processing schedules")
        )
        cat_b_cards = KnowledgeBaseService.create_category(
            db, bank.id, KBCategoryCreate(name="Debit Cards & Security", description="Lost card reporting, fraud rules, and PIN guidance")
        )
        cat_b_lending = KnowledgeBaseService.create_category(
            db, bank.id, KBCategoryCreate(name="Mortgages & Lending", description="Home loans and credit line underwriting")
        )

        # Bank Published Documents (Embedded in vector store)
        KnowledgeBaseService.create_document(
            db,
            bank.id,
            DocumentCreate(
                title="Wire Transfer Limits and Processing Hours",
                category="Transfers & Payments",
                category_id=cat_b_transfers.id,
                source_type="policy",
                content=(
                    "Meridian Trust Bank processes domestic wire transfers submitted before 4:00 PM EST on business days with same-day settlement. "
                    "Standard online daily wire limit is $25,000 for verified retail accounts. "
                    "International outgoing wires require two-factor SMS verification and carry a $35 processing fee. "
                    "Employees and automated voice assistants are strictly prohibited from verbally waiving wire transfer security verifications."
                ),
                status=KBWorkflowStatus.PUBLISHED
            ),
            author_id=admin_b.id
        )
        KnowledgeBaseService.create_document(
            db,
            bank.id,
            DocumentCreate(
                title="Lost or Stolen Debit Card Security Protocol",
                category="Debit Cards & Security",
                category_id=cat_b_cards.id,
                source_type="procedure",
                content=(
                    "If a customer suspects debit card loss or unauthorized transaction activity, cards can be frozen immediately 24/7. "
                    "Replacement contactless cards are issued free of charge and arrive within 3 to 5 business days. "
                    "Emergency expedited courier delivery is available for a $20 express fee. "
                    "Never ask callers for their 4-digit PIN or full online banking password over the telephone."
                ),
                status=KBWorkflowStatus.PUBLISHED
            ),
            author_id=admin_b.id
        )

        # Bank Draft Document (Demonstrating Workflow State)
        KnowledgeBaseService.create_document(
            db,
            bank.id,
            DocumentCreate(
                title="2027 Commercial Real Estate Lending Policy (Draft)",
                category="Mortgages & Lending",
                category_id=cat_b_lending.id,
                source_type="manual",
                content="Underwriting guidelines for multi-family residential developments in metropolitan areas. Requires 25% down payment.",
                status=KBWorkflowStatus.DRAFT
            ),
            author_id=admin_b.id
        )

        # Bank Published FAQs (Q&A Entries)
        KnowledgeBaseService.create_faq(
            db,
            bank.id,
            FAQItemCreate(
                question="What is the cutoff time for same-day domestic wire transfers?",
                answer="Domestic wire transfers must be submitted before 4:00 PM EST on business days for same-day processing.",
                category="Transfers & Payments",
                category_id=cat_b_transfers.id,
                status=KBWorkflowStatus.PUBLISHED
            )
        )
        KnowledgeBaseService.create_faq(
            db,
            bank.id,
            FAQItemCreate(
                question="Are there foreign transaction fees on Meridian debit cards?",
                answer="Meridian Premier checking accounts have no foreign transaction fees. Standard retail accounts carry a 1.5% currency conversion fee on international purchases.",
                category="Debit Cards & Security",
                category_id=cat_b_cards.id,
                status=KBWorkflowStatus.PUBLISHED
            )
        )
        KnowledgeBaseService.create_faq(
            db,
            bank.id,
            FAQItemCreate(
                question="How can I set up overdraft protection on my checking account?",
                answer="Overdraft protection can be linked to a secondary Meridian savings account or approved personal credit line with no annual maintenance fee.",
                category="Transfers & Payments",
                category_id=cat_b_transfers.id,
                status=KBWorkflowStatus.PUBLISHED
            )
        )

        # Bank Unanswered Question (Gap Table)
        RetrievalService.log_unanswered_question(
            db=db,
            organisation_id=bank.id,
            question="Can I open an offshore corporate trust account in the Cayman Islands over the phone?",
            channel="voice",
            caller_identifier="+15557778899",
            confidence_score=0.22,
            detected_category="Specialized Banking"
        )

        # Bank Seed Ticket
        TicketService.create_ticket(
            db,
            bank.id,
            TicketCreate(
                customer_name="Arthur Pendelton",
                customer_phone="+15557778899",
                category=IssueCategory.BILLING,
                priority=TicketPriority.HIGH,
                subject="Disputed foreign transaction on checking debit card",
                description="Caller reported unrecognized $124.50 charge from overseas merchant; card has been temporarily frozen.",
                source_channel="voice"
            )
        )
        ensure_opening_hours_faq(db, bank, "bank")
        seed_demo_calls_and_tickets(
            db,
            bank,
            "bank",
            [dept_bank_care, dept_bank_fraud],
            [admin_b, supervisor_b, agent_b1, agent_b2]
        )
        print(" Tenant 1 (Meridian Trust Bank) seeded with Categories, Documents, FAQs, Calls & Tickets.")

        print("\n=== 3. Onboarding Tenant 2: HealthFirst Medical Clinic ===")
        clinic = OrganisationService.create_organisation(
            db,
            OrganisationCreate(
                name="HealthFirst Medical Clinic",
                slug="healthfirst-clinic",
                status=OrganisationStatus.ACTIVE.value,
                timezone="Asia/Kolkata",
                branding={
                    "logo_url": "https://healthfirst.demo/logo.png",
                    "primary_color": "#0d6efd",
                    "company_tagline": "Compassionate Family Care"
                },
                business_hours={"mon_fri": "08:00-18:00", "sat": "09:00-14:00", "sun": "closed"},
                phone_numbers=["+18005550200"],
                languages=["en", "es"],
                ai_voice_id="aura-asteria-en",
                limits={
                    "max_concurrent_calls": 25,
                    "ai_minutes_quota": 10000
                },
                max_concurrent_calls=25,
                ai_minutes_quota=10000
            )
        )

        # Clinic Departments
        dept_clinic_triage = DepartmentService.create_department(
            db, clinic.id, DepartmentCreate(name="General Triage & Urgent Care", description="Patient intake and clinical urgency assessment")
        )
        dept_clinic_records = DepartmentService.create_department(
            db, clinic.id, DepartmentCreate(name="Appointments & Patient Records", description="Scheduling doctor consults and lab files")
        )
        dept_clinic_billing = DepartmentService.create_department(
            db, clinic.id, DepartmentCreate(name="Billing & Insurance", description="Claims processing and copay inquiries")
        )

        # Clinic Staff: Admin, Supervisor, 2 Agents
        admin_c = AuthService.create_user(
            db,
            UserCreate(
                email="admin@healthfirst.com",
                password="AdminPass123!",
                full_name="Dr. Elena Vance (Medical Director)",
                role=UserRole.ORG_ADMIN,
                organisation_id=clinic.id,
                department_id=dept_clinic_triage.id,
                work_channels=["voice", "chat", "whatsapp"],
                permissions={"calls.recordings": True, "customers.export": True, "reports.export": True}
            )
        )
        supervisor_c = AuthService.create_user(
            db,
            UserCreate(
                email="supervisor@healthfirst.com",
                password="SuperPass123!",
                full_name="Nurse David Ross (Clinical Supervisor)",
                role=UserRole.SUPERVISOR,
                organisation_id=clinic.id,
                department_id=dept_clinic_triage.id,
                work_channels=["voice", "chat", "whatsapp"],
                permissions={"calls.recordings": True, "reports.export": True}
            )
        )
        agent_c1 = AuthService.create_user(
            db,
            UserCreate(
                email="agent.sarah@healthfirst.com",
                password="AgentPass123!",
                full_name="Sarah Jenkins (Patient Care Coordinator)",
                role=UserRole.AGENT,
                organisation_id=clinic.id,
                department_id=dept_clinic_records.id,
                work_channels=["voice", "chat", "whatsapp"],
                permissions={"calls.recordings": True}
            )
        )
        agent_c2 = AuthService.create_user(
            db,
            UserCreate(
                email="agent.david@healthfirst.com",
                password="AgentPass123!",
                full_name="David Kim (Front Desk Specialist)",
                role=UserRole.AGENT,
                organisation_id=clinic.id,
                department_id=dept_clinic_records.id,
                work_channels=["voice", "chat", "whatsapp"],
                permissions={"calls.recordings": True}
            )
        )

        # Clinic KB Categories
        cat_c_sched = KnowledgeBaseService.create_category(
            db, clinic.id, KBCategoryCreate(name="Scheduling & Appointments", description="Doctor visits, late policies, and checkups")
        )
        cat_c_billing = KnowledgeBaseService.create_category(
            db, clinic.id, KBCategoryCreate(name="Billing & Copayments", description="Insurance networks, self-pay terms, and copays")
        )
        cat_c_urgent = KnowledgeBaseService.create_category(
            db, clinic.id, KBCategoryCreate(name="Clinical Triage & Emergencies", description="Urgent medical protocols and emergency rerouting")
        )

        # Clinic Published Documents (Embedded in vector store)
        KnowledgeBaseService.create_document(
            db,
            clinic.id,
            DocumentCreate(
                title="Appointment Booking and Cancellation Policy",
                category="Scheduling & Appointments",
                category_id=cat_c_sched.id,
                source_type="policy",
                content=(
                    "HealthFirst clinic appointments must be cancelled at least 24 hours in advance to avoid a $25 late cancellation fee. "
                    "Routine checkups can be scheduled Monday through Friday between 8:00 AM and 5:30 PM. "
                    "Same-day walk-in appointments are available for urgent minor injuries between 9:00 AM and 1:00 PM on Saturdays. "
                    "Patients must arrive 15 minutes before their scheduled appointment with a valid photo ID and insurance card."
                ),
                status=KBWorkflowStatus.PUBLISHED
            ),
            author_id=admin_c.id
        )
        KnowledgeBaseService.create_document(
            db,
            clinic.id,
            DocumentCreate(
                title="Insurance Network and Copayment Terms",
                category="Billing & Copayments",
                category_id=cat_c_billing.id,
                source_type="policy",
                content=(
                    "HealthFirst participates with Medicare, Blue Cross Blue Shield, Aetna, and UnitedHealthcare. "
                    "Standard primary care specialist copayments are $30 for in-network participants. "
                    "Self-pay patients receive a 20% discount if settled in full on the date of examination. "
                    "The clinic strictly does not offer verbal discounts or fee waivers over the telephone without written billing department sign-off."
                ),
                status=KBWorkflowStatus.PUBLISHED
            ),
            author_id=admin_c.id
        )

        # Clinic Draft Document
        KnowledgeBaseService.create_document(
            db,
            clinic.id,
            DocumentCreate(
                title="Pediatric Telehealth Protocols (Draft Review)",
                category="Clinical Triage & Emergencies",
                category_id=cat_c_urgent.id,
                source_type="procedure",
                content="Protocols for remote pediatric video consults. Requires parental consent and video recording.",
                status=KBWorkflowStatus.DRAFT
            ),
            author_id=admin_c.id
        )

        # Clinic Published FAQs (Q&A Entries)
        KnowledgeBaseService.create_faq(
            db,
            clinic.id,
            FAQItemCreate(
                question="What is the fee if I cancel my clinic appointment less than 24 hours in advance?",
                answer="Appointments cancelled with less than 24 hours notice incur a $25 late cancellation fee.",
                category="Scheduling & Appointments",
                category_id=cat_c_sched.id,
                status=KBWorkflowStatus.PUBLISHED
            )
        )
        KnowledgeBaseService.create_faq(
            db,
            clinic.id,
            FAQItemCreate(
                question="What should I do if I am experiencing acute chest pain or difficulty breathing?",
                answer="If you are experiencing chest pain, difficulty breathing, or severe acute trauma, immediately hang up and dial 911 or visit the nearest emergency room. HealthFirst clinic does not handle critical acute trauma.",
                category="Clinical Triage & Emergencies",
                category_id=cat_c_urgent.id,
                status=KBWorkflowStatus.PUBLISHED
            )
        )
        KnowledgeBaseService.create_faq(
            db,
            clinic.id,
            FAQItemCreate(
                question="How do I request a routine prescription medication refill?",
                answer="Prescription refills should be submitted through your local pharmacy or our secure patient portal at least 48 business hours prior to exhausting your current supply.",
                category="Clinical Triage & Emergencies",
                category_id=cat_c_urgent.id,
                status=KBWorkflowStatus.PUBLISHED
            )
        )

        # Clinic Unanswered Question (Gap Table)
        RetrievalService.log_unanswered_question(
            db=db,
            organisation_id=clinic.id,
            question="Do your doctors perform elective cosmetic rhinoplasty surgeries on weekends?",
            channel="chat",
            caller_identifier="web_visitor_992",
            confidence_score=0.18,
            detected_category="Plastic Surgery"
        )

        # Clinic Seed Ticket
        TicketService.create_ticket(
            db,
            clinic.id,
            TicketCreate(
                customer_name="Robert Smith",
                customer_phone="+15551234567",
                category=IssueCategory.INQUIRY,
                priority=TicketPriority.MEDIUM,
                subject="Inquiry regarding Blue Cross copay for dermatology visit",
                description="Caller wanted confirmation of dermatology copay under in-network plan.",
                source_channel="voice"
            )
        )
        ensure_opening_hours_faq(db, clinic, "clinic")
        seed_demo_calls_and_tickets(
            db,
            clinic,
            "clinic",
            [dept_clinic_triage, dept_clinic_records, dept_clinic_billing],
            [admin_c, supervisor_c, agent_c1, agent_c2]
        )
        print(" Tenant 2 (HealthFirst Medical Clinic) seeded with Categories, Documents, FAQs, Calls & Tickets.")

        print("\n=== 4. Seeding Usage & Billing Records ===")
        now = datetime.now(timezone.utc)
        # Seed billing record for Meridian Bank
        b1 = BillingRecord(
            organisation_id=bank.id,
            invoice_number="INV-BNK-202611-0001",
            billing_period="2026-11",
            ai_minutes_consumed=3420,
            ai_minutes_quota=15000,
            calls_processed=248,
            tickets_logged=19,
            chat_sessions=85,
            base_fee=499.0,
            overage_fee=0.0,
            total_amount=499.0,
            currency="USD",
            payment_status=PaymentStatus.PAID.value,
            due_date=now + timedelta(days=15),
            paid_at=now
        )
        db.add(b1)

        # Seed billing record for HealthFirst Clinic
        b2 = BillingRecord(
            organisation_id=clinic.id,
            invoice_number="INV-CLN-202611-0002",
            billing_period="2026-11",
            ai_minutes_consumed=5120,
            ai_minutes_quota=5000,
            calls_processed=182,
            tickets_logged=14,
            chat_sessions=64,
            base_fee=299.0,
            overage_fee=6.0,  # 120 mins overage @ $0.05
            total_amount=305.0,
            currency="USD",
            payment_status=PaymentStatus.PENDING.value,
            due_date=now + timedelta(days=15)
        )
        db.add(b2)
        if is_demo:
            seed_demo_organisations(db)
        db.commit()
        print(" Seeded 2 Billing & Usage Invoices (Meridian Bank: Paid, HealthFirst Clinic: Pending).")

        print("\n=======================================================")
        print(" SEEDING COMPLETE! Multi-Tenant Demo Data Ready:")
        print(" Platform Owner: owner@callcentre.platform / OwnerPass123!")
        print(" ------------------------------------------------------")
        print(" Meridian Trust Bank (slug: meridian-bank, Enterprise All Channels):")
        print("   - Admin:      admin@meridianbank.com / AdminPass123!")
        print("   - Supervisor: supervisor@meridianbank.com / SuperPass123!")
        print("   - Agent 1:    agent.john@meridianbank.com / AgentPass123! (Customer Care)")
        print("   - Agent 2:    agent.lisa@meridianbank.com / AgentPass123! (Fraud & Security)")
        print(" ------------------------------------------------------")
        print(" HealthFirst Medical Clinic (slug: healthfirst-clinic, Healthcare All Channels):")
        print("   - Admin:      admin@healthfirst.com / AdminPass123!")
        print("   - Supervisor: supervisor@healthfirst.com / SuperPass123!")
        print("   - Agent 1:    agent.sarah@healthfirst.com / AgentPass123! (Appointments)")
        print("   - Agent 2:    agent.david@healthfirst.com / AgentPass123! (Front Desk)")
        print(" ------------------------------------------------------")
        print(" Sunrise Clinic (slug: sunrise-clinic, Voice-only):")
        print("   - Admin:      priya@sunriseclinic.com / DemoPass123!")
        print("   - Supervisor: supervisor@sunrise-clinic.com / SuperPass123!")
        print("   - Agent 1:    amina@sunriseclinic.com / DemoPass123!")
        print("   - Agent 2:    agent2@sunrise-clinic.com / DemoPass123!")
        print(" ------------------------------------------------------")
        print(" QuickCart Store (slug: quickcart-store, Chat + WhatsApp):")
        print("   - Admin:      rohan@quickcart.com / DemoPass123!")
        print("   - Supervisor: supervisor@quickcart-store.com / SuperPass123!")
        print("   - Agent 1:    agent1@quickcart-store.com / DemoPass123!")
        print("   - Agent 2:    agent2@quickcart-store.com / DemoPass123!")
        print("=======================================================")

    finally:
        db.close()


if __name__ == "__main__":
    run_seed()
