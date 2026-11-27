from fastapi import APIRouter
from app.api.v1.endpoints import (
    auth,
    public,
    organisations,
    departments,
    users,
    knowledge_base,
    ai_agent,
    tickets,
    escalation,
    chat,
    voice_simulation,
    campaigns,
    reports,
    admin_console,
    agent_workspace,
    navigation,
    customers,
    queues,
    whatsapp,
    templates_consents,
    routing,
    audit,
)

api_router = APIRouter()
api_router.include_router(navigation.router, prefix="/me", tags=["Current User Profile & Navigation"])
api_router.include_router(auth.router, prefix="/auth", tags=["Authentication & RBAC"])
api_router.include_router(public.router, prefix="/public", tags=["Public"])
api_router.include_router(organisations.router, prefix="/organisations", tags=["Tenants Management"])
api_router.include_router(departments.router, prefix="/departments", tags=["Departments Management"])
api_router.include_router(users.router, prefix="/users", tags=["Users & Staff"])
api_router.include_router(knowledge_base.router, prefix="/kb", tags=["Knowledge Base & Vector Grounding"])
api_router.include_router(ai_agent.router, prefix="/ai", tags=["AI Voice & Chat Orchestrator"])
api_router.include_router(tickets.router, prefix="/tickets", tags=["Ticketing & CRM Case Management"])
api_router.include_router(escalation.router, prefix="/escalation", tags=["Human Escalation & Live Workspace"])
api_router.include_router(chat.router, prefix="/chat", tags=["Web Chatbot & Embeddable Widget"])
api_router.include_router(voice_simulation.router, prefix="/voice", tags=["Voice Simulation & Audio Turns"])
api_router.include_router(campaigns.router, prefix="/campaigns", tags=["Outbound Campaigns"])
api_router.include_router(reports.router, prefix="/reports", tags=["Reporting & Operational Analytics"])
api_router.include_router(admin_console.router, prefix="/admin", tags=["Platform Owner Administration Console"])
api_router.include_router(agent_workspace.router, prefix="/workspace", tags=["Agent Workspace & Supervisor Operations"])
api_router.include_router(customers.router, prefix="/customers", tags=["Customers Directory"])
api_router.include_router(queues.router, prefix="/queues", tags=["Dashboard & Supervisor Queue Monitor"])
api_router.include_router(whatsapp.router, prefix="/whatsapp", tags=["WhatsApp Inbox & Webhook Simulator"])
api_router.include_router(templates_consents.templates_router, prefix="/templates", tags=["WhatsApp Templates"])
api_router.include_router(templates_consents.consents_router, prefix="/consents", tags=["Customer Opt-in & Consents"])
api_router.include_router(routing.router, prefix="/routing", tags=["Call Routing, IVR, Holidays & Voicemail"])
api_router.include_router(audit.router, prefix="/audit", tags=["Organisation Audit Log"])
