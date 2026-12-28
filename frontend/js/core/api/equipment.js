import { request } from '../http.js';

export const equipmentApi = {
  listEquipment: (q = '') => request(`/api/equipment${q ? `?q=${encodeURIComponent(q)}` : ''}`),
  getEquipment: (id) => request(`/api/equipment/${id}`),
  getEquipmentSchema: () => request('/api/equipment/schema'),
  createEquipment: (body) => request('/api/equipment', { method: 'POST', body }),
  updateEquipment: (id, body) => request(`/api/equipment/${id}`, { method: 'PATCH', body }),
  deleteEquipment: (id, cascade = false) =>
    request(`/api/equipment/${id}?cascade=${cascade}`, { method: 'DELETE' }),
  bulkDeleteEquipment: (ids, cascade = false) =>
    request('/api/equipment/bulk-delete', { method: 'POST', body: { ids, cascade } }),
  getEquipmentUsage: (id) => request(`/api/equipment/${id}/usage`),
  previewEquipmentImport: (id, payload) =>
    request(`/api/equipment/${id}/import-preview`, { method: 'POST', body: { payload } }),
  applyEquipmentImport: (id, { payload, selected_modules = [], mode = 'fill_empty' }) =>
    request(`/api/equipment/${id}/import-apply`, {
      method: 'POST',
      body: { payload, selected_modules, mode },
    }),
  getEquipmentNotebookPrompt: (id) => request(`/api/equipment/${id}/notebook-prompt`),
  uploadEquipmentImage: (id, file) => {
    const fd = new FormData();
    fd.append('file', file);
    return request(`/api/equipment/${id}/image`, { method: 'POST', body: fd });
  },
};
