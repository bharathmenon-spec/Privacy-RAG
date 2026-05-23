import { useState } from 'react';
import { User } from '../types';
import { QueryPage } from './pages/QueryPage';
import { DocumentsPage } from './pages/DocumentsPage';
import { VaultPage } from './pages/VaultPage';
import { RBACPage } from './pages/RBACPage';
import { AuditPage } from './pages/AuditPage';

type PageType = 'query' | 'documents' | 'vault' | 'rbac' | 'audit';

interface DashboardProps {
  user: User;
  onLogout: () => void;
}

const ROLE_COLORS: Record<string, string> = {
  L0: 'bg-blue-100 text-blue-700',
  L1: 'bg-green-100 text-green-700',
  L2: 'bg-purple-100 text-purple-700',
  L3: 'bg-red-100 text-red-700',
};

export function Dashboard({ user, onLogout }: DashboardProps) {
  const [currentPage, setCurrentPage] = useState<PageType>('query');

  const pages = {
    query: { label: '💬 Secure Query', component: QueryPage },
    documents: { label: '🗂️ Knowledge Base', component: DocumentsPage },
    vault: { label: '🔐 Token Vault', component: VaultPage },
    rbac: { label: '🛡️ RBAC Policy', component: RBACPage },
    audit: { label: '📋 Audit Log', component: AuditPage },
  };

  const CurrentPageComponent = pages[currentPage].component;

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-50 to-slate-100">
      {/* Header */}
      <header className="glass border-b border-slate-200">
        <div className="max-w-7xl mx-auto px-6 py-4 flex items-center justify-between">
          <div className="flex items-center gap-4">
            <h1 className="text-3xl font-bold gradient-text">🔐 Privacy RAG</h1>
            <div className="flex items-center gap-3">
              <span className="text-slate-600">Welcome, <strong>{user.username}</strong></span>
              <span className={`badge ${ROLE_COLORS[user.clearance_level] || 'bg-slate-100 text-slate-700'}`}>
                {user.clearance_level}
              </span>
              {user.department && (
                <span className="badge bg-slate-100 text-slate-700">{user.department}</span>
              )}
            </div>
          </div>
          <button
            onClick={onLogout}
            className="btn-secondary"
          >
            Logout
          </button>
        </div>
      </header>

      {/* Navigation */}
      <nav className="glass border-b border-slate-200 sticky top-0 z-40">
        <div className="max-w-7xl mx-auto px-6">
          <div className="flex gap-1 overflow-x-auto">
            {(Object.entries(pages) as [PageType, typeof pages[PageType]][]).map(([key, page]) => (
              <button
                key={key}
                onClick={() => setCurrentPage(key)}
                className={`px-6 py-4 font-semibold border-b-2 transition-all duration-200 whitespace-nowrap ${
                  currentPage === key
                    ? 'border-blue-600 text-blue-600'
                    : 'border-transparent text-slate-600 hover:text-slate-900'
                }`}
              >
                {page.label}
              </button>
            ))}
          </div>
        </div>
      </nav>

      {/* Main Content */}
      <main className="max-w-7xl mx-auto px-6 py-8">
        <CurrentPageComponent user={user} />
      </main>
    </div>
  );
}
