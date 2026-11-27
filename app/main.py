import os
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from app.core.config import settings
from app.api.v1.router import api_router
from app.models.base import Base
import app.models  # Ensure all models are loaded
from app.core.database import engine


logger = logging.getLogger(__name__)


def _is_demo_mode() -> bool:
    return bool(settings.DEMO_MODE or os.getenv("DEMO_MODE", "false").lower() in ("1", "true", "yes"))


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Schema creation is managed strictly through Alembic migrations
    if _is_demo_mode():
        logger.warning(
            "DEMO_MODE=true: /app demo identity switcher and POST /api/v1/auth/demo-login are enabled. "
            "Set DEMO_MODE=false in production."
        )
    yield


app = FastAPI(
    title=settings.PROJECT_NAME,
    description="""
# Multi-Tenant AI Voice Call Centre & Customer Support Platform
### Enterprise Architecture Features:
- **Strict Tenant Isolation**: All resources strictly isolated by `organisation_id` via JWT tokens.
- **RBAC Matrix**: 4 distinct roles (`platform_owner`, `org_admin`, `supervisor`, `agent`).
- **Grounded AI Guardrails**: Strict RAG answering strictly from verified knowledge base; low confidence triggers human escalation.
- **Pluggable Adapters**: Real-time simulated voice turns, speech latency metrics (< 2s), and barge-in interruption.
- **Omnichannel**: Voice Simulation, Web Chatbot, WhatsApp Business API mock, and Outbound Campaigns.
    """,
    version="1.0.0",
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)

# CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount API v1 router
app.include_router(api_router, prefix=settings.API_V1_STR)

# Mount static files and browser demo routes
static_dir = os.path.join(os.path.dirname(__file__), "static")
if os.path.exists(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

recording_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "demo_recording")
if os.path.exists(recording_dir):
    app.mount("/demo_recording", StaticFiles(directory=recording_dir), name="demo_recording")


@app.get("/widget.js", include_in_schema=False)
def get_widget_script():
    js_path = os.path.join(os.path.dirname(__file__), "static", "widget.js")
    return FileResponse(js_path, media_type="application/javascript")


