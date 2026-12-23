from datetime import datetime
from pydantic import BaseModel, EmailStr, Field, validator
from typing import Optional, List


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)

    @validator('password')
    def validate_password(cls, v):
        if not any(c.isupper() for c in v):
            raise ValueError('Password must contain at least one uppercase letter')
        if not any(c.isdigit() for c in v):
            raise ValueError('Password must contain at least one digit')
        return v


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UploadResponse(BaseModel):
    document_id: int
    chunk_count: int


class DocumentSummary(BaseModel):
    id: int
    filename: str
    created_at: datetime
    chunk_count: Optional[int] = None


class QueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    document_id: Optional[int] = None
    document_ids: Optional[List[int]] = None

    @validator('query')
    def validate_query(cls, v):
        if not v.strip():
            raise ValueError('Query cannot be empty or whitespace')
        return v

    def resolved_document_ids(self) -> Optional[List[int]]:
        if self.document_ids:
            return sorted(set(self.document_ids))
        if self.document_id is not None:
            return [self.document_id]
        return None


class SourceCitation(BaseModel):
    chunk_id: int
    document_id: int
    filename: str
    excerpt: str
    content: Optional[str] = None
    page: Optional[int] = None
    score: Optional[float] = None


class QueryResponse(BaseModel):
    answer: str
    sources: List[SourceCitation] = []
    # False when the documents did not contain the answer, or no LLM was available to write one.
    answered: bool = True


class HealthResponse(BaseModel):
    status: str
    database: bool
    redis: bool
    llm: bool = False
    model: Optional[str] = None
