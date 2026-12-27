import { request } from '../http.js';

export const tasksApi = {
  listTasks: ({ project_id = '', status = '' } = {}) => {
    const p = new URLSearchParams();
    if (project_id) p.set('project_id', project_id);
    if (status) p.set('status', status);
    const qs = p.toString();
    return request(`/api/tasks${qs ? `?${qs}` : ''}`);
  },
  createTask: (body) => request('/api/tasks', { method: 'POST', body }),
  updateTask: (id, body) => request(`/api/tasks/${id}`, { method: 'PATCH', body }),
  deleteTask: (id, cascade = false) =>
    request(`/api/tasks/${id}?cascade=${cascade}`, { method: 'DELETE' }),
  bulkDeleteTasks: (ids, cascade = false) =>
    request('/api/tasks/bulk-delete', { method: 'POST', body: { ids, cascade } }),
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
};
