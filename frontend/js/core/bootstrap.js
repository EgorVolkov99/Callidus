import { $ } from './utils.js';
import { state } from './state.js';
import { api } from './api/index.js';

export async function reloadReferenceData() {
  const [docTypes, templates, orgs] = await Promise.all([
    api.getDocTypes(),
    api.getTemplates(),
    api.listOrganizations(),
  ]);
  state.docTypes = docTypes;
  state.templates = templates;
  state.organizations = orgs;
}

export async function refreshTrashBadge() {
  try {
    const dash = await api.getDashboard();
    const el = $('#trashCount');
    if (el) el.textContent = String(dash.counts.trash_total ?? dash.counts.trash_docs ?? 0);
  } catch (_) {}
}
