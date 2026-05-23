
export interface User {
  username: string;
  clearance_level: 'L0' | 'L1' | 'L2' | 'L3';
  department?: string;
}

export interface QueryResult {
  original_query: string;
  rewritten_query: string;
  final_answer: string;
  trust_score: number;
  llm_used: boolean;
  llm_provider?: string;
  llm_cached?: boolean;
  retrieved_chunks: Chunk[];
  revealed_fields: RevealedField[];
  redacted_fields: RedactedField[];
  injection_blocked: boolean;
  access_denied?: boolean;
  canonicalization: CanonicalizeData;
  decomposition: DecompositionData;
  context_sanitization: ContextSanitization;
  role: string;
  notes?: string[];
  retrieval_filters: RetrievalFilters;
}

export interface Chunk {
  chunk_id: string;
  filename: string;
  score: number;
  security_level: string;
  department?: string;
  text: string;
  matched_subquery: string;
  injection_found?: boolean;
}

export interface RevealedField {
  token: string;
  entity_type: string;
  value: string;
}

export interface RedactedField {
  token: string;
  entity_type: string;
  security_level: string;
}

export interface CanonicalizeData {
  resolved: ResolvedEntity[];
  unknown: string[];
}

export interface ResolvedEntity {
  mention: string;
  token: string;
  raw_value: string;
  entity_type: string;
  score: number;
  ambiguous: boolean;
}

export interface DecompositionData {
  decomposed: boolean;
  strategy: string;
  intent: string;
  subqueries: string[];
}

export interface ContextSanitization {
  injection_in_documents: boolean;
  removed: string[];
}

export interface RetrievalFilters {
  clearance: string;
  department?: string;
  accessible_folders?: string;
  scoped_folders?: string;
  chunks_filtered_out: number;
}

export interface Document {
  document_id: string;
  filename: string;
  security_level: string;
  department?: string;
  tags: string[];
  uploaded_at: string;
}

export interface Folder {
  path: string;
  minimum_clearance: string;
  allowed_departments: string[];
  accessible: boolean;
}
