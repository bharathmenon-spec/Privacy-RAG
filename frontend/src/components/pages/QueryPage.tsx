import React, { useState } from 'react';
import { apiClient } from '../../services/api';
import { User, QueryResult } from '../../types';
import { QueryResultDisplay } from '../QueryResultDisplay';

const SAMPLE_QUERIES = [
  "What is Priya Sharma's salary?",
  "What is Priya's email and phone number?",
  "Explain Priya Sharma's role and project responsibilities",
  "What is Rahul's salary?",
  "What are the active projects in Engineering?",
];

interface QueryPageProps {
  user: User;
}

export function QueryPage({ user }: QueryPageProps) {
  const [query, setQuery] = useState('');
  const [result, setResult] = useState<QueryResult | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState('');

  const handleQuery = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!query.trim()) return;

    setError('');
    setIsLoading(true);
    try {
      const response = await apiClient.query(query, user.clearance_level);
      setResult(response);
    } catch (err) {
      setError('Failed to process query. Please try again.');
      console.error(err);
    } finally {
      setIsLoading(false);
    }
  };

  const handleSampleQuery = (sampleQuery: string) => {
    setQuery(sampleQuery);
  };

  return (
    <div className="space-y-8">
      {/* Query Info */}
      <div className="card">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-2xl font-bold text-slate-900">💬 Secure Query</h2>
          <div className="text-sm text-slate-600">
            Querying as <strong>{user.username}</strong> · Clearance <span className="font-mono font-bold">{user.clearance_level}</span>
          </div>
        </div>
        <p className="text-slate-600">
          Ask natural language questions over your documents. All queries are tokenized before retrieval and de-tokenized based on your clearance level.
        </p>
      </div>

      {/* Query Form */}
      <div className="card">
        <form onSubmit={handleQuery} className="space-y-4">
          <div>
            <label className="block text-sm font-semibold text-slate-700 mb-2">
              Your Question
            </label>
            <textarea
              className="input-field h-24 resize-none"
              placeholder="e.g., What is Priya Sharma's salary?"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              disabled={isLoading}
            />
          </div>

          {error && (
            <div className="p-4 bg-red-100 border border-red-300 rounded-lg text-red-700 text-sm">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={isLoading || !query.trim()}
            className="btn-primary w-full"
          >
            {isLoading ? '🔄 Processing...' : '🔍 Run Secure Query'}
          </button>
        </form>

        {/* Sample Queries */}
        <div className="mt-6 pt-6 border-t border-slate-200">
          <p className="text-sm font-semibold text-slate-700 mb-3">Try a sample query:</p>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
            {SAMPLE_QUERIES.map((sample, i) => (
              <button
                key={i}
                onClick={() => handleSampleQuery(sample)}
                className="text-left p-3 rounded-lg bg-gradient-to-r from-blue-50 to-purple-50 border border-blue-200 hover:border-blue-400 hover:from-blue-100 hover:to-purple-100 transition-all duration-200 text-sm text-slate-700 hover:text-slate-900"
              >
                {sample}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Results */}
      {result && <QueryResultDisplay result={result} />}
    </div>
  );
}
