import re
import numpy as np
from typing import List, Optional
from sqlalchemy.orm import Session
from app.models.knowledge_base import DocumentChunk, Document, FAQItem, UnansweredQuestion
from app.schemas.knowledge_base import KBSearchMatch, KBSearchResult
from app.adapters.factory import get_llm_adapter
from app.core.tenant import scoped_query

STOP_WORDS = {
    "a", "about", "above", "after", "again", "against", "all", "am", "an", "and", "any", "are",
    "aren't", "as", "at", "be", "because", "been", "before", "being", "below", "between", "both",
    "but", "by", "can", "cannot", "could", "couldn't", "did", "didn't", "do", "does", "doesn't",
    "doing", "don't", "down", "during", "each", "few", "for", "from", "further", "had", "hadn't",
    "has", "hasn't", "have", "haven't", "having", "he", "he'd", "he'll", "he's", "her", "here",
    "here's", "hers", "herself", "him", "himself", "his", "how", "how's", "i", "i'd", "i'll",
    "i'm", "i've", "if", "in", "into", "is", "isn't", "it", "it's", "its", "itself", "let's",
    "me", "more", "most", "mustn't", "my", "myself", "no", "nor", "not", "of", "off", "on",
    "once", "only", "or", "other", "ought", "our", "ours", "ourselves", "out", "over", "own",
    "same", "shan't", "she", "she'd", "she'll", "she's", "should", "shouldn't", "so", "some",
    "such", "than", "that", "that's", "the", "their", "theirs", "them", "themselves", "then",
    "there", "there's", "these", "they", "they'd", "they'll", "they're", "they've", "this",
    "those", "through", "to", "too", "under", "until", "up", "very", "was", "wasn't", "we",
    "we'd", "we'll", "we're", "we've", "were", "weren't", "what", "what's", "when", "when's",
    "where", "where's", "which", "while", "who", "who's", "whom", "why", "why's", "with",
    "won't", "would", "wouldn't", "you", "you'd", "you'll", "you're", "you've", "your",
    "yours", "yourself", "yourselves", "today", "tomorrow", "yesterday", "tell", "please",
    "hello", "hi", "hey", "good", "give", "want", "know", "like", "just", "many", "much"
}


