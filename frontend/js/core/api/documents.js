import { request } from '../http.js';

export const documentsApi = {
  listDocs: ({ project_id = '', doc_type = '', q = '' } = {}) => {
    const p = new URLSearchParams();
    if (project_id) p.set('project_id', project_id);
    if (doc_type) p.set('doc_type', doc_type);
    if (q) p.set('q', q);
    const qs = p.toString();
    return request(`/api/docs${qs ? `?${qs}` : ''}`);
  },
  getDoc: (id) => request(`/api/docs/${id}`),
  updateDoc: (id, body) => request(`/api/docs/${id}`, { method: 'PATCH', body }),
  deleteDoc: (id) => request(`/api/docs/${id}`, { method: 'DELETE' }),
  bulkDeleteDocs: (ids) => request('/api/docs/bulk-delete', { method: 'POST', body: { ids, cascade: false } }),

  getDocVersion: (id, vid) => request(`/api/docs/${id}/versions/${vid}`),
  createDocVersion: (id) => request(`/api/docs/${id}/versions`, { method: 'POST' }),
  updateDocVersion: (id, vid, body) => request(`/api/docs/${id}/versions/${vid}`, { method: 'PUT', body }),
  deleteDocVersion: (id, vid) => request(`/api/docs/${id}/versions/${vid}`, { method: 'DELETE' }),

  previewReadable: (id, vid = null) =>
    request(`/api/docs/${id}/preview-readable${vid ? `?version_id=${vid}` : ''}`),
  previewDraft: (id, user_content_json, version_id = null) =>
    request(`/api/docs/${id}/preview-draft`, { method: 'POST', body: { user_content_json, version_id } }),
  generateDocs: (body) => request('/api/docs/generate', { method: 'POST', body }),
  getNotebookPrompt: (docId) => request(`/api/docs/${docId}/notebook-prompt`),
  getDocSchema: (docType) => request(`/api/directories/doc-types/${encodeURIComponent(docType)}/schema`),

  getSpreadCandidates: (docId) => request(`/api/docs/${docId}/spread-candidates`),
  spreadDocEquipment: (docId, project_equipment_ids) =>
    request(`/api/docs/${docId}/equipment`, { method: 'PUT', body: { project_equipment_ids } }),

  getVrkCandidates: (docId) => request(`/api/docs/${docId}/vrk-candidates`),
  refreshVrk: (docId, body) => request(`/api/docs/${docId}/vrk-refresh`, { method: 'POST', body }),
  getVeCandidates: (docId) => request(`/api/docs/${docId}/ve-candidates`),
  refreshVe: (docId, body) => request(`/api/docs/${docId}/ve-refresh`, { method: 'POST', body }),

  // Queue Jobs
  listJobs: (limit = 20) => request(`/api/jobs?limit=${limit}`),
  getJob: (id) => request(`/api/jobs/${id}`),
  clearJobs: (includeQueued = true) =>
    request(`/api/jobs?include_queued=${includeQueued}`, { method: 'DELETE' }),
};
