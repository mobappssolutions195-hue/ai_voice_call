from datetime import datetime, timedelta, timezone
from typing import Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_tenant, get_current_user, RequireRole
from app.core.exceptions import ResourceNotFoundException
from app.core.tenant import scoped_query, set_current_tenant_id
from app.models.chat import ChatMessage, ChatSession, ChatSessionStatus, MessageSender
from app.models.customer import Customer
from app.models.user import User, UserRole
from app.models.whatsapp_template import WhatsAppTemplate
from app.schemas.chat import ChatMessageSend
from app.services.audit_service import OrganisationAuditService
from app.services.chat_service import ChatService

router = APIRouter()


class WhatsAppReplyRequest(BaseModel):
    content: Optional[str] = None
    template_name: Optional[str] = None


class WhatsAppWebhookSimRequest(BaseModel):
    session_id: Optional[str] = None
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    content: str = Field(..., min_length=1)


def _within_24h(session: ChatSession, now: datetime) -> bool:
    ref = session.last_customer_message_at or session.updated_at or session.created_at
    if not ref:
        return False
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=timezone.utc)
    return (now - ref) <= timedelta(hours=24)


def _serialize_thread(s: ChatSession, user_map: dict, now: datetime) -> dict:
    return {
        "id": s.id,
        "session_token": s.session_token,
        "customer_id": s.customer_id,
        "customer_name": s.customer_name,
        "customer_phone": s.customer_phone,
        "channel": s.channel,
        "status": s.status,
        "assigned_agent_id": s.assigned_agent_id,
        "assigned_agent_name": user_map.get(s.assigned_agent_id) if s.assigned_agent_id else None,
        "ticket_id": s.ticket_id,
        "ticket_number": s.ticket_number,
        "within_24h": _within_24h(s, now),
        "last_customer_message_at": s.last_customer_message_at.isoformat() if s.last_customer_message_at else None,
        "updated_at": s.updated_at.isoformat() if s.updated_at else None,
        "created_at": s.created_at.isoformat() if s.created_at else None,
        "messages": [
            {
                "id": m.id,
                "sender": m.sender,
                "content": m.content,
                "confidence_score": m.confidence_score,
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m in (s.messages or [])
        ],
    }


@router.get("/threads")
def list_whatsapp_threads(
    current_tenant=Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value, UserRole.AGENT.value])),
    db: Session = Depends(get_db),
):
    set_current_tenant_id(current_tenant.id)
    now = datetime.now(timezone.utc)
    user_map = {u.id: u.full_name for u in scoped_query(db, User).all()}
    sessions = (
        scoped_query(db, ChatSession)
        .filter(ChatSession.channel == "whatsapp")
        .order_by(ChatSession.updated_at.desc())
        .limit(50)
        .all()
    )
    return [_serialize_thread(s, user_map, now) for s in sessions]


@router.post("/threads/{session_id}/reply")
def reply_whatsapp_thread(
    session_id: str,
    payload: WhatsAppReplyRequest,
    current_tenant=Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value, UserRole.AGENT.value])),
    db: Session = Depends(get_db),
):
    set_current_tenant_id(current_tenant.id)
    now = datetime.now(timezone.utc)
    sess = scoped_query(db, ChatSession).filter(ChatSession.id == session_id, ChatSession.channel == "whatsapp").first()
    if not sess:
        raise ResourceNotFoundException("ChatSession")

    if payload.template_name:
        tpl = scoped_query(db, WhatsAppTemplate).filter(WhatsAppTemplate.name == payload.template_name).first()
        if not tpl:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="WhatsApp template not found")
        if tpl.status != "APPROVED":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only approved templates may be sent")
        rendered = (payload.content or tpl.body).replace("{{name}}", sess.customer_name or "Customer")
        text_to_send = f"[Template: {tpl.name}] {rendered}"
        audit_action = "whatsapp.template_sent"
    else:
        if not _within_24h(sess, now):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="24-hour customer service window closed; send an approved template instead.",
            )
        if not (payload.content and payload.content.strip()):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Message content is required")
        text_to_send = payload.content.strip()
        audit_action = "whatsapp.agent_reply"

    msg = ChatMessage(
        id=str(uuid.uuid4()),
        organisation_id=current_tenant.id,
        session_id=sess.id,
        sender=MessageSender.AGENT.value,
        content=text_to_send,
        confidence_score=None,
    )
    sess.assigned_agent_id = current_user.id
    db.add(msg)
    db.commit()
    OrganisationAuditService.log_action(
        db=db,
        organisation_id=current_tenant.id,
        action=audit_action,
        actor_user_id=current_user.id,
        new_value={"entity": "ChatSession", "customer": sess.customer_name, "preview": text_to_send[:100]},
    )
    user_map = {u.id: u.full_name for u in scoped_query(db, User).all()}
    db.refresh(sess)
    return _serialize_thread(sess, user_map, now)


