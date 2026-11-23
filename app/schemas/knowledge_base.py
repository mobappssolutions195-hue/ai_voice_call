from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict
from app.models.knowledge_base import KBWorkflowStatus


class KBCategoryBase(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    description: Optional[str] = None


class KBCategoryCreate(KBCategoryBase):
    pass


class KBCategoryResponse(KBCategoryBase):
    id: str
    organisation_id: str
    slug: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DocumentVersionResponse(BaseModel):
    id: str
    document_id: str
    version_number: int
    title: str
    content: str
    status: str
    changed_by_id: Optional[str]
    change_summary: Optional[str]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DocumentBase(BaseModel):
    title: str = Field(..., min_length=2, max_length=255)
    source_type: str = "policy"
    category: str = "General"
    category_id: Optional[str] = None
    content: str = Field(..., min_length=5)


class DocumentCreate(DocumentBase):
    status: KBWorkflowStatus = KBWorkflowStatus.DRAFT


class DocumentUpdate(BaseModel):
    title: Optional[str] = None
    category: Optional[str] = None
    category_id: Optional[str] = None
    content: Optional[str] = None
    change_summary: Optional[str] = "Updated document content"


class DocumentWorkflowUpdate(BaseModel):
    status: KBWorkflowStatus
    change_summary: Optional[str] = None


class DocumentResponse(DocumentBase):
    id: str
    organisation_id: str
    status: str
    version: int
    is_published: bool
    file_path: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    versions: List[DocumentVersionResponse] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


class FAQItemBase(BaseModel):
    question: str = Field(..., min_length=3, max_length=500)
    answer: str = Field(..., min_length=2)
    category: str = "FAQ"
    category_id: Optional[str] = None


class FAQItemCreate(FAQItemBase):
    status: KBWorkflowStatus = KBWorkflowStatus.DRAFT


class FAQItemUpdate(BaseModel):
    question: Optional[str] = None
    answer: Optional[str] = None
    category: Optional[str] = None
    category_id: Optional[str] = None


class FAQWorkflowUpdate(BaseModel):
    status: KBWorkflowStatus


class FAQItemResponse(FAQItemBase):
    id: str
    organisation_id: str
    status: str
    version: int
    is_published: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class KBSearchRequest(BaseModel):
    query: str = Field(..., min_length=2)
    top_k: int = 3
    min_confidence: float = 0.60
    category: Optional[str] = None


class KBSearchMatch(BaseModel):
    chunk_id: str
    document_id: Optional[str] = None
    faq_id: Optional[str] = None
    source_title: str
    content: str
    similarity_score: float
    confidence_score: float  # alias
    category: str
    chunk_index: int = 0


class KBSearchResult(BaseModel):
    query: str
    matches: List[KBSearchMatch]
    best_confidence: float
    is_reliable: bool
    total_chunks_matched: int


class UnansweredQuestionResponse(BaseModel):
    id: str
    organisation_id: str
    question: str
    channel: str
    caller_identifier: Optional[str]
    confidence_score: float
    detected_category: Optional[str]
    status: str
    resolution_notes: Optional[str]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class UnansweredQuestionUpdate(BaseModel):
    status: Optional[str] = None
    resolution_notes: Optional[str] = None
