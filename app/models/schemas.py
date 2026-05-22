"""Pydantic request/response schemas for the FastAPI layer."""
from __future__ import annotations

from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    query: str = Field(..., min_length=1, description="The user's question.")
    role: str = Field("L0", description="Clearance: L0 / L1 / L2 / L3.")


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