@router.post("/threads/{session_id}/handback-ai")
def handback_whatsapp_to_ai(
    session_id: str,
    current_tenant=Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value, UserRole.AGENT.value])),
    db: Session = Depends(get_db),
):
    set_current_tenant_id(current_tenant.id)
    now = datetime.now(timezone.utc)
    sess = scoped_query(db, ChatSession).filter(ChatSession.id == session_id, ChatSession.channel == "whatsapp").first()
    if not sess:
        raise ResourceNotFoundException("ChatSession")

    sess.status = ChatSessionStatus.ACTIVE.value
    sess.is_queued = False
    sess.assigned_agent_id = None
    db.add(ChatMessage(
        id=str(uuid.uuid4()),
        organisation_id=current_tenant.id,
        session_id=sess.id,
        sender=MessageSender.AI.value,
        content=f"{current_user.full_name} handed this conversation back to the AI assistant.",
        confidence_score=1.0,
    ))
    db.commit()
    OrganisationAuditService.log_action(
        db=db,
        organisation_id=current_tenant.id,
        action="whatsapp.handed_to_ai",
        actor_user_id=current_user.id,
        new_value={"entity": "ChatSession", "customer": sess.customer_name},
    )
    user_map = {u.id: u.full_name for u in scoped_query(db, User).all()}
    db.refresh(sess)
    return _serialize_thread(sess, user_map, now)


@router.post("/simulate-inbound")
def simulate_whatsapp_webhook(
    payload: WhatsAppWebhookSimRequest,
    current_tenant=Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db),
):
    """Simulate an inbound Cloud API WhatsApp webhook and run grounded AI auto-reply."""
    set_current_tenant_id(current_tenant.id)
    now = datetime.now(timezone.utc)
    sess = None
    if payload.session_id:
        sess = scoped_query(db, ChatSession).filter(ChatSession.id == payload.session_id, ChatSession.channel == "whatsapp").first()

    if not sess:
        cust = None
        if payload.customer_phone:
            cust = scoped_query(db, Customer).filter(Customer.phone == payload.customer_phone).first()
        sess = ChatSession(
            id=str(uuid.uuid4()),
            organisation_id=current_tenant.id,
            session_token=f"wa_{uuid.uuid4().hex}",
            customer_id=cust.id if cust else None,
            customer_name=payload.customer_name or (cust.full_name if cust else "WhatsApp Customer"),
            customer_phone=payload.customer_phone or (cust.phone if cust else "+91 98000 00000"),
            channel="whatsapp",
            status=ChatSessionStatus.ACTIVE.value,
            last_customer_message_at=now,
        )
        db.add(sess)
        db.commit()
        db.refresh(sess)
    else:
        sess.last_customer_message_at = now
        db.commit()

    ai_msg = ChatService.send_message(
        db=db,
        organisation=current_tenant,
        session_id=sess.id,
        req=ChatMessageSend(content=payload.content),
        sender=MessageSender.CUSTOMER.value,
    )
    db.refresh(sess)
    webhook_payload = {
        "object": "whatsapp_business_account",
        "entry": [{
            "id": current_tenant.slug,
            "changes": [{
                "field": "messages",
                "value": {
                    "messaging_product": "whatsapp",
                    "contacts": [{"profile": {"name": sess.customer_name}, "wa_id": sess.customer_phone}],
                    "messages": [{
                        "from": sess.customer_phone,
                        "id": f"wamid.{uuid.uuid4().hex[:16]}",
                        "timestamp": str(int(now.timestamp())),
                        "type": "text",
                        "text": {"body": payload.content},
                    }],
                },
            }],
        }],
    }
    user_map = {u.id: u.full_name for u in scoped_query(db, User).all()}
    return {
        "delivered": True,
        "ai_replies": 1 if ai_msg else 0,
        "webhook_payload": webhook_payload,
        "thread": _serialize_thread(sess, user_map, now),
    }

