import { request } from '../http.js';

export const equipmentApi = {
  listEquipment: (q = '') => request(`/api/equipment${q ? `?q=${encodeURIComponent(q)}` : ''}`),
  createEquipment: (body) => request('/api/equipment', { method: 'POST', body }),
  updateEquipment: (id, body) => request(`/api/equipment/${id}`, { method: 'PATCH', body }),
  deleteEquipment: (id, cascade = false) =>
    request(`/api/equipment/${id}?cascade=${cascade}`, { method: 'DELETE' }),
  bulkDeleteEquipment: (ids, cascade = false) =>
    request('/api/equipment/bulk-delete', { method: 'POST', body: { ids, cascade } }),
  getEquipmentUsage: (id) => request(`/api/equipment/${id}/usage`),
  uploadEquipmentImage: (id, file) => {
    const fd = new FormData();
    fd.append('file', file);
    return request(`/api/equipment/${id}/image`, { method: 'POST', body: fd });
  },
};
