import React, { useState } from 'react';
import { apiClient } from '../services/api';
import { User } from '../types';

const DEMO_ACCOUNTS = [
  { username: 'guest', password: 'guest123', role: 'L0', label: 'Guest · L0 · General' },
  { username: 'shreshth', password: 'eng123', role: 'L1', label: 'Employee · L1 · Engineering' },
  { username: 'priya', password: 'mgr123', role: 'L2', label: 'Manager · L2 · Engineering' },
  { username: 'neha', password: 'hr123', role: 'L2', label: 'Manager · L2 · HR' },
  { username: 'ravi', password: 'fin123', role: 'L2', label: 'Manager · L2 · Finance' },
  { username: 'admin', password: 'admin123', role: 'L3', label: 'Super Admin · L3 · Security' },
];

interface LoginPageProps {
  onLoginSuccess: (user: User, token: string) => void;
}

export function LoginPage({ onLoginSuccess }: LoginPageProps) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState('');

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setIsLoading(true);

    try {
      const response = await apiClient.login(username, password);
      const user = await apiClient.getMe();
      onLoginSuccess(user, response.access_token);
    } catch (err) {
      setError('Invalid credentials. Please try again.');
    } finally {
      setIsLoading(false);
    }
  };

  const handleDemoLogin = async (account: typeof DEMO_ACCOUNTS[0]) => {
    setError('');
    setIsLoading(true);
    try {
      const response = await apiClient.login(account.username, account.password);
      const user = await apiClient.getMe();
      onLoginSuccess(user, response.access_token);
    } catch (err) {
      setError('Login failed. Backend may be offline.');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-blue-50 via-purple-50 to-slate-100 flex items-center justify-center p-4">
      <div className="w-full max-w-2xl">
        <div className="text-center mb-12">
          <h1 className="text-5xl font-bold gradient-text mb-4">🔐 Privacy-First RAG</h1>
          <p className="text-lg text-slate-600">Secure document retrieval with deterministic RBAC</p>
        </div>

        <div className="grid md:grid-cols-2 gap-8">
          {/* Login Form */}
          <div className="glass p-8">
            <h2 className="text-2xl font-bold text-slate-900 mb-6">Sign In</h2>
            <form onSubmit={handleLogin} className="space-y-4">
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-2">
                  Username
                </label>
                <input
                  type="text"
                  className="input-field"
                  placeholder="Enter username"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  disabled={isLoading}
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-2">
                  Password
                </label>
                <input
                  type="password"
                  className="input-field"
                  placeholder="Enter password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  disabled={isLoading}
                />
              </div>
              {error && <div className="p-3 bg-red-100 text-red-700 rounded-lg text-sm">{error}</div>}
              <button
                type="submit"
                disabled={isLoading || !username || !password}
                className="btn-primary w-full"
              >
                {isLoading ? 'Signing in...' : 'Sign In'}
              </button>
            </form>
          </div>

          {/* Demo Accounts */}
          <div className="glass p-8">
            <h2 className="text-2xl font-bold text-slate-900 mb-6">Demo Accounts</h2>
            <p className="text-sm text-slate-600 mb-4">Click to quick-login with demo credentials:</p>
            <div className="space-y-2 max-h-96 overflow-y-auto">
              {DEMO_ACCOUNTS.map((account) => (
                <button
                  key={account.username}
                  onClick={() => handleDemoLogin(account)}
                  disabled={isLoading}
                  className="w-full p-3 text-left bg-gradient-to-r from-blue-50 to-purple-50 hover:from-blue-100 hover:to-purple-100 border border-blue-200 rounded-lg transition-all duration-200 disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  <div className="font-semibold text-slate-900">{account.label}</div>
                  <div className="text-xs text-slate-600">
                    {account.username} • {account.password}
                  </div>
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="mt-8 p-6 glass text-center">
          <p className="text-slate-600 mb-2">
            <strong>Backend required:</strong> Start the FastAPI server with:
          </p>
          <code className="bg-slate-900 text-emerald-400 px-4 py-2 rounded-lg inline-block text-sm">
            uvicorn app.main:app --port 8000
          </code>
        </div>
      </div>
    </div>
  );
}
