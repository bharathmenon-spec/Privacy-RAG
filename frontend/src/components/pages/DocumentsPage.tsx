import React, { useState, useEffect } from 'react';
import { apiClient } from '../../services/api';
import { User, Document } from '../../types';

interface DocumentsPageProps {
  user: User;
}

interface EditingDocument {
  document_id: string;
  department?: string;
  security_level?: string;
  tags?: string[];
}

export function DocumentsPage({ user }: DocumentsPageProps) {
  const [documents, setDocuments] = useState<Document[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [isUploading, setIsUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [editingDoc, setEditingDoc] = useState<EditingDocument | null>(null);
  const [deleteConfirm, setDeleteConfirm] = useState<string | null>(null);
  const [isProcessing, setIsProcessing] = useState(false);
  const [uploadSecurityLevel, setUploadSecurityLevel] = useState<string>('L1');
  const [uploadDepartment, setUploadDepartment] = useState<string>('Engineering');

  useEffect(() => {
    fetchDocuments();
  }, []);

  const fetchDocuments = async () => {
    try {
      setIsLoading(true);
      const docs = await apiClient.getDocuments();
      setDocuments(docs || []);
      setError('');
    } catch (err) {
      setError('Failed to load documents');
    } finally {
      setIsLoading(false);
    }
  };

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFile) return;

    setIsUploading(true);
    setError('');
    setUploadProgress(0);
    
    try {
      // Simulate progress for better UX during upload
      const progressInterval = setInterval(() => {
        setUploadProgress(prev => Math.min(prev + Math.random() * 30, 90));
      }, 200);

      await apiClient.uploadDocument(selectedFile, undefined, [], uploadSecurityLevel, uploadDepartment);
      clearInterval(progressInterval);
      setUploadProgress(100);
      
      setSelectedFile(null);
      setUploadSecurityLevel('L1');
      setUploadDepartment('Engineering');
      setSuccess('Document uploaded successfully!');
      setTimeout(() => setSuccess(''), 3000);
      fetchDocuments();
    } catch (err: any) {
      const message = err.response?.data?.detail || err.message || 'Failed to upload document';
      setError(message);
    } finally {
      setIsUploading(false);
      setUploadProgress(0);
    }
  };

  const handleDeleteClick = (docId: string) => {
    setDeleteConfirm(docId);
  };

  const handleDeleteConfirm = async (docId: string) => {
    setIsProcessing(true);
    try {
      await apiClient.deleteDocument(docId);
      setSuccess('Document deleted successfully!');
      setDeleteConfirm(null);
      setTimeout(() => setSuccess(''), 3000);
      fetchDocuments();
    } catch (err: any) {
      const message = err.response?.data?.detail || err.message || 'Failed to delete document';
      setError(message);
    } finally {
      setIsProcessing(false);
    }
  };

  const handleEditStart = (doc: Document) => {
    setEditingDoc({
      document_id: doc.document_id,
      department: doc.department || '',
      security_level: doc.security_level,
      tags: doc.tags || [],
    });
  };

  const handleEditSave = async () => {
    if (!editingDoc) return;
    setIsProcessing(true);
    try {
      await apiClient.updateDocument(editingDoc.document_id, {
        department: editingDoc.department,
        security_level: editingDoc.security_level,
        tags: editingDoc.tags,
      });
      setSuccess('Document updated successfully!');
      setEditingDoc(null);
      setTimeout(() => setSuccess(''), 3000);
      fetchDocuments();
    } catch (err: any) {
      const message = err.response?.data?.detail || err.message || 'Failed to update document';
      setError(message);
    } finally {
      setIsProcessing(false);
    }
  };

  return (
    <div className="space-y-8">
      <div className="card">
        <h2 className="text-2xl font-bold text-slate-900 mb-4">🗂️ Knowledge Base</h2>
        <p className="text-slate-600">
          Documents are automatically tokenized upon ingestion. Raw sensitive values stay in the vault. Only tokens are indexed.
        </p>
      </div>

      {/* Error/Success Messages */}
      {error && (
        <div className="p-4 bg-red-100 border border-red-300 rounded-lg text-red-700 text-sm">
          {error}
        </div>
      )}
      {success && (
        <div className="p-4 bg-green-100 border border-green-300 rounded-lg text-green-700 text-sm">
          {success}
        </div>
      )}

      {/* Upload Form */}
      <div className="card">
        <h3 className="text-xl font-bold text-slate-900 mb-4">📥 Upload Document</h3>
        <form onSubmit={handleUpload} className="space-y-4">
          <div>
            <label className="block text-sm font-semibold text-slate-700 mb-2">
              Select Document
            </label>
            <input
              type="file"
              className="w-full px-4 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500"
              onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
              disabled={isUploading}
              accept=".txt,.pdf,.doc,.docx,.jpg,.jpeg,.png,.gif,.bmp,.webp,.tiff"
            />
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-semibold text-slate-700 mb-2">
                Security Level
              </label>
              <select
                value={uploadSecurityLevel}
                onChange={(e) => setUploadSecurityLevel(e.target.value)}
                disabled={isUploading}
                className="w-full px-4 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500"
              >
                <option value="L0">L0 - Public</option>
                <option value="L1">L1 - Internal</option>
                <option value="L2">L2 - Confidential</option>
                <option value="L3">L3 - Secret</option>
              </select>
            </div>

            <div>
              <label className="block text-sm font-semibold text-slate-700 mb-2">
                Department
              </label>
              <select
                value={uploadDepartment}
                onChange={(e) => setUploadDepartment(e.target.value)}
                disabled={isUploading}
                className="w-full px-4 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500"
              >
                <option value="Engineering">Engineering</option>
                <option value="HR">HR</option>
                <option value="Finance">Finance</option>
                <option value="Security">Security</option>
                <option value="Other">Other</option>
              </select>
            </div>
          </div>

          <button
            type="submit"
            disabled={isUploading || !selectedFile}
            className="btn-primary w-full"
          >
            {isUploading ? `Uploading... ${uploadProgress}%` : 'Upload Document'}
          </button>
          
          {/* Upload Progress Bar */}
          {isUploading && (
            <div className="w-full bg-slate-200 rounded-lg h-2 overflow-hidden">
              <div 
                className="bg-gradient-to-r from-blue-500 to-blue-600 h-full transition-all duration-300 ease-out"
                style={{ width: `${uploadProgress}%` }}
              />
            </div>
          )}
        </form>
      </div>

      {/* Documents List */}
      {isLoading ? (
        <div className="text-center py-12">
          <div className="inline-block w-8 h-8 border-4 border-blue-200 border-t-blue-600 rounded-full animate-spin"></div>
          <p className="text-slate-600 mt-4">Loading documents...</p>
        </div>
      ) : documents.length === 0 ? (
        <div className="card text-center py-12">
          <p className="text-slate-600">No documents uploaded yet.</p>
        </div>
      ) : (
        <div className="card">
          <h3 className="text-xl font-bold text-slate-900 mb-4">Uploaded Documents</h3>
          <div className="space-y-3">
            {documents.map((doc) => (
              <div key={doc.document_id} className="p-4 border border-slate-200 rounded-lg hover:border-slate-300 transition-colors">
                <div className="flex items-center justify-between">
                  <div className="flex-1">
                    <h4 className="font-semibold text-slate-900">{doc.filename}</h4>
                    <div className="flex gap-2 mt-2">
                      <span className="badge badge-info">{doc.security_level}</span>
                      {doc.department && <span className="badge bg-slate-100 text-slate-700">{doc.department}</span>}
                      {doc.tags.map((tag) => (
                        <span key={tag} className="badge bg-blue-100 text-blue-700">{tag}</span>
                      ))}
                    </div>
                    <p className="text-xs text-slate-500 mt-1">{new Date(doc.uploaded_at).toLocaleString()}</p>
                  </div>
                  {/* L3-only actions */}
                  {user.clearance_level === 'L3' && (
                    <div className="flex gap-2 ml-4">
                      <button
                        onClick={() => handleEditStart(doc)}
                        className="px-3 py-1 text-sm bg-blue-100 text-blue-700 rounded hover:bg-blue-200 transition-colors"
                        disabled={isProcessing}
                      >
                        ✏️ Edit
                      </button>
                      <button
                        onClick={() => handleDeleteClick(doc.document_id)}
                        className="px-3 py-1 text-sm bg-red-100 text-red-700 rounded hover:bg-red-200 transition-colors"
                        disabled={isProcessing}
                      >
                        🗑️ Delete
                      </button>
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Delete Confirmation Modal */}
      {deleteConfirm && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
          <div className="bg-white rounded-lg p-6 max-w-sm w-full mx-4">
            <h3 className="text-lg font-bold text-slate-900 mb-4">Delete Document?</h3>
            <p className="text-slate-600 mb-6">
              This action cannot be undone. All associated chunks and tokens will be removed from the system.
            </p>
            <div className="flex gap-3">
              <button
                onClick={() => setDeleteConfirm(null)}
                disabled={isProcessing}
                className="flex-1 px-4 py-2 border border-slate-300 text-slate-700 rounded-lg hover:bg-slate-50 transition-colors"
              >
                Cancel
              </button>
              <button
                onClick={() => handleDeleteConfirm(deleteConfirm)}
                disabled={isProcessing}
                className="flex-1 px-4 py-2 bg-red-600 text-white rounded-lg hover:bg-red-700 transition-colors"
              >
                {isProcessing ? 'Deleting...' : 'Delete'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Edit Modal */}
      {editingDoc && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
          <div className="bg-white rounded-lg p-6 max-w-lg w-full mx-4 max-h-96 overflow-y-auto">
            <h3 className="text-lg font-bold text-slate-900 mb-4">Edit Document</h3>
            <div className="space-y-4">
              <div>
                <label className="block text-sm font-semibold text-slate-700 mb-1">Department</label>
                <input
                  type="text"
                  value={editingDoc.department || ''}
                  onChange={(e) => setEditingDoc({ ...editingDoc, department: e.target.value })}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500"
                  placeholder="e.g., HR, Finance"
                />
              </div>
              <div>
                <label className="block text-sm font-semibold text-slate-700 mb-1">Security Level</label>
                <select
                  value={editingDoc.security_level || 'L1'}
                  onChange={(e) => setEditingDoc({ ...editingDoc, security_level: e.target.value })}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500"
                >
                  <option value="L0">L0 - Public</option>
                  <option value="L1">L1 - Internal</option>
                  <option value="L2">L2 - Confidential</option>
                  <option value="L3">L3 - Secret</option>
                </select>
              </div>
              <div>
                <label className="block text-sm font-semibold text-slate-700 mb-1">Tags (comma-separated)</label>
                <input
                  type="text"
                  value={editingDoc.tags?.join(', ') || ''}
                  onChange={(e) => setEditingDoc({
                    ...editingDoc,
                    tags: e.target.value.split(',').map(t => t.trim()).filter(t => t)
                  })}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500"
                  placeholder="e.g., HR, Salary, Confidential"
                />
              </div>
            </div>
            <div className="flex gap-3 mt-6">
              <button
                onClick={() => setEditingDoc(null)}
                disabled={isProcessing}
                className="flex-1 px-4 py-2 border border-slate-300 text-slate-700 rounded-lg hover:bg-slate-50 transition-colors"
              >
                Cancel
              </button>
              <button
                onClick={handleEditSave}
                disabled={isProcessing}
                className="flex-1 px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors"
              >
                {isProcessing ? 'Saving...' : 'Save Changes'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
