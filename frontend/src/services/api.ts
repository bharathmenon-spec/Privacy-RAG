import axios, { AxiosInstance } from 'axios';

const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

class APIClient {
  private client: AxiosInstance;
  private token: string | null = null;

  constructor() {
    this.client = axios.create({
      baseURL: API_BASE_URL,
      timeout: 600000,  // 10 minutes timeout for image OCR processing
    });

    // Add token to headers for all requests
    this.client.interceptors.request.use((config) => {
      if (this.token) {
        config.headers.Authorization = `Bearer ${this.token}`;
      }
      return config;
    });
  }

  setToken(token: string) {
    this.token = token;
  }

  clearToken() {
    this.token = null;
  }

  async health() {
    try {
      const response = await this.client.get('/health');
      return response.data;
    } catch (error) {
      return null;
    }
  }

  async login(username: string, password: string) {
    const response = await this.client.post('/auth/login', { username, password });
    this.token = response.data.access_token;
    return response.data;
  }

  async getMe() {
    const response = await this.client.get('/auth/me');
    return response.data;
  }

  async getFolders() {
    const response = await this.client.get('/folders');
    return response.data.folders;
  }

  async query(query: string, role: string, folderId?: string) {
    const payload: any = { query, role };
    if (folderId) {
      payload.folder_id = folderId;
    }
    const response = await this.client.post('/query', payload);
    return response.data;
  }

  async getTokens(role: string) {
    const response = await this.client.get('/tokens', { params: { role } });
    return response.data;
  }

  async getRBACPolicy() {
    const response = await this.client.get('/rbac/policy');
    return response.data;
  }

  async getAuditLog() {
    const response = await this.client.get('/audit');
    return response.data.audit_log;
  }

  async uploadDocument(file: File, folderId?: string, tags?: string[], securityLevel?: string, department?: string) {
    const formData = new FormData();
    formData.append('file', file);
    if (folderId) {
      formData.append('folder_id', folderId);
    }
    if (tags && tags.length > 0) {
      formData.append('tags', JSON.stringify(tags));
    }
    if (securityLevel) {
      formData.append('security_level', securityLevel);
    }
    if (department) {
      formData.append('department', department);
    }
    const response = await this.client.post('/ingest', formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    });
    return response.data;
  }

  async getDocuments() {
    const response = await this.client.get('/documents');
    return response.data.documents;
  }

  async getDocumentDetail(documentId: string) {
    const response = await this.client.get(`/documents/${documentId}`);
    return response.data;
  }

  async deleteDocument(documentId: string) {
    const response = await this.client.delete(`/documents/${documentId}`);
    return response.data;
  }

  async updateDocument(documentId: string, data: {
    department?: string;
    security_level?: string;
    tags?: string[];
  }) {
    const response = await this.client.patch(`/documents/${documentId}`, data);
    return response.data;
  }
}

export const apiClient = new APIClient();
