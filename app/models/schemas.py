"""Pydantic request/response schemas for the FastAPI layer."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


# --- query ----------------------------------------------------------------
class QueryRequest(BaseModel):
    query: str = Field(..., min_length=1, description="The user's question.")
    role: str = Field("L0", description="Clearance: L0 / L1 / L2 / L3. "
                       "Ignored when an authenticated Bearer token is sent.")
    folder_id: Optional[int] = Field(
        None, description="Optional namespace — restrict retrieval to this "
        "folder and its subfolders. Omit to search everything allowed.")


class IngestResponse(BaseModel):
    document_id: str
    filename: str
    security_level: str
    entity_count: int
    unique_entities: int
    chunk_count: int


class HealthResponse(BaseModel):
    status: str
    gemini_available: bool
    documents: int
    tokens: int
    chunks: int
    faiss_vectors: int


# --- authentication -------------------------------------------------------
class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=40)
    password: str = Field(..., min_length=4)
    department: str = Field(..., min_length=1)
    clearance_level: str = Field("L1", description="L0 / L1 / L2 / L3.")


class UserOut(BaseModel):
    id: int
    username: str
    department: str
    clearance_level: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# --- folders --------------------------------------------------------------
class FolderCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    parent_id: Optional[int] = Field(
        None, description="Parent folder id; omit to create a top-level folder.")
    minimum_clearance: str = Field(
        "L0", description="Lowest clearance allowed to access this folder.")
    allowed_departments: Optional[list[str]] = Field(
        None, description="Departments allowed in. Empty/omitted => all "
        "departments. Defaults to the parent folder's setting.")


class FolderOut(BaseModel):
    id: int
    name: str
    parent_id: Optional[int]
    path: str
    minimum_clearance: str
    allowed_departments: list[str]
    created_at: str