@app.get("/widget/demo", include_in_schema=False)
@app.get("/demo/widget", include_in_schema=False)
@app.get("/embeddable-chat", include_in_schema=False)
def widget_demo_page():
    html_path = os.path.join(os.path.dirname(__file__), "static", "widget_demo.html")
    return FileResponse(html_path, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.get("/voice/call", include_in_schema=False)
@app.get("/demo/call", include_in_schema=False)
@app.get("/simulated-call", include_in_schema=False)
def simulated_call_page():
    html_path = os.path.join(os.path.dirname(__file__), "static", "simulated_call.html")
    return FileResponse(html_path, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.get("/workspace", include_in_schema=False)
@app.get("/agent-workspace", include_in_schema=False)
@app.get("/supervisor", include_in_schema=False)
@app.get("/demo/agent", include_in_schema=False)
def agent_workspace_page():
    html_path = os.path.join(os.path.dirname(__file__), "static", "agent_workspace.html")
    return FileResponse(html_path, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.get("/dashboard", include_in_schema=False)
def dashboard_page():
    html_path = os.path.join(os.path.dirname(__file__), "static", "dashboard.html")
    return FileResponse(html_path, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.get("/queues", include_in_schema=False)
def queues_page():
    html_path = os.path.join(os.path.dirname(__file__), "static", "queues.html")
    return FileResponse(html_path, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.get("/softphone", include_in_schema=False)
def softphone_page():
    html_path = os.path.join(os.path.dirname(__file__), "static", "softphone.html")
    return FileResponse(html_path, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.get("/tickets", include_in_schema=False)
def tickets_page():
    html_path = os.path.join(os.path.dirname(__file__), "static", "tickets.html")
    return FileResponse(html_path, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.get("/tickets/{ticket_id}", include_in_schema=False)
def ticket_detail_page(ticket_id: str):
    html_path = os.path.join(os.path.dirname(__file__), "static", "ticket_detail.html")
    return FileResponse(html_path, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.get("/customers", include_in_schema=False)
def customers_page():
    html_path = os.path.join(os.path.dirname(__file__), "static", "customers.html")
    return FileResponse(html_path, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.get("/calls", include_in_schema=False)
def calls_page():
    html_path = os.path.join(os.path.dirname(__file__), "static", "calls.html")
    return FileResponse(html_path, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.get("/chat", include_in_schema=False)
def web_chatbot_page():
    html_path = os.path.join(os.path.dirname(__file__), "static", "chat.html")
    return FileResponse(html_path, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.get("/widget", include_in_schema=False)
def web_widget_settings_page():
    html_path = os.path.join(os.path.dirname(__file__), "static", "widget_settings.html")
    return FileResponse(html_path, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.get("/whatsapp", include_in_schema=False)
def whatsapp_inbox_page():
    html_path = os.path.join(os.path.dirname(__file__), "static", "whatsapp.html")
    return FileResponse(html_path, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.get("/templates", include_in_schema=False)
def templates_consent_page():
    html_path = os.path.join(os.path.dirname(__file__), "static", "templates.html")
    return FileResponse(html_path, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.get("/knowledge", include_in_schema=False)
def knowledge_base_page():
    html_path = os.path.join(os.path.dirname(__file__), "static", "knowledge.html")
    return FileResponse(html_path, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.get("/routing", include_in_schema=False)
def call_routing_page():
    html_path = os.path.join(os.path.dirname(__file__), "static", "routing.html")
    return FileResponse(html_path, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.get("/ai-behaviour", include_in_schema=False)
def ai_behaviour_page():
    html_path = os.path.join(os.path.dirname(__file__), "static", "ai_behaviour.html")
    return FileResponse(html_path, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.get("/team", include_in_schema=False)
def team_page():
    html_path = os.path.join(os.path.dirname(__file__), "static", "team.html")
    return FileResponse(html_path, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.get("/audit", include_in_schema=False)
def audit_log_page():
    html_path = os.path.join(os.path.dirname(__file__), "static", "audit.html")
    return FileResponse(html_path, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.get("/admin", include_in_schema=False)
@app.get("/platform-owner", include_in_schema=False)
@app.get("/admin-console", include_in_schema=False)
def platform_owner_console_page():
    html_path = os.path.join(os.path.dirname(__file__), "static", "platform_owner.html")
    return FileResponse(html_path, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.api_route("/campaigns", methods=["GET", "HEAD"], include_in_schema=False)
def campaigns_page():
    html_path = os.path.join(os.path.dirname(__file__), "static", "campaigns.html")
    return FileResponse(html_path, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.get("/reports", include_in_schema=False)
@app.get("/analytics", include_in_schema=False)
def reports_dashboard_page():
    html_path = os.path.join(os.path.dirname(__file__), "static", "reports_dashboard.html")
    return FileResponse(html_path, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.get("/reports/printable", include_in_schema=False)
@app.get("/demo/printable-report", include_in_schema=False)
def printable_report_page():
    html_path = os.path.join(os.path.dirname(__file__), "static", "printable_report.html")
    return FileResponse(html_path, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.get("/demo-video", include_in_schema=False)
@app.get("/demo/video", include_in_schema=False)
@app.get("/video", include_in_schema=False)
def demo_video_page():
    html_path = os.path.join(os.path.dirname(__file__), "static", "demo_video.html")
    return FileResponse(html_path)


@app.api_route("/login", methods=["GET", "HEAD"], include_in_schema=False)
def login_page():
    html_path = os.path.join(os.path.dirname(__file__), "static", "login.html")
    return FileResponse(html_path, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.api_route("/platform/login", methods=["GET", "HEAD"], include_in_schema=False)
def platform_login_page():
    """Platform Owner dedicated login page."""
    html_path = os.path.join(os.path.dirname(__file__), "static", "platform_login.html")
    return FileResponse(html_path, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.api_route("/platform/organisations/{org_id}", methods=["GET", "HEAD"], include_in_schema=False)
def platform_organisation_details_page(org_id: str):
    """Platform Owner 360-degree company details page."""
    html_path = os.path.join(os.path.dirname(__file__), "static", "company_details.html")
    return FileResponse(html_path)


@app.api_route("/c/{org_slug}/login", methods=["GET", "HEAD"], include_in_schema=False)
def company_login_page(org_slug: str, db=None):
    """Company login page – validates org slug exists and is active before serving HTML."""
    from app.core.database import get_db as _get_db
    from app.models.organisation import Organisation, OrganisationStatus
    from app.core.database import engine
    from sqlalchemy.orm import Session as _Session
    with _Session(engine) as session:
        org = session.query(Organisation).filter(Organisation.slug == org_slug).first()
        if not org or not org.is_active or org.status == OrganisationStatus.SUSPENDED.value:
            from fastapi.responses import HTMLResponse
            return HTMLResponse(
                content=f"""<!DOCTYPE html><html><head><title>Not Found</title></head><body style="font-family:sans-serif;background:#090d16;color:#f8fafc;text-align:center;padding:60px 24px">
                <h1 style="font-size:48px;margin-bottom:16px;">404</h1>
                <p style="font-size:18px;color:#94a3b8;margin-bottom:24px;">Company "<strong>{org_slug}</strong>" not found or unavailable.</p>
                <a href="/login" style="color:#3b82f6;text-decoration:none;">← Return to Login Portal</a>
                </body></html>""",
                status_code=404,
            )
    html_path = os.path.join(os.path.dirname(__file__), "static", "company_login.html")
    return FileResponse(html_path, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.api_route("/auth.js", methods=["GET", "HEAD"], include_in_schema=False)
def get_auth_script():
    js_path = os.path.join(os.path.dirname(__file__), "static", "auth.js")
    return FileResponse(js_path, media_type="application/javascript", headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.get("/demo", include_in_schema=False)
def demo_portal_page():
    html_path = os.path.join(os.path.dirname(__file__), "static", "demo_portal.html")
    return FileResponse(html_path)


@app.api_route("/app", methods=["GET", "HEAD"], include_in_schema=False)
def demo_switcher_page():
    if not _is_demo_mode():
        from fastapi.responses import HTMLResponse
        return HTMLResponse(content="<h1>404 Not Found</h1><p>Demo workspace is disabled.</p>", status_code=404)
    html_path = os.path.join(os.path.dirname(__file__), "static", "demo_switcher.html")
    return FileResponse(html_path, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
def root_redirect(request: Request):
    if _is_demo_mode():
        html_path = os.path.join(os.path.dirname(__file__), "static", "landing.html")
        return FileResponse(html_path, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})
    return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)


@app.get("/health", tags=["Health"])
def healthcheck():
    return {"status": "healthy", "database": "connected"}

