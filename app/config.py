"""Central configuration for the Privacy-First Secure RAG Gateway.

Every tunable lives here. Values are read from the environment (.env) so the
prototype is reproducible and deterministic across runs.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# --- Paths ----------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
STORAGE_DIR = DATA_DIR / "storage"
SAMPLE_DOCS_DIR = DATA_DIR / "sample_docs"
STORAGE_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = str(STORAGE_DIR / "gateway.db")
FAISS_INDEX_PATH = str(STORAGE_DIR / "faiss.index")

# --- Security -------------------------------------------------------------
# The HMAC secret is the trust anchor for deterministic tokenization.
# In production this belongs in a secrets manager / HSM, never in source.
HMAC_SECRET_KEY = os.getenv("HMAC_SECRET_KEY", "hackeasy-dev-secret-change-in-prod")
TOKEN_HEX_LENGTH = 6  # PERSON_a8f3d1  -> 6 hex chars by default

# --- Authentication (JWT) -------------------------------------------------
# Secret used to sign user session JWTs. Independent of HMAC_SECRET_KEY so
# rotating login sessions never affects deterministic tokenization.
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "hackeasy-jwt-secret-change-in-prod")
JWT_ALGORITHM = "HS256"
JWT_EXPIRY_HOURS = int(os.getenv("JWT_EXPIRY_HOURS", "12"))

# --- Embeddings / retrieval ----------------------------------------------
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
EMBEDDING_DIM = 384
CHUNK_SIZE_WORDS = int(os.getenv("CHUNK_SIZE_WORDS", "70"))
CHUNK_OVERLAP_WORDS = int(os.getenv("CHUNK_OVERLAP_WORDS", "18"))
TOP_K = int(os.getenv("TOP_K", "4"))

# --- Fuzzy matching (query-time canonicalization) -------------------------
FUZZY_THRESHOLD = int(os.getenv("FUZZY_THRESHOLD", "82"))
FUZZY_AMBIGUOUS_MARGIN = 6  # two candidates within this score => ambiguous

# --- LLM provider (pluggable) --------------------------------------------
# The answer-generation LLM is pluggable. "auto" uses OpenRouter when its
# key is set, otherwise Gemini, otherwise a deterministic local fallback.
# Force a provider with LLM_PROVIDER = openrouter | gemini | none.
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "auto").strip().lower()

# OpenRouter — OpenAI-compatible model aggregator (https://openrouter.ai).
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
OPENROUTER_MODEL = os.getenv(
    "OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct:free"
)
OPENROUTER_BASE_URL = os.getenv(
    "OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"
)

# Google Gemini.  flash-lite is the cheapest / most widely available model.
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")

# --- API ------------------------------------------------------------------
API_HOST = os.getenv("API_HOST", "0.0.0.0")
API_PORT = int(os.getenv("API_PORT", "8000"))
API_BASE_URL = os.getenv("API_BASE_URL", f"http://localhost:{API_PORT}")
