import { useState, useEffect, useMemo } from 'react';
import { apiClient } from '../../services/api';
import { User } from '../../types';

interface AuditPageProps {
  user?: User;
}

const ITEMS_PER_PAGE = 20;

export function AuditPage({ }: AuditPageProps) {
  const [auditLog, setAuditLog] = useState<any[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [currentPage, setCurrentPage] = useState(1);

  useEffect(() => {
    fetchAuditLog();
  }, []);

  const fetchAuditLog = async () => {
    try {
      setIsLoading(true);
      const log = await apiClient.getAuditLog();
      setAuditLog(log || []);
      setCurrentPage(1);
    } catch (err) {
      setError('Failed to load audit log');
    } finally {
      setIsLoading(false);
    }
  };

  // Filter audit log based on search query
  const filteredLog = useMemo(() => {
    if (!searchQuery.trim()) {
      return auditLog;
    }
    
    const query = searchQuery.toLowerCase();
    return auditLog.filter((entry) => {
      return (
        entry.query?.toLowerCase().includes(query) ||
        entry.rewritten_query?.toLowerCase().includes(query) ||
        entry.request_id?.toLowerCase().includes(query) ||
        entry.clearance_level?.toLowerCase().includes(query) ||
        entry.department_scope?.toLowerCase().includes(query) ||
        new Date(entry.timestamp).toLocaleString().toLowerCase().includes(query)
      );
    });
  }, [auditLog, searchQuery]);

  // Calculate pagination
  const totalPages = Math.ceil(filteredLog.length / ITEMS_PER_PAGE);
  const startIndex = (currentPage - 1) * ITEMS_PER_PAGE;
  const endIndex = startIndex + ITEMS_PER_PAGE;
  const paginatedLog = filteredLog.slice(startIndex, endIndex);

  const handleSearchChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setSearchQuery(e.target.value);
    setCurrentPage(1);
  };

  const handlePreviousPage = () => {
    setCurrentPage((prev) => Math.max(prev - 1, 1));
    window.scrollTo(0, 0);
  };

  const handleNextPage = () => {
    setCurrentPage((prev) => Math.min(prev + 1, totalPages));
    window.scrollTo(0, 0);
  };

  const handlePageJump = (page: number) => {
    setCurrentPage(page);
    window.scrollTo(0, 0);
  };

  return (
    <div className="space-y-8">
      <div className="card">
        <h2 className="text-2xl font-bold text-slate-900 mb-4">📋 Audit Log</h2>
        <p className="text-slate-600">
          Every query is recorded for explainability, compliance, and security monitoring.
        </p>
      </div>

      {isLoading ? (
        <div className="text-center py-12">
          <div className="inline-block w-8 h-8 border-4 border-blue-200 border-t-blue-600 rounded-full animate-spin"></div>
          <p className="text-slate-600 mt-4">Loading audit log...</p>
        </div>
      ) : error ? (
        <div className="card bg-red-50 border-2 border-red-300">
          <p className="text-red-700">{error}</p>
        </div>
      ) : auditLog.length === 0 ? (
        <div className="card text-center py-12">
          <p className="text-slate-600">No audit entries yet.</p>
        </div>
      ) : (
        <div className="space-y-4">
          {/* Search Box */}
          <div className="card">
            <div className="space-y-2">
              <label className="block text-sm font-semibold text-slate-700">🔍 Search Audit Logs</label>
              <input
                type="text"
                placeholder="Search by query, request ID, user, or date..."
                value={searchQuery}
                onChange={handleSearchChange}
                className="w-full px-4 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent"
              />
              <p className="text-xs text-slate-500">
                Found {filteredLog.length} {filteredLog.length === 1 ? 'entry' : 'entries'}
                {searchQuery && ` matching "${searchQuery}"`}
              </p>
            </div>
          </div>

          {/* Results Summary */}
          <div className="card bg-slate-50">
            <div className="flex items-center justify-between">
              <span className="text-sm text-slate-600">
                Showing {filteredLog.length === 0 ? 0 : startIndex + 1} to {Math.min(endIndex, filteredLog.length)} of {filteredLog.length} entries
                {totalPages > 1 && ` (Page ${currentPage} of ${totalPages})`}
              </span>
              <button
                onClick={fetchAuditLog}
                className="px-3 py-1 text-sm bg-blue-100 text-blue-700 rounded hover:bg-blue-200 transition-colors"
              >
                🔄 Refresh
              </button>
            </div>
          </div>

          {/* Audit Entries */}
          {paginatedLog.length === 0 ? (
            <div className="card text-center py-12">
              <p className="text-slate-600">No audit entries match your search.</p>
            </div>
          ) : (
            <div className="space-y-4">
              {paginatedLog.map((entry, i) => (
                <details key={startIndex + i} className="group card cursor-pointer">
                  <summary className="flex items-center justify-between p-4 hover:bg-slate-50">
                    <div className="flex items-center gap-3 flex-1">
                      {entry.injection_blocked && <span className="badge badge-danger">🛑 Blocked</span>}
                      <span className="font-semibold text-slate-900">{entry.query?.substring(0, 60)}...</span>
                      <span className="badge badge-info">{entry.clearance_level || entry.user_role}</span>
                    </div>
                    <span className="text-sm text-slate-500">{new Date(entry.timestamp).toLocaleString()}</span>
                  </summary>
              <div className="p-4 border-t border-slate-200 space-y-3 text-sm">
                <div>
                  <strong className="text-slate-700">Request ID:</strong>
                  <code className="ml-2 bg-slate-100 px-2 py-1 rounded text-xs">{entry.request_id}</code>
                </div>
                <div>
                  <strong className="text-slate-700">User:</strong>
                  <span className="ml-2">{entry.clearance_level || entry.user_role} - {entry.department_scope || 'N/A'}</span>
                </div>
                <div>
                  <strong className="text-slate-700">Query:</strong>
                  <p className="mt-1 text-slate-600">{entry.query}</p>
                </div>
                <div>
                  <strong className="text-slate-700">Rewritten Query:</strong>
                  <p className="mt-1 font-mono text-xs text-slate-600">{entry.rewritten_query}</p>
                </div>
                {entry.subqueries && entry.subqueries.length > 0 && (
                  <div>
                    <strong className="text-slate-700">Sub-queries:</strong>
                    <ul className="mt-1 ml-4 list-disc text-slate-600">
                      {entry.subqueries.map((sq: string, idx: number) => (
                        <li key={idx}>{sq}</li>
                      ))}
                    </ul>
                  </div>
                )}
                <div>
                  <strong className="text-slate-700">Retrieved Chunks:</strong>
                  {Array.isArray(entry.retrieved_chunks) ? (
                    <div className="mt-1 space-y-1">
                      {entry.retrieved_chunks.length > 0 ? (
                        entry.retrieved_chunks.map((chunk: any, idx: number) => (
                          <div key={idx} className="text-slate-600 text-xs">
                            • {chunk.filename} (ID: {chunk.chunk_id}, Score: {chunk.score?.toFixed(3)})
                          </div>
                        ))
                      ) : (
                        <p className="text-slate-600">No chunks retrieved</p>
                      )}
                    </div>
                  ) : (
                    <p className="mt-1 text-slate-600">{entry.retrieved_chunks}</p>
                  )}
                </div>
                {entry.detokenized_fields && entry.detokenized_fields.length > 0 && (
                  <div>
                    <strong className="text-slate-700">Detokenized Values:</strong>
                    <div className="mt-1 space-y-1 text-xs">
                      {entry.detokenized_fields.map((field: any, idx: number) => (
                        <div key={idx} className="text-slate-600">
                          • {field.token} ({field.entity_type}) → {field.value}
                        </div>
                      ))}
                    </div>
                  </div>
                )}
                <div>
                  <strong className="text-slate-700">Trust Score:</strong>
                  <p className="mt-1 text-slate-600">{entry.trust_score?.toFixed(2) || '—'}</p>
                </div>
                {entry.injection_blocked && (
                  <div className="p-3 bg-red-100 rounded text-red-700 text-xs">
                    <strong>Injection Detection:</strong> This query was blocked by the prompt-injection firewall.
                  </div>
                )}
              </div>
            </details>
              ))}
            </div>
          )}

          {/* Pagination Controls */}
          {totalPages > 1 && (
            <div className="card">
              <div className="flex items-center justify-between gap-4">
                <button
                  onClick={handlePreviousPage}
                  disabled={currentPage === 1}
                  className="px-4 py-2 bg-slate-100 text-slate-700 rounded-lg hover:bg-slate-200 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
                >
                  ← Previous
                </button>

                <div className="flex items-center gap-2">
                  {Array.from({ length: totalPages }, (_, i) => i + 1).map((page) => {
                    // Show first page, last page, current page range, and ... for gaps
                    const showPage =
                      page === 1 ||
                      page === totalPages ||
                      (page >= currentPage - 1 && page <= currentPage + 1);

                    if (!showPage) {
                      // Show ... only once between gaps
                      if (page === currentPage - 2) {
                        return (
                          <span key={`gap-${page}`} className="text-slate-500">
                            ...
                          </span>
                        );
                      }
                      return null;
                    }

                    return (
                      <button
                        key={page}
                        onClick={() => handlePageJump(page)}
                        className={`px-3 py-2 rounded-lg transition-colors ${
                          currentPage === page
                            ? 'bg-blue-600 text-white'
                            : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                        }`}
                      >
                        {page}
                      </button>
                    );
                  })}
                </div>

                <button
                  onClick={handleNextPage}
                  disabled={currentPage === totalPages}
                  className="px-4 py-2 bg-slate-100 text-slate-700 rounded-lg hover:bg-slate-200 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
                >
                  Next →
                </button>
              </div>
              <div className="text-center text-sm text-slate-600 mt-3">
                Page {currentPage} of {totalPages} ({totalPages * ITEMS_PER_PAGE > filteredLog.length ? filteredLog.length : totalPages * ITEMS_PER_PAGE} total {filteredLog.length === 1 ? 'entry' : 'entries'})
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
