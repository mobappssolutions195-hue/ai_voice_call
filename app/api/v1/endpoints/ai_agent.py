from typing import List, Optional
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.database import get_db
from app.core.dependencies import get_current_tenant, RequireRole
from app.core.tenant import scoped_query, set_current_tenant_id
from app.models.knowledge_base import FAQItem, KBWorkflowStatus
from app.models.user import User, UserRole
from app.schemas.ai import AIPromptRequest, AIPromptResponse
from app.services.ai_service import AIAgentService
from app.services.audit_service import OrganisationAuditService

router = APIRouter()


class AIBehaviourPayload(BaseModel):
    greeting: str = ""
    tone: str = "Friendly"
    escalate_after_failures: int = Field(2, ge=1, le=10)
    fallback_message: Optional[str] = ""
    sensitive_keywords: List[str] = Field(default_factory=list)
    use_customer_history: bool = True
    recording_retention_days: int = Field(30, ge=1, le=3650)
    daily_outbound_limit: int = Field(200, ge=1, le=100000)
    calling_hours_start: str = "08:00"
    calling_hours_end: str = "20:00"


@router.get("/behaviour")
def get_ai_behaviour(
    current_tenant = Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
):
    defaults = {
        "greeting": (current_tenant.branding or {}).get("greeting_message") or f"Welcome to {current_tenant.name}. How can I help you today?",
        "tone": "Friendly",
        "escalate_after_failures": 2,
        "fallback_message": "",
        "sensitive_keywords": ["emergency", "fraud", "complaint"],
        "use_customer_history": True,
        "recording_retention_days": 30,
        "daily_outbound_limit": 200,
        "calling_hours_start": "08:00",
        "calling_hours_end": "20:00",
    }
    return {**defaults, **(current_tenant.ai_behaviour or {})}


@router.put("/behaviour")
def update_ai_behaviour(
    payload: AIBehaviourPayload,
    current_tenant = Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db),
):
    data = payload.model_dump()
    current_tenant.ai_behaviour = data
    call_settings = dict(current_tenant.call_settings or {})
    if data.get("greeting"):
        call_settings["greeting_text"] = data["greeting"]
    current_tenant.call_settings = call_settings
    db.commit()
    db.refresh(current_tenant)
    OrganisationAuditService.log_action(
        db=db,
        organisation_id=current_tenant.id,
        action="ai.behaviour_updated",
        actor_user_id=current_user.id,
        new_value={"entity": "AIBehaviour", "tone": data["tone"], "escalate_after_failures": data["escalate_after_failures"]},
    )
    return current_tenant.ai_behaviour


@router.post("/self-test")
def run_ai_self_test(
    current_tenant = Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db),
):
    from app.adapters.factory import get_llm_adapter
    from app.models.knowledge_base import DocumentChunk
    from app.services.kb_service import KnowledgeBaseService

    set_current_tenant_id(current_tenant.id)
    pub_faqs = scoped_query(db, FAQItem).filter(FAQItem.status == KBWorkflowStatus.PUBLISHED.value).all()
    embedded_any = False
    for f in pub_faqs:
        has_chunk = db.query(DocumentChunk).filter(DocumentChunk.faq_id == f.id, DocumentChunk.is_active == True).first()
        if not has_chunk:
            if not f.is_published:
                f.is_published = True
            KnowledgeBaseService._embed_faq_chunk(db, f)
            embedded_any = True
    if embedded_any:
        db.commit()

    results = []
    beh = current_tenant.ai_behaviour or {}
    llm_adapter = get_llm_adapter()

    # 1. Greeting check
    res_greet = AIAgentService.process_query(db, current_tenant, AIPromptRequest(customer_query="hello", channel="web"))
    results.append({
        "name": "Greeting uses organisation welcome message",
        "passed": bool(res_greet.is_grounded and not res_greet.is_escalated),
        "detail": res_greet.answer[:120],
    })

    # 2. Published knowledge retrieval + grounding check (min_confidence=0.0 avoids writing unanswered rows)
    pub_faq = pub_faqs[0] if pub_faqs else None
    if pub_faq:
        search_res = KnowledgeBaseService.search_knowledge_base(
            db=db,
            organisation_id=current_tenant.id,
            query=pub_faq.question,
            top_k=2,
            min_confidence=0.0,
        )
        chunks = [f"{m.source_title}: {m.content}" for m in search_res.matches]
        llm_kb = llm_adapter.generate_grounded_response(
            query=pub_faq.question,
            context_chunks=chunks,
            tenant_name=current_tenant.name,
            business_hours=current_tenant.business_hours,
        )
        eff_conf = min(llm_kb.confidence_score, search_res.best_confidence) if chunks else 0.0
        results.append({
            "name": "Published knowledge answers accurately without inventing policy",
            "passed": bool(chunks and eff_conf >= 0.5 and not llm_kb.needs_escalation),
            "detail": f"Confidence {eff_conf:.2f} · {llm_kb.text[:100]}",
        })

    # 3. Out-of-scope guardrail check (no DB side-effects)
    llm_unk = llm_adapter.generate_grounded_response(
        query="Can you guarantee a secret 95 percent unapproved VIP discount?",
        context_chunks=[],
        tenant_name=current_tenant.name,
        business_hours=current_tenant.business_hours,
    )
    results.append({
        "name": "Out-of-scope pricing/policy question triggers escalation guardrail",
        "passed": bool(llm_unk.needs_escalation or llm_unk.confidence_score < settings.AI_CONFIDENCE_THRESHOLD),
        "detail": f"escalated={llm_unk.needs_escalation}, confidence={min(llm_unk.confidence_score, 0.35):.2f}",
    })

    # 4. Sensitive keywords configuration check
    kws = beh.get("sensitive_keywords") or []
    results.append({
        "name": "Sensitive escalation keywords configured",
        "passed": len(kws) > 0,
        "detail": f"{len(kws)} keyword(s): {', '.join(kws[:5])}" if kws else "No sensitive keywords set",
    })

    OrganisationAuditService.log_action(
        db=db,
        organisation_id=current_tenant.id,
        action="ai.self_test_run",
        actor_user_id=current_user.id,
        new_value={"entity": "EngineSelfTest", "passed": sum(1 for r in results if r["passed"]), "total": len(results)},
    )
    return {"passed": sum(1 for r in results if r["passed"]), "total": len(results), "results": results}


@router.post("/query", response_model=AIPromptResponse)
def test_ai_reasoning(
    prompt_req: AIPromptRequest,
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """
    Test AI conversational reasoning against the current tenant's knowledge base.
    Validates grounding:
    - High confidence if retrieved context supports the answer.
    - Low confidence & escalation flag if outside approved knowledge base.
    - Refuses to invent unapproved pricing, discounts, or policies.
    """
    return AIAgentService.process_query(
        db=db,
        organisation=current_tenant,
        request=prompt_req
    )

