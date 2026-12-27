import { request } from '../http.js';

export const projectsApi = {
  listProjects: () => request('/api/projects'),
  createProject: (body) => request('/api/projects', { method: 'POST', body }),
  getProject: (id) => request(`/api/projects/${id}`),
  getProjectStructureGraph: (id) => request(`/api/projects/${id}/structure-graph`),
  updateProject: (id, body) => request(`/api/projects/${id}`, { method: 'PATCH', body }),
  deleteProject: (id, cascade = false) =>
    request(`/api/projects/${id}?cascade=${cascade}`, { method: 'DELETE' }),
  bulkDeleteProjects: (ids, cascade = false) =>
    request('/api/projects/bulk-delete', { method: 'POST', body: { ids, cascade } }),

  listProjectSystems: (pid) => request(`/api/projects/${pid}/systems`),
  createProjectSystem: (pid, body) => request(`/api/projects/${pid}/systems`, { method: 'POST', body }),
  updateProjectSystem: (pid, sid, body) => request(`/api/projects/${pid}/systems/${sid}`, { method: 'PATCH', body }),
  deleteProjectSystem: (pid, sid, cascade = false) =>
    request(`/api/projects/${pid}/systems/${sid}?cascade=${cascade}`, { method: 'DELETE' }),
  bulkDeleteProjectSystems: (pid, ids, cascade = false) =>
    request(`/api/projects/${pid}/systems/bulk-delete`, { method: 'POST', body: { ids, cascade } }),

  listProjectEquipment: (pid) => request(`/api/projects/${pid}/equipment`),
  addProjectEquipmentBatch: (pid, body) => request(`/api/projects/${pid}/equipment/batch`, { method: 'POST', body }),
  updateProjectEquipment: (pid, peid, body) => request(`/api/projects/${pid}/equipment/${peid}`, { method: 'PATCH', body }),
  removeProjectEquipment: (pid, peid, cascade = false) =>
    request(`/api/projects/${pid}/equipment/${peid}?cascade=${cascade}`, { method: 'DELETE' }),
  bulkDeleteProjectEquipment: (pid, ids, cascade = false) =>
    request(`/api/projects/${pid}/equipment/bulk-delete`, { method: 'POST', body: { ids, cascade } }),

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
};
