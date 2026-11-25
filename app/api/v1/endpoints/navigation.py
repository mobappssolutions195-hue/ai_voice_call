import os
from typing import List, Optional
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.user import User, UserRole
from app.models.organisation import Organisation

router = APIRouter()


class NavigationItem(BaseModel):
    title: str
    path: str
    icon: Optional[str] = None
    badge: Optional[str] = None
    service_required: Optional[str] = None


class NavigationResponse(BaseModel):
    role: str
    role_label: str
    user_id: str
    user_email: str
    full_name: str
    organisation_id: Optional[str] = None
    organisation_name: str
    enabled_channels: List[str]
    items: List[NavigationItem]
    demo_mode: bool


ROLE_DISPLAY_LABELS = {
    UserRole.PLATFORM_OWNER.value: "Platform Owner",
    UserRole.ORG_ADMIN.value: "Org Admin",
    UserRole.SUPERVISOR.value: "Supervisor",
    UserRole.AGENT.value: "Agent",
}


@router.get("/navigation", response_model=NavigationResponse)
def get_user_navigation(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Returns role-based dynamic navigation items filtered by the organisation's enabled services.
    - platform_owner: Dashboard, Organisations, All Staff, Usage & Billing, Reports, System Health, Audit Log.
    - org_admin: Dashboard, Settings, Knowledge Base, Tickets, Voice (needs voice), Chat & WhatsApp (needs chat or whatsapp), Campaigns (needs campaigns), Reports, Team & Staff.
    - supervisor: Supervisor Dashboard, Tickets, Voice monitor (voice), Chat monitor (chat or whatsapp), Reports.
    - agent: Agent Desk and Voice Softphone (voice), Chat & WhatsApp Inbox (chat or whatsapp), My Tickets, My Status.
    """
    role = current_user.role
    org = None
    if current_user.organisation_id:
        org = db.query(Organisation).filter(Organisation.id == current_user.organisation_id).first()

    org_name = org.name if org else ("Global Platform" if role == UserRole.PLATFORM_OWNER.value else "Unknown")
    channels = (org.enabled_channels or ["voice", "chat", "whatsapp", "campaigns"]) if org else ["voice", "chat", "whatsapp", "campaigns"]
    is_demo = os.getenv("DEMO_MODE", "false").lower() in ("1", "true", "yes") or getattr(settings, "DEMO_MODE", False)

    items: List[NavigationItem] = []

    if role == UserRole.PLATFORM_OWNER.value:
        items = [
            NavigationItem(title="Dashboard", path="/platform-owner#overview", icon="📊"),
            NavigationItem(title="Organisations", path="/platform-owner#organisations", icon="🏢"),
            NavigationItem(title="All Staff", path="/platform-owner#staff", icon="👥"),
            NavigationItem(title="Usage & Billing", path="/platform-owner#billing", icon="💳"),
            NavigationItem(title="Reports", path="/reports", icon="📈"),
            NavigationItem(title="System Health", path="/platform-owner#system", icon="🖥️"),
            NavigationItem(title="Audit Log", path="/platform-owner#audit", icon="📜"),
        ]
    elif role == UserRole.ORG_ADMIN.value:
        # org_admin: Dashboard, Team & Staff, Knowledge Base, Tickets, Voice Calls*, Chat & WhatsApp*, Campaigns*, Reports, Settings
        items = [
            NavigationItem(title="Dashboard", path="/reports", icon="📊"),
            NavigationItem(title="Team & Staff", path="/agent-workspace#team", icon="👥"),
            NavigationItem(title="Knowledge Base", path="/agent-workspace#kb", icon="📚"),
            NavigationItem(title="Tickets", path="/agent-workspace#tickets", icon="🎫"),
        ]
        if "voice" in channels:
            items.append(NavigationItem(title="Voice Calls", path="/agent-workspace#voice-calls", icon="📞", service_required="voice"))
        if "chat" in channels or "whatsapp" in channels:
            items.append(NavigationItem(title="Chat & WhatsApp", path="/agent-workspace#chat", icon="💬", service_required="chat"))
        if "campaigns" in channels:
            items.append(NavigationItem(title="Campaigns", path="/campaigns", icon="📢", service_required="campaigns"))
        items.append(NavigationItem(title="Reports", path="/reports", icon="📈"))
        items.append(NavigationItem(title="Settings", path="/agent-workspace#settings", icon="⚙️"))

    elif role == UserRole.SUPERVISOR.value:
        # supervisor: Dashboard, Live Calls*, Chat & WhatsApp*, Tickets, Team Status, Reports
        items = [
            NavigationItem(title="Dashboard", path="/agent-workspace#dashboard", icon="📊"),
        ]
        if "voice" in channels:
            items.append(NavigationItem(title="Live Calls", path="/agent-workspace#voice-monitor", icon="📞", service_required="voice"))
        if "chat" in channels or "whatsapp" in channels:
            items.append(NavigationItem(title="Chat & WhatsApp", path="/agent-workspace#chat-monitor", icon="💬", service_required="chat"))
        items.append(NavigationItem(title="Tickets", path="/agent-workspace#tickets", icon="🎫"))
        items.append(NavigationItem(title="Team Status", path="/agent-workspace#status", icon="👥"))
        items.append(NavigationItem(title="Reports", path="/reports", icon="📈"))

    elif role == UserRole.AGENT.value:
        # agent: My Workspace, My Tickets, Knowledge Base (read-only), My Performance (*hide if company lacks that service)
        items = [
            NavigationItem(title="My Workspace", path="/agent-workspace#workspace", icon="🎧"),
            NavigationItem(title="My Tickets", path="/agent-workspace#my-tickets", icon="🎫"),
            NavigationItem(title="Knowledge Base (read-only)", path="/agent-workspace#kb", icon="📚"),
            NavigationItem(title="My Performance", path="/agent-workspace#performance", icon="📈"),
        ]

    return NavigationResponse(
        role=role,
        role_label=ROLE_DISPLAY_LABELS.get(role, role.title()),
        user_id=current_user.id,
        user_email=current_user.email,
        full_name=current_user.full_name or current_user.email,
        organisation_id=current_user.organisation_id,
        organisation_name=org_name,
        enabled_channels=channels,
        items=items,
        demo_mode=is_demo
    )
