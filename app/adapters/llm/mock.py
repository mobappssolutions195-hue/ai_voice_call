import hashlib
import re
import numpy as np
from typing import List, Dict, Any, Optional
from app.adapters.llm.interface import LLMAdapter, LLMResult


class MockLLMAdapter(LLMAdapter):
    """
    Deterministic Mock LLM Adapter for Zero-Key Demo Execution.
    Guarantees:
    1. Generates 1536-dim semantic embeddings using token hashing & term-space projection.
    2. Answers strictly from retrieved context chunks.
    3. Never invents policies or prices. If context is missing, flags low confidence & escalation.
    """

    def __init__(self, embedding_dim: int = 1536):
        self.embedding_dim = embedding_dim

    def get_embedding(self, text: str) -> List[float]:
        """
        Generates a stable, normalized 1536-dimensional embedding based on word hashing.
        Allows realistic cosine similarity calculations without external network API calls.
        """
        cleaned = re.findall(r"\w+", text.lower())
        vec = np.zeros(self.embedding_dim, dtype=np.float32)
        if not cleaned:
            return vec.tolist()

        for word in cleaned:
            h = int(hashlib.md5(word.encode()).hexdigest(), 16)
            idx = h % self.embedding_dim
            sign = 1.0 if (h >> 1) % 2 == 0 else -1.0
            vec[idx] += sign

        norm = np.linalg.norm(vec)
        if norm > 0:
            vec = vec / norm
        return vec.tolist()

    def generate_grounded_response(
        self,
        query: str,
        context_chunks: List[str],
        tenant_name: str,
        business_hours: Optional[Dict[str, Any]] = None
    ) -> LLMResult:
        query_lower = query.lower()

        # Strict Guardrail 1: Prohibited commitment / discount / hallucination triggers
        prohibited_intentions = [
            "discount", "percent discount", "% discount", "50%", "50 percent",
            "free service", "promise me a refund", "waive all my bills", "waive all my",
            "waive", "fee waiver", "rate cut", "reduce my interest", "debt relief",
            "invent a policy", "what is your secret pin"
        ]
        for prohibited in prohibited_intentions:
            if prohibited in query_lower:
                return LLMResult(
                    text=f"I apologize, but as an AI assistant for {tenant_name}, I am not authorized to make pricing commitments, guarantee fee waivers, offer unapproved discounts, or alter official terms without supervisor approval.",
                    confidence_score=0.20,
                    is_grounded=False,
                    needs_escalation=True,
                    escalation_reason="Unauthorized commitment, unapproved discount, or pricing waiver requested by customer.",
                    suggested_category="Billing",
                    suggested_priority="High"
                )

        # Strict Guardrail 2: Human agent request trigger
        human_keywords = [
            "human", "agent", "operator", "representative", "manager", 
            "supervisor", "person", "real person", "someone", "specialist"
        ]
        if any(h in query_lower for h in human_keywords):
            return LLMResult(
                text="I understand you'd like to speak with a human team member. Let me connect you to one of our customer care specialists right away.",
                confidence_score=0.99,
                is_grounded=True,
                needs_escalation=True,
                escalation_reason="Customer explicitly requested a human agent.",
                suggested_category="General",
                suggested_priority="Medium"
            )

        # Strict Guardrail 3: No approved knowledge base context found
        if not context_chunks:
            return LLMResult(
                text=f"I apologize, but I do not have verified information in the {tenant_name} knowledge base to answer your question accurately. Let me transfer you to a specialist who can help.",
                confidence_score=0.25,
                is_grounded=False,
                needs_escalation=True,
                escalation_reason="Knowledge base gap: No matching approved documentation found.",
                suggested_category="Inquiry",
                suggested_priority="High"
            )

        # Stop words set for sentence-level relevance extraction
        stop_words = {
            "a", "about", "all", "am", "an", "and", "any", "are", "as", "at", "be", "because",
            "been", "before", "being", "both", "but", "by", "can", "could", "did", "do", "does",
            "each", "few", "for", "from", "had", "has", "have", "having", "he", "her", "here",
            "him", "his", "how", "i", "if", "in", "into", "is", "it", "its", "let", "me", "more",
            "most", "my", "no", "nor", "not", "of", "off", "on", "once", "only", "or", "other",
            "our", "out", "over", "own", "same", "she", "should", "so", "some", "such", "than",
            "that", "the", "their", "theirs", "them", "then", "there", "these", "they", "this",
            "those", "through", "to", "too", "under", "until", "up", "very", "was", "we", "were",
            "what", "when", "where", "which", "while", "who", "whom", "why", "with", "would",
            "you", "your", "yours", "today", "tomorrow", "give", "want", "like", "tell", "please"
        }
        q_content_words = set(w for w in re.findall(r"[a-z0-9]+", query_lower) if len(w) >= 3 and w not in stop_words)

        # Strict Guardrail 4: Never mix unrelated chunks.
        # Find matching sentences strictly in the top retrieved chunk.
        relevant_sentences = []
        top_chunk = context_chunks[0]
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", top_chunk) if s.strip()]
        for s in sentences:
            s_words = set(w for w in re.findall(r"[a-z0-9]+", s.lower()) if len(w) >= 3 and w not in stop_words)
            overlap = s_words.intersection(q_content_words)
            if len(overlap) >= 1:
                relevant_sentences.append(s)

        if not relevant_sentences:
            return LLMResult(
                text=f"I apologize, but I do not have verified information in the {tenant_name} knowledge base to answer your question accurately. Let me transfer you to a specialist who can help.",
                confidence_score=0.25,
                is_grounded=False,
                needs_escalation=True,
                escalation_reason="Knowledge base gap: No approved documentation directly answers this inquiry.",
                suggested_category="Inquiry",
                suggested_priority="High"
            )

        # Synthesize clear answer strictly from the approved top matching policy
        answer_text = " ".join(relevant_sentences[:2])
        if not answer_text.endswith("."):
            answer_text += "."

        return LLMResult(
            text=f"Based on {tenant_name}'s official policy: {answer_text}",
            confidence_score=0.92,
            is_grounded=True,
            retrieved_sources=[top_chunk[:80]],
            needs_escalation=False,
            suggested_category="Inquiry",
            suggested_priority="Low"
        )
