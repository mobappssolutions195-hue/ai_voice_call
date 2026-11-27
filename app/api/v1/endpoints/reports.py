from typing import Optional
from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.dependencies import get_current_tenant, RequireRole
from app.models.user import UserRole
from app.schemas.report import (
    AnalyticsSummaryResponse,
    KBGapReportResponse,
    ComprehensiveReportResponse,
)
from app.services.report_service import ReportService

router = APIRouter()


@router.get("/summary", response_model=AnalyticsSummaryResponse)
def get_analytics_summary(
    start_date: Optional[str] = Query(None, description="Start date (YYYY-MM-DD or ISO)"),
    end_date: Optional[str] = Query(None, description="End date (YYYY-MM-DD or ISO)"),
    current_tenant = Depends(get_current_tenant),
    current_user = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value, UserRole.SUPERVISOR.value])),
    db: Session = Depends(get_db)
):
    """
    Get tenant operational KPIs with optional date range filter:
    - AI Containment / Resolution rate %
    - Average handling duration
    - Average AI response latency
    - SLA compliance %
    - Ticket volume & campaign counts
    """
    return ReportService.get_analytics_summary(db, current_tenant, start_date=start_date, end_date=end_date)


@router.get("/comprehensive", response_model=ComprehensiveReportResponse)
def get_comprehensive_report(
    start_date: Optional[str] = Query(None, description="Start date (YYYY-MM-DD or ISO)"),
    end_date: Optional[str] = Query(None, description="End date (YYYY-MM-DD or ISO)"),
    current_tenant = Depends(get_current_tenant),
    current_user = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value, UserRole.SUPERVISOR.value])),
    db: Session = Depends(get_db)
):
    """
    Full comprehensive reporting suite with date filtering:
    - Calls: AI answered / transferred / abandoned / resolution rate / escalation rate
    - Tickets: volume, open/escalated/resolved, average resolution time, SLA compliance
    - Top complaints: breakdown by category and top subjects
    - Unanswered questions / KB gaps
    - Chat activity: sessions, messages, containment
    - Campaign outcomes: dispatched, answered, delivered, failed, skipped opt-outs
    - Organisation usage: AI minutes vs quota, concurrent channels, active staff
    """
    return ReportService.get_comprehensive_report(db, current_tenant, start_date=start_date, end_date=end_date)


@router.get("/gaps", response_model=KBGapReportResponse)
def get_kb_gaps(
    start_date: Optional[str] = Query(None, description="Start date (YYYY-MM-DD or ISO)"),
    end_date: Optional[str] = Query(None, description="End date (YYYY-MM-DD or ISO)"),
    current_tenant = Depends(get_current_tenant),
    current_user = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value, UserRole.SUPERVISOR.value])),
    db: Session = Depends(get_db)
):
    """
    Knowledge Base Gap Analysis with date filter:
    Captures unanswered or low-confidence questions logged from customers.
    """
    return ReportService.get_kb_gap_report(db, current_tenant.id, start_date=start_date, end_date=end_date)


@router.get("/export/calls")
@router.get("/export-calls")
def export_calls_csv(
    start_date: Optional[str] = Query(None, description="Start date (YYYY-MM-DD or ISO)"),
    end_date: Optional[str] = Query(None, description="End date (YYYY-MM-DD or ISO)"),
    current_tenant = Depends(get_current_tenant),
    current_user = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value, UserRole.SUPERVISOR.value])),
    db: Session = Depends(get_db)
):
    """Download call logs as CSV with date filtering for auditing and billing reconciliation."""
    csv_data = ReportService.export_calls_csv(db, current_tenant.id, start_date=start_date, end_date=end_date)
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=calls_{current_tenant.slug}.csv"}
    )


@router.get("/export/tickets")
def export_tickets_csv(
    start_date: Optional[str] = Query(None, description="Start date (YYYY-MM-DD or ISO)"),
    end_date: Optional[str] = Query(None, description="End date (YYYY-MM-DD or ISO)"),
    current_tenant = Depends(get_current_tenant),
    current_user = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value, UserRole.SUPERVISOR.value])),
    db: Session = Depends(get_db)
):
    """Download ticket logs as CSV with date filtering."""
    csv_data = ReportService.export_tickets_csv(db, current_tenant.id, start_date=start_date, end_date=end_date)
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=tickets_{current_tenant.slug}.csv"}
    )


@router.get("/org-trends")
def get_org_report_trends(
    start_date: Optional[str] = Query(None, description="Start date (YYYY-MM-DD)"),
    end_date: Optional[str] = Query(None, description="End date (YYYY-MM-DD)"),
    current_tenant = Depends(get_current_tenant),
    current_user = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db),
):
    """Daily 7-day call/ticket trend + channel breakdown for Org Admin Base44 Reports view."""
    from datetime import datetime, timedelta, timezone
    from app.models.call import CallSession
    from app.models.chat import ChatSession
    from app.models.ticket import Ticket
    from app.services.report_service import parse_date

    report = ReportService.get_comprehensive_report(db, current_tenant, start_date=start_date, end_date=end_date)
    now = datetime.now(timezone.utc)
    end_dt = parse_date(end_date) or now
    days = [(end_dt - timedelta(days=offset)).strftime("%Y-%m-%d") for offset in range(6, -1, -1)]
    daily = {d: {"date": d, "label": d[5:], "calls": 0, "tickets": 0} for d in days}

    for c in db.query(CallSession).filter(CallSession.organisation_id == current_tenant.id).all():
        if c.created_at:
            key = c.created_at.strftime("%Y-%m-%d")
            if key in daily:
                daily[key]["calls"] += 1

    all_tickets = db.query(Ticket).filter(Ticket.organisation_id == current_tenant.id).all()
    for t in all_tickets:
        if t.created_at:
            key = t.created_at.strftime("%Y-%m-%d")
            if key in daily:
                daily[key]["tickets"] += 1

    chats = db.query(ChatSession).filter(ChatSession.organisation_id == current_tenant.id).all()
    by_channel = {
        "Voice": report.calls.total_calls,
        "Web": sum(1 for c in chats if (c.channel or "web") == "web"),
        "Whatsapp": sum(1 for c in chats if (c.channel or "") == "whatsapp"),
    }
    ticket_statuses = {}
    for t in all_tickets:
        ticket_statuses[t.status] = ticket_statuses.get(t.status, 0) + 1

    return {
        "comprehensive": report.model_dump(mode="json"),
        "daily_7d": list(daily.values()),
        "by_channel": by_channel,
        "ticket_statuses": ticket_statuses,
    }


@router.get("/export/summary")
def export_summary_csv(
    start_date: Optional[str] = Query(None, description="Start date (YYYY-MM-DD or ISO)"),
    end_date: Optional[str] = Query(None, description="End date (YYYY-MM-DD or ISO)"),
    current_tenant = Depends(get_current_tenant),
    current_user = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value, UserRole.SUPERVISOR.value])),
    db: Session = Depends(get_db)
):
    """Download executive KPI summary table as CSV."""
    csv_data = ReportService.export_summary_csv(db, current_tenant, start_date=start_date, end_date=end_date)
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=summary_{current_tenant.slug}.csv"}
    )
