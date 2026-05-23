import { useState, useEffect } from 'react';
import { apiClient } from '../../services/api';
import { User } from '../../types';

interface RBACPageProps {
  user?: User;
}

export function RBACPage({ }: RBACPageProps) {
  const [rbacData, setRbacData] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    fetchRBAC();
  }, []);

  const fetchRBAC = async () => {
    try {
      setIsLoading(true);
      const data = await apiClient.getRBACPolicy();
      setRbacData(data);
    } catch (err) {
      setError('Failed to load RBAC policy');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="space-y-8">
      <div className="card">
        <h2 className="text-2xl font-bold text-slate-900 mb-4">🛡️ RBAC Policy</h2>
        <p className="text-slate-600">
          Authorization operates through two deterministic layers. No LLM is ever involved in access-control decisions.
        </p>
        <ul className="mt-4 space-y-2 text-sm text-slate-700">
          <li><strong>Layer 1 — Folder RBAC:</strong> Clearance ≥ folder minimum AND department ∈ allowed departments</li>
          <li><strong>Layer 2 — Per-token de-tokenization:</strong> Clearance decides which tokens become real values in answers</li>
        </ul>
      </div>

      {isLoading ? (
        <div className="text-center py-12">
          <div className="inline-block w-8 h-8 border-4 border-blue-200 border-t-blue-600 rounded-full animate-spin"></div>
          <p className="text-slate-600 mt-4">Loading RBAC policy...</p>
        </div>
      ) : error ? (
        <div className="card bg-red-50 border-2 border-red-300">
          <p className="text-red-700">{error}</p>
        </div>
      ) : (
        <>
          {/* Clearance Levels */}
          <div className="card">
            <h3 className="text-lg font-bold text-slate-900 mb-4">Clearance Levels</h3>
            <div className="grid grid-cols-4 gap-4">
              {rbacData?.roles && Object.entries(rbacData.roles).map(([key, value]: [string, any]) => (
                <div key={key} className={`p-4 rounded-lg text-white font-semibold text-center ${
                  key === 'L0' ? 'bg-blue-600' :
                  key === 'L1' ? 'bg-green-600' :
                  key === 'L2' ? 'bg-purple-600' :
                  'bg-red-600'
                }`}>
                  {key}
                  <div className="text-xs font-normal opacity-90 mt-1">{value}</div>
                </div>
              ))}
            </div>
          </div>

          {/* Entity Visibility Matrix */}
          {rbacData?.policy && rbacData.policy.length > 0 && (
            <div className="card">
              <h3 className="text-lg font-bold text-slate-900 mb-4">Entity Visibility Matrix (Layer 2)</h3>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-slate-300 bg-slate-50">
                      <th className="text-left p-3 font-semibold text-slate-900">Entity Type</th>
                      <th className="text-left p-3 font-semibold text-slate-900">Requires</th>
                      <th className="text-center p-3 font-semibold text-slate-900">L0</th>
                      <th className="text-center p-3 font-semibold text-slate-900">L1</th>
                      <th className="text-center p-3 font-semibold text-slate-900">L2</th>
                      <th className="text-center p-3 font-semibold text-slate-900">L3</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rbacData.policy.map((row: any, i: number) => (
                      <tr key={i} className="border-b border-slate-200 hover:bg-slate-50">
                        <td className="p-3 font-semibold text-slate-900">{row.entity_type}</td>
                        <td className="p-3"><span className="badge badge-warning">{row.required_level}</span></td>
                        <td className="text-center p-3">{row.L0 ? '✅' : '⛔'}</td>
                        <td className="text-center p-3">{row.L1 ? '✅' : '⛔'}</td>
                        <td className="text-center p-3">{row.L2 ? '✅' : '⛔'}</td>
                        <td className="text-center p-3">{row.L3 ? '✅' : '⛔'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
