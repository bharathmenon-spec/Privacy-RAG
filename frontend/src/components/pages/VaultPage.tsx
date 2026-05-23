import { useState, useEffect } from 'react';
import { apiClient } from '../../services/api';
import { User } from '../../types';

interface VaultPageProps {
  user: User;
}

export function VaultPage({ user }: VaultPageProps) {
  const [vaultData, setVaultData] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    fetchVault();
  }, [user.clearance_level]);

  const fetchVault = async () => {
    try {
      setIsLoading(true);
      const data = await apiClient.getTokens(user.clearance_level);
      setVaultData(data);
    } catch (err) {
      setError('Failed to load vault');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="space-y-8">
      <div className="card">
        <h2 className="text-2xl font-bold text-slate-900 mb-4">🔐 Token Vault</h2>
        <p className="text-slate-600">
          The vault is the ONLY place raw sensitive values are stored. Values below are RBAC-masked for your clearance level.
        </p>
      </div>

      {isLoading ? (
        <div className="text-center py-12">
          <div className="inline-block w-8 h-8 border-4 border-blue-200 border-t-blue-600 rounded-full animate-spin"></div>
          <p className="text-slate-600 mt-4">Loading vault...</p>
        </div>
      ) : error ? (
        <div className="card bg-red-50 border-2 border-red-300">
          <p className="text-red-700">{error}</p>
        </div>
      ) : !vaultData || !vaultData.tokens || vaultData.tokens.length === 0 ? (
        <div className="card text-center py-12">
          <p className="text-slate-600">Vault is empty. Ingest a document first to populate tokens.</p>
        </div>
      ) : (
        <div className="card">
          <h3 className="text-lg font-bold text-slate-900 mb-4">
            {vaultData.count} Tokens · Viewing as {vaultData.role_name}
          </h3>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-300 bg-slate-50">
                  <th className="text-left p-3 font-semibold text-slate-900">Token</th>
                  <th className="text-left p-3 font-semibold text-slate-900">Type</th>
                  <th className="text-left p-3 font-semibold text-slate-900">Security Level</th>
                  <th className="text-left p-3 font-semibold text-slate-900">Raw Value (RBAC-masked)</th>
                  <th className="text-left p-3 font-semibold text-slate-900">Visible</th>
                </tr>
              </thead>
              <tbody>
                {vaultData.tokens.map((token: any, i: number) => (
                  <tr key={i} className="border-b border-slate-200 hover:bg-slate-50">
                    <td className="p-3"><code className="bg-slate-100 px-2 py-1 rounded text-xs">{token.token}</code></td>
                    <td className="p-3">{token.entity_type}</td>
                    <td className="p-3"><span className="badge badge-info">{token.security_level}</span></td>
                    <td className="p-3 font-mono text-xs">{token.raw_value}</td>
                    <td className="p-3">{token.visible ? '✅' : '⛔'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
