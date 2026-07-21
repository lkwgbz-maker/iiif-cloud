from __future__ import annotations

from collections.abc import Callable


def dcriis_graph_html(html_page: Callable[[str, str], bytes]) -> bytes:
    body = r"""<style>
.graph-header h1 { font-size: 30px; }
.graph-page { padding: 20px min(3vw, 40px) 40px; }
.graph-summary { display: flex; flex-wrap: wrap; gap: 18px; align-items: center; margin-bottom: 14px; color: var(--muted); font-size: 13px; }
.graph-summary strong { color: var(--ink); font-size: 17px; }
.graph-legend { display: flex; flex-wrap: wrap; gap: 14px; margin-left: auto; }
.graph-key { display: inline-flex; align-items: center; gap: 6px; }
.graph-swatch { width: 11px; height: 11px; border-radius: 2px; }
.graph-swatch.local { background: #087f7a; }
.graph-swatch.assertion { background: #b56518; border-radius: 50%; }
.graph-swatch.source { background: #4e5aa8; }
.graph-controls { display: grid; grid-template-columns: minmax(220px, 1.6fr) repeat(3, minmax(155px, 1fr)) auto; gap: 10px; align-items: end; padding: 14px 0; border-top: 1px solid var(--line); border-bottom: 1px solid var(--line); }
.graph-controls label { display: grid; gap: 5px; color: var(--muted); font-size: 12px; }
.graph-controls input, .graph-controls select { width: 100%; min-width: 0; }
.graph-command { min-height: 38px; border: 1px solid var(--line); border-radius: 6px; padding: 7px 12px; color: var(--accent); background: white; font: inherit; cursor: pointer; }
.graph-workspace { display: grid; grid-template-columns: minmax(0, 1fr) 330px; min-height: 640px; margin-top: 16px; border: 1px solid var(--line); background: white; }
.graph-stage { position: relative; min-width: 0; min-height: 640px; overflow: hidden; background: #fbfcfa; }
#graph-canvas { display: block; width: 100%; height: 100%; min-height: 640px; touch-action: none; cursor: grab; }
#graph-canvas.is-panning { cursor: grabbing; }
.graph-tools { position: absolute; z-index: 2; top: 12px; right: 12px; display: grid; grid-template-columns: repeat(3, 38px); gap: 6px; }
.graph-tools button { width: 38px; height: 38px; border: 1px solid var(--line); border-radius: 4px; background: white; color: var(--ink); font: 650 17px/1 "Segoe UI", sans-serif; cursor: pointer; }
.graph-tools button:last-child { width: auto; min-width: 48px; padding: 0 8px; font-size: 12px; }
.graph-message { position: absolute; inset: 0; display: grid; place-content: center; padding: 24px; color: var(--muted); text-align: center; pointer-events: none; }
.graph-message[hidden] { display: none; }
.graph-details { min-width: 0; padding: 20px; border-left: 1px solid var(--line); background: #fffdf8; overflow-wrap: anywhere; }
.graph-details h2 { margin: 0 0 8px; font-size: 19px; }
.graph-details > p { margin-bottom: 16px; font-size: 13px; }
.graph-details dl { margin: 18px 0; }
.graph-details dl > div { padding: 9px 0; border-top: 1px solid var(--line); }
.graph-details dt { color: var(--muted); font-size: 11px; text-transform: uppercase; }
.graph-details dd { margin: 4px 0 0; font-size: 13px; line-height: 1.5; }
.graph-details .detail-links { display: flex; flex-wrap: wrap; gap: 8px; }
.graph-details .detail-links a { color: var(--accent); font-size: 13px; }
.graph-node { cursor: pointer; outline: none; }
.graph-node:focus .node-shape, .graph-node.selected .node-shape { stroke: #111; stroke-width: 3; }
.graph-node text { pointer-events: none; font-family: "Segoe UI", "Microsoft YaHei", Arial, sans-serif; letter-spacing: 0; }
.graph-edge { fill: none; stroke: #b9c2be; stroke-width: 1.6; opacity: .8; }
.graph-edge.related { stroke: #a56584; }
.graph-lane { fill: #6b7571; font: 700 12px "Segoe UI", "Microsoft YaHei", sans-serif; letter-spacing: 0; }
.graph-lane-rule { stroke: #dde2df; stroke-width: 1; stroke-dasharray: 5 7; }
@media (max-width: 1080px) {
  .graph-controls { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .graph-workspace { grid-template-columns: 1fr; }
  .graph-details { border-left: 0; border-top: 1px solid var(--line); }
}
@media (max-width: 620px) {
  .graph-header h1 { font-size: 26px; }
  .graph-page { padding-left: 12px; padding-right: 12px; }
  .graph-controls { grid-template-columns: 1fr; }
  .graph-summary { align-items: flex-start; }
  .graph-legend { width: 100%; margin-left: 0; }
  .graph-workspace, .graph-stage, #graph-canvas { min-height: 560px; }
}
</style>
<header class="graph-header">
  <h1><span class="lang-en">DCRIIS knowledge graph</span><span class="lang-zh">DCRIIS 知识图谱</span></h1>
  <p class="lang-en">Trace each local cloud-pattern resource through an explicit alignment assertion to its source record.</p>
  <p class="lang-zh">沿着明确的关系断言，追踪每条本地云纹资源与外部来源记录之间的证据链。</p>
  <div class="toolbar">
    <div class="lang-toggle" aria-label="Language">
      <button type="button" data-lang-target="en" aria-pressed="true">English</button>
      <button type="button" data-lang-target="zh" aria-pressed="false">中文</button>
    </div>
    <a class="button" href="/dcriis"><span class="lang-en">Resources</span><span class="lang-zh">资源浏览</span></a>
    <a class="button" href="/dcriis/review"><span class="lang-en">Review alignments</span><span class="lang-zh">审核对齐</span></a>
    <a class="button" href="/dcriis/api/graph.ttl">RDF Turtle</a>
    <a class="button" href="/dcriis/api/graph.jsonld">JSON-LD</a>
    <a class="button" href="/dcriis/api/graph">Graph API</a>
  </div>
</header>
<main class="graph-page">
  <section class="graph-summary" aria-live="polite">
    <span><strong id="visible-local">0</strong> <span class="lang-en">local resources</span><span class="lang-zh">条本地资源</span></span>
    <span><strong id="visible-assertions">0</strong> <span class="lang-en">assertions</span><span class="lang-zh">条关系断言</span></span>
    <span><strong id="visible-sources">0</strong> <span class="lang-en">source records</span><span class="lang-zh">条来源记录</span></span>
    <div class="graph-legend" aria-label="Node legend">
      <span class="graph-key"><i class="graph-swatch local"></i><span class="lang-en">Local DCRIIS</span><span class="lang-zh">本地 DCRIIS</span></span>
      <span class="graph-key"><i class="graph-swatch assertion"></i><span class="lang-en">Assertion</span><span class="lang-zh">关系断言</span></span>
      <span class="graph-key"><i class="graph-swatch source"></i><span class="lang-en">Source record</span><span class="lang-zh">来源记录</span></span>
    </div>
  </section>
  <section class="graph-controls" aria-label="Graph filters">
    <label><span class="lang-en">Search</span><span class="lang-zh">搜索</span><input id="graph-search" type="search" placeholder="Search ID or label"></label>
    <label><span class="lang-en">Source</span><span class="lang-zh">来源</span><select id="graph-source"><option value="">All sources / 全部来源</option><option value="cloud-pattern-naming-index">Naming index / 命名索引</option><option value="national-palace-museum-iiif">National Palace Museum / 国立故宫博物院</option></select></label>
    <label><span class="lang-en">Relationship</span><span class="lang-zh">关系</span><select id="graph-predicate"><option value="">All relationships / 全部关系</option><option value="alignedWith">Exact alignment / 精确对齐</option><option value="relatedMotif">Related motif / 相关纹样</option></select></label>
    <label><span class="lang-en">Review status</span><span class="lang-zh">审核状态</span><select id="graph-status"><option value="">All statuses / 全部状态</option><option value="proposed">Proposed / 待审核</option><option value="approved">Approved / 已批准</option><option value="rejected">Rejected / 已拒绝</option></select></label>
    <button class="graph-command" id="graph-clear" type="button"><span class="lang-en">Clear</span><span class="lang-zh">清除</span></button>
  </section>
  <section class="graph-workspace">
    <div class="graph-stage">
      <div class="graph-tools" aria-label="Graph view controls">
        <button id="graph-zoom-in" type="button" title="Zoom in" aria-label="Zoom in">+</button>
        <button id="graph-zoom-out" type="button" title="Zoom out" aria-label="Zoom out">−</button>
        <button id="graph-fit" type="button" title="Fit graph" aria-label="Fit graph">Fit</button>
      </div>
      <svg id="graph-canvas" viewBox="0 0 1400 760" role="img" aria-label="DCRIIS layered knowledge graph">
        <g id="graph-world"></g>
      </svg>
      <div class="graph-message" id="graph-message"><span class="lang-en">Loading graph evidence...</span><span class="lang-zh">正在加载图谱证据...</span></div>
    </div>
    <aside class="graph-details" id="graph-details" aria-live="polite"></aside>
  </section>
</main>
<script>
(() => {
  'use strict';
  const NS = 'http://www.w3.org/2000/svg';
  const resourceEndpoint = '/dcriis/api/resources';
  const alignmentEndpoint = '/dcriis/api/alignments';
  const svg = document.querySelector('#graph-canvas');
  const world = document.querySelector('#graph-world');
  const message = document.querySelector('#graph-message');
  const details = document.querySelector('#graph-details');
  const search = document.querySelector('#graph-search');
  const sourceFilter = document.querySelector('#graph-source');
  const predicateFilter = document.querySelector('#graph-predicate');
  const statusFilter = document.querySelector('#graph-status');
  const langButtons = Array.from(document.querySelectorAll('[data-lang-target]'));
  const state = { resources: [], alignments: [], resourceByUri: new Map(), lang: 'en', scale: 1, tx: 0, ty: 0, width: 1360, height: 700, selected: null };

  const labels = {
    en: {
      introTitle: 'Select a node',
      intro: 'Local resources are linked to source records through auditable assertions. Select any node to inspect its evidence.',
      local: 'Local DCRIIS resource', assertion: 'Relationship assertion', source: 'Source record',
      identifier: 'Identifier', period: 'Period', dataset: 'Source dataset', relationship: 'Relationship',
      confidence: 'Confidence', status: 'Review status', method: 'Method', matched: 'Matched fields',
      scope: 'Scope note', reviews: 'Reviews', objectType: 'Object type', sourceId: 'Source identifier',
      openResource: 'Open resource', openAssertion: 'Open assertion JSON', reviewQueue: 'Open review queue',
      officialRecord: 'Official record', manifest: 'IIIF Manifest', proposed: 'Proposed', approved: 'Approved', rejected: 'Rejected',
      alignedWith: 'Exact alignment', relatedMotif: 'Related motif candidate', noResults: 'No relationships match these filters.',
      loadError: 'The graph data could not be loaded.'
    },
    zh: {
      introTitle: '选择一个节点',
      intro: '本地资源通过可审核的关系断言连接到来源记录。请选择任一节点查看证据。',
      local: '本地 DCRIIS 资源', assertion: '关系断言', source: '来源记录',
      identifier: '标识符', period: '时代', dataset: '来源数据集', relationship: '关系',
      confidence: '置信度', status: '审核状态', method: '生成方法', matched: '匹配字段',
      scope: '范围说明', reviews: '审核记录', objectType: '对象类型', sourceId: '来源标识符',
      openResource: '打开资源', openAssertion: '打开断言 JSON', reviewQueue: '打开审核队列',
      officialRecord: '官方记录', manifest: 'IIIF Manifest', proposed: '待审核', approved: '已批准', rejected: '已拒绝',
      alignedWith: '精确对齐', relatedMotif: '相关纹样候选', noResults: '没有符合当前筛选条件的关系。',
      loadError: '无法加载图谱数据。'
    }
  };

  function t(key) { return labels[state.lang][key] || key; }
  function escapeHtml(value) { return String(value ?? '').replace(/[&<>'"]/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[char])); }
  function safeUrl(value) { const url = String(value || ''); return /^(https?:\/\/|\/)/.test(url) ? escapeHtml(url) : '#'; }
  function tail(value) { try { return decodeURIComponent(String(value || '').split('/').filter(Boolean).pop() || ''); } catch (_) { return String(value || ''); } }
  function predicateName(uri) { return String(uri || '').split(/[#/]/).pop(); }
  function clip(value, length) { const text = String(value || ''); return text.length > length ? text.slice(0, length - 1) + '…' : text; }
  function sourceValues(alignment) { return (alignment.evidence && alignment.evidence.sourceValues) || {}; }
  function localRecord(alignment) { return state.resourceByUri.get(alignment.subject) || state.resources.find(item => tail(item.id) === tail(alignment.subject)) || {}; }
  function resourceLabel(record) { return state.lang === 'zh' ? (record.preferredLabelZh || record.label) : (record.preferredLabel || record.label || record.preferredLabelZh); }
  function sourceLabel(alignment) { const values = sourceValues(alignment); return state.lang === 'zh' ? (values.preferredLabelZh || values.preferredLabel || values.id || tail(alignment.object)) : (values.preferredLabel || values.preferredLabelZh || values.id || tail(alignment.object)); }
  function datasetLabel(id) { if (id === 'national-palace-museum-iiif') return state.lang === 'zh' ? '国立故宫博物院' : 'National Palace Museum'; return state.lang === 'zh' ? '云纹命名索引' : 'Cloud-pattern naming index'; }
  function statusColor(status) { return status === 'approved' ? '#2f7d4a' : status === 'rejected' ? '#a33f42' : '#b56518'; }

  function svgElement(tag, attrs = {}, parent = world) {
    const element = document.createElementNS(NS, tag);
    for (const [name, value] of Object.entries(attrs)) element.setAttribute(name, String(value));
    parent.appendChild(element);
    return element;
  }

  function textElement(parent, x, y, value, attrs = {}) {
    const element = svgElement('text', {x, y, ...attrs}, parent);
    element.textContent = value;
    return element;
  }

  function filteredAlignments() {
    const query = search.value.trim().toLowerCase();
    const resourceOrder = new Map(state.resources.map((resource, index) => [resource.id, index]));
    return state.alignments.filter(alignment => {
      const predicate = predicateName(alignment.predicate);
      const resource = localRecord(alignment);
      const haystack = [alignment.localId, alignment.sourceId, predicate, sourceLabel(alignment), resourceLabel(resource), resource.preferredLabelZh, tail(alignment.subject), tail(alignment.object)].join(' ').toLowerCase();
      return (!query || haystack.includes(query)) && (!sourceFilter.value || alignment.sourceId === sourceFilter.value) && (!predicateFilter.value || predicate === predicateFilter.value) && (!statusFilter.value || alignment.reviewStatus === statusFilter.value);
    }).sort((a, b) => {
      const localDiff = (resourceOrder.get(a.subject) ?? 999) - (resourceOrder.get(b.subject) ?? 999);
      return localDiff || a.sourceId.localeCompare(b.sourceId) || sourceLabel(a).localeCompare(sourceLabel(b));
    });
  }

  function buildLayout(alignments) {
    const top = 92;
    const gap = 52;
    const relations = alignments.map((alignment, index) => ({alignment, y: top + index * gap}));
    const localGroups = new Map();
    const sourceGroups = new Map();
    for (const relation of relations) {
      if (!localGroups.has(relation.alignment.subject)) localGroups.set(relation.alignment.subject, []);
      if (!sourceGroups.has(relation.alignment.object)) sourceGroups.set(relation.alignment.object, []);
      localGroups.get(relation.alignment.subject).push(relation.y);
      sourceGroups.get(relation.alignment.object).push(relation.y);
    }
    const average = values => values.reduce((sum, value) => sum + value, 0) / values.length;
    const locals = Array.from(localGroups, ([key, values]) => ({key, y: average(values), alignment: relations.find(item => item.alignment.subject === key).alignment}));
    const sources = Array.from(sourceGroups, ([key, values]) => ({key, y: average(values), alignment: relations.find(item => item.alignment.object === key).alignment}));
    return {relations, locals, sources, height: Math.max(620, top + Math.max(0, relations.length - 1) * gap + 100)};
  }

  function addLane(x, title, height) {
    textElement(world, x, 28, title.toUpperCase(), {class: 'graph-lane'});
    svgElement('line', {x1: x, y1: 44, x2: x, y2: height - 20, class: 'graph-lane-rule'});
  }

  function bindNode(group, kind, key, data) {
    group.setAttribute('class', 'graph-node');
    group.setAttribute('role', 'button');
    group.setAttribute('tabindex', '0');
    group.dataset.kind = kind;
    group.dataset.key = key;
    if (state.selected && state.selected.kind === kind && state.selected.key === key) group.classList.add('selected');
    const select = event => {
      event.stopPropagation();
      state.selected = {kind, key, data};
      document.querySelectorAll('.graph-node.selected').forEach(node => node.classList.remove('selected'));
      group.classList.add('selected');
      showDetails(kind, data);
    };
    group.addEventListener('click', select);
    group.addEventListener('keydown', event => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); select(event); } });
  }

  function drawRectNode(kind, key, x, y, width, fill, title, subtitle, data) {
    const group = svgElement('g', {transform: `translate(${x} ${y - 28})`});
    svgElement('rect', {class: 'node-shape', width, height: 56, rx: 5, fill, stroke: '#ffffff', 'stroke-width': 1.5}, group);
    textElement(group, 14, 23, clip(title, 34), {fill: '#fff', 'font-size': 14, 'font-weight': 650});
    textElement(group, 14, 42, clip(subtitle, 38), {fill: '#edf4f2', 'font-size': 11});
    const tooltip = svgElement('title', {}, group);
    tooltip.textContent = title;
    bindNode(group, kind, key, data);
  }

  function drawAssertion(relation) {
    const alignment = relation.alignment;
    const predicate = predicateName(alignment.predicate);
    const group = svgElement('g', {transform: `translate(680 ${relation.y})`});
    svgElement('circle', {class: 'node-shape', r: 16, fill: predicate === 'relatedMotif' ? '#9a5575' : '#b56518', stroke: statusColor(alignment.reviewStatus), 'stroke-width': 4}, group);
    textElement(group, 25, -2, t(predicate), {fill: '#27302d', 'font-size': 12, 'font-weight': 650});
    textElement(group, 25, 14, `${Math.round((alignment.confidence || 0) * 100)}% · ${t(alignment.reviewStatus)}`, {fill: '#6b7571', 'font-size': 10});
    bindNode(group, 'assertion', alignment.localId, alignment);
  }

  function render(fit = true) {
    world.replaceChildren();
    const alignments = filteredAlignments();
    const layout = buildLayout(alignments);
    state.width = 1380;
    state.height = layout.height;
    document.querySelector('#visible-local').textContent = String(layout.locals.length);
    document.querySelector('#visible-assertions').textContent = String(layout.relations.length);
    document.querySelector('#visible-sources').textContent = String(layout.sources.length);
    message.hidden = alignments.length > 0;
    if (!alignments.length) {
      message.textContent = t('noResults');
      showIntro();
      return;
    }
    addLane(40, t('local'), layout.height);
    addLane(650, t('assertion'), layout.height);
    addLane(1010, t('source'), layout.height);

    const localY = new Map(layout.locals.map(item => [item.key, item.y]));
    const sourceY = new Map(layout.sources.map(item => [item.key, item.y]));
    for (const relation of layout.relations) {
      const predicate = predicateName(relation.alignment.predicate);
      svgElement('path', {d: `M 320 ${localY.get(relation.alignment.subject)} C 470 ${localY.get(relation.alignment.subject)}, 525 ${relation.y}, 662 ${relation.y}`, class: `graph-edge ${predicate === 'relatedMotif' ? 'related' : ''}`});
      svgElement('path', {d: `M 698 ${relation.y} C 820 ${relation.y}, 865 ${sourceY.get(relation.alignment.object)}, 1010 ${sourceY.get(relation.alignment.object)}`, class: `graph-edge ${predicate === 'relatedMotif' ? 'related' : ''}`});
    }
    for (const local of layout.locals) {
      const record = localRecord(local.alignment);
      drawRectNode('local', local.key, 40, local.y, 280, '#087f7a', resourceLabel(record) || tail(local.key), state.lang === 'zh' ? (record.temporalCoverageZh || record.identifier) : (record.temporalCoverage || record.identifier), record);
    }
    for (const relation of layout.relations) drawAssertion(relation);
    for (const source of layout.sources) {
      drawRectNode('source', source.key, 1010, source.y, 330, '#4e5aa8', sourceLabel(source.alignment), datasetLabel(source.alignment.sourceId), source.alignment);
    }
    if (fit) fitGraph(); else applyTransform();
    if (state.selected) showDetails(state.selected.kind, state.selected.data);
  }

  function row(label, value) { return `<div><dt>${escapeHtml(label)}</dt><dd>${escapeHtml(value || '—')}</dd></div>`; }
  function link(url, label) { return `<a href="${safeUrl(url)}">${escapeHtml(label)}</a>`; }
  function showIntro() { details.innerHTML = `<h2>${escapeHtml(t('introTitle'))}</h2><p>${escapeHtml(t('intro'))}</p>`; }
  function showDetails(kind, data) {
    if (kind === 'local') {
      details.innerHTML = `<h2>${escapeHtml(resourceLabel(data) || tail(data.id))}</h2><p>${escapeHtml(t('local'))}</p><dl>${row(t('identifier'), data.identifier || tail(data.id))}${row(t('period'), state.lang === 'zh' ? data.temporalCoverageZh : data.temporalCoverage)}</dl><div class="detail-links">${link(data.id, t('openResource'))}${data.api ? link(data.api, 'Resource JSON') : ''}</div>`;
      return;
    }
    if (kind === 'assertion') {
      const predicate = predicateName(data.predicate);
      const matched = (data.evidence && (data.evidence.matchedFields || data.evidence.matchedTerms)) || [];
      const scope = data.evidence && data.evidence.scopeNote;
      details.innerHTML = `<h2>${escapeHtml(t(predicate))}</h2><p>${escapeHtml(t('assertion'))}</p><dl>${row(t('relationship'), t(predicate))}${row(t('dataset'), datasetLabel(data.sourceId))}${row(t('confidence'), `${Math.round((data.confidence || 0) * 100)}%`)}${row(t('status'), t(data.reviewStatus))}${row(t('method'), data.method)}${row(t('matched'), matched.join(', '))}${row(t('reviews'), `${data.currentReviewCount || 0} current / ${data.staleReviewCount || 0} historical`)}${row(t('scope'), scope)}</dl><div class="detail-links">${link(data.id, t('openAssertion'))}${link('/dcriis/review', t('reviewQueue'))}</div>`;
      return;
    }
    const values = sourceValues(data);
    details.innerHTML = `<h2>${escapeHtml(sourceLabel(data))}</h2><p>${escapeHtml(t('source'))}</p><dl>${row(t('sourceId'), values.sourceIdentifier || values.id || tail(data.object))}${row(t('dataset'), datasetLabel(data.sourceId))}${row(t('period'), values.temporalCoverage)}${row(t('objectType'), values.objectType)}</dl><div class="detail-links">${link(data.object, t('openResource'))}${values.sourceRecord ? link(values.sourceRecord, t('officialRecord')) : ''}${values.iiifManifest ? link(values.iiifManifest, t('manifest')) : ''}</div>`;
  }

  function applyTransform() { world.setAttribute('transform', `translate(${state.tx} ${state.ty}) scale(${state.scale})`); }
  function fitGraph() {
    state.scale = Math.min(1, 1320 / state.width, 690 / state.height);
    state.tx = (1400 - state.width * state.scale) / 2;
    state.ty = Math.max(38, (760 - state.height * state.scale) / 2);
    applyTransform();
  }
  function zoomBy(factor) {
    const next = Math.max(.25, Math.min(2.5, state.scale * factor));
    const cx = 700, cy = 380, ratio = next / state.scale;
    state.tx = cx - (cx - state.tx) * ratio;
    state.ty = cy - (cy - state.ty) * ratio;
    state.scale = next;
    applyTransform();
  }

  function setLanguage(lang) {
    state.lang = lang;
    document.body.dataset.lang = lang;
    search.placeholder = lang === 'zh' ? '搜索 ID 或名称' : 'Search ID or label';
    langButtons.forEach(button => button.setAttribute('aria-pressed', String(button.dataset.langTarget === lang)));
    if (state.alignments.length) render(false); else showIntro();
  }

  async function load() {
    try {
      const [resourceResponse, alignmentResponse] = await Promise.all([fetch(resourceEndpoint), fetch(alignmentEndpoint)]);
      if (!resourceResponse.ok || !alignmentResponse.ok) throw new Error(`HTTP ${resourceResponse.status}/${alignmentResponse.status}`);
      const [resources, alignments] = await Promise.all([resourceResponse.json(), alignmentResponse.json()]);
      state.resources = resources.items || [];
      state.alignments = alignments.items || [];
      state.resourceByUri = new Map(state.resources.map(resource => [resource.id, resource]));
      message.hidden = true;
      render(true);
    } catch (error) {
      message.hidden = false;
      message.textContent = `${t('loadError')} ${error.message}`;
      details.innerHTML = `<h2>${escapeHtml(t('loadError'))}</h2><p>${escapeHtml(error.message)}</p>`;
    }
  }

  [sourceFilter, predicateFilter, statusFilter].forEach(control => control.addEventListener('change', () => render(true)));
  search.addEventListener('input', () => render(true));
  document.querySelector('#graph-clear').addEventListener('click', () => { search.value = ''; sourceFilter.value = ''; predicateFilter.value = ''; statusFilter.value = ''; state.selected = null; render(true); showIntro(); });
  document.querySelector('#graph-zoom-in').addEventListener('click', () => zoomBy(1.25));
  document.querySelector('#graph-zoom-out').addEventListener('click', () => zoomBy(.8));
  document.querySelector('#graph-fit').addEventListener('click', fitGraph);
  langButtons.forEach(button => button.addEventListener('click', () => setLanguage(button.dataset.langTarget)));

  let drag = null;
  svg.addEventListener('pointerdown', event => {
    if (event.target.closest('.graph-node')) return;
    const rect = svg.getBoundingClientRect();
    drag = {x: event.clientX, y: event.clientY, tx: state.tx, ty: state.ty, xFactor: 1400 / rect.width, yFactor: 760 / rect.height};
    svg.setPointerCapture(event.pointerId);
    svg.classList.add('is-panning');
  });
  svg.addEventListener('pointermove', event => { if (drag) { state.tx = drag.tx + (event.clientX - drag.x) * drag.xFactor; state.ty = drag.ty + (event.clientY - drag.y) * drag.yFactor; applyTransform(); } });
  const stopDrag = event => { if (drag) { drag = null; svg.classList.remove('is-panning'); if (svg.hasPointerCapture(event.pointerId)) svg.releasePointerCapture(event.pointerId); } };
  svg.addEventListener('pointerup', stopDrag);
  svg.addEventListener('pointercancel', stopDrag);
  svg.addEventListener('wheel', event => { event.preventDefault(); zoomBy(event.deltaY < 0 ? 1.12 : .89); }, {passive: false});
  svg.addEventListener('click', event => { if (event.target === svg || event.target === world) { state.selected = null; document.querySelectorAll('.graph-node.selected').forEach(node => node.classList.remove('selected')); showIntro(); } });

  showIntro();
  setLanguage('en');
  load();
})();
</script>"""
    return html_page("DCRIIS knowledge graph", body)
