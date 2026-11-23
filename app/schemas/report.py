from typing import List, Dict, Any, Optional
from pydantic import BaseModel


class AnalyticsSummaryResponse(BaseModel):
    organisation_name: str
    total_calls: int
    ai_handled_calls: int
    transferred_calls: int
    ai_containment_rate_percent: float
    average_handle_duration_seconds: float
    average_ai_latency_ms: float
    total_tickets: int
    open_tickets: int
    resolved_tickets: int
    sla_compliance_rate_percent: float
    active_campaigns: int


class ContainmentRateResponse(BaseModel):
    total_sessions: int
    ai_resolved: int
    human_escalated: int
    containment_rate_percent: float


class KBGapItem(BaseModel):
    unanswered_query: str
    occurrences: int
    last_occurred_channel: str
    suggested_action: str
    status: Optional[str] = "unresolved"
    created_at: Optional[str] = None


class KBGapReportResponse(BaseModel):
    organisation_id: str
    total_gaps_identified: int
    unanswered_questions: List[KBGapItem]


class CallsMetrics(BaseModel):
    total_calls: int
    ai_answered: int
    transferred: int
    abandoned: int
    ai_resolution_rate: float
    escalation_rate: float
    avg_handle_duration_seconds: float
    avg_ai_latency_ms: float


class TicketsMetrics(BaseModel):
    total_tickets: int
    open_tickets: int
    escalated_tickets: int
    resolved_tickets: int
    closed_tickets: int
    avg_resolution_time_hours: float
    sla_compliance_rate_percent: float
    sla_breached_count: int


class ComplaintCategoryItem(BaseModel):
    category: str
    count: int
    percentage: float


class TopComplaintSubject(BaseModel):
    subject: str
    count: int
    category: str


class TopComplaintsReport(BaseModel):
    by_category: List[ComplaintCategoryItem]
    top_subjects: List[TopComplaintSubject]


class ChatActivityMetrics(BaseModel):
    total_chat_sessions: int
    active_sessions: int
    escalated_sessions: int
    total_messages: int
    ai_containment_rate_percent: float


class CampaignOutcomeMetrics(BaseModel):
    total_campaigns: int
    total_contacts: int
    dispatched: int
    answered: int
    delivered: int
    failed: int
    retried: int
    skipped_opt_out: int
    success_rate_percent: float


class OrganisationUsageMetrics(BaseModel):
    organisation_id: str
    organisation_name: str
    slug: str
    is_active: bool
    ai_minutes_used: int
    ai_minutes_quota: int
    usage_percent: float
    max_concurrent_calls: int
    active_users_count: int
    total_calls_processed: int
    total_tickets_logged: int
    total_kb_documents: int


class ComprehensiveReportResponse(BaseModel):
    organisation_name: str
    organisation_slug: str
    organisation_id: str
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    calls: CallsMetrics
    tickets: TicketsMetrics
    top_complaints: TopComplaintsReport
    kb_gaps: KBGapReportResponse
    chat_activity: ChatActivityMetrics
    campaigns: CampaignOutcomeMetrics
    usage: OrganisationUsageMetrics
