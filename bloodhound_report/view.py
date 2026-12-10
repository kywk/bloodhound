"""Render the investigation and its deterministic and optional AI results."""

import json
from html import escape
from pathlib import Path
from string import Template

from .evidence import EvidenceRef
from .explanation import Claim, Explanation
from .investigation import DIRECTIONS, FORM_FIELDS, KINDS
from .report import Report, ReportPath, STATUSES, operation_label


_PAGE = Template(Path(__file__).with_name("page.html").read_text(encoding="utf-8"))
_STOP = {
    "conditional_branch": "條件分支",
    "consumer_output": "消費端對外輸出",
    "coverage_gap": "涵蓋率缺口",
    "cycle": "回到已走訪狀態",
    "depth_limit": "已達跳數上限",
    "operation_selection": "操作定位",
    "path_limit": "已達路徑上限",
    "provider_version": "提供端版本對應待查",
    "request_argument": "請求送值",
    "request_omitted": "請求未送值",
    "request_sink": "後續請求參數",
    "retired_operation": "操作下架",
    "strict_parser": "嚴格解析",
    "type_check": "型別相容性",
    "unproven_behavior": "行為影響待查",
    "unrelated_projection": "無關欄位投影",
}
_HOP = {
    "call": "呼叫",
    "derive": "衍生",
    "deserialize": "解析",
    "forward": "轉傳",
    "read": "讀取",
    "validate": "驗證",
}
_MODEL = {
    "disabled": "AI 判讀已停用",
    "optional": "可選用 AI 判讀",
    "ready": "已取得 AI 判讀",
    "no_evidence": "此路徑缺少獲准提供給模型的證據。",
    "unavailable": "模型目前無法使用。",
    "invalid": "模型回覆缺少有效的證據引用。",
    "pending": "等待背景送件。",
    "submitted": "已送件，等待同步狀態。",
    "queued": "背景任務排隊中。",
    "running": "背景任務執行中。",
    "waiting_input": "背景任務等待補件。",
    "cancelling": "背景任務取消中。",
    "cancelled": "背景任務已取消。",
    "failed": "背景任務執行失敗。",
    "rejected": "Gateway 拒絕送件。",
    "retrying": "Gateway 連線或憑證暫時不可用，將自動重試。",
    "restricted": "目前無權查看此判讀。",
    "result_pending": "任務已完成，等待宿主結果。",
}
_ORDER = {"affected": 0, "unknown": 1, "excluded": 2}


def _text(value) -> str:
    return escape(str(value), quote=True)


def page(
    fields: dict[str, str],
    *,
    demo: bool = False,
    model_enabled: bool = False,
    report: Report | None = None,
    error: str = "",
    explanations: dict[str, Explanation] | None = None,
    saved_id: str | None = None,
    model_status: str | None = None,
) -> str:
    values = {key: _text(fields.get(key, "")) for key in FORM_FIELDS}
    values.update(
        demo_label='<span class="demo-label">公開合成資料</span>' if demo else "",
        kinds=_options(KINDS, fields.get("kind", "remove")),
        directions=_options(DIRECTIONS, fields.get("direction", "response")),
        detail_open="open" if fields.get("detail", "").strip() else "",
        snapshots_checked="checked" if fields.get("scope") != "deployment" else "",
        deployment_checked="checked" if fields.get("scope") == "deployment" else "",
        report=_report(fields, report, error, model_enabled, explanations or {}, saved_id, model_status),
    )
    return _PAGE.substitute(values)


def _options(options: dict, selected: str) -> str:
    return "".join(
        f'<option value="{key}"{" selected" if key == selected else ""}>{label}</option>'
        for key, label in options.items()
    )


