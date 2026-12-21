async function request(url, options = {}) {
  const opts = { ...options };
  if (opts.body && !(opts.body instanceof FormData)) {
    opts.headers = { 'Content-Type': 'application/json', ...(opts.headers || {}) };
    opts.body = JSON.stringify(opts.body);
  }
  const resp = await fetch(url, opts);
  const text = await resp.text();
  let data = null;
  if (text) {
    try { data = JSON.parse(text); } catch { data = text; }
  }
  if (!resp.ok) {
    const detail = (data && typeof data === 'object' && data.detail) ? data.detail : `HTTP ${resp.status}`;
    throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail));
  }
  return data;
}

export const api = {
  // Dashboard & App Settings
  getDashboard: () => request('/api/dashboard'),
  getAppSettings: () => request('/api/settings/app'),

  // Directories (Организации, Подписанты, Шаблоны, Типы документов)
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

  // Trash (Корзина 30 дней)
  listTrash: () => request('/api/trash'),
  restoreDoc: (id) => request(`/api/trash/docs/${id}/restore`, { method: 'POST' }),
  hardDeleteDoc: (id) => request(`/api/trash/docs/${id}`, { method: 'DELETE' }),
  emptyTrash: () => request('/api/trash/empty', { method: 'POST' }),

  // Projects, Systems/Subsystems, ProjectEquipment
  listProjects: () => request('/api/projects'),
  createProject: (body) => request('/api/projects', { method: 'POST', body }),
  getProject: (id) => request(`/api/projects/${id}`),
  updateProject: (id, body) => request(`/api/projects/${id}`, { method: 'PATCH', body }),
  deleteProject: (id) => request(`/api/projects/${id}`, { method: 'DELETE' }),

  listProjectSystems: (pid) => request(`/api/projects/${pid}/systems`),
  createProjectSystem: (pid, body) => request(`/api/projects/${pid}/systems`, { method: 'POST', body }),
  updateProjectSystem: (pid, sid, body) => request(`/api/projects/${pid}/systems/${sid}`, { method: 'PATCH', body }),
  deleteProjectSystem: (pid, sid) => request(`/api/projects/${pid}/systems/${sid}`, { method: 'DELETE' }),

  listProjectEquipment: (pid) => request(`/api/projects/${pid}/equipment`),
  addProjectEquipmentBatch: (pid, body) => request(`/api/projects/${pid}/equipment/batch`, { method: 'POST', body }),
  updateProjectEquipment: (pid, peid, body) => request(`/api/projects/${pid}/equipment/${peid}`, { method: 'PATCH', body }),
  removeProjectEquipment: (pid, peid) => request(`/api/projects/${pid}/equipment/${peid}`, { method: 'DELETE' }),

  uploadProjectCover: (pid, file) => {
    const fd = new FormData();
    fd.append('file', file);
    return request(`/api/projects/${pid}/cover`, { method: 'POST', body: fd });
  },

  importProjectPackage: (body, onExists = 'error') =>
    request(`/api/projects/import-package?on_exists=${encodeURIComponent(onExists)}`, { method: 'POST', body }),
  importProjectSystems: (pid, body) =>
    request(`/api/projects/${pid}/import-systems`, { method: 'POST', body }),

  importEquipmentPackage: (pid, body, createTask = true) =>
    request(`/api/projects/${pid}/import-equipment-package?create_task=${createTask}`, { method: 'POST', body }),

  // Equipment Catalog + Photo + Usage
  listEquipment: (q = '') => request(`/api/equipment${q ? `?q=${encodeURIComponent(q)}` : ''}`),
  createEquipment: (body) => request('/api/equipment', { method: 'POST', body }),
  updateEquipment: (id, body) => request(`/api/equipment/${id}`, { method: 'PATCH', body }),
  deleteEquipment: (id) => request(`/api/equipment/${id}`, { method: 'DELETE' }),
  getEquipmentUsage: (id) => request(`/api/equipment/${id}/usage`),
  uploadEquipmentImage: (id, file) => {
    const fd = new FormData();
    fd.append('file', file);
    return request(`/api/equipment/${id}/image`, { method: 'POST', body: fd });
  },

  // Tasks & Matrix & Fanout Passports
  listTasks: ({ project_id = '', status = '' } = {}) => {
    const p = new URLSearchParams();
    if (project_id) p.set('project_id', project_id);
    if (status) p.set('status', status);
    const qs = p.toString();
    return request(`/api/tasks${qs ? `?${qs}` : ''}`);
  },
  createTask: (body) => request('/api/tasks', { method: 'POST', body }),
  updateTask: (id, body) => request(`/api/tasks/${id}`, { method: 'PATCH', body }),
  deleteTask: (id) => request(`/api/tasks/${id}`, { method: 'DELETE' }),
  addTaskEquipment: (tid, project_equipment_ids) =>
    request(`/api/tasks/${tid}/equipment`, { method: 'POST', body: { project_equipment_ids } }),
  addTaskEquipmentFromCatalog: (tid, body) =>
    request(`/api/tasks/${tid}/equipment/from-catalog`, { method: 'POST', body }),
  removeTaskEquipment: (tid, peid) =>
    request(`/api/tasks/${tid}/equipment/${peid}`, { method: 'DELETE' }),
  getTaskMatrix: (tid) => request(`/api/tasks/${tid}/matrix`),
  registerTaskDocument: (tid, body) => request(`/api/tasks/${tid}/documents`, { method: 'POST', body }),
  fanoutPassports: (tid, body) => request(`/api/tasks/${tid}/documents/fanout-passports`, { method: 'POST', body }),
  generateTask: (tid, body) => request(`/api/tasks/${tid}/generate`, { method: 'POST', body }),
  importTaskContentBatch: (tid, body) =>
    request(`/api/tasks/${tid}/documents/import-content-batch`, { method: 'POST', body }),

  // Documents, Versions, Readable Preview, Inline PDF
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
  getDocVersion: (id, vid) => request(`/api/docs/${id}/versions/${vid}`),
  createDocVersion: (id) => request(`/api/docs/${id}/versions`, { method: 'POST' }),
  updateDocVersion: (id, vid, body) => request(`/api/docs/${id}/versions/${vid}`, { method: 'PUT', body }),
  previewReadable: (id, vid = null) =>
    request(`/api/docs/${id}/preview-readable${vid ? `?version_id=${vid}` : ''}`),
  generateDocs: (body) => request('/api/docs/generate', { method: 'POST', body }),
  getNotebookPrompt: (docId) => request(`/api/docs/${docId}/notebook-prompt`),
  getVrkCandidates: (docId) => request(`/api/docs/${docId}/vrk-candidates`),
  refreshVrk: (docId, body) => request(`/api/docs/${docId}/vrk-refresh`, { method: 'POST', body }),
    getVeCandidates: (docId) => request(`/api/docs/${docId}/ve-candidates`),
  refreshVe: (docId, body) => request(`/api/docs/${docId}/ve-refresh`, { method: 'POST', body }),


  // Queue Jobs
  listJobs: (limit = 20) => request(`/api/jobs?limit=${limit}`),
  getJob: (id) => request(`/api/jobs/${id}`),

  // Quality, Linter, Remarks, Bulk Patcher, ESKD Changes (Step 5)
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