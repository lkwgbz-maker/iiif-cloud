from __future__ import annotations

from collections.abc import Callable
from html import escape
from typing import Any
from urllib.parse import quote


def dcriis_home_html(records: list[dict[str, Any]], html_page: Callable[[str, str], bytes]) -> bytes:
    periods = sorted({record["period"] for record in records})
    cards = []
    for record in records:
        tags = " ".join(record["semanticTags"] + record["semanticTagsZh"])
        card_tags_en = " ".join(f"<span>{escape(tag)}</span>" for tag in record["semanticTags"])
        card_tags_zh = " ".join(f"<span>{escape(tag)}</span>" for tag in record["semanticTagsZh"])
        search_text = " ".join(
            [
                record["localId"],
                record["label"],
                record["preferredLabelZh"],
                record["period"],
                record["temporalCoverageZh"],
                tags,
            ]
        ).lower()
        cards.append(
            f"""<article class="card dcriis-card" data-period="{escape(record['period'])}" data-search="{escape(search_text)}">
  <img class="thumb" src="{record['iiifRegionImage']}" alt="">
  <div class="meta">
    <div class="name"><span class="lang-en">{escape(record['label'])}</span><span class="lang-zh">{escape(record['preferredLabelZh'])}</span></div>
    <div class="sub"><span class="lang-en">{escape(record['temporalCoverage'])} · {escape(record['resourceType'])}</span><span class="lang-zh">{escape(record['temporalCoverageZh'])} · 云纹资源</span></div>
    <div class="kv"><strong>Identifier:</strong> {escape(record['identifier'])}</div>
    <div class="kv"><strong>CRM candidate:</strong> {escape(record['crmClassCandidate'])}</div>
    <p class="summary lang-en">{escape(record['culturalContext'])}</p>
    <p class="summary lang-zh">{escape(record['culturalContextZh'])}</p>
    <div class="tags lang-en">{card_tags_en}</div>
    <div class="tags lang-zh">{card_tags_zh}</div>
    <div class="kv"><strong><span class="lang-en">Evidence</span><span class="lang-zh">证据</span>:</strong> IIIF · Annotation · JSON-LD · rights/provenance</div>
    <div class="toolbar compact">
      <a class="button" href="{record['iiifFullImage']}">Full</a>
      <a class="button" href="{record['iiifDetailImage']}">Detail</a>
      <a class="button" href="{record['iiifRegionImage']}">Region</a>
      <a class="button" href="{record['jsonld']}">JSON-LD</a>
      <a class="button" href="{record['annotation']}">Annotation</a>
    </div>
  </div>
</article>"""
        )
    options = "".join(f'<option value="{escape(period)}">{escape(period)}</option>' for period in periods)
    body = f"""<header>
  <h1><span class="lang-en">DCRIIS Core MVP</span><span class="lang-zh">DCRIIS 核心最小可实现版本</span></h1>
  <p class="lang-en">Ten curated cloud-pattern resources demonstrating DCRIIS metadata, IIIF image delivery, annotation, retrieval, and JSON-LD export.</p>
  <p class="lang-zh">10 条精选云纹资源，展示 DCRIIS 元数据、IIIF 图像服务、标注、检索和 JSON-LD 导出如何协同工作。</p>
  <div class="toolbar">
    <div class="lang-toggle" aria-label="Language">
      <button type="button" data-lang-target="en" aria-pressed="true">English</button>
      <button type="button" data-lang-target="zh" aria-pressed="false">中文</button>
    </div>
    <a class="button" href="/">IIIF collection</a>
    <a class="button" href="/dcriis/review"><span class="lang-en">Review alignments</span><span class="lang-zh">审核对齐</span></a>
    <a class="button" href="/dcriis/graph"><span class="lang-en">Knowledge graph</span><span class="lang-zh">知识图谱</span></a>
    <a class="button" href="/dcriis/api/resources">Resources API</a>
    <a class="button" href="/dcriis/api/conformance">Conformance</a>
  </div>
</header>
<main>
  <section class="evidence">
    <h2><span class="lang-en">DCRIIS Core Profile evidence</span><span class="lang-zh">DCRIIS 核心画像证据</span></h2>
    <p class="lang-en">This MVP demonstrates the minimum interoperability path from cultural metadata to IIIF delivery, Web Annotation style tagging, JSON-LD export, and a machine-readable conformance statement.</p>
    <p class="lang-zh">这个 MVP 展示从文化元数据到 IIIF 图像交付、Web Annotation 风格标注、JSON-LD 导出和机器可读符合性声明的最小互操作路径。</p>
    <ul>
      <li class="lang-en">Persistent DCRIIS identifiers for 10 curated cloud-pattern records</li>
      <li class="lang-zh">为 10 条精选云纹记录提供稳定 DCRIIS 标识符</li>
      <li class="lang-en">Core metadata with temporal coverage, subject, rights and provenance</li>
      <li class="lang-zh">包含时代范围、主题、权利和来源的核心元数据</li>
      <li class="lang-en">IIIF image services and region delivery for full/detail resources</li>
      <li class="lang-zh">为整图和局部图提供 IIIF 图像服务与区域裁切</li>
      <li class="lang-en">W3C Web Annotation style tags targeting IIIF image regions</li>
      <li class="lang-zh">面向 IIIF 图像区域的 W3C Web Annotation 风格标签</li>
      <li class="lang-en">JSON-LD resource descriptions with DCRIIS, DCTERMS, OA, IIIF and Schema context terms</li>
      <li class="lang-zh">使用 DCRIIS、DCTERMS、OA、IIIF 和 Schema 上下文术语的 JSON-LD 资源描述</li>
      <li class="lang-en">Conformance statement distinguishing required, recommended and out-of-scope capabilities</li>
      <li class="lang-zh">区分必需、推荐和范围外能力的符合性声明</li>
    </ul>
  </section>
  <section class="filters">
    <input id="q" type="search" placeholder="Search id, label, tag">
    <select id="period"><option value="">All periods</option>{options}</select>
  </section>
  <section class="grid dcriis-grid">{''.join(cards)}</section>
</main>
<script>
const q = document.querySelector('#q');
const period = document.querySelector('#period');
const cards = Array.from(document.querySelectorAll('.dcriis-card'));
const langButtons = Array.from(document.querySelectorAll('[data-lang-target]'));
function applyFilters() {{
  const query = q.value.trim().toLowerCase();
  const selected = period.value;
  for (const card of cards) {{
    const matchesText = !query || card.dataset.search.includes(query);
    const matchesPeriod = !selected || card.dataset.period === selected;
    card.style.display = matchesText && matchesPeriod ? '' : 'none';
  }}
}}
function setLanguage(lang) {{
  document.body.dataset.lang = lang;
  q.placeholder = lang === 'zh' ? '搜索 ID、名称、标签' : 'Search id, label, tag';
  langButtons.forEach(button => button.setAttribute('aria-pressed', String(button.dataset.langTarget === lang)));
}}
q.addEventListener('input', applyFilters);
period.addEventListener('change', applyFilters);
langButtons.forEach(button => button.addEventListener('click', () => setLanguage(button.dataset.langTarget)));
setLanguage('en');
</script>"""
    return html_page("DCRIIS Core MVP", body)