def _report(fields, report, error, model_enabled, explanations, saved_id, model_status):
    focus = "" if error or explanations else " tabindex=\"-1\" data-focus"
    title = f'<h2 id="report-title"{focus if report else ""}>影響報告</h2>'
    error_notice = (
        f'<p class="notice error" role="alert" tabindex="-1" data-focus>{_text(error)}</p>'
        if error else ""
    )
    if report is None:
        return f"""
          <header class="report-header">{title}</header>
          {error_notice}
          <div class="empty">
            <span class="empty-mark" aria-hidden="true"></span>
            <h3>等待查詢</h3>
            <p>提交變更後，即可查看消費端、逐跳證據及涵蓋率缺口。</p>
          </div>"""

    status = report.resolution["status"]
    context = _context(fields, omit_operation=status == "ambiguous", saved_id=saved_id)
    resolution = _resolution(report.resolution)
    change = report.analysis["change"]
    operation = report.resolution.get("operation")
    label = operation_label(operation) if operation else change["operation"]
    version = operation.get("version") if operation else change.get("version")
    version_label = f" · {_text(version)}" if version else ""
    kind = KINDS[change["kind"]]
    if "field" in change:
        kind += f" · {DIRECTIONS[change['direction']]} {_field(change['field'])}"
    if model_status is None:
        model_status = "optional" if model_enabled else "disabled"
        if not saved_id and len(explanations) == 1:
            state = next(iter(explanations.values())).status
            if state not in ("invalid", "no_evidence"):
                model_status = state
    groups = sorted(report.groups.items(), key=lambda item: min(_ORDER[p.row["status"]] for p in item[1]))
    path_groups = "".join(
        _group(report, group, paths, model_enabled and status == "resolved", explanations, bool(saved_id))
        for group, paths in groups
    )
    if not path_groups and status == "resolved":
        path_groups = '<p class="notice">這組快照未回傳消費路徑。</p>'
    truncated = (
        '<p class="notice">追蹤達到分析上限，部分候選路徑尚待確認。</p>'
        if report.truncated else ""
    )
    permalink = (
        f'<p><a href="/reports/{_text(saved_id)}">開啟保存的報告與最新判讀狀態</a></p>' if saved_id else ""
    )
    return f"""
      <header class="report-header">
        <div>{title}<p class="operation"><code>{_text(label)}</code>{version_label}</p></div>
        <p class="model-status">{_text(_MODEL[model_status])}</p>
      </header>
      <p class="query-summary"><code>{_text(change['providerSnapshot'])}</code> · {_text(kind)}</p>
      {permalink}
      {error_notice}
      {context}
      {resolution}
      {_counts(report)}
      {_snapshots(report)}
      {_coverage(report)}
      {truncated}
      {path_groups}"""


def _context(fields: dict[str, str], *, omit_operation: bool, saved_id: str | None) -> str:
    inputs = "".join(
        f'<input type="hidden" name="{key}" value="{_text(fields[key])}">'
        for key in FORM_FIELDS if key in fields and (key != "operation" or not omit_operation)
    )
    if saved_id:
        inputs += f'<input type="hidden" name="report_id" value="{_text(saved_id)}">'
    return f'<form id="report-context" method="post" action="/report">{inputs}</form>'


def _resolution(resolution: dict) -> str:
    status = resolution["status"]
    if status == "resolved":
        return ""
    if status == "ambiguous":
        choices = "".join(
            f"""<li><button type="submit" class="secondary choice-button" form="report-context"
                 name="operation" value="{_text(op['id'])}">
                 <code>{_text(operation_label(op))}</code>
                 <span>{_text(op['protocol'])} · {_text(op.get('version') or '無 API 版本')} ·
                 {_text(op['id'])}</span></button></li>"""
            for op in resolution["candidates"]
        )
        return f'<div class="notice"><h3>請選擇操作</h3><ul class="candidates">{choices}</ul></div>'
    message = (
        "提供端快照尚無可用索引，請確認涵蓋率缺口。"
        if status == "unindexed" else "找不到對應操作，請確認快照、協定、操作名稱與 API 版本。"
    )
    return f'<p class="notice">{message}</p>'


