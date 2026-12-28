import { projectsApi } from './projects.js';
import { equipmentApi } from './equipment.js';
import { tasksApi } from './tasks.js';
import { documentsApi } from './documents.js';
import { trashApi } from './trash.js';
import { searchApi } from './search.js';
import { qualityApi } from './quality.js';
import { ssotApi } from './ssot.js';

export const api = {
  ...qualityApi,
  ...projectsApi,
  ...equipmentApi,
  ...tasksApi,
  ...documentsApi,
  ...trashApi,
  ...searchApi,
  ...ssotApi,
};
