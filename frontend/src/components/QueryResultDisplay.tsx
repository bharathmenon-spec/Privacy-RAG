import { QueryResult } from '../types';

interface QueryResultDisplayProps {
  result: QueryResult;
}

export function QueryResultDisplay({ result }: QueryResultDisplayProps) {
  return (
    <div className="space-y-6">
      {/* Status */}
      {result.injection_blocked && (
        <div className="card border-2 border-red-300 bg-red-50">
          <div className="text-red-700 font-semibold mb-2">🛑 Prompt-injection firewall — request blocked</div>
          <p className="text-red-600">{result.final_answer}</p>
        </div>
      )}

      {result.access_denied && (
        <div className="card border-2 border-orange-300 bg-orange-50">
          <div className="text-orange-700 font-semibold mb-2">⛔ Folder RBAC — access denied</div>
          <p className="text-orange-600">{result.final_answer}</p>
        </div>
      )}

      {/* Pipeline Overview */}
      {!result.injection_blocked && !result.access_denied && (
        <>
          <div className="card">
            <h3 className="text-lg font-bold text-slate-900 mb-4">🔬 Pipeline Trace</h3>
            <div className="grid grid-cols-4 gap-4">
              <div className="bg-gradient-to-br from-blue-50 to-blue-100 rounded-lg p-4">
                <div className="text-sm text-slate-600">Trust Score</div>
                <div className="text-2xl font-bold text-blue-600">{result.trust_score?.toFixed(2) || '—'}</div>
              </div>
              <div className="bg-gradient-to-br from-purple-50 to-purple-100 rounded-lg p-4">
                <div className="text-sm text-slate-600">LLM Provider</div>
                <div className="text-lg font-bold text-purple-600">
                  {result.llm_used ? (result.llm_provider || 'Gemini') : 'Fallback'}
                </div>
                {result.llm_cached && <div className="text-xs text-purple-500">cached</div>}
              </div>
              <div className="bg-gradient-to-br from-emerald-50 to-emerald-100 rounded-lg p-4">
                <div className="text-sm text-slate-600">Retrieved Chunks</div>
                <div className="text-2xl font-bold text-emerald-600">{result.retrieved_chunks?.length || 0}</div>
              </div>
              <div className="bg-gradient-to-br from-amber-50 to-amber-100 rounded-lg p-4">
                <div className="text-sm text-slate-600">Filtered Out</div>
                <div className="text-2xl font-bold text-amber-600">{result.retrieval_filters?.chunks_filtered_out || 0}</div>
              </div>
            </div>
          </div>

          {/* Queries */}
          <div className="card">
            <h3 className="text-lg font-bold text-slate-900 mb-4">📝 Query Processing</h3>
            <div className="space-y-3">
              <div>
                <label className="text-sm font-semibold text-slate-700">Original Query:</label>
                <p className="mt-1 text-slate-600">{result.original_query}</p>
              </div>
              <div>
                <label className="text-sm font-semibold text-slate-700">Rewritten Query:</label>
                <code className="mt-1 block p-3 bg-slate-100 rounded text-sm text-slate-800 overflow-x-auto">
                  {result.rewritten_query}
                </code>
              </div>
            </div>
          </div>

          {/* Retrieved Chunks */}
          {result.retrieved_chunks && result.retrieved_chunks.length > 0 && (
            <div className="card">
              <h3 className="text-lg font-bold text-slate-900 mb-4">③ Retrieved Chunks</h3>
              <div className="space-y-3">
                {result.retrieved_chunks.map((chunk) => (
                  <details key={chunk.chunk_id} className="group">
                    <summary className="cursor-pointer p-4 bg-slate-100 rounded-lg hover:bg-slate-200 transition-colors">
                      <span className="font-semibold text-slate-900">
                        {chunk.filename} · score {chunk.score?.toFixed(3)}
                      </span>
                      <span className="ml-2 badge badge-info">{chunk.security_level}</span>
                      {chunk.injection_found && <span className="ml-2 badge badge-danger">Injection found</span>}
                    </summary>
                    <div className="mt-2 p-4 bg-slate-50 rounded-lg border-l-4 border-blue-500">
                      <p className="text-slate-700 mb-2">{chunk.text}</p>
                      <p className="text-xs text-slate-500">Matched: {chunk.matched_subquery}</p>
                    </div>
                  </details>
                ))}
              </div>
            </div>
          )}

          {/* Final Answer */}
          <div className="card bg-gradient-to-br from-emerald-50 to-emerald-100 border-2 border-emerald-300">
            <h3 className="text-lg font-bold text-emerald-900 mb-3">⑤ Final Answer</h3>
            <p className="text-emerald-900 text-lg leading-relaxed">{result.final_answer}</p>
          </div>

          {/* De-tokenization Breakdown */}
          <div className="card">
            <h3 className="text-lg font-bold text-slate-900 mb-4">🛡️ RBAC De-tokenization</h3>
            <div className="grid md:grid-cols-2 gap-6">
              <div>
                <h4 className="font-semibold text-emerald-700 mb-3">✅ Revealed Fields</h4>
                {result.revealed_fields && result.revealed_fields.length > 0 ? (
                  <ul className="space-y-2">
                    {result.revealed_fields.map((field, i) => (
                      <li key={i} className="p-3 bg-emerald-50 rounded border border-emerald-200">
                        <code className="text-xs text-slate-600">{field.token}</code>
                        <div className="text-sm font-semibold text-emerald-900 mt-1">{field.value}</div>
                        <div className="text-xs text-emerald-700">Type: {field.entity_type}</div>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-slate-600">No fields revealed for this clearance.</p>
                )}
              </div>
              <div>
                <h4 className="font-semibold text-red-700 mb-3">⛔ Redacted Fields</h4>
                {result.redacted_fields && result.redacted_fields.length > 0 ? (
                  <ul className="space-y-2">
                    {result.redacted_fields.map((field, i) => (
                      <li key={i} className="p-3 bg-red-50 rounded border border-red-200">
                        <code className="text-xs text-slate-600">{field.token}</code>
                        <div className="text-sm text-red-900 mt-1">Requires {field.security_level}</div>
                        <div className="text-xs text-red-700">Type: {field.entity_type}</div>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-slate-600">No fields redacted for this clearance.</p>
                )}
              </div>
            </div>
          </div>

          {/* Notes */}
          {result.notes && result.notes.length > 0 && (
            <div className="card bg-blue-50 border-2 border-blue-200">
              <h3 className="font-semibold text-blue-900 mb-3">ℹ️ Notes</h3>
              <ul className="space-y-2">
                {result.notes.map((note, i) => (
                  <li key={i} className="text-blue-800">• {note}</li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}
    </div>
  );
}