def _counts(report: Report) -> str:
    items = "".join(
        f'<div class="count {status}"><dt>{label}</dt><dd>{report.counts[status]}</dd></div>'
        for status, label in STATUSES.items()
    )
    return f'<dl class="counts" aria-label="路徑判定統計">{items}</dl>'


def _snapshots(report: Report) -> str:
    items = "".join(
        f"""<li><code>{_text(item['id'])}</code>
             <span>{'已索引' if item['indexed'] else '未索引'}</span>
             {_version(item)}</li>"""
        for item in report.snapshots.values()
    )
    return f"""<details class="scope">
        <summary>快照範圍 <span>{len(report.snapshots)}</span></summary>
        <ul class="snapshots">{items}</ul>
      </details>"""


def _version(item: dict) -> str:
    if not item["indexed"]:
        return ""
    return f"""<small>儲存庫 <code>{_text(item.get('repo', ''))}</code></small>
               <small>提交 <code>{_text(item['commit'])}</code></small>
               <small>內容摘要 <code>{_text(item['content_digest'])}</code></small>"""


def _coverage(report: Report) -> str:
    if not report.coverage:
        return ""
    items = []
    for gap in report.coverage:
        ref = report.gap_source(gap)
        location = f'<code class="source">{_text(ref.location)}</code>' if ref else ""
        items.append(
            f"<li><code>{_text(gap['snapshot'])}</code> · {_text(gap['reason'])}{location}</li>"
        )
    return f"""<section class="coverage">
        <h3>涵蓋率缺口 <span>{len(items)}</span></h3><ul>{''.join(items)}</ul>
      </section>"""


def _group(report, group, paths, model_enabled, explanations, background):
    snapshot, operation = group
    label = report.labels.get(group, operation or "快照層級")
    version = report.snapshots[snapshot].get("commit", "")
    commit = f'<span class="commit" title="{_text(version)}">{_text(version[:12])}</span>' if version else ""
    rendered = "".join(
        _path(path, report, model_enabled, explanations.get(path.id), background) for path in paths
    )
    return f"""<section class="consumer">
        <header class="consumer-header">
          <div><p class="snapshot-tag"><code>{_text(snapshot)}</code> {commit}</p>
            <h3><code>{_text(label)}</code></h3></div>
          <span class="path-count">{len(paths)} 條路徑</span>
        </header>
        {rendered}
      </section>"""


def _path(path: ReportPath, report: Report, model_enabled: bool, ai: Explanation | None, background: bool) -> str:
    row = path.row
    status = row["status"]
    stop = _STOP.get(row["stop"], row["stop"])
    anchors = {}
    steps = "".join(
        _hop(hop, refs, anchors, path.id, report)
        for hop, refs in zip(row["hops"], path.hop_sources)
    )
    hop_list = f'<ol class="hops">{steps}</ol>' if steps else ""
    gap = (
        _source_list((path.gap_source,), anchors, path.id)
        if path.gap_source and path.gap_source.id not in anchors else ""
    )
    extra = ""
    if row.get("exception"):
        extra += f'<p>解析例外 <code>{_text(row["exception"])}</code></p>'
    if row.get("replay"):
        replay = _text(json.dumps(row["replay"], ensure_ascii=True, indent=2))
        extra += f'<details class="replay"><summary>重播輸入</summary><pre>{replay}</pre></details>'
    if row.get("provider_candidates"):
        candidates = "、".join(
            f"{item['snapshot']} · {item['operation']}" for item in row["provider_candidates"]
        )
        extra += f"<p>候選提供端 <code>{_text(candidates)}</code></p>"
    action = _ai_section(path.id, ai, anchors, model_enabled and bool(path.evidence), background)
    return f"""<article class="path" id="{path.id}">
        <header class="path-header">
          <span class="judgment {status}">{STATUSES[status]}</span>
          <span class="stop">停止於 <span>{_text(stop)}</span></span>
        </header>
        <p class="reason">{_text(row['explanation'])}</p>
        {hop_list}{gap}{extra}{action}
      </article>"""


