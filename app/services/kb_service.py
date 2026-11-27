import uuid
import re
import io
try:
    import pypdf
except ImportError:
    pypdf = None
from typing import List, Optional, Tuple
from sqlalchemy.orm import Session
from app.models.knowledge_base import (
    KBCategory,
    Document,
    DocumentVersion,
    FAQItem,
    DocumentChunk,
    UnansweredQuestion,
    KBWorkflowStatus,
)
from app.schemas.knowledge_base import (
    KBCategoryCreate,
    DocumentCreate,
    DocumentUpdate,
    DocumentWorkflowUpdate,
    FAQItemCreate,
    FAQItemUpdate,
    FAQWorkflowUpdate,
    KBSearchResult,
)
from app.adapters.factory import get_llm_adapter
from app.core.tenant import scoped_query
from app.core.exceptions import ResourceNotFoundException
from app.services.retrieval_service import RetrievalService


class KnowledgeBaseService:
    # ==================== Categories ====================
    @staticmethod
    def create_category(db: Session, organisation_id: str, cat_in: KBCategoryCreate) -> KBCategory:
        slug = re.sub(r"[^a-zA-Z0-9]+", "-", cat_in.name.lower()).strip("-")
        category = KBCategory(
            id=str(uuid.uuid4()),
            organisation_id=organisation_id,
            name=cat_in.name,
            slug=slug,
            description=cat_in.description
        )
        db.add(category)
        db.commit()
        db.refresh(category)
        return category

    @staticmethod
    def list_categories(db: Session, organisation_id: str) -> List[KBCategory]:
        return scoped_query(db, KBCategory, tenant_id=organisation_id).all()

    # ==================== Documents ====================
    @staticmethod
    def create_document(
        db: Session,
        organisation_id: str,
        doc_in: DocumentCreate,
        author_id: Optional[str] = None
    ) -> Document:
        doc = Document(
            id=str(uuid.uuid4()),
            organisation_id=organisation_id,
            title=doc_in.title,
            source_type=doc_in.source_type,
            category_id=doc_in.category_id,
            category=doc_in.category,
            content=doc_in.content,
            status=doc_in.status.value,
            version=1,
            is_published=(doc_in.status == KBWorkflowStatus.PUBLISHED)
        )
        db.add(doc)
        db.flush()

        # Initial Version 1 Snapshot
        ver = DocumentVersion(
            id=str(uuid.uuid4()),
            organisation_id=organisation_id,
            document_id=doc.id,
            version_number=1,
            title=doc.title,
            content=doc.content,
            status=doc.status,
            changed_by_id=author_id,
            change_summary="Initial document creation."
        )
        db.add(ver)

        if doc.is_published:
            KnowledgeBaseService._embed_document_chunks(db, doc)

        db.commit()
        db.refresh(doc)
        return doc

    @staticmethod
    def upload_document_file(
        db: Session,
        organisation_id: str,
        filename: str,
        file_bytes: bytes,
        category: str = "General",
        category_id: Optional[str] = None,
        author_id: Optional[str] = None
    ) -> Document:
        """Parses TXT or PDF upload, extracts plain text and creates a draft document with Version 1."""
        content = ""
        source_type = "txt"
        if filename.lower().endswith(".pdf"):
            source_type = "pdf"
            if pypdf is None:
                raise ValueError("The 'pypdf' package is required to parse PDF documents. Please install pypdf.")
            reader = pypdf.PdfReader(io.BytesIO(file_bytes))
            text_pages = [page.extract_text() for page in reader.pages if page.extract_text()]
            content = "\n\n".join(text_pages).strip()
        else:
            content = file_bytes.decode("utf-8", errors="replace").strip()

        if not content:
            content = f"Uploaded document {filename} (empty content)"

        title = filename.rsplit(".", 1)[0].replace("_", " ").replace("-", " ").title()

        doc_in = DocumentCreate(
            title=title,
            source_type=source_type,
            category=category,
            category_id=category_id,
            content=content,
            status=KBWorkflowStatus.DRAFT
        )
        return KnowledgeBaseService.create_document(db, organisation_id, doc_in, author_id)

    @staticmethod
    def update_document(
        db: Session,
        organisation_id: str,
        document_id: str,
        doc_update: DocumentUpdate,
        author_id: Optional[str] = None
    ) -> Document:
        doc = scoped_query(db, Document, tenant_id=organisation_id).filter(Document.id == document_id).first()
        if not doc:
            raise ResourceNotFoundException("Document")

        if doc_update.title:
            doc.title = doc_update.title
        if doc_update.category:
            doc.category = doc_update.category
        if doc_update.category_id is not None:
            doc.category_id = doc_update.category_id
        if doc_update.content:
            doc.content = doc_update.content

        # Increment version and capture snapshot
        doc.version += 1
        ver = DocumentVersion(
            id=str(uuid.uuid4()),
            organisation_id=organisation_id,
            document_id=doc.id,
            version_number=doc.version,
            title=doc.title,
            content=doc.content,
            status=doc.status,
            changed_by_id=author_id,
            change_summary=doc_update.change_summary or f"Updated to version {doc.version}"
        )
        db.add(ver)

        if doc.is_published:
            KnowledgeBaseService._embed_document_chunks(db, doc)

        db.commit()
        db.refresh(doc)
        return doc

    @staticmethod
    def transition_document_workflow(
        db: Session,
        organisation_id: str,
        document_id: str,
        workflow_update: DocumentWorkflowUpdate,
        author_id: Optional[str] = None
    ) -> Document:
        doc = scoped_query(db, Document, tenant_id=organisation_id).filter(Document.id == document_id).first()
        if not doc:
            raise ResourceNotFoundException("Document")

        old_status = doc.status
        new_status = workflow_update.status.value
        doc.status = new_status
        doc.is_published = (new_status == KBWorkflowStatus.PUBLISHED.value)

        # Record Version Snapshot of the status transition
        doc.version += 1
        ver = DocumentVersion(
            id=str(uuid.uuid4()),
            organisation_id=organisation_id,
            document_id=doc.id,
            version_number=doc.version,
            title=doc.title,
            content=doc.content,
            status=doc.status,
            changed_by_id=author_id,
            change_summary=workflow_update.change_summary or f"Workflow state transitioned from {old_status} to {new_status}"
        )
        db.add(ver)

        if doc.is_published:
            KnowledgeBaseService._embed_document_chunks(db, doc)
        else:
            # Deactivate existing chunks
            db.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).update({"is_active": False})

        db.commit()
        db.refresh(doc)
        return doc

    @staticmethod
    def _embed_document_chunks(db: Session, doc: Document) -> None:
        """Chunks and embeds published document content strictly for doc.organisation_id."""
        llm_adapter = get_llm_adapter()

        # Remove existing chunks for this document
        db.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).delete()

        raw_chunks = [p.strip() for p in re.split(r"\n\s*\n|\.\s+", doc.content) if len(p.strip()) > 20]
        if not raw_chunks:
            raw_chunks = [doc.content]

        for idx, chunk_text in enumerate(raw_chunks):
            embedding_vec = llm_adapter.get_embedding(chunk_text)
            chunk = DocumentChunk(
                id=str(uuid.uuid4()),
                organisation_id=doc.organisation_id,
                document_id=doc.id,
                faq_id=None,
                chunk_index=idx,
                content=chunk_text,
                embedding=embedding_vec,
                metadata_json={"title": doc.title, "category": doc.category, "type": "document"},
                is_active=True
            )
            db.add(chunk)

    @staticmethod
    def get_document(db: Session, organisation_id: str, document_id: str) -> Optional[Document]:
        return scoped_query(db, Document, tenant_id=organisation_id).filter(Document.id == document_id).first()

    @staticmethod
    def list_documents(
        db: Session,
        organisation_id: str,
        category: Optional[str] = None,
        status: Optional[str] = None
    ) -> List[Document]:
        q = scoped_query(db, Document, tenant_id=organisation_id)
        if category:
            q = q.filter(Document.category == category)
        if status:
            q = q.filter(Document.status == status)
        return q.order_by(Document.updated_at.desc()).all()

    # ==================== Q&A / FAQs ====================
    @staticmethod
    def create_faq(db: Session, organisation_id: str, faq_in: FAQItemCreate) -> FAQItem:
        faq = FAQItem(
            id=str(uuid.uuid4()),
            organisation_id=organisation_id,
            question=faq_in.question,
            answer=faq_in.answer,
            category_id=faq_in.category_id,
            category=faq_in.category,
            status=faq_in.status.value,
            version=1,
            is_published=(faq_in.status == KBWorkflowStatus.PUBLISHED)
        )
        db.add(faq)
        db.flush()

        if faq.is_published:
            KnowledgeBaseService._embed_faq_chunk(db, faq)

        db.commit()
        db.refresh(faq)
        return faq

    @staticmethod
    def transition_faq_workflow(
        db: Session,
        organisation_id: str,
        faq_id: str,
        workflow_update: FAQWorkflowUpdate
    ) -> FAQItem:
        faq = scoped_query(db, FAQItem, tenant_id=organisation_id).filter(FAQItem.id == faq_id).first()
        if not faq:
            raise ResourceNotFoundException("FAQItem")

        faq.status = workflow_update.status.value
        faq.is_published = (workflow_update.status == KBWorkflowStatus.PUBLISHED)

        if faq.is_published:
            KnowledgeBaseService._embed_faq_chunk(db, faq)
        else:
            db.query(DocumentChunk).filter(DocumentChunk.faq_id == faq.id).update({"is_active": False})

        db.commit()
        db.refresh(faq)
        return faq

    @staticmethod
    def _embed_faq_chunk(db: Session, faq: FAQItem) -> None:
        """Chunks and embeds Q&A pair."""
        llm_adapter = get_llm_adapter()
        db.query(DocumentChunk).filter(DocumentChunk.faq_id == faq.id).delete()

        content = f"Question: {faq.question}\nAnswer: {faq.answer}"
        embedding_vec = llm_adapter.get_embedding(content)
        chunk = DocumentChunk(
            id=str(uuid.uuid4()),
            organisation_id=faq.organisation_id,
            document_id=None,
            faq_id=faq.id,
            chunk_index=0,
            content=content,
            embedding=embedding_vec,
            metadata_json={"title": faq.question, "category": faq.category, "type": "faq"},
            is_active=True
        )
        db.add(chunk)

    @staticmethod
    def list_faqs(
        db: Session,
        organisation_id: str,
        category: Optional[str] = None,
        status: Optional[str] = None
    ) -> List[FAQItem]:
        q = scoped_query(db, FAQItem, tenant_id=organisation_id)
        if category:
            q = q.filter(FAQItem.category == category)
        if status:
            q = q.filter(FAQItem.status == status)
        return q.all()

    # ==================== Vector Retrieval ====================
    @staticmethod
    def search_knowledge_base(
        db: Session,
        organisation_id: str,
        query: str,
        top_k: int = 3,
        min_confidence: float = 0.60
    ) -> KBSearchResult:
        return RetrievalService.retrieve_top_k(
            db=db,
            organisation_id=organisation_id,
            query=query,
            top_k=top_k,
            min_confidence=min_confidence
        )

    # ==================== Unanswered Questions ====================
    @staticmethod
    def list_unanswered_questions(db: Session, organisation_id: str) -> List[UnansweredQuestion]:
        return scoped_query(db, UnansweredQuestion, tenant_id=organisation_id).order_by(
            UnansweredQuestion.created_at.desc()
        ).all()

    @staticmethod
    def update_faq(
        db: Session,
        organisation_id: str,
        faq_id: str,
        faq_update: FAQItemUpdate
    ) -> FAQItem:
        faq = scoped_query(db, FAQItem, tenant_id=organisation_id).filter(FAQItem.id == faq_id).first()
        if not faq:
            raise ResourceNotFoundException("FAQItem")
        if faq_update.question is not None:
            faq.question = faq_update.question
        if faq_update.answer is not None:
            faq.answer = faq_update.answer
        if faq_update.category is not None:
            faq.category = faq_update.category
        if faq_update.category_id is not None:
            faq.category_id = faq_update.category_id
        faq.version = (faq.version or 1) + 1
        if faq.is_published:
            KnowledgeBaseService._embed_faq_chunk(db, faq)
        db.commit()
        db.refresh(faq)
        return faq

    @staticmethod
    def delete_faq(db: Session, organisation_id: str, faq_id: str) -> str:
        faq = scoped_query(db, FAQItem, tenant_id=organisation_id).filter(FAQItem.id == faq_id).first()
        if not faq:
            raise ResourceNotFoundException("FAQItem")
        q_title = faq.question
        db.query(DocumentChunk).filter(DocumentChunk.faq_id == faq.id).delete()
        db.delete(faq)
        db.commit()
        return q_title

    @staticmethod
    def delete_document(db: Session, organisation_id: str, doc_id: str) -> str:
        doc = scoped_query(db, Document, tenant_id=organisation_id).filter(Document.id == doc_id).first()
        if not doc:
            raise ResourceNotFoundException("Document")
        d_title = doc.title
        db.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).delete()
        db.delete(doc)
        db.commit()
        return d_title

    @staticmethod
    def answer_unanswered(
        db: Session,
        organisation_id: str,
        uq_id: str,
        answer: str,
        category: str = "General",
        publish: bool = True,
    ) -> tuple[UnansweredQuestion, FAQItem]:
        uq = scoped_query(db, UnansweredQuestion, tenant_id=organisation_id).filter(UnansweredQuestion.id == uq_id).first()
        if not uq:
            raise ResourceNotFoundException("UnansweredQuestion")
        status_enum = KBWorkflowStatus.PUBLISHED if publish else KBWorkflowStatus.DRAFT
        faq = KnowledgeBaseService.create_faq(
            db=db,
            organisation_id=organisation_id,
            faq_in=FAQItemCreate(
                question=uq.question,
                answer=answer,
                category=category or "General",
                status=status_enum,
            ),
        )
        uq.status = "added_to_kb"
        uq.resolution_notes = f"Converted to FAQ ({faq.id})"
        db.commit()
        db.refresh(uq)
        return uq, faq

    @staticmethod
    def dismiss_unanswered(db: Session, organisation_id: str, uq_id: str) -> UnansweredQuestion:
        uq = scoped_query(db, UnansweredQuestion, tenant_id=organisation_id).filter(UnansweredQuestion.id == uq_id).first()
        if not uq:
            raise ResourceNotFoundException("UnansweredQuestion")
        uq.status = "dismissed"
        uq.resolution_notes = "Dismissed by administrator"
        db.commit()
        db.refresh(uq)
        return uq
