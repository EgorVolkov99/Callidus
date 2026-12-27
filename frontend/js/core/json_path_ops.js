export function getByPath(obj, path) {
  let curr = obj;
  for (const key of path || []) {
    if (curr == null) return undefined;
    curr = curr[key];
  }
  return curr;
}

export function setByPath(rootObj, path, value) {
  if (!path || !path.length) return;
  let curr = rootObj;
  for (let i = 0; i < path.length - 1; i += 1) {
    const k = path[i];
    const nextK = path[i + 1];
    if (curr[k] == null || typeof curr[k] !== 'object') {
      curr[k] = typeof nextK === 'number' ? [] : {};
    }
    curr = curr[k];
  }
  curr[path[path.length - 1]] = value;
}

export function deleteByPath(rootObj, path) {
  if (!path || !path.length) return false;
  const parent = getByPath(rootObj, path.slice(0, -1));
  const last = path[path.length - 1];
  if (Array.isArray(parent) && typeof last === 'number') {
    if (last >= 0 && last < parent.length) {
      parent.splice(last, 1);
      return true;
    }
    return false;
  }
  if (parent && typeof parent === 'object' && Object.prototype.hasOwnProperty.call(parent, last)) {
    delete parent[last];
    return true;
  }
  return false;
}

export function deepClone(val) {
  return JSON.parse(JSON.stringify(val ?? {}));
}

export function buildEmptySectionFromSchema(secSpec) {
  if (!secSpec) return {};
  if (secSpec.kind === 'text_bi') return { rus: '', eng: '' };
  if (secSpec.kind === 'dict_list_bi') return { rus: [], eng: [] };
  if (secSpec.kind === 'kv_bi') return { rus: {}, eng: {} };
  if (secSpec.kind === 'columnar_bi') {
    const rus = {};
    const eng = {};
    (secSpec.columns_rus || []).forEach((c) => { rus[c] = []; });
    (secSpec.columns_eng || []).forEach((c) => { eng[c] = []; });
    return { rus, eng };
  }
  const out = {};
  (secSpec.fields || []).forEach((f) => {
    out[f.key] = deepClone(f.empty_value ?? { rus: '', eng: '' });
  });
  return out;
}
