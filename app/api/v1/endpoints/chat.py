from typing import List, Optional, Dict, Any
import uuid
from fastapi import APIRouter, Depends, status, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.dependencies import get_current_tenant, get_current_user, RequireRole
from app.core.tenant import scoped_query, set_current_tenant_id
from app.models.chat import ChatSession, ChatMessage, MessageSender
from app.models.user import User, UserRole
from app.services.audit_service import OrganisationAuditService
from app.schemas.chat import (
    ChatStartRequest,
    ChatMessageSend,
    ChatMessageResponse,
    ChatSessionResponse,
    WidgetConfigResponse,
    WidgetSessionStartRequest,
    WidgetSessionResponse,
    WidgetMessageSendRequest,
    WidgetMessageResponse,
)
from app.services.chat_service import ChatService
from app.core.exceptions import ResourceNotFoundException

router = APIRouter()


# =============================================================================
# Authenticated Admin / Agent Chat Endpoints
# =============================================================================

@router.post("/sessions", response_model=ChatSessionResponse, status_code=status.HTTP_201_CREATED)
def start_chat_session(
    chat_req: ChatStartRequest,
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """Start an authenticated customer chat or incoming WhatsApp session."""
    session = ChatService.start_session(db, current_tenant.id, chat_req)
    return ChatSessionResponse.model_validate(session)


@router.post("/sessions/{session_id}/messages", response_model=ChatMessageResponse)
def send_chat_message(
    session_id: str,
    msg_in: ChatMessageSend,
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """
    Send a message in the chat session.
    If sent by customer, the AI answers using the tenant's approved knowledge base.
    """
    msg = ChatService.send_message(
        db=db,
        organisation=current_tenant,
        session_id=session_id,
        req=msg_in
    )
    return ChatMessageResponse.model_validate(msg)


@router.get("/sessions", response_model=List[ChatSessionResponse])
def list_chat_sessions(
    channel: Optional[str] = Query(None, description="Optional channel filter (web, whatsapp)"),
    status: Optional[str] = Query(None, description="Optional status filter"),
    limit: int = Query(50, description="Max sessions to return"),
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """List authenticated customer chat and WhatsApp sessions for the tenant."""
    from app.models.chat import ChatSession
    query = db.query(ChatSession).filter(ChatSession.organisation_id == current_tenant.id)
    if channel:
        query = query.filter(ChatSession.channel == channel)
    if status:
        query = query.filter(ChatSession.status == status)
    sessions = query.order_by(ChatSession.created_at.desc()).limit(limit).all()
    return [ChatSessionResponse.model_validate(s) for s in sessions]


@router.get("/sessions/{session_id}", response_model=ChatSessionResponse)
def get_chat_session(
    session_id: str,
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """Retrieve full chat session history and message transcripts."""
    session = ChatService.get_session(db, current_tenant.id, session_id)
    if not session:
        raise ResourceNotFoundException("ChatSession")
    return ChatSessionResponse.model_validate(session)


# =============================================================================
# Public Embeddable Chat Widget Endpoints (No JWT required)
# Powered by single <script src="/widget.js" data-org="<ORG_SLUG>"></script>
# =============================================================================

@router.get("/widget/config", response_model=WidgetConfigResponse)
def get_widget_configuration(
    org: str = Query(..., description="Organisation ID or slug (e.g. meridian-bank, healthfirst-clinic)"),
    db: Session = Depends(get_db)
):
    """
    Returns public branding, colors, logo, and greetings for the embeddable chat widget.
    Enforces tenant scoping by organisation ID or slug.
    """
    return ChatService.get_widget_config(db, org)


@router.post("/widget/session", response_model=WidgetSessionResponse, status_code=status.HTTP_201_CREATED)
def start_widget_session(
    session_in: WidgetSessionStartRequest,
    db: Session = Depends(get_db)
):
    """
    Initializes a visitor chat session from an embedded widget script on an external website.
    """
    return ChatService.start_widget_session(db, session_in)


@router.post("/widget/message", response_model=WidgetMessageResponse)
def send_widget_message(
    msg_in: WidgetMessageSendRequest,
    db: Session = Depends(get_db)
):
    """
    Process message from embeddable widget:
    - Uses the EXACT same knowledge base & grounded RAG AI service.
    - If low confidence (< 0.75) or complaint, automatically creates a ticket & queues for human agent.
    """
    return ChatService.process_widget_message(db, msg_in)


class WidgetSettingsUpdate(BaseModel):
    display_name: Optional[str] = None
    primary_color: Optional[str] = None
    allowed_website: Optional[str] = None
    welcome_message: Optional[str] = None
    enabled: Optional[bool] = None


class WidgetThreadReplyRequest(BaseModel):
    content: str = Field(..., min_length=1)


@router.get("/widget/settings")
def get_org_widget_settings(
    current_tenant=Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
):
    branding = dict(current_tenant.branding or {})
    return {
        "organisation_id": current_tenant.id,
        "slug": current_tenant.slug,
        "display_name": branding.get("display_name") or current_tenant.name,
        "primary_color": branding.get("primary_color") or "#0f766e",
        "allowed_website": branding.get("allowed_website") or "",
        "welcome_message": branding.get("welcome_message") or branding.get("greeting_message") or f"Hello! Welcome to {current_tenant.name}. How can I help today?",
        "enabled": branding.get("enabled", True),
        "embed_code": f'<script src="/widget.js" data-org="{current_tenant.slug}"></script>',
    }


@router.put("/widget/settings")
def update_org_widget_settings(
    payload: WidgetSettingsUpdate,
    current_tenant=Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db),
):
    branding = dict(current_tenant.branding or {})
    updates = payload.model_dump(exclude_unset=True)
    for k, v in updates.items():
        if v is not None:
            branding[k] = v
    if "welcome_message" in updates and updates["welcome_message"] is not None:
        branding["greeting_message"] = updates["welcome_message"]
    current_tenant.branding = branding
    db.commit()
    db.refresh(current_tenant)
    OrganisationAuditService.log_action(
        db=db,
        organisation_id=current_tenant.id,
        action="widget.settings_updated",
        actor_user_id=current_user.id,
        new_value={"display_name": branding.get("display_name"), "enabled": branding.get("enabled", True)},
    )
    return {
        "organisation_id": current_tenant.id,
        "slug": current_tenant.slug,
        "display_name": branding.get("display_name") or current_tenant.name,
        "primary_color": branding.get("primary_color") or "#0f766e",
        "allowed_website": branding.get("allowed_website") or "",
        "welcome_message": branding.get("welcome_message") or "",
        "enabled": branding.get("enabled", True),
        "embed_code": f'<script src="/widget.js" data-org="{current_tenant.slug}"></script>',
    }


@router.get("/widget/threads")
def list_org_widget_threads(
    current_tenant=Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db),
):
    set_current_tenant_id(current_tenant.id)
    sessions = (
        scoped_query(db, ChatSession)
        .filter(ChatSession.channel == "web")
        .order_by(ChatSession.updated_at.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": s.id,
            "session_token": s.session_token,
            "customer_name": s.customer_name,
            "customer_phone": s.customer_phone,
            "status": s.status,
            "ticket_number": s.ticket_number,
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
        for s in sessions
    ]


@router.post("/widget/threads/{session_id}/reply")
def reply_widget_thread(
    session_id: str,
    payload: WidgetThreadReplyRequest,
    current_tenant=Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db),
):
    set_current_tenant_id(current_tenant.id)
    sess = scoped_query(db, ChatSession).filter(ChatSession.id == session_id, ChatSession.channel == "web").first()
    if not sess:
        raise ResourceNotFoundException("ChatSession")
    msg = ChatMessage(
        id=str(uuid.uuid4()),
        organisation_id=current_tenant.id,
        session_id=sess.id,
        sender=MessageSender.AGENT.value,
        content=payload.content.strip(),
        confidence_score=None,
    )
    sess.assigned_agent_id = current_user.id
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return {
        "id": msg.id,
        "sender": msg.sender,
        "content": msg.content,
        "created_at": msg.created_at.isoformat() if msg.created_at else None,
    }