def dcriis_review_html(
    alignments: list[dict[str, Any]],
    html_page: Callable[[str, str], bytes],
) -> bytes:
    def safe(value: Any, fallback: str = "Not supplied") -> str:
        if value is None or value == "":
            value = fallback
        return escape(str(value))

    def predicate_local(uri: str) -> str:
        return uri.rsplit("#", 1)[-1].rsplit("/", 1)[-1]

    def period_range(value: Any) -> str:
        if isinstance(value, list) and len(value) == 2:
            return f"[{value[0]}, {value[1]})"
        return "unknown"

    rows = []
    for alignment in alignments:
        evidence = alignment["evidence"]
        source_values = evidence["sourceValues"]
        local_id = alignment["localId"]
        source_id = alignment["sourceId"]
        predicate = predicate_local(alignment["predicate"])
        review_url = f"/dcriis/api/alignments/{quote(local_id, safe='')}/reviews"
        matched_fields = ", ".join(
            safe(value) for value in evidence.get("matchedFields", [])
        )
        latest_review = alignment.get("latestReview")
        current_count = alignment.get("currentReviewCount", 0)
        stale_count = alignment.get("staleReviewCount", 0)
        if latest_review:
            latest = (
                f'<span class="lang-en">Latest current review: {safe(latest_review.get("reviewer"))} '
                f'({safe(latest_review.get("created"))})</span>'
                f'<span class="lang-zh">最近当前审核：{safe(latest_review.get("reviewer"))}'
                f'（{safe(latest_review.get("created"))}）</span>'
            )
        else:
            latest = (
                '<span class="lang-en">No review for the current evidence</span>'
                '<span class="lang-zh">当前证据尚无审核</span>'
            )

        form = f"""<div class="review-latest">{latest} ·
    <span class="lang-en">Current {current_count}, historical {stale_count}</span>
    <span class="lang-zh">当前 {current_count}，历史 {stale_count}</span> ·
    <a href="{safe(review_url)}"><span class="lang-en">History JSON</span><span class="lang-zh">审核历史 JSON</span></a>
  </div>
  <form class="review-form">
    <label><span class="lang-en">Reviewer name</span><span class="lang-zh">审核人姓名</span><input name="reviewer" maxlength="120" required autocomplete="name"></label>
    <label><span class="lang-en">Review note (optional)</span><span class="lang-zh">审核说明（可选）</span><textarea name="note" maxlength="2000" rows="2"></textarea></label>
    <div class="review-actions">
      <button type="button" class="review-action approve" data-action="approved"><span class="lang-en">Approve</span><span class="lang-zh">批准</span></button>
      <button type="button" class="review-action reject" data-action="rejected"><span class="lang-en">Reject</span><span class="lang-zh">拒绝</span></button>
      <span class="review-result" role="status" aria-live="polite"></span>
    </div>
  </form>"""

        attributes = (
            f'class="review-row" data-alignment-id="{safe(local_id)}" '
            f'data-source="{safe(source_id)}" data-predicate="{safe(predicate)}" '
            f'data-status="{safe(alignment["reviewStatus"])}"'
        )
        status = (
            '<div class="status-box"><span class="lang-en">Status</span>'
            '<span class="lang-zh">状态</span>: '
            f'<strong data-status-label>{safe(alignment["reviewStatus"])}</strong></div>'
        )

        if source_id == "national-palace-museum-iiif":
            local_values = evidence.get("localValues", {})
            temporal = evidence.get("temporalEvidence", {})
            detail_path = str(local_values.get("detailImagePath") or "")
            region = str(local_values.get("region") or "full")
            local_thumbnail = (
                f"/iiif/3/{quote(detail_path, safe=':')}/"
                f"{quote(region, safe=':,')}/400,/0/default.jpg"
            )
            snapshot_version = str(
                source_values.get("snapshotVersion")
                or evidence.get("sourceSnapshot")
                or ""
            )
            thumbnail_path = str(source_values.get("thumbnailPath") or "")
            source_thumbnail = (
                f"/dcriis/source-assets/npm/{quote(snapshot_version, safe='')}/"
                f"{quote(thumbnail_path, safe='/')}"
            )
            matched_terms = ", ".join(
                safe(value) for value in evidence.get("matchedTerms", [])
            )
            rows.append(
                f"""<article {attributes}>
  <div class="review-summary">
    <div>
      <div class="review-title"><span class="lang-en">Related motif candidate</span><span class="lang-zh">相关纹样候选</span></div>
      <div class="review-links"><a href="{safe(alignment['subject'])}">DCRIIS resource</a> / <a href="{safe(alignment['object'])}">Source record</a></div>
    </div>
    {status}
  </div>
  <div class="review-grid">
    <section class="review-column">
      <div class="review-kicker"><span class="lang-en">Local DCRIIS resource</span><span class="lang-zh">本地 DCRIIS 资源</span></div>
      <img class="review-image" src="{safe(local_thumbnail)}" alt="">
      <h2><span class="lang-en">{safe(local_values.get('preferredLabel'))}</span><span class="lang-zh">{safe(local_values.get('preferredLabelZh'))}</span></h2>
      <dl class="review-facts">
        <div><dt>ID</dt><dd>{safe(local_values.get('id'))}</dd></div>
        <div><dt><span class="lang-en">Period</span><span class="lang-zh">时代</span></dt><dd><span class="lang-en">{safe(local_values.get('temporalCoverage'))}</span><span class="lang-zh">{safe(local_values.get('temporalCoverageZh'))}</span></dd></div>
      </dl>
      <a href="{safe(alignment['subject'])}"><span class="lang-en">Open local resource</span><span class="lang-zh">打开本地资源</span></a>
    </section>
    <section class="review-column relation-column">
      <div class="review-kicker"><span class="lang-en">Relationship evidence</span><span class="lang-zh">关系证据</span></div>
      <h2><span class="lang-en">Related motif candidate</span><span class="lang-zh">相关纹样候选</span></h2>
      <dl class="review-facts">
        <div><dt><span class="lang-en">Matched terms</span><span class="lang-zh">匹配术语</span></dt><dd>{matched_terms}</dd></div>
        <div><dt><span class="lang-en">Local range</span><span class="lang-zh">本地年代范围</span></dt><dd>{safe(period_range(temporal.get('localRange')))}</dd></div>
        <div><dt><span class="lang-en">NPM range</span><span class="lang-zh">故宫年代范围</span></dt><dd>{safe(period_range(temporal.get('sourceRange')))}</dd></div>
        <div><dt><span class="lang-en">Overlap</span><span class="lang-zh">年代重叠</span></dt><dd>{safe(temporal.get('overlap'))}</dd></div>
        <div><dt><span class="lang-en">Confidence</span><span class="lang-zh">置信度</span></dt><dd>{alignment['confidence']:.2f}</dd></div>
        <div><dt><span class="lang-en">Rule version</span><span class="lang-zh">规则版本</span></dt><dd>{safe(evidence.get('ruleVersion'))}</dd></div>
      </dl>
      <p class="scope-note">{safe(evidence.get('scopeNote'))}</p>
    </section>
    <section class="review-column">
      <div class="review-kicker"><span class="lang-en">National Palace Museum source</span><span class="lang-zh">国立故宫博物院来源</span></div>
      <img class="review-image" src="{safe(source_thumbnail)}" alt="">
      <p class="attribution">{safe(source_values.get('attribution'))}</p>
      <h2><span class="lang-en">{safe(source_values.get('preferredLabel'))}</span><span class="lang-zh">{safe(source_values.get('preferredLabelZh'))}</span></h2>
      <dl class="review-facts">
        <div><dt><span class="lang-en">Object number</span><span class="lang-zh">文物编号</span></dt><dd>{safe(source_values.get('sourceIdentifier'))}</dd></div>
        <div><dt><span class="lang-en">Period</span><span class="lang-zh">时代</span></dt><dd>{safe(source_values.get('temporalCoverage'))}</dd></div>
        <div><dt><span class="lang-en">Category</span><span class="lang-zh">类别</span></dt><dd>{safe(source_values.get('objectType'))}</dd></div>
      </dl>
      <div class="review-links"><a href="{safe(source_values.get('sourceRecord'))}"><span class="lang-en">Official record</span><span class="lang-zh">官方记录</span></a> / <a href="{safe(source_values.get('iiifManifest'))}">IIIF Manifest</a></div>
    </section>
  </div>
  {form}
</article>"""
            )
        else:
            rows.append(
                f"""<article {attributes}>
  <div class="review-summary">
    <div><div class="review-title">{safe(source_values.get('id'))}</div>
    <div class="review-links"><a href="{safe(alignment['subject'])}">DCRIIS resource</a> / <a href="{safe(alignment['object'])}">Source record</a></div></div>
    {status}
  </div>
  <dl class="review-evidence">
    <div><dt><span class="lang-en">Source row</span><span class="lang-zh">源数据行</span></dt><dd>{safe(evidence.get('sourceRow'))}</dd></div>
    <div><dt><span class="lang-en">Matched fields</span><span class="lang-zh">匹配字段</span></dt><dd>{matched_fields}</dd></div>
    <div><dt><span class="lang-en">Method</span><span class="lang-zh">方法</span></dt><dd>{safe(alignment['method'])}</dd></div>
    <div><dt><span class="lang-en">Confidence</span><span class="lang-zh">置信度</span></dt><dd>{alignment['confidence']:.2f}</dd></div>
  </dl>
  {form}
</article>"""
            )

    body = f"""<style>
.review-controls {{ display: flex; flex-wrap: wrap; align-items: end; gap: 10px; margin-bottom: 18px; }}
.review-controls label {{ display: grid; gap: 5px; color: var(--muted); font-size: 12px; }}
.review-controls input, .review-controls select {{ min-height: 36px; border: 1px solid var(--line); border-radius: 6px; padding: 7px 9px; color: var(--ink); background: white; font: inherit; }}
.review-list {{ display: grid; gap: 14px; }}
.review-row {{ border: 1px solid var(--line); border-radius: 8px; background: white; padding: 16px; overflow-wrap: anywhere; }}
.review-summary {{ display: flex; justify-content: space-between; gap: 16px; }}
.review-title {{ font-size: 17px; font-weight: 650; word-break: break-word; }}
.review-links, .review-latest {{ margin-top: 5px; color: var(--muted); font-size: 12px; overflow-wrap: anywhere; }}
.review-links a, .review-latest a, .review-column a {{ color: var(--accent); }}
.status-box {{ flex: 0 0 auto; padding: 5px 8px; border: 1px solid var(--line); border-radius: 6px; font-size: 13px; }}
.review-grid {{ display: grid; grid-template-columns: minmax(0, 1fr) minmax(240px, .9fr) minmax(0, 1fr); gap: 20px; margin: 18px 0 12px; }}
.review-column {{ min-width: 0; }}
.review-column h2 {{ margin: 8px 0 10px; font-size: 16px; line-height: 1.35; }}
.review-kicker {{ color: var(--muted); font-size: 12px; font-weight: 650; }}
.review-image {{ width: 100%; aspect-ratio: 4 / 3; object-fit: contain; margin-top: 8px; border: 1px solid var(--line); background: #f2f1ec; }}
.attribution, .scope-note {{ margin-top: 7px; color: var(--muted); font-size: 11px; line-height: 1.45; }}
.review-facts, .review-evidence {{ display: grid; gap: 8px; margin: 12px 0; }}
.review-evidence {{ grid-template-columns: repeat(4, minmax(0, 1fr)); }}
.review-facts div, .review-evidence div {{ min-width: 0; }}
.review-facts dt, .review-evidence dt {{ color: var(--muted); font-size: 11px; }}
.review-facts dd, .review-evidence dd {{ margin: 3px 0 0; font-size: 13px; overflow-wrap: anywhere; }}
.review-form {{ display: grid; grid-template-columns: minmax(180px, .7fr) minmax(260px, 1.3fr); gap: 10px; margin-top: 14px; padding-top: 14px; border-top: 1px solid var(--line); }}
.review-form label {{ display: grid; gap: 5px; color: var(--muted); font-size: 12px; }}
.review-form input, .review-form textarea {{ width: 100%; min-width: 0; border: 1px solid var(--line); border-radius: 6px; padding: 8px 10px; color: var(--ink); font: inherit; resize: vertical; }}
.review-actions {{ grid-column: 1 / -1; display: flex; flex-wrap: wrap; align-items: center; gap: 8px; min-height: 38px; }}
.review-action {{ min-height: 36px; border: 1px solid var(--line); border-radius: 6px; padding: 7px 12px; background: white; font: inherit; cursor: pointer; }}
.review-action.approve {{ border-color: #7ba49a; color: #145553; }}
.review-action.reject {{ border-color: #bd8d77; color: #783b23; }}
.review-action:disabled {{ cursor: wait; opacity: .55; }}
.review-result {{ color: var(--muted); font-size: 13px; }}
@media (max-width: 980px) {{ .review-grid {{ grid-template-columns: 1fr; }} }}
@media (max-width: 760px) {{ .review-summary {{ display: grid; }} .status-box {{ justify-self: start; }} .review-evidence, .review-form {{ grid-template-columns: 1fr; }} .review-actions {{ grid-column: 1; }} }}
</style>
<header>
  <h1><span class="lang-en">Alignment review queue</span><span class="lang-zh">对齐审核队列</span></h1>
  <p class="lang-en">Compare auditable evidence from both sources and record an append-only decision.</p>
  <p class="lang-zh">并排核对两个来源的可追溯证据，并以追加方式记录审核决定。</p>
  <div class="toolbar">
    <div class="lang-toggle" aria-label="Language"><button type="button" data-lang-target="en" aria-pressed="true">English</button><button type="button" data-lang-target="zh" aria-pressed="false">中文</button></div>
    <a class="button" href="/dcriis"><span class="lang-en">Resources</span><span class="lang-zh">资源浏览</span></a>
    <a class="button" href="/dcriis/graph"><span class="lang-en">Knowledge graph</span><span class="lang-zh">知识图谱</span></a>
    <a class="button" href="/dcriis/api/alignments">Alignments API</a>
    <a class="button" href="/dcriis/api/reviews">Reviews API</a>
  </div>
</header>
<main>
  <section class="review-controls">
    <label for="review-token"><span class="lang-en">Review token</span><span class="lang-zh">审核令牌</span><input id="review-token" type="password" autocomplete="off" required></label>
    <label for="review-source"><span class="lang-en">Source</span><span class="lang-zh">来源</span><select id="review-source"><option value="">All sources / 全部来源</option><option value="cloud-pattern-naming-index">Naming index / 命名索引</option><option value="national-palace-museum-iiif">National Palace Museum / 国立故宫博物院</option></select></label>
    <label for="review-predicate"><span class="lang-en">Relationship</span><span class="lang-zh">关系</span><select id="review-predicate"><option value="">All relationships / 全部关系</option><option value="alignedWith">Exact alignment / 精确对齐</option><option value="relatedMotif">Related motif / 相关纹样</option></select></label>
    <label for="review-status"><span class="lang-en">Status</span><span class="lang-zh">状态</span><select id="review-status"><option value="">All statuses / 全部状态</option><option value="proposed">Proposed / 待审核</option><option value="approved">Approved / 已批准</option><option value="rejected">Rejected / 已拒绝</option></select></label>
  </section>
  <section class="review-list">{''.join(rows)}</section>
</main>
<script>
const rows = Array.from(document.querySelectorAll('.review-row'));
const sourceFilter = document.querySelector('#review-source');
const predicateFilter = document.querySelector('#review-predicate');
const statusFilter = document.querySelector('#review-status');
const reviewTokenInput = document.querySelector('#review-token');
const langButtons = Array.from(document.querySelectorAll('[data-lang-target]'));
function setLanguage(lang) {{ document.body.dataset.lang = lang; langButtons.forEach(button => button.setAttribute('aria-pressed', String(button.dataset.langTarget === lang))); }}
function applyFilters() {{
  for (const row of rows) {{
    const sourceMatches = !sourceFilter.value || row.dataset.source === sourceFilter.value;
    const predicateMatches = !predicateFilter.value || row.dataset.predicate === predicateFilter.value;
    const statusMatches = !statusFilter.value || row.dataset.status === statusFilter.value;
    row.hidden = !(sourceMatches && predicateMatches && statusMatches);
  }}
}}
[sourceFilter, predicateFilter, statusFilter].forEach(control => control.addEventListener('change', applyFilters));
langButtons.forEach(button => button.addEventListener('click', () => setLanguage(button.dataset.langTarget)));
for (const row of rows) {{
  const form = row.querySelector('.review-form');
  const result = row.querySelector('.review-result');
  const actions = Array.from(row.querySelectorAll('[data-action]'));
  for (const button of actions) button.addEventListener('click', async () => {{
    const reviewToken = reviewTokenInput.value.trim();
    const reviewer = form.elements.reviewer.value.trim();
    const note = form.elements.note.value.trim();
    if (!reviewToken) {{ result.textContent = document.body.dataset.lang === 'zh' ? '请输入审核令牌。' : 'Review token is required.'; reviewTokenInput.focus(); return; }}
    if (!reviewer) {{ result.textContent = document.body.dataset.lang === 'zh' ? '请输入审核人姓名。' : 'Reviewer name is required.'; form.elements.reviewer.focus(); return; }}
    actions.forEach(action => action.disabled = true);
    result.textContent = document.body.dataset.lang === 'zh' ? '正在保存...' : 'Saving...';
    try {{
      const response = await fetch('/dcriis/api/alignments/' + encodeURIComponent(row.dataset.alignmentId) + '/reviews', {{method: 'POST', headers: {{'Content-Type': 'application/json', 'Authorization': 'Bearer ' + reviewToken}}, body: JSON.stringify({{status: button.dataset.action, reviewer, note}})}});
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.error || ('HTTP ' + response.status));
      row.dataset.status = payload.status;
      row.querySelector('[data-status-label]').textContent = payload.status;
      result.textContent = document.body.dataset.lang === 'zh' ? '审核决定已保存。' : 'Review decision saved.';
      applyFilters();
    }} catch (error) {{ result.textContent = (document.body.dataset.lang === 'zh' ? '保存失败' : 'Save failed') + ': ' + error.message; }}
    finally {{ actions.forEach(action => action.disabled = false); }}
  }});
}}
setLanguage('en');
</script>"""
    return html_page("DCRIIS alignment review", body)
