import { request } from '../http.js';

export const ssotApi = {
  getResolutionReport: (docId, versionId, { include_context = false, builder_backend = '', builder_version = '' } = {}) => {
    const p = new URLSearchParams();
    if (include_context) p.set('include_context', 'true');
    if (builder_backend) p.set('builder_backend', builder_backend);
    if (builder_version) p.set('builder_version', builder_version);
    const qs = p.toString();
    return request(`/api/docs/${docId}/versions/${versionId}/resolution-report${qs ? `?${qs}` : ''}`);
  },

  getDriftDiff: (docId, versionId, { target_builder_backend = '', target_builder_version = '', persist = false } = {}) => {
    const p = new URLSearchParams();
    if (target_builder_backend) p.set('target_builder_backend', target_builder_backend);
    if (target_builder_version) p.set('target_builder_version', target_builder_version);
    if (persist) p.set('persist', 'true');
    const qs = p.toString();
    return request(`/api/docs/${docId}/versions/${versionId}/drift-diff${qs ? `?${qs}` : ''}`);
  },

  listVersionOverrides: (docId, versionId) =>
    request(`/api/docs/${docId}/versions/${versionId}/overrides`),

  upsertVersionOverride: (docId, versionId, body) =>
    request(`/api/docs/${docId}/versions/${versionId}/overrides`, { method: 'PUT', body }),

  deleteVersionOverride: (docId, versionId, overrideId) =>
    request(`/api/docs/${docId}/versions/${versionId}/overrides/${overrideId}`, { method: 'DELETE' }),

  getEquipmentImpact: (equipmentId) =>
    request(`/api/ssot/equipment/${equipmentId}/impact`),

  propagateDocumentDrift: (docId, dryRun = false) =>
    request(`/api/docs/${docId}/propagate-drift?dry_run=${dryRun ? 'true' : 'false'}`, { method: 'POST' }),

  checkDocumentLinkCycle: (sourceDocId, targetDocId, linkType = 'references') => {
    const p = new URLSearchParams({
      source_doc_id: String(sourceDocId),
      target_doc_id: String(targetDocId),
      link_type: linkType,
    });
    return request(`/api/ssot/links/check-cycle?${p.toString()}`);
  },

  rebuildDriftedDocs: (body) =>
    request('/api/ssot/rebuild-drifted', { method: 'POST', body }),
};
