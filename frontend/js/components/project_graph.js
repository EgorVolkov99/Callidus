import { $, $$, esc, ICONS } from '../core/utils.js';
import { mountGliders, activateTrackButton } from './seg_glider.js';

const NODE_W = 268;
const ROOT_W = 280;
const LEVEL_GAP_X = 96;
const NODE_GAP_Y = 22;
const EST_NODE_H = 148;
const PAD = 48;

/**
 * Интерактивное графическое представление структуры проекта (А3, А4):
 * - Pan (перетаскивание) & Zoom (колёсико мыши + кнопки)
 * - Сворачивание/разворачивание веток систем
 * - Режим отображения оборудования: «По КД» (группы) или «По KKS» (единицы)
 * - Поиск и подсветка узлов с авто-фокусом
 * - Добавление подсистем и оборудования прямо с любого узла (включая корень проекта)
 */
export function renderProjectGraph(container, graphData, handlers) {
  const collapsed = new Set();
  let eqMode = 'kd'; // 'kd' | 'kks'
  let searchQuery = '';
  let isFullscreen = false;

  // Камера (pan / zoom)
  let scale = 1;
  let tx = 24;
  let ty = 24;
  let dragging = false;
  let dragStartX = 0;
  let dragStartY = 0;
  let worldW = 1000;
  let worldH = 600;
  let laidOutNodes = [];
  const measuredHeights = new Map();

  container.innerHTML = `
    <div class="graph-shell" id="projGraphShell">
      <div class="graph-toolbar">
        <div class="dt-panel-left">
          <div class="seg-track" id="graphEqModeSeg">
            <span class="seg-glider"></span>
            <button type="button" class="is-active" data-geq-mode="kd">Оборудование по КД</button>
            <button type="button" data-geq-mode="kks">По KKS (${graphData.stats?.equipment_positions_count || 0})</button>
          </div>
          <input class="input" id="graphSearchInp" type="search" placeholder="Найти систему, KKS или изделие..." style="min-width:220px;" />
          <span class="mono muted" id="graphMatchStat" style="font-size:11.5px;"></span>
        </div>
        <div class="dt-panel-right">
          <button type="button" class="btn btn-sm btn-ghost" id="btnGraphExpandAll">Развернуть все</button>
          <button type="button" class="btn btn-sm btn-ghost" id="btnGraphCollapseAll">Свернуть ветки</button>
          <button type="button" class="btn btn-sm btn-ghost" id="btnGraphFullscreen" title="На весь экран">⛶</button>
        </div>
      </div>

      <div class="graph-stage" id="graphStage">
        <div class="graph-world" id="graphWorld"></div>
        <div class="graph-legend">
          <span><i class="graph-dot" style="background:var(--brand-ember);"></i>Проект</span>
          <span><i class="graph-dot" style="background:var(--viz-1);"></i>Система / Подсистема</span>
          <span><i class="graph-dot" style="background:var(--brand-signal);"></i>Оборудование</span>
        </div>
        <div class="graph-controls">
          <button type="button" class="icon-btn" id="btnZoomOut" title="Уменьшить">−</button>
          <span class="mono muted" id="zoomPct" style="min-width:44px;text-align:center;font-size:11.5px;">100%</span>
          <button type="button" class="icon-btn" id="btnZoomIn" title="Увеличить">+</button>
          <button type="button" class="btn btn-sm btn-ghost" id="btnZoomFit" title="Вписать схему в окно">⊡ Вписать</button>
        </div>
      </div>
    </div>`;

  mountGliders(container);

  const stage = $('#graphStage', container);
  const world = $('#graphWorld', container);

  const buildEquipmentChildren = (items, groups, parentKey) => {
    if (eqMode === 'kd') {
      return (groups || []).map((g) => ({
        node_id: `${parentKey}_eqg_${g.equipment_id}`,
        kind: 'equip_group',
        equipment_id: g.equipment_id,
        pe_ids: g.project_equipment_ids,
        title: g.name_rus,
        code: g.kd_designation || `Изделие #${g.equipment_id}`,
        sub: [g.brand, g.model].filter(Boolean).join(' · ') || 'Каталог оборудования',
        count: g.count,
        docs_count: g.docs_count,
        kks_preview: g.kks_items.map((x) => x.kks_code).filter(Boolean).join(', '),
        orphan: g.has_orphan_system,
        children: [],
      }));
    }
    return (items || []).map((it) => ({
      node_id: `${parentKey}_pe_${it.project_equipment_id}`,
      kind: 'equip_item',
      equipment_id: it.equipment_id,
      pe_ids: [it.project_equipment_id],
      title: it.equipment_name_rus,
      code: it.kks_code || `Поз. #${it.project_equipment_id}`,
      sub: [it.kd_designation, it.model].filter(Boolean).join(' · '),
      count: 1,
      docs_count: it.docs_count,
      kks_preview: it.kks_code || '',
      orphan: it.orphan_system,
      children: [],
    }));
  };

  const buildTreeRoot = () => {
    const mapSystem = (s) => {
      const subNodes = (s.subsystems || []).map(mapSystem);
      const eqNodes = buildEquipmentChildren(s.equipment_items, s.equipment_groups, s.node_id);
      return {
        node_id: s.node_id,
        kind: 'system',
        system_id: s.id,
        parent_id: s.parent_id,
        code: s.code,
        title: s.name_rus,
        sub: s.building_rus || s.name_eng || '',
        total_eq: s.total_equipment_count,
        raw: s,
        children: [...subNodes, ...eqNodes],
      };
    };

    const p = graphData.project;
    const rootEq = buildEquipmentChildren(graphData.root_equipment_items, graphData.root_equipment_groups, 'root');
    const rootSys = (graphData.systems || []).map(mapSystem);

    return {
      node_id: p.node_id,
      kind: 'project',
      project_id: p.id,
      code: p.code,
      title: p.name,
      sub: p.plant_name_rus || 'Верхний уровень проекта',
      children: [...rootEq, ...rootSys],
    };
  };

  const layoutTree = (rootNode) => {
    const nodes = [];
    const edges = [];
    let cursorY = PAD;

    const walk = (node, depth, parentLayout = null) => {
      const w = node.kind === 'project' ? ROOT_W : NODE_W;
      const x = PAD + depth * (NODE_W + LEVEL_GAP_X) + (depth > 0 ? (ROOT_W - NODE_W) : 0);
      const isCollapsed = collapsed.has(node.node_id);
      const visibleChildren = isCollapsed ? [] : (node.children || []);

      const entry = {
        node,
        depth,
        x,
        y: 0,
        w,
        h: measuredHeights.get(node.node_id) || EST_NODE_H,
        hasChildren: (node.children || []).length > 0,
        childCount: (node.children || []).length,
        isCollapsed,
      };
      nodes.push(entry);

      if (parentLayout) {
        edges.push({ from: parentLayout, to: entry, kind: node.kind === 'system' ? 'is-system' : 'is-equip' });
      }

      if (!visibleChildren.length) {
        entry.y = cursorY;
        cursorY += entry.h + NODE_GAP_Y;
      } else {
        const childLayouts = visibleChildren.map((ch) => walk(ch, depth + 1, entry));
        const firstY = childLayouts[0].y;
        const lastY = childLayouts[childLayouts.length - 1].y;
        entry.y = Math.round((firstY + lastY) / 2);
      }
      return entry;
    };

    walk(rootNode, 0, null);
    const maxX = Math.max(...nodes.map((n) => n.x + n.w), 600) + PAD;
    const maxY = Math.max(...nodes.map((n) => n.y + n.h), 400) + PAD;
    return { nodes, edges, width: maxX, height: maxY };
  };

  const applyTransform = () => {
    world.style.transform = `translate3d(${tx}px, ${ty}px, 0) scale(${scale})`;
    const zLbl = $('#zoomPct', container);
    if (zLbl) zLbl.textContent = `${Math.round(scale * 100)}%`;
  };

  const fitToView = () => {
    const rect = stage.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const sx = (rect.width - 40) / worldW;
    const sy = (rect.height - 56) / worldH;
    scale = Math.max(0.25, Math.min(1.05, Math.min(sx, sy)));
    tx = Math.round((rect.width - worldW * scale) / 2);
    ty = Math.max(20, Math.round((rect.height - worldH * scale) / 2));
    applyTransform();
  };

  const draw = (shouldFit = false) => {
    const treeRoot = buildTreeRoot();
    const layout = layoutTree(treeRoot);
    laidOutNodes = layout.nodes;
    worldW = layout.width;
    worldH = layout.height;

    const needle = searchQuery.trim().toLowerCase();
    const matchedIds = new Set();
    if (needle) {
      layout.nodes.forEach((ln) => {
        const hay = `${ln.node.code || ''} ${ln.node.title || ''} ${ln.node.sub || ''} ${ln.node.kks_preview || ''}`.toLowerCase();
        if (hay.includes(needle)) matchedIds.add(ln.node.node_id);
      });
    }

    const statEl = $('#graphMatchStat', container);
    if (statEl) statEl.textContent = needle ? `Найдено: ${matchedIds.size}` : '';

    const buildSvgPaths = (edgesList) => edgesList.map((e) => {
      const x1 = e.from.x + e.from.w;
      const y1 = e.from.y + e.from.h / 2;
      const x2 = e.to.x;
      const y2 = e.to.y + e.to.h / 2;
      const dx = Math.max(36, (x2 - x1) * 0.5);
      const dim = needle && !matchedIds.has(e.to.node.node_id) && !matchedIds.has(e.from.node.node_id);
      return `<path class="graph-edge ${e.kind} ${dim ? 'is-dimmed' : ''}" d="M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}" />`;
    }).join('');
    const svgPaths = buildSvgPaths(layout.edges);

    const nodesHtml = layout.nodes.map((ln) => {
      const n = ln.node;
      const clsKind = n.kind === 'project' ? 'is-project' : (n.kind === 'system' ? 'is-system' : 'is-equip');
      const isMatch = needle && matchedIds.has(n.node_id);
      const isDim = needle && !isMatch;

      let topBadge = '';
      let actions = '';
      if (n.kind === 'project') {
        topBadge = `<span class="badge badge-ok">${esc(n.code)}</span>`;
        actions = `
          <button type="button" class="graph-btn" data-g-add-sys="" title="Добавить систему">${ICONS.ADD} Система</button>
          <button type="button" class="graph-btn" data-g-add-eq="" title="Добавить оборудование на верхний уровень проекта">${ICONS.ADD} Обор.</button>`;
      } else if (n.kind === 'system') {
        topBadge = `<span class="badge badge-info">${esc(n.code)}</span>${n.total_eq ? `<span class="mono muted" style="font-size:10.5px;">${n.total_eq} поз.</span>` : ''}`;
        actions = `
          <button type="button" class="graph-btn" data-g-add-sys="${n.system_id}" title="Добавить подсистему">${ICONS.ADD} Подсист.</button>
          <button type="button" class="graph-btn" data-g-add-eq="${n.system_id}" title="Добавить оборудование в систему">${ICONS.ADD} Обор.</button>
          <button type="button" class="graph-btn" data-g-edit-sys="${n.system_id}" title="Изменить систему">${ICONS.EDIT}</button>
          <button type="button" class="graph-btn is-danger" data-g-del-sys="${n.system_id}" title="Удалить систему">${ICONS.DEL}</button>`;
      } else {
        const cntBadge = n.count > 1 ? `<span class="badge badge-info">${n.count} KKS</span>` : '';
        const docBadge = n.docs_count ? `<span class="badge badge-ok">${n.docs_count} док.</span>` : '';
        topBadge = `<span class="mono" style="font-size:11px;font-weight:600;color:var(--brand-ember-text);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(n.code)}</span><span style="display:inline-flex;gap:4px;">${cntBadge}${docBadge}</span>`;
        actions = `
          <button type="button" class="graph-btn" data-g-open-eq="${n.equipment_id}" title="Карточка изделия">Карточка</button>
          <button type="button" class="graph-btn is-danger" data-g-del-pe="${n.pe_ids.join(',')}" title="Убрать из проекта">${ICONS.DEL}</button>`;
      }

      const collapseBtn = ln.hasChildren
        ? `<button type="button" class="graph-collapse-btn" data-g-toggle="${esc(n.node_id)}" title="${ln.isCollapsed ? 'Развернуть' : 'Свернуть'}">${ln.isCollapsed ? `+${ln.childCount}` : '−'}</button>`
        : '';

      return `
        <div class="graph-node ${clsKind} ${isMatch ? 'is-match' : ''} ${isDim ? 'is-dimmed' : ''}"
             data-node-id="${esc(n.node_id)}"
             style="left:${ln.x}px;top:${ln.y}px;width:${ln.w}px;"
             ${n.kind !== 'project' && n.kind !== 'system' ? `data-g-card-eq="${n.equipment_id}"` : ''}
             title="${esc(n.kks_preview || n.title)}">
          <div class="graph-node-top">${topBadge}</div>
          <div class="graph-node-title">${esc(n.title)}</div>
          ${n.sub ? `<div class="graph-node-sub">${esc(n.sub)}</div>` : ''}
          ${n.orphan ? `<div class="badge badge-warn" style="align-self:flex-start;font-size:10px;">Родительская система в корзине</div>` : ''}
          <div class="graph-node-actions" onclick="event.stopPropagation()">${actions}</div>
          ${collapseBtn}
        </div>`;
    }).join('');

    world.style.width = `${worldW}px`;
    world.style.height = `${worldH}px`;
    world.innerHTML = `<svg class="graph-edges" width="${worldW}" height="${worldH}">${svgPaths}</svg>${nodesHtml}`;

    // Второй проход: измеряем реальную высоту каждого узла в DOM и перекладываем дерево без наложений
    let heightsChanged = false;
    $$('.graph-node[data-node-id]', world).forEach((el) => {
      const nid = el.dataset.nodeId;
      const realH = Math.max(76, Math.ceil(el.offsetHeight));
      if (measuredHeights.get(nid) !== realH) {
        measuredHeights.set(nid, realH);
        heightsChanged = true;
      }
    });
    if (heightsChanged) {
      const refined = layoutTree(treeRoot);
      laidOutNodes = refined.nodes;
      worldW = refined.width;
      worldH = refined.height;
      world.style.width = `${worldW}px`;
      world.style.height = `${worldH}px`;
      const posById = new Map(refined.nodes.map((ln) => [ln.node.node_id, ln]));
      $$('.graph-node[data-node-id]', world).forEach((el) => {
        const ln = posById.get(el.dataset.nodeId);
        if (ln) {
          el.style.left = `${ln.x}px`;
          el.style.top = `${ln.y}px`;
        }
      });
      const svgEl = $('.graph-edges', world);
      if (svgEl) {
        svgEl.setAttribute('width', String(worldW));
        svgEl.setAttribute('height', String(worldH));
        svgEl.innerHTML = buildSvgPaths(refined.edges);
      }
    }

    // Bind node interactions
    $$('[data-g-toggle]', world).forEach((btn) => btn.addEventListener('click', (e) => {
      e.stopPropagation();
      const nid = btn.dataset.gToggle;
      if (collapsed.has(nid)) collapsed.delete(nid); else collapsed.add(nid);
      draw(false);
    }));
    $$('[data-g-add-sys]', world).forEach((btn) => btn.addEventListener('click', () => {
      const pid = btn.dataset.gAddSys ? Number(btn.dataset.gAddSys) : null;
      handlers.onAddSystem?.(pid);
    }));
    $$('[data-g-add-eq]', world).forEach((btn) => btn.addEventListener('click', () => {
      const sid = btn.dataset.gAddEq ? Number(btn.dataset.gAddEq) : null;
      handlers.onAddEquipment?.(sid);
    }));
    $$('[data-g-edit-sys]', world).forEach((btn) => btn.addEventListener('click', () => {
      handlers.onEditSystem?.(Number(btn.dataset.gEditSys));
    }));
    $$('[data-g-del-sys]', world).forEach((btn) => btn.addEventListener('click', () => {
      handlers.onDeleteSystem?.(Number(btn.dataset.gDelSys));
    }));
    $$('[data-g-open-eq], [data-g-card-eq]', world).forEach((el) => el.addEventListener('click', () => {
      const eqId = Number(el.dataset.gOpenEq || el.dataset.gCardEq);
      if (eqId) handlers.onOpenEquipment?.(eqId);
    }));
    $$('[data-g-del-pe]', world).forEach((btn) => btn.addEventListener('click', () => {
      const peIds = btn.dataset.gDelPe.split(',').map(Number).filter(Boolean);
      if (peIds.length) handlers.onDeleteProjectEquipment?.(peIds);
    }));

    if (shouldFit) fitToView();
    else applyTransform();
  };

  // Pan & Wheel Zoom
  stage.addEventListener('pointerdown', (e) => {
    if (e.target.closest('.graph-node, .graph-controls, .graph-legend')) return;
    dragging = true;
    dragStartX = e.clientX - tx;
    dragStartY = e.clientY - ty;
    stage.setPointerCapture(e.pointerId);
  });
  stage.addEventListener('pointermove', (e) => {
    if (!dragging) return;
    tx = e.clientX - dragStartX;
    ty = e.clientY - dragStartY;
    applyTransform();
  });
  stage.addEventListener('pointerup', () => { dragging = false; });
  stage.addEventListener('pointercancel', () => { dragging = false; });

  stage.addEventListener('wheel', (e) => {
    e.preventDefault();
    const rect = stage.getBoundingClientRect();
    const mx = e.clientX - rect.left;
    const my = e.clientY - rect.top;
    const factor = e.deltaY < 0 ? 1.12 : 0.89;
    const nextScale = Math.max(0.2, Math.min(2.0, scale * factor));
    tx = mx - ((mx - tx) * nextScale) / scale;
    ty = my - ((my - ty) * nextScale) / scale;
    scale = nextScale;
    applyTransform();
  }, { passive: false });

  // Toolbar controls
  $$('[data-geq-mode]', container).forEach((btn) => btn.addEventListener('click', () => {
    eqMode = btn.dataset.geqMode;
    activateTrackButton($('#graphEqModeSeg', container), btn);
    draw(true);
  }));

  $('#graphSearchInp', container).addEventListener('input', (e) => {
    searchQuery = e.target.value;
    draw(false);
    // Auto-center on first match
    const needle = searchQuery.trim().toLowerCase();
    if (needle) {
      const hit = laidOutNodes.find((ln) => {
        const hay = `${ln.node.code || ''} ${ln.node.title || ''} ${ln.node.sub || ''} ${ln.node.kks_preview || ''}`.toLowerCase();
        return hay.includes(needle);
      });
      if (hit) {
        const rect = stage.getBoundingClientRect();
        tx = Math.round(rect.width / 2 - (hit.x + hit.w / 2) * scale);
        ty = Math.round(rect.height / 2 - (hit.y + hit.h / 2) * scale);
        applyTransform();
      }
    }
  });

  $('#btnGraphExpandAll', container).addEventListener('click', () => { collapsed.clear(); draw(true); });
  $('#btnGraphCollapseAll', container).addEventListener('click', () => {
    collapsed.clear();
    const markSys = (list) => (list || []).forEach((s) => {
      if ((s.subsystems?.length || 0) + (s.equipment_items?.length || 0) > 0) collapsed.add(s.node_id);
      markSys(s.subsystems);
    });
    markSys(graphData.systems);
    draw(true);
  });
  $('#btnGraphFullscreen', container).addEventListener('click', () => {
    isFullscreen = !isFullscreen;
    $('#projGraphShell', container).classList.toggle('is-fullscreen', isFullscreen);
    setTimeout(fitToView, 60);
  });
  $('#btnZoomIn', container).addEventListener('click', () => { scale = Math.min(2.0, scale * 1.18); applyTransform(); });
  $('#btnZoomOut', container).addEventListener('click', () => { scale = Math.max(0.2, scale / 1.18); applyTransform(); });
  $('#btnZoomFit', container).addEventListener('click', fitToView);

  draw(true);
}
