import uuid
from datetime import datetime, timezone
from typing import List, Optional, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import or_

from app.models.chat import ChatSession, ChatMessage, ChatSessionStatus, MessageSender
from app.models.organisation import Organisation
from app.schemas.chat import (
    ChatStartRequest,
    ChatMessageSend,
    WidgetConfigResponse,
    WidgetSessionStartRequest,
    WidgetSessionResponse,
    WidgetMessageSendRequest,
    WidgetMessageResponse,
)
from app.schemas.ai import AIPromptRequest
from app.services.ai_service import AIAgentService
from app.services.ticket_service import TicketService
from app.core.exceptions import ResourceNotFoundException
from app.core.business_hours import is_within_business_hours
from app.core.websocket_manager import ws_manager
from app.services.access_guard import check_org_access
from app.services.usage_service import UsageService


class ChatService:
    @staticmethod
    def start_session(
        db: Session,
        organisation_id: str,
        req: ChatStartRequest
    ) -> ChatSession:
        org = db.query(Organisation).filter(Organisation.id == organisation_id).first()
        if not org:
            raise ResourceNotFoundException("Organisation")
        check_org_access(db, org, "chat")

        token = f"chat_{uuid.uuid4().hex}"
        session = ChatSession(
            id=str(uuid.uuid4()),
            organisation_id=organisation_id,
            session_token=token,
            customer_name=req.customer_name,
            customer_phone=req.customer_phone,
            channel=req.channel,
            status=ChatSessionStatus.ACTIVE.value
        )
        db.add(session)
        db.commit()
        db.refresh(session)
        return session

    @staticmethod
    def send_message(
        db: Session,
        organisation: Organisation,
        session_id: str,
        req: ChatMessageSend,
        sender: str = MessageSender.CUSTOMER.value
    ) -> ChatMessage:
        session = db.query(ChatSession).filter(
            ChatSession.id == session_id,
            ChatSession.organisation_id == organisation.id
        ).first()

        if not session:
            raise ResourceNotFoundException("ChatSession")

        check_org_access(db, organisation, "chat")
        UsageService.record_usage(
            db=db,
            organisation_id=organisation.id,
            channel="chat",
            quantity=1,
            unit="messages",
            reference_id=session_id
        )

        # Save user message
        user_msg = ChatMessage(
            id=str(uuid.uuid4()),
            organisation_id=organisation.id,
            session_id=session.id,
            sender=sender,
            content=req.content,
            confidence_score=None
        )
        db.add(user_msg)
        db.flush()

        # If sent by customer, trigger grounded AI response
        if sender == MessageSender.CUSTOMER.value:
            ai_req = AIPromptRequest(
                customer_query=req.content,
                customer_phone=session.customer_phone,
                customer_name=session.customer_name,
                channel=session.channel
            )
            ai_res = AIAgentService.process_query(db, organisation, ai_req)

            ai_msg = ChatMessage(
                id=str(uuid.uuid4()),
                organisation_id=organisation.id,
                session_id=session.id,
                sender=MessageSender.AI.value,
                content=ai_res.answer,
                confidence_score=ai_res.confidence_score
            )
            db.add(ai_msg)

            user_text = (req.content or "").lower()
            is_complaint = any(w in user_text for w in ["complaint", "unhappy", "terrible", "angry", "dissatisfied", "dispute"])
            if ai_res.is_escalated or is_complaint:
                session.status = ChatSessionStatus.ESCALATED.value
                session.is_queued = True
                session.queue_entered_at = datetime.now(timezone.utc)

                # Auto-create or link ticket for repeat customers / complaints / escalations
                t, _ = TicketService.auto_create_or_link_ticket(
                    db=db,
                    organisation_id=organisation.id,
                    customer_phone=session.customer_phone or "web_chat",
                    customer_name=session.customer_name or "Chat Customer",
                    query_text=req.content,
                    channel=session.channel,
                    is_complaint=is_complaint,
                    is_unresolved=ai_res.is_escalated,
                    escalation_reason=ai_res.escalation_reason or ("Customer Complaint: " + req.content[:80])
                )
                session.ticket_id = t.id
                session.ticket_number = t.ticket_number

                # Broadcast real-time WebSocket update to agent workspace
                ws_manager.broadcast_sync(
                    organisation.id,
                    "CHAT_QUEUED",
                    {
                        "session_id": session.id,
                        "customer_name": session.customer_name,
                        "ticket_number": t.ticket_number,
                        "channel": session.channel
                    }
                )

            db.commit()
            db.refresh(ai_msg)
            return ai_msg

        db.commit()
        db.refresh(user_msg)
        return user_msg

    @staticmethod
    def get_session(db: Session, organisation_id: str, session_id: str) -> Optional[ChatSession]:
        return db.query(ChatSession).filter(
            ChatSession.id == session_id,
            ChatSession.organisation_id == organisation_id
        ).first()

    # =========================================================================
    # Embeddable Chat Widget Services (Single script tag per organisation)
    # =========================================================================

    @staticmethod
    def resolve_organisation(db: Session, org_identifier: str) -> Organisation:
        """Resolves tenant organisation by slug or UUID, with fallback aliases."""
        org = db.query(Organisation).filter(
            or_(Organisation.slug == org_identifier, Organisation.id == org_identifier)
        ).first()
        if not org and org_identifier in ["bank-alpha", "meridian-bank"]:
            org = db.query(Organisation).filter(
                or_(Organisation.slug == "meridian-bank", Organisation.slug == "bank-alpha")
            ).first()
        if not org and org_identifier in ["clinic-beta", "healthfirst-clinic"]:
            org = db.query(Organisation).filter(
                or_(Organisation.slug == "healthfirst-clinic", Organisation.slug == "clinic-beta")
            ).first()
        if not org:
            raise ResourceNotFoundException("Organisation")
        return org

    @staticmethod
    def get_widget_config(db: Session, org_identifier: str) -> WidgetConfigResponse:
        """Returns public branding and configuration for the embeddable chat widget."""
        org = ChatService.resolve_organisation(db, org_identifier)
        enabled_channels = getattr(org, "enabled_channels", None) or ["voice", "chat", "whatsapp", "campaigns"]
        is_chat_enabled = "chat" in enabled_channels and org.is_active and org.status != "suspended"

        branding = org.branding or {}

        primary_color = branding.get("primary_color", "#2563eb")
        logo_url = branding.get("logo_url", "https://cdn.jsdelivr.net/gh/twitter/twemoji@14.0.2/assets/72x72/1f916.png")
        tagline = branding.get("company_tagline", "AI Customer Assistant")

        if not is_chat_enabled:
            greeting = "Service not available. Online chat support is currently disabled for this organisation."
        else:
            greeting = (
                (org.branding or {}).get("greeting_message")
                or (org.branding or {}).get("greeting_text")
                or f"Hello! Welcome to {org.name}. How can I assist you today?"
            )

        return WidgetConfigResponse(
            organisation_id=org.id,
            name=org.name,
            slug=org.slug,
            branding={
                "primary_color": primary_color,
                "logo_url": logo_url,
                "tagline": tagline
            },
            greeting_message=greeting,
            business_hours=org.business_hours,
            languages=org.languages or ["en"]
        )

    @staticmethod
    def start_widget_session(db: Session, req: WidgetSessionStartRequest) -> WidgetSessionResponse:
        """Initializes a public widget session for an anonymous or returning visitor."""
        org = ChatService.resolve_organisation(db, req.org)
        enabled_channels = getattr(org, "enabled_channels", None) or ["voice", "chat", "whatsapp", "campaigns"]
        is_chat_enabled = "chat" in enabled_channels and org.is_active and org.status != "suspended"

        token = f"wgt_{uuid.uuid4().hex}"

        session = ChatSession(
            id=str(uuid.uuid4()),
            organisation_id=org.id,
            session_token=token,
            customer_name=req.customer_name or "Website Visitor",
            customer_phone=req.customer_phone,
            channel="web",
            status=ChatSessionStatus.ACTIVE.value
        )
        db.add(session)
        db.commit()
        db.refresh(session)

        if not is_chat_enabled:
            greeting = "Service not available. Online chat support is currently disabled for this organisation."
        else:
            greeting = (
                (org.branding or {}).get("greeting_message")
                or (org.branding or {}).get("greeting_text")
                or f"Hello! Welcome to {org.name}. How can I assist you today?"
            )
        return WidgetSessionResponse(
            session_id=session.id,
            session_token=session.session_token,
            organisation_id=org.id,
            customer_name=session.customer_name,
            greeting_message=greeting
        )

    @staticmethod
    def process_widget_message(db: Session, req: WidgetMessageSendRequest) -> WidgetMessageResponse:
        """
        Processes visitor message in the embeddable widget:
        - Resolves tenant from session token.
        - Enforces access guard (channel enabled, suspension, billing status, chat limits).
        - Records UsageEvent for chat messages.
        - Calls the EXACT SAME KB and AI service (AIAgentService.process_query).
        - If low confidence or complaint, auto-creates ticket & queues for human agent.
        """
        session = db.query(ChatSession).filter(ChatSession.session_token == req.session_token).first()
        if not session:
            raise ResourceNotFoundException("ChatSession")

        org = db.query(Organisation).filter(Organisation.id == session.organisation_id).first()
        if not org:
            raise ResourceNotFoundException("Organisation")

        # Access guard enforcement
        check_org_access(db, org, "chat")

        # Record usage event
        UsageService.record_usage(
            db=db,
            organisation_id=org.id,
            channel="chat",
            quantity=1,
            unit="messages",
            reference_id=session.id
        )

        # Update customer phone if provided
        if req.customer_phone and not session.customer_phone:
            session.customer_phone = req.customer_phone

        # 1. Record Visitor Message
        visitor_msg = ChatMessage(
            id=str(uuid.uuid4()),
            organisation_id=org.id,
            session_id=session.id,
            sender=MessageSender.CUSTOMER.value,
            content=req.content,
            confidence_score=None
        )
        db.add(visitor_msg)
        db.flush()

        # 2. Grounded RAG Query using approved Knowledge Base
        ai_req = AIPromptRequest(
            customer_query=req.content,
            customer_phone=session.customer_phone,
            customer_name=session.customer_name,
            channel="web"
        )
        ai_res = AIAgentService.process_query(db, org, ai_req)

        # 3. Record AI Response Message
        ai_msg = ChatMessage(
            id=str(uuid.uuid4()),
            organisation_id=org.id,
            session_id=session.id,
            sender=MessageSender.AI.value,
            content=ai_res.answer,
            confidence_score=ai_res.confidence_score
        )
        db.add(ai_msg)

        # 4. Check for Escalation Triggers
        user_text = (req.content or "").lower()
        is_complaint = any(w in user_text for w in ["complaint", "unhappy", "terrible", "angry", "dissatisfied", "dispute", "fraud", "unauthorized"])
        is_human_request = any(p in user_text for p in ["human agent", "talk to a human", "speak to a human", "speak with a human", "live agent", "real person", "representative", "operator"])
        is_escalated = ai_res.is_escalated or is_complaint or is_human_request
        ticket_number = None

        if is_human_request and not ai_res.is_escalated:
            ai_res.answer = "I am transferring you to a human agent right away. A support ticket has been created for your request."
            ai_msg.content = ai_res.answer

        if is_escalated:
            session.status = ChatSessionStatus.ESCALATED.value
            session.is_queued = True
            session.queue_entered_at = datetime.now(timezone.utc)

            ticket, _ = TicketService.auto_create_or_link_ticket(
                db=db,
                organisation_id=org.id,
                customer_phone=session.customer_phone or "web_chat",
                customer_name=session.customer_name or "Web Visitor",
                query_text=req.content,
                channel="web",
                is_complaint=is_complaint,
                is_unresolved=ai_res.is_escalated or is_human_request,
                escalation_reason=ai_res.escalation_reason or ("Human Agent Requested: " if is_human_request else "Visitor Complaint: ") + req.content[:80]
            )
            session.ticket_id = ticket.id
            session.ticket_number = ticket.ticket_number
            ticket_number = ticket.ticket_number

            # Real-time WebSocket push to Agent Workspace
            ws_manager.broadcast_sync(
                org.id,
                "CHAT_QUEUED",
                {
                    "session_id": session.id,
                    "customer_name": session.customer_name,
                    "ticket_number": ticket.ticket_number,
                    "channel": "web"
                }
            )

        db.commit()

        return WidgetMessageResponse(
            answer=ai_res.answer,
            sender="ai",
            confidence_score=ai_res.confidence_score,
            is_escalated=is_escalated,
            ticket_number=ticket_number,
            escalation_reason=ai_res.escalation_reason
        )
