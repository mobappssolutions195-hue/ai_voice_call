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
