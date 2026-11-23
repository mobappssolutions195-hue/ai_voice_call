from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from pydantic import BaseModel


class LLMResult(BaseModel):
    text: str
    confidence_score: float
    is_grounded: bool
    retrieved_sources: List[str] = []
    suggested_category: str = "General"
    suggested_priority: str = "Medium"
    needs_escalation: bool = False
    escalation_reason: Optional[str] = None


class LLMAdapter(ABC):
    @abstractmethod
    def get_embedding(self, text: str) -> List[float]:
        """Generate a 1536-dimensional vector embedding for text."""
        pass

    @abstractmethod
    def generate_grounded_response(
        self,
        query: str,
        context_chunks: List[str],
        tenant_name: str,
        business_hours: Optional[Dict[str, Any]] = None
    ) -> LLMResult:
        """
        Generate response strictly bounded to context_chunks.
        Must refuse to invent prices, commitments or unapproved policies.
        """
        pass