def dcriis_resource_html(record: dict[str, Any], html_page: Callable[[str, str], bytes]) -> bytes:
    tags = ", ".join(record["semanticTags"])
    tags_zh = ", ".join(record["semanticTagsZh"])
    body = f"""<header>
  <h1>{escape(record['label'])} / {escape(record['preferredLabelZh'])}</h1>
  <p>Canonical resource URI: <code>{escape(record['id'])}</code></p>
  <div class="toolbar">
    <a class="button" href="{record['api']}">Resource JSON</a>
    <a class="button" href="{record['jsonld']}">JSON-LD</a>
    <a class="button" href="{record['annotation']}">Annotation</a>
    <a class="button" href="{record['iiifFullImage']}">Full image</a>
    <a class="button" href="{record['iiifRegionImage']}">IIIF region</a>
  </div>
</header>
<main>
  <section class="evidence">
    <h2>Core metadata</h2>
    <p><strong>Local identifier:</strong> {escape(record['identifier'])}</p>
    <p><strong>Temporal coverage:</strong> {escape(record['temporalCoverage'])} / {escape(record['temporalCoverageZh'])}</p>
    <p><strong>Context:</strong> {escape(record['culturalContext'])}</p>
    <p><strong>Tags:</strong> {escape(tags)} / {escape(tags_zh)}</p>
    <p><strong>Rights:</strong> {escape(record['rights'])}</p>
    <p><strong>Provenance:</strong> {escape(record['provenance'])}</p>
  </section>
</main>"""
    return html_page(f"DCRIIS / {record['label']}", body)
