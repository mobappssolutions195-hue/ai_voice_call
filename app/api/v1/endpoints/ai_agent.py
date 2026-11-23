from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.dependencies import get_current_tenant
from app.schemas.ai import AIPromptRequest, AIPromptResponse
from app.services.ai_service import AIAgentService

router = APIRouter()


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

