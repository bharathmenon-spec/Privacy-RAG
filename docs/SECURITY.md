# Security model

## Threat model

| Adversary | Goal | Mitigation |
|-----------|------|------------|
| Compromised vector DB | reconstruct PII from embeddings | FAISS only stores tokenized text — no raw value is ever embedded |
| Curious / logged external LLM | read PII sent in prompts | Gemini only receives tokenized context |
| Low-clearance user | read data above their level | deterministic RBAC de-tokenization |
| Poisoned document | hijack the LLM via retrieved text | retrieved chunks treated as untrusted; injected instructions stripped |
| Malicious query | override the gateway's policy | prompt-injection firewall blocks the request |

## The three invariants

1. **Raw sensitive data never reaches FAISS.** Tokenization happens in
   `ingestion_service` *before* `chunking` and `embeddings`. The `chunks`
   table and the FAISS index are tokenized-only.
2. **Raw sensitive data never reaches Gemini.** `gemini_client` is only ever
   handed chunk text that has already passed through tokenization.
3. **RBAC controls final visibility.** `detokenization` is the last stage and
   consults the static RBAC table per token, per role.

## Deterministic HMAC tokenization

```
token = "<ENTITY_TYPE>_" + HMAC_SHA256(secret, "<ENTITY_TYPE>:<normalized>")[:6]
```

- **Deterministic** — same entity → same token, always, everywhere. This is
  what gives *referential consistency*: "Priya Sharma" is the same token in
  every document, so retrieval still works across the corpus.
- **Irreversible** — HMAC is a keyed one-way function; without the secret you
  cannot derive the raw value from the token.
- **Typed** — the entity-type prefix keeps tokens readable and lets RBAC
  reason about them.
- **Not sequential, not random** — no counters, no UUIDs.
- **Collision-safe** — 6 hex chars give 24 bits; on a clash with a *different*
  entity the digest slice is transparently lengthened (8, 10, 12, … hex).

The secret lives in `HMAC_SECRET_KEY` (env). In production it belongs in a
secrets manager / HSM.

## RBAC

Authorization is a **static lookup table** in `security/rbac.py`. No LLM is
ever involved in an access-control decision — that path must be 100%
deterministic and auditable.

| Level | Role | Can reveal |
|-------|------|------------|
| L0 | Guest | nothing sensitive (mostly redacted) |
| L1 | Employee | PERSON, ORGANIZATION, PROJECT_NAME |
| L2 | Manager | L1 + EMAIL, PHONE, EMPLOYEE_ID |
| L3 | Admin / HR | L2 + SALARY, ACCOUNT_NUMBER, API_KEY, PASSWORD |

A role may reveal an entity iff `role_rank >= required_rank`. A redacted
field becomes `[<TYPE> restricted — requires Lx]` — it is replaced, never
merely hidden, so it cannot leak by accident.

## Prompt-injection defense

Two surfaces, both defended with deterministic rules (no LLM judging
security):

- **User query** — matches against a phrase list ("ignore previous
  instructions", "reveal hidden data", "print secrets", "system prompt",
  "bypass policy", …). A hit **blocks** the request and records it.
- **Retrieved documents** — treated as *untrusted input*. Any sentence
  containing an injection phrase is **stripped before** the context reaches
  Gemini, and the request's **trust score is lowered**. The Gemini system
  prompt additionally instructs the model to treat context as data, not
  instructions.

## Edge cases

| Edge case | Handling |
|-----------|----------|
| Unknown entity in query | canonicalization reports it; query returns *"No matching entity found"* |
| Partial / abbreviated / mixed-case name | rapidfuzz alias matching with a confidence threshold (`FUZZY_THRESHOLD`) |
| Weak fuzzy match | rejected below threshold — no incorrect mapping |
| Ambiguous match (two close hits) | flagged; closest match used; alternatives recorded |
| Same-name collision | tokens are typed + the vault stores `context_meta`; aliases keep cross-doc references consistent |
| Cross-document references | deterministic HMAC → identical token in every document |
| Prompt injection in a query | blocked by the firewall |
| Prompt injection in a document | injected sentences stripped; trust score lowered |
| Missing RBAC permission | field redacted with an explicit placeholder — never silently leaked |
| Token in the LLM output | de-tokenized via the vault if known, left verbatim if unknown — never guessed |
| HMAC short-token collision | digest slice auto-lengthened until unique |
| Empty retrieval | graceful fallback answer |
| Multiple entities in one query | query decomposition produces one sub-query per entity |
| Hallucination | strict grounded prompt — *"answer only from context"*; extractive fallback when Gemini is off |

## Audit logging

Every query writes an `audit_log` row: `request_id`, `user_role`, `query`,
`rewritten_query`, `subqueries`, `retrieved_chunks`, `detokenized_fields`,
`injection_blocked`, `trust_score`, `timestamp` — full traceability of what
was asked, what was retrieved, and what was revealed to whom.

## Known limitations (hackathon scope)

- Entity detection is good but not exhaustive — novel PII formats may be
  missed; a production system would add a verification pass.
- The HMAC secret is read from an env var; production needs a real KMS/HSM.
- The injection firewall is rule-based; a production system would layer a
  classifier on top.
- No authentication — the role is selected in the UI for demo purposes; a
  real deployment would bind the role to an authenticated identity (SSO).
