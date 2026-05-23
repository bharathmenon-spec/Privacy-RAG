"""FastAPI application entry point.

Run with:
    uvicorn app.main:app --reload --port 8000
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import config
from app.api.routes import router
from app.services import llm_client
from app.storage.database import get_db
from app.storage.seed import seed_users

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(name)s  %(message)s",
)
logger = logging.getLogger("secure-rag-gateway")


@asynccontextmanager
async def lifespan(app: "FastAPI"):
    db = get_db()       # initialize/migrate the SQLite schema + seed folders
    seed_users()        # seed example accounts on first run (idempotent)
    
    # Warm up embedding model on startup (avoid cold start on first request)
    logger.info("Warming up embedding model...")
    from app.retrieval.embeddings import get_model
    model = get_model()
    _ = model.encode(["warm up"], show_progress_bar=False, convert_to_numpy=True)
    logger.info("✓ Embedding model ready")
    
    # Note: OCR model is loaded on-demand (first image upload)
    # This avoids long startup times if OCR isn't used
    
    stats = db.stats()
    logger.info("=" * 64)
    logger.info("Privacy-First Secure RAG Gateway — API ready")
    logger.info("LLM provider: %s (model: %s)",
                llm_client.active_provider(), llm_client.active_model())
    logger.info("Knowledge base: %s folders · %s users",
                stats["folders"], stats["users"])
    logger.info("Docs: http://localhost:%s/docs", config.API_PORT)
    logger.info("=" * 64)
    yield


app = FastAPI(
    lifespan=lifespan,
    title="Privacy-First Secure RAG Gateway",
    description=(
        "A RAG gateway that tokenizes sensitive data BEFORE embedding, so "
        "FAISS and the LLM never see raw secrets, and de-tokenizes answers "
        "through deterministic RBAC."
    ),
    version="1.0.0",
)

# The Streamlit UI runs on a different port — allow it to call the API.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


@app.get("/")
def root() -> dict:
    return {
        "service": "Privacy-First Secure RAG Gateway",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health",
    }
