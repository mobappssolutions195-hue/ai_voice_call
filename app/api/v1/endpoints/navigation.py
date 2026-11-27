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
    group: Optional[str] = None
    icon: Optional[str] = None
    badge: Optional[str] = None
    service_required: Optional[str] = None


class NavigationGroup(BaseModel):
    label: str
    items: List[NavigationItem]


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
    groups: List[NavigationGroup] = []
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
    groups: List[NavigationGroup] = []

    if role == UserRole.PLATFORM_OWNER.value:
        items = [
            NavigationItem(title="Dashboard", path="/platform-owner#overview", group="PLATFORM", icon="📊"),
            NavigationItem(title="Organisations", path="/platform-owner#organisations", group="PLATFORM", icon="🏢"),
            NavigationItem(title="All Staff", path="/platform-owner#staff", group="PLATFORM", icon="👥"),
            NavigationItem(title="Usage & Billing", path="/platform-owner#billing", group="PLATFORM", icon="💳"),
            NavigationItem(title="Reports", path="/reports", group="PLATFORM", icon="📈"),
            NavigationItem(title="System Health", path="/platform-owner#system", group="PLATFORM", icon="🖥️"),
            NavigationItem(title="Audit Log", path="/platform-owner#audit", group="PLATFORM", icon="📜"),
        ]
    elif role == UserRole.ORG_ADMIN.value:
        items = [
            NavigationItem(title="Dashboard", path="/dashboard", group="OVERVIEW", icon="dashboard"),
            NavigationItem(title="Reports", path="/reports", group="OVERVIEW", icon="reports"),
            NavigationItem(title="Queue monitor", path="/queues", group="OVERVIEW", icon="queues"),
            NavigationItem(title="Tickets", path="/tickets", group="SUPPORT", icon="tickets"),
            NavigationItem(title="Customers", path="/customers", group="SUPPORT", icon="customers"),
            NavigationItem(title="Call history", path="/calls", group="SUPPORT", icon="calls"),
            NavigationItem(title="Web chatbot", path="/chat", group="CHANNELS", icon="chat"),
            NavigationItem(title="Web widget", path="/widget", group="CHANNELS", icon="widget"),
            NavigationItem(title="WhatsApp", path="/whatsapp", group="CHANNELS", icon="whatsapp"),
            NavigationItem(title="Templates & consent", path="/templates", group="CHANNELS", icon="templates"),
            NavigationItem(title="Campaigns", path="/campaigns", group="CHANNELS", icon="campaigns"),
            NavigationItem(title="Knowledge base", path="/knowledge", group="CONFIGURE", icon="knowledge"),
            NavigationItem(title="Call routing", path="/routing", group="CONFIGURE", icon="routing"),
            NavigationItem(title="AI behaviour", path="/ai-behaviour", group="CONFIGURE", icon="ai"),
            NavigationItem(title="Team", path="/team", group="CONFIGURE", icon="team"),
            NavigationItem(title="Audit log", path="/audit", group="CONFIGURE", icon="audit"),
        ]
    elif role == UserRole.SUPERVISOR.value:
        items = [
            NavigationItem(title="Queue monitor", path="/queues", group="LIVE", icon="queues"),
            NavigationItem(title="Dashboard", path="/dashboard", group="LIVE", icon="dashboard"),
            NavigationItem(title="Tickets", path="/tickets", group="RECORDS", icon="tickets"),
            NavigationItem(title="Customers", path="/customers", group="RECORDS", icon="customers"),
            NavigationItem(title="Call history", path="/calls", group="RECORDS", icon="calls"),
            NavigationItem(title="Reports", path="/reports", group="RECORDS", icon="reports"),
        ]
    elif role == UserRole.AGENT.value:
        items = [
            NavigationItem(title="Softphone", path="/softphone", group="WORKSPACE", icon="softphone"),
            NavigationItem(title="WhatsApp inbox", path="/whatsapp", group="WORKSPACE", icon="whatsapp"),
            NavigationItem(title="Tickets", path="/tickets", group="RECORDS", icon="tickets"),
            NavigationItem(title="Customers", path="/customers", group="RECORDS", icon="customers"),
        ]

    group_map = {}
    group_order = []
    for item in items:
        lbl = item.group or "MENU"
        if lbl not in group_map:
            group_map[lbl] = []
            group_order.append(lbl)
        group_map[lbl].append(item)

    groups = [NavigationGroup(label=lbl, items=group_map[lbl]) for lbl in group_order]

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
        groups=groups,
        demo_mode=is_demo
    )
