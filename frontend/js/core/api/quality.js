import { request } from '../http.js';

export const qualityApi = {
  getDashboard: () => request('/api/dashboard'),
  getAppSettings: () => request('/api/settings/app'),

  listOrganizations: (role = '') =>
    request(`/api/directories/organizations${role ? `?role=${encodeURIComponent(role)}` : ''}`),
  createOrganization: (body) => request('/api/directories/organizations', { method: 'POST', body }),
  updateOrganization: (id, body) => request(`/api/directories/organizations/${id}`, { method: 'PATCH', body }),
  deleteOrganization: (id) => request(`/api/directories/organizations/${id}`, { method: 'DELETE' }),

  listSigners: (orgId = '') =>
    request(`/api/directories/signers${orgId ? `?organization_id=${orgId}` : ''}`),
  createSigner: (body) => request('/api/directories/signers', { method: 'POST', body }),
  updateSigner: (id, body) => request(`/api/directories/signers/${id}`, { method: 'PATCH', body }),
  deleteSigner: (id) => request(`/api/directories/signers/${id}`, { method: 'DELETE' }),

  getTemplates: () => request('/api/directories/templates'),
  getDocTypes: () => request('/api/directories/doc-types'),

  lintDocument: (docId, vid = null) =>
    request(`/api/linter/document/${docId}${vid ? `?version_id=${vid}` : ''}`, { method: 'POST' }),
  lintTask: (taskId) => request(`/api/linter/task/${taskId}`, { method: 'POST' }),

  listRemarks: ({ project_id = '', task_id = '', status = '' } = {}) => {
    const p = new URLSearchParams();
    if (project_id) p.set('project_id', project_id);
    if (task_id) p.set('task_id', task_id);
    if (status) p.set('status', status);
    const qs = p.toString();
    return request(`/api/remarks${qs ? `?${qs}` : ''}`);
  },
  createRemark: (body) => request('/api/remarks', { method: 'POST', body }),
  updateRemark: (id, body) => request(`/api/remarks/${id}`, { method: 'PATCH', body }),
  deleteRemark: (id) => request(`/api/remarks/${id}`, { method: 'DELETE' }),
  importRemarks: (projectId, file, taskId = null) => {
    const fd = new FormData();
    fd.append('project_id', String(projectId));
    if (taskId) fd.append('task_id', String(taskId));
    fd.append('file', file);
    return request('/api/remarks/import', { method: 'POST', body: fd });
  },

  patcherPreview: (body) => request('/api/patcher/preview', { method: 'POST', body }),
  patcherApply: (body) => request('/api/patcher/apply', { method: 'POST', body }),

  getReasonCodes: () => request('/api/changes/reason-codes'),
  listChangeOrders: (projectId = '') =>
    request(`/api/changes${projectId ? `?project_id=${projectId}` : ''}`),
  createChangeOrder: (body) => request('/api/changes', { method: 'POST', body }),
  issueChangeOrder: (id, body) => request(`/api/changes/${id}/issue`, { method: 'POST', body }),
  deleteChangeOrder: (id) => request(`/api/changes/${id}`, { method: 'DELETE' }),
};