def _hop(hop, refs, anchors, path_id, report):
    kind = _HOP.get(hop["kind"], hop["kind"])
    source = _endpoint(hop["from"], report)
    destination = _endpoint(hop["to"], report)
    site = (
        f"<p class='call-site'>呼叫點 <code>{_text(hop['call_site'])}</code></p>"
        if hop.get("call_site") else ""
    )
    consumed = (
        f"<p>讀取範圍 <code>{_text(_field(hop['consumed_path']))}</code></p>"
        if hop.get("consumed_path") else ""
    )
    sink = f"<p>後續請求 {_endpoint(hop['sink'], report)}</p>" if hop.get("sink") else ""
    return f"""<li class="hop">
        <span class="hop-kind">{_text(kind)}</span>
        <div class="endpoints">{source}<span aria-label="傳至">→</span>{destination}</div>
        {site}{consumed}{sink}
        {_source_list(refs, anchors, path_id)}
      </li>"""


def _endpoint(endpoint: dict, report: Report) -> str:
    snapshot, operation = endpoint.get("snapshot"), endpoint["operation"]
    title = report.labels.get((snapshot, operation), operation)
    pieces = [item for item in (snapshot, title) if item]
    if "path" in endpoint:
        direction = {"input": "請求", "output": "回應"}[endpoint["direction"]]
        pieces.append(f"{direction} {_field(endpoint['path'])}")
    return f"<code>{_text(' · '.join(pieces))}</code>"


def _field(segments: list[str | None]) -> str:
    if isinstance(segments, str):
        return segments
    parts = ""
    for segment in segments:
        if segment is None:
            parts += "[]"
        elif not segment or "." in segment:
            parts += f"[{json.dumps(segment, ensure_ascii=False)}]"
        else:
            parts += ("." if parts else "") + segment
    return parts


def _source_list(refs: tuple[EvidenceRef, ...], anchors: dict, path_id: str) -> str:
    if not refs:
        return ""
    items = []
    for ref in dict.fromkeys(refs):
        location = _text(ref.location)
        if ref.id in anchors:
            target, _ = anchors[ref.id]
            value = f'<a href="#{target}"><code>{location}</code></a>'
        else:
            target = f"{path_id}-source-{len(anchors) + 1}"
            label = f"證據 {len(anchors) + 1}"
            anchors[ref.id] = (target, label)
            value = f'<span id="{target}" class="source-point"><code>{location}</code></span>'
        items.append(f"<li>{value}</li>")
    return f'<ul class="sources" aria-label="證據來源">{"".join(items)}</ul>'


def _ai_section(path_id: str, ai: Explanation | None, anchors: dict, show_action: bool, background: bool) -> str:
    if ai is None and not show_action:
        return ""
    content = ""
    if ai and ai.explanation:
        explanation = _claim(ai.explanation, anchors)
        checks = "".join(f"<li>{_claim(item, anchors)}</li>" for item in ai.verification)
        content = f"""
          <div class="ai-content">{explanation}
            <h5>驗證建議</h5><ul>{checks}</ul>
          </div>"""
    elif ai:
        content = f'<p class="ai-state" role="status">{_text(_MODEL[ai.status])}</p>'
    focus = ' tabindex="-1" data-focus' if ai and not background else ""
    button = ""
    if show_action and (not ai or (not background and not ai.explanation)):
        button = f"""<button class="secondary" type="submit" form="report-context"
                     formaction="/explain" name="path_id" value="{path_id}">產生 AI 判讀</button>"""
    return f"""<section class="ai">
        <div class="ai-header"><h4{focus}>AI 判讀</h4>{button}</div>
        {content}
      </section>"""


def _claim(claim: Claim, anchors: dict) -> str:
    citations = " ".join(
        f'<a class="citation" href="#{anchors[ref][0]}">{anchors[ref][1]}</a>'
        for ref in claim.evidence_ids
    )
    return f"<p>{_text(claim.text)} {citations}</p>"
