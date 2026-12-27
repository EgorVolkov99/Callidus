import { request } from '../http.js';

export const trashApi = {
  listTrash: (entityType = '') =>
    request(`/api/trash${entityType ? `?entity_type=${encodeURIComponent(entityType)}` : ''}`),
  getTrashSummary: (entityType = '') =>
    request(`/api/trash/summary${entityType ? `?entity_type=${encodeURIComponent(entityType)}` : ''}`),
  getDeleteImpact: (entity_type, ids) =>
    request('/api/trash/impact', { method: 'POST', body: { entity_type, ids } }),
  restoreEntity: (entityType, id, restoreBatch = false) =>
    request(`/api/trash/${encodeURIComponent(entityType)}/${id}/restore`, {
      method: 'POST',
      body: { restore_batch: restoreBatch },
    }),
  hardDeleteEntity: (entityType, id) =>
    request(`/api/trash/${encodeURIComponent(entityType)}/${id}`, { method: 'DELETE' }),
  restoreDoc: (id) => request(`/api/trash/docs/${id}/restore`, { method: 'POST' }),
  hardDeleteDoc: (id) => request(`/api/trash/docs/${id}`, { method: 'DELETE' }),
  emptyTrash: (entityType = '') =>
    request(`/api/trash/empty${entityType ? `?entity_type=${encodeURIComponent(entityType)}` : ''}`, { method: 'POST' }),
};
