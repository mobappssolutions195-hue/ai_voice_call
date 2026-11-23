from typing import Optional, List
from sqlalchemy.orm import Session
from app.models.organisation import Organisation
from app.schemas.ai import AIPromptRequest, AIPromptResponse
from app.services.kb_service import KnowledgeBaseService
from app.adapters.factory import get_llm_adapter
from app.core.config import settings


class AIAgentService:
    """
    Core AI Orchestrator enforcing Strict Guardrails:
    1. Answers ONLY from tenant's approved knowledge base chunks.
    2. Zero hallucination: Never invents commitments, discounts, prices, or policies.
    3. Low Confidence (< threshold) triggers automatic escalation to human staff.
    """
    @staticmethod
    def process_query(
        db: Session,
        organisation: Organisation,
        request: AIPromptRequest
    ) -> AIPromptResponse:
        llm_adapter = get_llm_adapter()

        # Step 1: Semantic retrieval scoped strictly to organisation.id
        search_result = KnowledgeBaseService.search_knowledge_base(
            db=db,
            organisation_id=organisation.id,
            query=request.customer_query,
            top_k=2,
            min_confidence=0.70
        )

        context_chunks = [f"{m.source_title}: {m.content}" for m in search_result.matches]

        # Step 2: Generate response via adapter with strict tenant grounding
        llm_res = llm_adapter.generate_grounded_response(
            query=request.customer_query,
            context_chunks=context_chunks,
            tenant_name=organisation.name,
            business_hours=organisation.business_hours
        )

        if llm_res.needs_escalation or not context_chunks:
            effective_confidence = min(llm_res.confidence_score, 0.35)
        else:
            effective_confidence = min(llm_res.confidence_score, search_result.best_confidence)

        # Step 3: Guardrail Enforcement
        is_escalated = llm_res.needs_escalation
        escalation_reason = llm_res.escalation_reason

        # If confidence is below threshold, trigger escalation
        if effective_confidence < settings.AI_CONFIDENCE_THRESHOLD and not is_escalated:
            is_escalated = True
            escalation_reason = (
                f"Confidence {effective_confidence:.2f} is below required threshold ({settings.AI_CONFIDENCE_THRESHOLD}). "
                "Escalating to human agent to prevent inaccurate commitment."
            )

        # Auto-create ticket when inquiry is escalated / outside approved KB
        ticket_id = None
        ticket_number = None
        if is_escalated:
            from app.services.ticket_service import TicketService
            q_lower = request.customer_query.lower()
            is_comp = any(w in q_lower for w in ["complaint", "unhappy", "terrible", "angry", "dissatisfied", "dispute", "fraud"])
            t, _ = TicketService.auto_create_or_link_ticket(
                db=db,
                organisation_id=organisation.id,
                customer_phone=request.customer_phone or "+15559998877",
                customer_name=request.customer_name or "Caller",
                query_text=request.customer_query,
                channel=request.channel or "voice",
                is_complaint=is_comp,
                is_unresolved=True,
                escalation_reason=escalation_reason
            )
            ticket_id = t.id
            ticket_number = t.ticket_number

        sources = [m.source_title for m in search_result.matches]

        return AIPromptResponse(
            answer=llm_res.text,
            confidence_score=round(effective_confidence, 3),
            is_grounded=llm_res.is_grounded and bool(context_chunks) and not is_escalated,
            is_escalated=is_escalated,
            escalation_reason=escalation_reason,
            suggested_ticket_category=llm_res.suggested_category,
            suggested_priority=llm_res.suggested_priority,
            retrieved_sources=sources,
            ticket_id=ticket_id,
            ticket_number=ticket_number
        )

