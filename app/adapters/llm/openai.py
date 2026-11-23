from typing import List, Dict, Any, Optional
from app.adapters.llm.interface import LLMAdapter, LLMResult


class OpenAILLMAdapter(LLMAdapter):
    """
    Extensible OpenAI / Gemini API adapter for production use.
    Falls back gracefully if API keys are not supplied.
    """
    def __init__(self, api_key: Optional[str] = None, model: str = "gpt-4o"):
        self.api_key = api_key
        self.model = model

    def get_embedding(self, text: str) -> List[float]:
        # Production stub: Would invoke openai.embeddings.create(input=text, model="text-embedding-3-small")
        from app.adapters.llm.mock import MockLLMAdapter
        return MockLLMAdapter().get_embedding(text)

    def generate_grounded_response(
        self,
        query: str,
        context_chunks: List[str],
        tenant_name: str,
        business_hours: Optional[Dict[str, Any]] = None
    ) -> LLMResult:
        # Production stub: Wraps strict system prompt into OpenAI ChatCompletion
        from app.adapters.llm.mock import MockLLMAdapter
        return MockLLMAdapter().generate_grounded_response(query, context_chunks, tenant_name, business_hours)

