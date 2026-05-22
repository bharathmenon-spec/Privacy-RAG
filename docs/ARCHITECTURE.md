# Architecture

## Design principles

The prototype was built to be **simple, deterministic, modular, explainable
and demo-ready** — explicitly *not* a distributed system. It runs as two
local processes (FastAPI backend + Streamlit UI) over SQLite and an
on-disk FAISS index.

## Process / module layout

```
Streamlit UI  ──HTTP──►  FastAPI  ──►  services  ──►  security + retrieval
(app/ui)                 (app/api)     (app/services)  (app/security,
                                                        app/retrieval)
                                              │
                                              ▼
                                   SQLite (app/storage) + FAISS index
```

The UI is a pure HTTP client — it never imports the security or retrieval
code directly. That keeps the trust boundary in one place: the API process.

## The two pipelines

### Ingestion pipeline (`services/ingestion_service.py`)

```
extract text            utils/text_extract.py     TXT / PDF / DOCX
  └► normalize          utils/normalize.py        whitespace + unicode
     └► detect entities security/entity_detection regex + spaCy + fuzzy
        └► tokenize     security/tokenization.py  HMAC-SHA256, deterministic
           └► store map storage/database.py       the token vault
              └► sanitize                          raw values → tokens
                 └► chunk retrieval/chunking.py    sentence-aware + overlap
                    └► embed retrieval/embeddings  all-MiniLM-L6-v2
                       └► index retrieval/vector_store  FAISS (tokens only)
                          └► persist storage/database.py  documents + chunks
```

**Invariant:** raw sensitive values are written to exactly one table —
`tokens`. The `chunks` table and the FAISS index only ever hold tokenized
text.

### Query pipeline (`services/query_service.py`)

```
prompt-injection scan   security/prompt_defense   hostile query → BLOCK
  └► canonicalize       retrieval/canonicalization names → tokens (fuzzy)
     └► decompose       retrieval/decomposition    compound → sub-queries
        └► retrieve     retrieval/vector_store      FAISS top-k per sub-query
           └► merge                                 best score per chunk
              └► sanitize context security/prompt_defense  strip injected text
                 └► generate services/gemini_client  Gemini (tokenized only)
                    └► de-tokenize security/detokenization  RBAC decides
                       └► audit storage/database.py   audit_log row
```

## Data model (SQLite)

| Table | Holds | Sensitive? |
|-------|-------|------------|
| `documents` | original + sanitized document text | original text yes — local only |
| `tokens` | **the vault** — token ↔ raw value | yes — the *only* place |
| `chunks` | tokenized, retrievable text + metadata | **no** — tokens only |
| `audit_log` | one row per query | references, not raw values |

`chunks.chunk_id` (SQLite autoincrement) is used directly as the FAISS
vector ID via `IndexIDMap2`, so a similarity hit maps straight back to a row.

## Vector search

- Model: `all-MiniLM-L6-v2`, 384-dim, embeddings L2-normalized.
- Index: `faiss.IndexIDMap2(faiss.IndexFlatIP(384))`. Because vectors are
  normalized, inner product equals cosine similarity.
- Retrieval: each decomposed sub-query is embedded and searched; results are
  merged keeping the best score per chunk, then ranked.

## Why these choices

- **HMAC, not encryption, for tokens** — we never need to reverse a token
  *from* the token; we look the raw value up in the vault. HMAC gives a
  deterministic, irreversible, collision-resistant mapping with a tiny
  surface area.
- **FAISS `IndexFlatIP`** — exact search, zero training, perfectly
  deterministic; ideal for a hackathon corpus.
- **Rule-based decomposition first** — deterministic and explainable; Gemini
  is only a fallback for genuinely compound queries the rules miss.
- **SQLite** — one file, zero setup, transactional, easy for judges to
  inspect.