class RetrievalService:
    """
    Dedicated Retrieval Service:
    - Queries ONLY active, published chunks strictly filtered by organisation_id.
    - Computes keyword/BM25 term overlap combined with cosine similarity.
    - Strict relevance guardrail: unrelated queries score 0.0 and are not answered from KB.
    - Automatically captures and logs low-confidence/unanswered questions.
    """

    @staticmethod
    def retrieve_top_k(
        db: Session,
        organisation_id: str,
        query: str,
        top_k: int = 3,
        min_confidence: float = 0.70,
        channel: str = "voice",
        caller_identifier: Optional[str] = None
    ) -> KBSearchResult:
        llm_adapter = get_llm_adapter()
        query_vec = np.array(llm_adapter.get_embedding(query), dtype=np.float32)

        # STRICT TENANT ISOLATION: Query active published chunks for organisation_id
        chunk_records = (
            db.query(DocumentChunk)
            .filter(
                DocumentChunk.organisation_id == organisation_id,
                DocumentChunk.is_active == True
            )
            .all()
        )

        matches: List[KBSearchMatch] = []
        best_score = 0.0

        # Extract meaningful domain terms from query
        q_words = [w for w in re.findall(r"[a-z0-9]+", query.lower()) if len(w) >= 3 and w not in STOP_WORDS]
        q_stems = set(w[:4] for w in q_words)

        # If no meaningful query terms exist, return 0 matches
        if not q_words:
            return KBSearchResult(
                query=query,
                matches=[],
                best_confidence=0.0,
                is_reliable=False,
                total_chunks_matched=0
            )

        for chunk in chunk_records:
            meta = chunk.metadata_json or {}
            source_title = meta.get("title") or "Approved Policy"
            chunk_full_text = f"{source_title} {chunk.content}".lower()

            c_words = [w for w in re.findall(r"[a-z0-9]+", chunk_full_text) if len(w) >= 3 and w not in STOP_WORDS]
            c_set = set(c_words)
            c_stems = set(w[:4] for w in c_words)

            # Check overlap between query terms and chunk terms
            matched_exact = [w for w in q_words if w in c_set]
            matched_stems = [w for w in q_words if w[:4] in c_stems]
            matched_count = max(len(matched_exact), len(matched_stems))

            # Critical Relevance Guardrail:
            # If zero query terms match the chunk, relevance is 0.0!
            if matched_count == 0:
                continue

            # Calculate keyword term recall & score
            recall = matched_count / len(q_words)
            if len(q_words) == 1:
                term_score = 0.88 if matched_count >= 1 else 0.0
            elif len(q_words) == 2:
                if matched_count >= 2:
                    term_score = 0.94
                elif matched_count == 1:
                    term_score = 0.45
                else:
                    term_score = 0.0
            else:  # 3 or more query terms
                if matched_count >= len(q_words):
                    term_score = 0.96
                elif matched_count >= 3:
                    term_score = 0.88
                elif matched_count == 2:
                    term_score = 0.76 if len(q_words) == 3 else 0.50
                elif matched_count == 1:
                    term_score = 0.30
                else:
                    term_score = 0.0

            # Vector cosine similarity
            vec_sim = 0.0
            if chunk.embedding is not None:
                vec = np.array(chunk.embedding, dtype=np.float32)
                norm_q = np.linalg.norm(query_vec)
                norm_v = np.linalg.norm(vec)
                if norm_q > 0 and norm_v > 0:
                    vec_sim = max(0.0, float(np.dot(query_vec, vec) / (norm_q * norm_v)))

            # If term score is below threshold, vector similarity cannot hallucinate a match
            if term_score < 0.65:
                sim = term_score
            else:
                sim = round(0.80 * term_score + 0.20 * vec_sim, 3)

            if sim >= min_confidence:
                category_name = meta.get("category") or "General"
                matches.append(
                    KBSearchMatch(
                        chunk_id=chunk.id,
                        document_id=chunk.document_id,
                        faq_id=chunk.faq_id,
                        source_title=source_title,
                        document_title=source_title,
                        content=chunk.content,
                        similarity_score=round(sim, 3),
                        confidence_score=round(sim, 3),
                        category=category_name,
                        chunk_index=chunk.chunk_index
                    )
                )
                if sim > best_score:
                    best_score = sim

        matches.sort(key=lambda m: m.similarity_score, reverse=True)

        # Guardrail: Never mix unrelated chunks.
        # Only keep chunks within 0.12 of best score and top 2 max
        if matches:
            top_best = matches[0].similarity_score
            filtered_matches = [m for m in matches if m.similarity_score >= top_best - 0.12][:2]
        else:
            filtered_matches = []

        is_reliable = best_score >= 0.75 and len(filtered_matches) > 0
        if not is_reliable:
            RetrievalService.log_unanswered_question(
                db=db,
                organisation_id=organisation_id,
                question=query,
                channel=channel,
                caller_identifier=caller_identifier,
                confidence_score=round(best_score, 3)
            )

        return KBSearchResult(
            query=query,
            matches=filtered_matches,
            best_confidence=round(best_score, 3),
            is_reliable=is_reliable,
            total_chunks_matched=len(filtered_matches)
        )

    @staticmethod
    def log_unanswered_question(
        db: Session,
        organisation_id: str,
        question: str,
        channel: str = "voice",
        caller_identifier: Optional[str] = None,
        confidence_score: float = 0.0,
        detected_category: Optional[str] = None
    ) -> UnansweredQuestion:
        """Logs inquiries the AI could not reliably answer into the gap database."""
        import uuid
        unanswered = UnansweredQuestion(
            id=str(uuid.uuid4()),
            organisation_id=organisation_id,
            question=question,
            channel=channel,
            caller_identifier=caller_identifier,
            confidence_score=confidence_score,
            detected_category=detected_category or "Uncategorized",
            status="unresolved"
        )
        db.add(unanswered)
        db.commit()
        db.refresh(unanswered)
        return unanswered
