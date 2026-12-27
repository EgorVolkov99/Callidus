import { request } from '../http.js';

export const searchApi = {
  jsonSearchPreview: (body) => request('/api/search/json/preview', { method: 'POST', body }),
  jsonSearchApply: (body) => request('/api/search/json/apply', { method: 'POST', body }),
  jsonSearchUndo: (logId) => request(`/api/search/json/undo/${logId}`, { method: 'POST' }),
  jsonSearchLogs: (limit = 20) => request(`/api/search/json/logs?limit=${limit}`),
};
