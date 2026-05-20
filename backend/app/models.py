from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field

# ===================== Folder =====================
class FolderBase(BaseModel):
    name: str
    parent_id: Optional[str] = None

class FolderCreate(FolderBase):
    pass

class FolderUpdate(BaseModel):
    name: Optional[str] = None
    parent_id: Optional[str] = None

class FolderResponse(FolderBase):
    id: str
    path: str
    created_at: datetime
    doc_count: int = 0

    class Config:
        from_attributes = True

class FolderTreeResponse(BaseModel):
    id: str
    name: str
    path: str
    doc_count: int
    children: List["FolderTreeResponse"] = []

    class Config:
        from_attributes = True

# ===================== Tag =====================
class TagBase(BaseModel):
    name: str
    color: str = "#0f3e17"

class TagCreate(TagBase):
    pass

class TagResponse(TagBase):
    id: str
    doc_count: int = 0
    created_at: datetime

    class Config:
        from_attributes = True

# ===================== Document =====================
class DocumentBase(BaseModel):
    filename: str
    original_name: str
    folder_id: Optional[str] = None

class DocumentCreate(DocumentBase):
    pass

class DocumentUpdate(BaseModel):
    folder_id: Optional[str] = None
    tags: Optional[List[str]] = None

class DocumentResponse(BaseModel):
    id: str
    filename: str
    original_name: str
    folder_id: Optional[str]
    folder_name: Optional[str] = None
    tags: List[TagResponse] = []
    status: str
    parse_progress: int
    page_count: int
    file_size: int
    metadata: dict = {}
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class DocumentListResponse(BaseModel):
    items: List[DocumentResponse]
    total: int
    page: int
    page_size: int

class DocumentParseStatus(BaseModel):
    id: str
    status: str
    parse_progress: int
    page_count: int

# ===================== Batch Operations =====================
class BatchMoveRequest(BaseModel):
    file_ids: List[str]
    target_folder_id: str

class BatchTagRequest(BaseModel):
    file_ids: List[str]
    tag_names: List[str]
    operation: str = "add"  # add or remove

class BatchDeleteRequest(BaseModel):
    file_ids: List[str]

# ===================== Query / RAG =====================
class QueryRequest(BaseModel):
    query: str
    doc_ids: Optional[List[str]] = None
    folder_id: Optional[str] = None
    top_k: int = Field(default=5, ge=1, le=20)
    stream: bool = False

class SourceInfo(BaseModel):
    doc_id: str
    doc_name: str
    page: int
    section: Optional[str] = None
    highlight: str
    score: float
    bbox: Optional[List[float]] = None

class QueryInfo(BaseModel):
    intent: str
    entities: dict
    retrieval_time_ms: int
    llm_time_ms: int

class QueryResponse(BaseModel):
    answer: str
    sources: List[SourceInfo]
    query_info: QueryInfo

# ===================== Stats =====================
class StatsOverview(BaseModel):
    total_documents: int
    total_companies: int
    total_storage_bytes: int
    total_chunks: int
    pending_count: int
    completed_count: int

class CompanyInfo(BaseModel):
    name: str
    stock_code: Optional[str] = None
    doc_count: int

# ===================== Upload =====================
class UploadResponse(BaseModel):
    id: str
    filename: str
    status: str
    message: str
