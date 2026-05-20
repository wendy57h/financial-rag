import type { Folder, Document, DocumentList, Tag, QueryRequest, QueryResponse, StatsOverview } from '../types';

const API_BASE = import.meta.env.VITE_API_BASE || '';

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${url}`, {
    ...options,
    headers: {
      ...(options?.headers || {}),
    },
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Unknown error' }));
    throw new Error(error.detail || `HTTP ${response.status}`);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return response.json();
}

export const api = {
  // Folders
  folders: {
    list: () => request<Folder[]>('/api/folders'),
    create: (data: { name: string; parent_id?: string }) =>
      request('/api/folders', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }),
    update: (id: string, data: { name?: string; parent_id?: string }) =>
      request(`/api/folders/${id}`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }),
    delete: (id: string) => request(`/api/folders/${id}`, { method: 'DELETE' }),
  },

  // Files
  files: {
    list: (params?: { folder_id?: string; status?: string; keyword?: string; page?: number; page_size?: number }) => {
      const searchParams = new URLSearchParams();
      if (params?.folder_id) searchParams.set('folder_id', params.folder_id);
      if (params?.status) searchParams.set('status', params.status);
      if (params?.keyword) searchParams.set('keyword', params.keyword);
      if (params?.page) searchParams.set('page', String(params.page));
      if (params?.page_size) searchParams.set('page_size', String(params.page_size));
      return request<DocumentList>(`/api/files?${searchParams}`);
    },
    upload: (file: File, folderId?: string) => {
      const form = new FormData();
      form.append('file', file);
      if (folderId) form.append('folder_id', folderId);
      return request('/api/files/upload', { method: 'POST', body: form });
    },
    batchUpload: (files: File[], folderId?: string) => {
      const form = new FormData();
      files.forEach(f => form.append('files', f));
      if (folderId) form.append('folder_id', folderId);
      return request('/api/files/batch-upload', { method: 'POST', body: form });
    },
    get: (id: string) => request<Document>(`/api/files/${id}`),
    delete: (id: string) => request(`/api/files/${id}`, { method: 'DELETE' }),
    batchDelete: (fileIds: string[]) =>
      request('/api/files/batch', { method: 'DELETE', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ file_ids: fileIds }) }),
    move: (id: string, folderId: string) =>
      request(`/api/files/${id}/move?folder_id=${folderId}`, { method: 'PUT' }),
    batchMove: (fileIds: string[], targetFolderId: string) =>
      request('/api/files/batch-move', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ file_ids: fileIds, target_folder_id: targetFolderId }) }),
    getStatus: (id: string) => request(`/api/files/${id}/parse-status`),
    preview: (id: string) => request(`/api/files/${id}/preview`),
    rawUrl: (id: string) => `${API_BASE}/api/files/${id}/raw`,
  },

  // Tags
  tags: {
    list: () => request<Tag[]>('/api/tags'),
    create: (data: { name: string; color?: string }) =>
      request('/api/tags', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }),
    delete: (id: string) => request(`/api/tags/${id}`, { method: 'DELETE' }),
  },

  // Query
  query: {
    ask: (data: QueryRequest) =>
      request<QueryResponse>('/api/query', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data),
      }),
    stream: (data: QueryRequest) => {
      return new EventSource(`${API_BASE}/api/query/stream?` + new URLSearchParams({
        query: data.query,
        ...(data.doc_ids ? { doc_ids: data.doc_ids.join(',') } : {}),
        ...(data.folder_id ? { folder_id: data.folder_id } : {}),
        ...(data.top_k ? { top_k: String(data.top_k) } : {}),
      }));
    },
    history: () => request('/api/query/history'),
  },

  // Stats
  stats: {
    overview: () => request<StatsOverview>('/api/stats/overview'),
    companies: () => request('/api/stats/company-list'),
  },
};

export function formatFileSize(bytes: number): string {
  if (bytes === 0) return '0 B';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return parseFloat((bytes / Math.pow(k, i)).toFixed(1)) + ' ' + sizes[i];
}

export function formatDate(dateStr: string): string {
  return new Date(dateStr).toLocaleDateString('zh-CN');
}
