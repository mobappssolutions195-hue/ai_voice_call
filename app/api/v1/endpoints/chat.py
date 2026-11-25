from typing import List, Optional
from fastapi import APIRouter, Depends, status, Query
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.dependencies import get_current_tenant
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
