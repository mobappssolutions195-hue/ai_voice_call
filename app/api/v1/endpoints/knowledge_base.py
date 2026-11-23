from typing import List, Optional
from fastapi import APIRouter, Depends, status, Query, UploadFile, File, Form
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.dependencies import get_current_tenant, get_current_user, RequireRole
from app.models.user import User, UserRole
from app.schemas.knowledge_base import (
    KBCategoryCreate,
    KBCategoryResponse,
    DocumentCreate,
    DocumentUpdate,
    DocumentWorkflowUpdate,
    DocumentResponse,
    DocumentVersionResponse,
    FAQItemCreate,
    FAQWorkflowUpdate,
    FAQItemResponse,
    KBSearchRequest,
    KBSearchResult,
    UnansweredQuestionResponse,
)
from app.services.kb_service import KnowledgeBaseService
from app.core.exceptions import ResourceNotFoundException

router = APIRouter()


# ==================== Categories ====================

@router.post("/categories", response_model=KBCategoryResponse, status_code=status.HTTP_201_CREATED)
def create_category(
    cat_in: KBCategoryCreate,
    current_tenant = Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db)
):
    """Create a new knowledge base classification category."""
    cat = KnowledgeBaseService.create_category(db, current_tenant.id, cat_in)
    return KBCategoryResponse.model_validate(cat)


@router.get("/categories", response_model=List[KBCategoryResponse])
def list_categories(
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """List knowledge base categories for the active tenant."""
    categories = KnowledgeBaseService.list_categories(db, current_tenant.id)
    return [KBCategoryResponse.model_validate(c) for c in categories]


# ==================== Documents ====================

@router.post("/documents", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
def create_document(
    doc_in: DocumentCreate,
    current_tenant = Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db)
):
    """
    Create a new knowledge document in Draft status (or specified status).
    Automatically initializes Version 1 snapshot.
    """
    doc = KnowledgeBaseService.create_document(db, current_tenant.id, doc_in, author_id=current_user.id)
    return DocumentResponse.model_validate(doc)


@router.post("/documents/upload", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document_file(
    file: UploadFile = File(...),
    category: str = Form("General"),
    category_id: Optional[str] = Form(None),
    current_tenant = Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db)
):
    """
    Upload a text (.txt, .md) or PDF (.pdf) policy/procedure document.
    Automatically parses text using pypdf and initializes a Draft document with Version 1.
    """
    file_bytes = await file.read()
    doc = KnowledgeBaseService.upload_document_file(
        db=db,
        organisation_id=current_tenant.id,
        filename=file.filename or "uploaded_document.txt",
        file_bytes=file_bytes,
        category=category,
        category_id=category_id,
        author_id=current_user.id
    )
    return DocumentResponse.model_validate(doc)


@router.get("/documents", response_model=List[DocumentResponse])
def list_documents(
    category: Optional[str] = Query(None),
    status: Optional[str] = Query(None, description="draft, reviewed, published, archived"),
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """List documents for the active tenant with optional status/category filtering."""
    docs = KnowledgeBaseService.list_documents(db, current_tenant.id, category=category, status=status)
    return [DocumentResponse.model_validate(d) for d in docs]


@router.get("/documents/{doc_id}", response_model=DocumentResponse)
def get_document(
    doc_id: str,
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """Get full document details including version history."""
    doc = KnowledgeBaseService.get_document(db, current_tenant.id, doc_id)
    if not doc:
        raise ResourceNotFoundException("Document")
    return DocumentResponse.model_validate(doc)


@router.patch("/documents/{doc_id}", response_model=DocumentResponse)
def update_document(
    doc_id: str,
    doc_update: DocumentUpdate,
    current_tenant = Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db)
):
    """Edit document text or title. Increments version and captures version history snapshot."""
    doc = KnowledgeBaseService.update_document(
        db, current_tenant.id, doc_id, doc_update, author_id=current_user.id
    )
    return DocumentResponse.model_validate(doc)


@router.post("/documents/{doc_id}/workflow", response_model=DocumentResponse)
def transition_document_workflow(
    doc_id: str,
    workflow_update: DocumentWorkflowUpdate,
    current_tenant = Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db)
):
    """
    Workflow transition: Draft -> Reviewed -> Published -> Archived.
    When Published: Chunks & vector embeddings are generated into pgvector.
    When Archived: Vector chunks are deactivated.
    """
    doc = KnowledgeBaseService.transition_document_workflow(
        db, current_tenant.id, doc_id, workflow_update, author_id=current_user.id
    )
    return DocumentResponse.model_validate(doc)


@router.get("/documents/{doc_id}/versions", response_model=List[DocumentVersionResponse])
def get_document_versions(
    doc_id: str,
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """View full version audit trail and historical snapshots of document."""
    doc = KnowledgeBaseService.get_document(db, current_tenant.id, doc_id)
    if not doc:
        raise ResourceNotFoundException("Document")
    return [DocumentVersionResponse.model_validate(v) for v in doc.versions]


# ==================== Q&A / FAQs ====================

@router.post("/faqs", response_model=FAQItemResponse, status_code=status.HTTP_201_CREATED)
def create_faq(
    faq_in: FAQItemCreate,
    current_tenant = Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db)
):
    """Create a structured Q&A entry."""
    faq = KnowledgeBaseService.create_faq(db, current_tenant.id, faq_in)
    return FAQItemResponse.model_validate(faq)


@router.get("/faqs", response_model=List[FAQItemResponse])
def list_faqs(
    category: Optional[str] = Query(None),
    status: Optional[str] = Query(None, description="draft, reviewed, published"),
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """List structured FAQs for the active tenant."""
    faqs = KnowledgeBaseService.list_faqs(db, current_tenant.id, category=category, status=status)
    return [FAQItemResponse.model_validate(f) for f in faqs]


@router.post("/faqs/{faq_id}/workflow", response_model=FAQItemResponse)
def transition_faq_workflow(
    faq_id: str,
    workflow_update: FAQWorkflowUpdate,
    current_tenant = Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db)
):
    """Transition FAQ workflow. When published, it is embedded for vector retrieval."""
    faq = KnowledgeBaseService.transition_faq_workflow(db, current_tenant.id, faq_id, workflow_update)
    return FAQItemResponse.model_validate(faq)


# ==================== Vector Retrieval ====================

@router.post("/search", response_model=KBSearchResult)
def search_knowledge_base(
    search_in: KBSearchRequest,
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """
    Vector Retrieval Engine:
    - Searches only active, published chunks strictly belonging to current tenant.
    - Returns top-k chunks ranked by cosine similarity score.
    - If similarity < 0.75 or no reliable match, automatically logs to UnansweredQuestion gap table.
    """
    return KnowledgeBaseService.search_knowledge_base(
        db=db,
        organisation_id=current_tenant.id,
        query=search_in.query,
        top_k=search_in.top_k,
        min_confidence=search_in.min_confidence
    )


# ==================== Unanswered Questions Gap Table ====================

@router.get("/unanswered", response_model=List[UnansweredQuestionResponse])
def list_unanswered_questions(
    current_tenant = Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value, UserRole.SUPERVISOR.value])),
    db: Session = Depends(get_db)
):
    """
    Knowledge Gap Monitoring:
    Returns questions the AI could not reliably answer, allowing staff to publish new FAQs.
    """
    items = KnowledgeBaseService.list_unanswered_questions(db, current_tenant.id)
    return [UnansweredQuestionResponse.model_validate(i) for i in items]
