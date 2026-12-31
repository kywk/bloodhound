/* Static synthetic API shim for Bloodhound Live Demo ($OUT/demo/).
 * Intercepts /api/* fetch calls using fixtures/go-demo/ synthetic data
 * so the real web/ app runs statically without a Go server.
 */
(() => {
  const SCRIPT_BASE = new URL('./', document.currentScript ? document.currentScript.src : location.href);
  const STORAGE_KEY = 'bloodhound.demo.reports.v1';
  const DEFAULT_AT = '2026-12-28T00:00:00Z';

  const realFetch = window.fetch.bind(window);
  let catalogPromise = null;
  let internalsPromise = null;

  function loadJson(relPath) {
    return realFetch(new URL(relPath, SCRIPT_BASE).href, { cache: 'no-store' }).then(res => {
      if (!res.ok) throw new Error('Failed to load fixture: ' + relPath);
      return res.json();
    });
  }

  function getRawCatalog() {
    if (!catalogPromise) catalogPromise = loadJson('fixtures/catalog.json');
    return catalogPromise;
  }

  function getRawInternals() {
    if (!internalsPromise) internalsPromise = loadJson('fixtures/internals.json');
    return internalsPromise;
  }

  function jsonResponse(status, body, headers = {}) {
    return new Response(body === null ? null : JSON.stringify(body), {
      status,
      headers: {
        'Content-Type': 'application/json; charset=utf-8',
        ...headers
      }
    });
  }

  // The Go server's sentences with their codes. tests/i18n.mjs compares this copy.
  const MESSAGES = {
    ai_mode_unavailable: '所選 AI 管道未啟用',
    call_cycle: '遇到回呼迴圈，停止重複展開',
    case_incomplete: '請選擇一個有版本的操作並提供 1 至 64 項異動',
    case_invalid: '變更案格式錯誤',
    change_forwarded: '這一跳會將變更傳給下游，仍須檢查後續用途',
    change_kind_invalid: '不支援的變更種類，整支操作下架應單獨送出',
    change_too_long: '欄位路徑上限為 1024 位元組，新舊規則與範例各為 8192 位元組',
    consumer_version_missing: '缺少對應的消費端版本',
    direction_required: '請選擇欄位方向',
    field_not_in_contract: '此版本契約未收錄指定方向與欄位，仍列出可追查的候選',
    field_required: '請指定欄位路徑',
    field_unused: '已核對解析器相容、沒有讀取且未向下游傳遞',
    gap_consumer_unreadable: '部分消費端版本沒有可讀的操作，無法展開',
    gap_consumer_version_unset: '存在未指定消費端版本的對照',
    gap_provider_out_of_scope: '部分呼叫的提供端不在目前範圍內',
    gap_version_without_evidence: '選定版本 {service}@{version} 缺少可用證據',
    hop_limit: '達到 16 跳上限',
    internals_query_incomplete: '請指定服務、操作、版本，以及 http 或 ui 協定',
    internals_unavailable: '無法取得這個版本的內部方法。',
    new_value_required: '請填寫變更後的型別或新增列舉值',
    no_consumer: '沒有可查證的消費端，請核對索引涵蓋範圍',
    operation_unavailable: '所選版本中沒有可用的上游操作',
    proof_missing: '缺少足以核對本次變更的解析、使用或傳遞證據',
    query_limit: '到達查詢上限，其餘路徑待確認',
    report_not_found: '找不到可讀的報告',
    request_depends: '後續請求的參數依賴此欄位',
    retired_still_called: '消費端仍呼叫將下架的操作',
    risk_boundary: '請比較邊界值與未涵蓋的條件',
    risk_calculation: '請依新舊規則重算並核對單位與重複運算',
    risk_conversion: '請核對轉型及驗證失敗的處理',
    risk_parse_all: '新增欄位可能導致整份回應解析失敗',
    risk_parse_value: '收到「{after}」時解析失敗',
    risk_replacement: '請核對替代操作及錯誤處理',
    rules_needed: '需要可比對的變更前後規則，保留已知路徑',
    scope_invalid: '請選擇有效環境與含時區的查詢時間',
    shared_use: '多欄位共同用於「{group}」，請比對新舊規則的組合效果',
    source_missing: '缺少完整來源或上游映射仍待確認',
    type_incompatible: '提供端新型別與消費端宣告不相容',
    unknown_field_rejected: '解析器拒絕未知欄位，即使沒有讀取也會拒絕回應',
    use_branch: '條件判斷',
    use_derive: '衍生計算',
    use_display: '畫面顯示',
    use_forward: '僅轉傳',
    use_ignore: '未使用',
    use_origin: '上游變更',
    use_read: '讀取',
    use_request: '後續送值',
    use_retired: '呼叫已下架操作',
    use_strict: '嚴格解析',
    use_tolerant: '寬鬆解析',
    use_unknown: '用途待查',
    use_validate: '驗證',
    value_accepted: '解析器接受新值或型別，且已確認沒有其他相依用途',
    value_calculated: '此欄位參與計算，輸入改變時衍生結果可能改變',
    value_checked: '此欄位參與判斷或驗證，可能改變流程分支',
    value_displayed: '前端直接顯示這個值，須核對顯示內容與格式',
    value_not_accepted: '新值或型別不在解析器接受範圍內',
    versions_incomplete: '候選版本必須指定服務與至少一個非空白版本',
    versions_invalid: '候選版本格式錯誤'
  };

  function say(code, params) {
    const text = MESSAGES[code].replace(/\{(\w+)\}/g, (_, name) => params[name]);
    return { text, code, ...(params ? { params } : {}) };
  }
  // The fields of one sentence: name, nameCode and nameParams.
  function sentence(name, { text, code, params }) {
    return { [name]: text, ...(code ? { [name + 'Code']: code } : {}), ...(params ? { [name + 'Params']: params } : {}) };
  }
  function listed(gaps) {
    return {
      gaps: gaps.map(gap => gap.text),
      ...(gaps.length ? { gapCodes: gaps.map(({ code, params }) => ({ code, params })) } : {})
    };
  }
  const sorted = gaps => [...new Map(gaps.map(gap => [gap.text, gap])).values()]
    .sort((a, b) => (a.text < b.text ? -1 : a.text > b.text ? 1 : 0));

  function fail(status, message) {
    return jsonResponse(status, { error: message.text, code: message.code, params: message.params });
  }

  function loadStoredReports() {
    try {
      return JSON.parse(sessionStorage.getItem(STORAGE_KEY) || '{}');
    } catch {
      return {};
    }
  }

  function saveStoredReport(report) {
    try {
      const store = loadStoredReports();
      store[report.id] = report;
      sessionStorage.setItem(STORAGE_KEY, JSON.stringify(store));
    } catch {
      // Ignore storage quota errors; in-memory map still holds the report.
    }
  }

  const memoryReports = new Map();

  function parseScope(params) {
    const environment = params.get('environment') || 'demo';
    const at = params.get('at') || DEFAULT_AT;
    let versions = {};
    const rawVersions = params.get('versions');
    if (rawVersions) {
      try {
        const parsed = JSON.parse(rawVersions);
        if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
          return { error: say('versions_invalid') };
        }
        versions = parsed;
      } catch {
        return { error: say('versions_invalid') };
      }
    }
    return { scope: { environment, at, versions } };
  }

  function validateVersions(versions) {
    const requested = new Map();
    for (const [service, vs] of Object.entries(versions || {})) {
      if (!service.trim() || !Array.isArray(vs) || !vs.length || vs.some(v => typeof v !== 'string' || !v.trim())) {
        return { error: say('versions_incomplete') };
      }
      for (const v of vs) {
        requested.set(JSON.stringify([service, v]), { service, version: v, found: false });
      }
    }
    return { requested };
  }

  function buildScopedCatalog(raw, scope, query = '') {
    if (scope.environment !== 'demo') {
      return { error: say('scope_invalid') };
    }
    const atTime = Date.parse(scope.at);
    if (Number.isNaN(atTime)) {
      return { error: say('scope_invalid') };
    }
    const { requested, error: verErr } = validateVersions(scope.versions);
    if (verErr) return { error: verErr };

    const selected = new Map();
    const ids = new Set();
    const operations = [];

    for (const op of raw.operations || []) {
      const key = JSON.stringify([op.id, op.version]);
      const pinned = Object.hasOwn(scope.versions || {}, op.service);
      let keep = false;
      if (!op.environment || op.environment === scope.environment) {
        if (pinned) {
          const reqKey = JSON.stringify([op.service, op.version]);
          if (requested.has(reqKey)) {
            requested.get(reqKey).found = true;
            keep = true;
          }
        } else {
          const startOk = !op.start || atTime >= Date.parse(op.start);
          const endOk = !op.end || atTime < Date.parse(op.end);
          keep = !op.candidate && startOk && endOk;
        }
      }
      if (!keep) {
        if (!selected.has(key)) selected.set(key, false);
        continue;
      }
      selected.set(key, true);
      ids.add(op.id);
      operations.push({ ...op, fields: op.fields || [] });
    }

    const edges = [];
    const gaps = (raw.gaps || []).map(text => ({ text }));
    let unpinned = false;
    let unreadable = false;

    for (const e of raw.edges || []) {
      const key = JSON.stringify([e.to, e.version]);
      const isSelected = selected.get(key) === true;
      const known = selected.has(key);
      if (isSelected) edges.push(e);
      if (!e.version) unpinned = true;
      if (e.version && !known && !ids.has(e.to)) unreadable = true;
    }

    if (unpinned) gaps.push(say('gap_consumer_version_unset'));
    if (unreadable) gaps.push(say('gap_consumer_unreadable'));
    for (const item of requested.values()) {
      if (!item.found) gaps.push(say('gap_version_without_evidence', { service: item.service, version: item.version }));
    }

    const uniqueGaps = sorted(gaps);
    let filteredOps = operations;
    if (query) {
      const term = query.toLowerCase();
      filteredOps = operations.filter(o => {
        if (o.searchHit) return true;
        const terms = [o.id, o.service, o.name, o.module || '', o.version];
        for (const f of o.fields || []) terms.push(f.path, f.type);
        return terms.join(' ').toLowerCase().includes(term);
      });
    }

    return { catalog: { operations: filteredOps, allOperations: operations, edges, gaps: uniqueGaps } };
  }

  function buildCallGraph(cat) {
    const nodes = cat.operations.map(o => ({
      id: o.id,
      service: o.service,
      protocol: o.protocol,
      ...(o.module ? { module: o.module } : {}),
      name: o.name,
      version: o.version
    }));
    nodes.sort((a, b) =>
      a.service.localeCompare(b.service) ||
      a.name.localeCompare(b.name) ||
      a.version.localeCompare(b.version) ||
      a.id.localeCompare(b.id)
    );

    const index = new Map();
    const versions = new Map();
    nodes.forEach((n, i) => {
      index.set(JSON.stringify([n.id, n.version]), i);
      if (!versions.has(n.id)) versions.set(n.id, []);
      versions.get(n.id).push(i);
    });

    const grouped = new Map();
    const gaps = [...cat.gaps];

    for (const e of cat.edges) {
      if (e.relation === 'supply') continue;
      const caller = index.get(JSON.stringify([e.to, e.version]));
      if (caller === undefined) continue;
      let callees = versions.get(e.from) || [];
      if (e.upstream) {
        const upIdx = index.get(JSON.stringify([e.from, e.upstream]));
        callees = upIdx !== undefined ? [upIdx] : [];
      }
      if (!callees.length) gaps.push(say('gap_provider_out_of_scope'));
      for (const callee of callees) {
        const pairKey = `${caller}:${callee}`;
        let link = grouped.get(pairKey);
        if (!link) {
          link = { caller, callee, basis: 'inferred', siteCount: 0, sites: [] };
          grouped.set(pairKey, link);
        }
        if (!e.file) continue;
        link.sites.push({ file: e.file, ...(e.line ? { line: e.line } : {}), ...(e.symbol ? { symbol: e.symbol } : {}) });
        if ((!e.relation || e.relation === 'call') && (e.line > 0 || e.symbol)) {
          link.basis = 'call';
        }
      }
    }

    const links = [...grouped.values()].map(link => {
      link.sites.sort((a, b) =>
        (a.file || '').localeCompare(b.file || '') ||
        ((a.line || 0) - (b.line || 0)) ||
        (a.symbol || '').localeCompare(b.symbol || '')
      );
      const seen = new Set();
      const deduped = [];
      for (const s of link.sites) {
        const k = JSON.stringify(s);
        if (!seen.has(k)) {
          seen.add(k);
          deduped.push(s);
        }
      }
      return {
        caller: link.caller,
        callee: link.callee,
        basis: link.basis,
        siteCount: deduped.length,
        sites: deduped.slice(0, 20)
      };
    });

    links.sort((a, b) => a.caller - b.caller || a.callee - b.callee);
    return { nodes, links, gaps: sorted(gaps) };
  }

  /* Faithful JS port of internal/impact/analyze.go + decision.go */
  const USES = ['forward', 'derive', 'display', 'branch', 'request', 'strict', 'tolerant', 'ignore', 'validate', 'read', 'unknown'];

  function validateRequest(req) {
    if (!req || !req.operation || !req.version || !Array.isArray(req.changes) || !req.changes.length || req.changes.length > 64) {
      return say('case_incomplete');
    }
    for (const c of req.changes) {
      if ((c.field || '').length > 1024 || (c.before || '').length > 8192 || (c.after || '').length > 8192 || (c.example || '').length > 8192) {
        return say('change_too_long');
      }
      if (c.kind === 'retire' && req.changes.length === 1) continue;
      if (!['input', 'output', 'changing', 'tables'].includes(c.direction)) {
        return say('direction_required');
      }
      if (!c.field || !c.field.trim() || c.field === '*') {
        return say('field_required');
      }
      if (['add', 'remove', 'semantic_change'].includes(c.kind)) continue;
      if (['type_change', 'add_enum_value'].includes(c.kind)) {
        if (!c.after || !c.after.trim()) return say('new_value_required');
      } else {
        return say('change_kind_invalid');
      }
    }
    return null;
  }

  function evaluateDecision(ch, e, direction) {
    const pending = { status: 'unknown', reason: say('proof_missing'), risk: null };
    if (ch.kind === 'retire') {
      return { status: 'affected', reason: say('retired_still_called'), risk: say('risk_replacement') };
    }
    if (e.use === 'strict') {
      if (ch.kind === 'add' && direction === 'output' && e.field === '*' && e.complete) {
        return { status: 'affected', reason: say('unknown_field_rejected'), risk: say('risk_parse_all') };
      }
      if ((ch.kind === 'add_enum_value' || ch.kind === 'type_change') && e.field !== '*' && e.accepts?.length) {
        if (!e.accepts.includes(ch.after)) {
          return { status: 'affected', reason: say('value_not_accepted'), risk: say('risk_parse_value', { after: ch.after }) };
        }
        if (e.complete) {
          return { status: 'excluded', reason: say('value_accepted'), risk: null };
        }
      }
      return pending;
    }
    if (e.use === 'ignore' || e.use === 'tolerant') {
      if (e.complete && direction === 'output') {
        return { status: 'excluded', reason: say('field_unused'), risk: null };
      }
      return pending;
    }
    if (ch.kind === 'semantic_change' && (!ch.before || !ch.after || ch.before === ch.after)) {
      return { status: 'unknown', reason: say('rules_needed'), risk: null };
    }
    if (e.field === '*' && e.use !== 'forward') return pending;
    if (ch.kind === 'type_change' && e.accepts?.length && !e.accepts.includes(ch.after)) {
      return { status: 'affected', reason: say('type_incompatible'), risk: say('risk_conversion') };
    }
    switch (e.use) {
      case 'forward':
        if (!e.target && e.field !== '*') return pending;
        return { status: 'affected', reason: say('change_forwarded'), risk: null };
      case 'derive':
        return { status: 'affected', reason: say('value_calculated'), risk: say('risk_calculation') };
      case 'display':
        return { status: 'affected', reason: say('value_displayed'), risk: null };
      case 'branch':
      case 'validate':
        return { status: 'affected', reason: say('value_checked'), risk: say('risk_boundary') };
      case 'request':
        return { status: 'affected', reason: say('request_depends'), risk: null };
      default:
        return pending;
    }
  }

  function analyzeImpact(cat, req) {
    const err = validateRequest(req);
    if (err) return { error: err };

    const opsById = new Map();
    let root = null;
    for (const o of cat.operations) {
      if (!opsById.has(o.id)) opsById.set(o.id, []);
      opsById.get(o.id).push(o);
      if (o.id === req.operation && o.version === req.version && o.protocol !== 'ui') {
        root = o;
      }
    }
    if (!root) return { error: say('operation_unavailable') };

    const edgesFrom = new Map();
    for (const e of cat.edges) {
      if (!edgesFrom.has(e.from)) edgesFrom.set(e.from, []);
      edgesFrom.get(e.from).push(e);
    }

    const result = {
      paths: [],
      evidence: [],
      gaps: [...cat.gaps],
      stats: { services: 0, apis: 0, features: 0, unknown: 0, affected: 0, excluded: 0 }
    };
    const refs = new Map();
    const groups = [];
    const groupIndex = new Map();
    let stopped = false;
    let remaining = 100000;

    function addPath(p) {
      if (result.paths.length >= 1000) {
        if (!stopped) result.gaps.push(say('query_limit'));
        stopped = true;
        return;
      }
      result.paths.push(p);
    }

    function makeHop(op, field, use, evidenceId) {
      return {
        service: op.service,
        operation: op.name,
        version: op.version,
        field,
        use: say(use).text,
        useCode: use,
        ...(evidenceId ? { evidenceId } : {}),
        _id: op.id,
        _protocol: op.protocol
      };
    }

    function getReference(o, e) {
      if (!e.file || ((e.line || 0) <= 0 && !e.symbol)) return '';
      const key = JSON.stringify([o.service, o.version, e.file, e.line || 0, e.symbol || '', e.excerpt || '']);
      if (refs.has(key)) return refs.get(key);
      const id = 'e' + (refs.size + 1);
      refs.set(key, id);
      result.evidence.push({
        id,
        service: o.service,
        version: o.version,
        file: e.file,
        ...(e.line ? { line: e.line } : {}),
        ...(e.symbol ? { symbol: e.symbol } : {}),
        ...(e.excerpt ? { excerpt: e.excerpt } : {})
      });
      return id;
    }

    function matchesEdge(s, e) {
      if (e.direction !== '*' && e.direction !== s.direction) return false;
      return e.field === '*' || e.field === s.field ||
        ((e.use === 'forward' || e.use === 'derive') && s.field.startsWith(e.field + '.'));
    }

    function applicableEdges(edges, ch) {
      if (ch.kind === 'retire') {
        const seen = new Set();
        return edges.filter(e => {
          const k = JSON.stringify([e.file || '', e.symbol || '', e.line || 0]);
          if (seen.has(k)) return false;
          seen.add(k);
          return true;
        });
      }
      if (edges.some(e => e.field !== '*' || e.use === 'forward')) {
        return edges.filter(e => !(e.field === '*' && (e.use === 'tolerant' || (e.use === 'strict' && ch.kind !== 'add'))));
      }
      return edges;
    }

    function targetField(s, e) {
      if (!e.target || e.target === '*') return s.field;
      if (e.field === '*') return e.target;
      return e.target + s.field.slice(e.field.length);
    }

    function nextDirection(e) {
      if (!e.target && e.field !== '*') return '';
      if (e.use === 'request') return 'input';
      if (e.use === 'forward' || e.use === 'derive') return 'output';
      return '';
    }

    function follow(s, o, e) {
      const ch = req.changes[s.change];
      const id = getReference(o, e);
      let field = targetField(s, e);
      let use = 'use_' + (USES.includes(e.use) ? e.use : 'unknown');
      if (ch.kind === 'retire') {
        field = '';
        use = 'use_retired';
      }
      const consumer = makeHop(o, field, use, id);
      const hops = [...s.hops, consumer];

      let verdict;
      if (!id || s.uncertain) {
        verdict = { status: 'unknown', reason: say('source_missing'), risk: null };
      } else {
        verdict = evaluateDecision(ch, e, s.direction);
        if (e.risk && verdict.status === 'affected' && ch.kind === 'semantic_change') {
          verdict.risk = { text: e.risk };
        }
      }

      addPath({
        status: verdict.status,
        ...sentence('reason', verdict.reason),
        ...(verdict.risk ? sentence('risk', verdict.risk) : {}),
        changes: [s.change],
        hops
      });

      if (e.group && verdict.status !== 'excluded' && id) {
        const gk = JSON.stringify([o.id, o.version, e.group]);
        let g = groupIndex.get(gk);
        if (!g) {
          g = { group: e.group, uses: new Map() };
          groupIndex.set(gk, g);
          groups.push(g);
        }
        g.uses.set(s.change, hops);
      }

      const next = nextDirection(e);
      if (!next || ch.kind === 'retire' || o.protocol === 'ui' || verdict.status === 'excluded') return;
      walkBranch({
        op: o.id,
        version: o.version,
        direction: next,
        field: consumer.field,
        change: s.change,
        hops,
        ancestors: s.ancestors,
        uncertain: verdict.status === 'unknown'
      });
    }

    function walkBranch(s) {
      if (stopped) return;
      const keyStr = JSON.stringify([s.op, s.version, s.direction, s.field]);
      let reason = '';
      if (s.ancestors.includes(keyStr)) reason = 'call_cycle';
      if (s.ancestors.length >= 16) reason = 'hop_limit';
      if (reason) {
        addPath({ status: 'unknown', ...sentence('reason', say(reason)), hops: s.hops, changes: [s.change] });
        return;
      }
      const nextAncestors = [...s.ancestors, keyStr];

      const ordered = [];
      const positions = new Map();
      const retired = req.changes[s.change].kind === 'retire';
      for (const e of edgesFrom.get(s.op) || []) {
        if (remaining === 0) {
          if (!stopped) result.gaps.push(say('query_limit'));
          stopped = true;
          return;
        }
        remaining--;
        if (e.upstream && e.upstream !== s.version) continue;
        const cKey = JSON.stringify([e.to, e.version]);
        if (!positions.has(cKey)) {
          positions.set(cKey, ordered.length);
          ordered.push({ id: e.to, version: e.version, matches: [] });
        }
        if (retired || matchesEdge(s, e)) {
          ordered[positions.get(cKey)].matches.push(e);
        }
      }
      if (!ordered.length && s.hops.length === 1) {
        addPath({ status: 'unknown', ...sentence('reason', say('no_consumer')), hops: s.hops, changes: [s.change] });
      }

      const branchWithAnc = { ...s, ancestors: nextAncestors };
      for (const c of ordered) {
        if (stopped) return;
        const edges = applicableEdges(c.matches, req.changes[s.change]);
        let found = false;
        for (const op of opsById.get(c.id) || []) {
          if (op.version !== c.version) continue;
          found = true;
          if (!edges.length) follow(branchWithAnc, op, { use: 'unknown' });
          for (const e of edges) {
            if (stopped) return;
            follow(branchWithAnc, op, e);
          }
        }
        if (!found) {
          addPath({ status: 'unknown', ...sentence('reason', say('consumer_version_missing')), hops: s.hops, changes: [s.change] });
        }
      }
    }

    req.changes.forEach((ch, i) => {
      const initHops = [makeHop(root, ch.field, 'use_origin', '')];
      let uncertain = false;
      if (ch.kind !== 'add' && ch.kind !== 'retire' &&
          !(root.fields || []).some(f => f.direction === ch.direction && f.path === ch.field)) {
        uncertain = true;
        addPath({
          status: 'unknown',
          ...sentence('reason', say('field_not_in_contract')),
          hops: initHops,
          changes: [i]
        });
      }
      walkBranch({
        op: root.id,
        version: root.version,
        direction: ch.direction,
        field: ch.field,
        change: i,
        hops: initHops,
        ancestors: [],
        uncertain
      });
    });

    for (const g of groups) {
      if (g.uses.size < 2 || stopped) continue;
      const p = {
        status: 'unknown',
        ...sentence('reason', say('shared_use', { group: g.group })),
        changes: [],
        hops: []
      };
      req.changes.forEach((_, i) => {
        if (g.uses.has(i)) {
          p.changes.push(i);
          p.hops.push(...g.uses.get(i));
        }
      });
      addPath(p);
    }

    const services = new Set();
    const apis = new Set();
    const features = new Set();
    for (const p of result.paths) {
      if (p.status === 'unknown') result.stats.unknown++;
      else if (p.status === 'excluded') result.stats.excluded++;
      else if (p.status === 'affected') {
        result.stats.affected++;
        const last = p.hops[p.hops.length - 1];
        if (last._protocol === 'ui') features.add(last._id);
        else {
          services.add(last.service);
          apis.add(last._id);
        }
      }
      p.hops = p.hops.map(({ _id, _protocol, ...clean }) => clean);
    }
    result.stats.services = services.size;
    result.stats.apis = apis.size;
    result.stats.features = features.size;
    return { result: { ...result, ...listed(result.gaps) } };
  }

  function randomHex32() {
    const bytes = new Uint8Array(16);
    crypto.getRandomValues(bytes);
    return Array.from(bytes, b => b.toString(16).padStart(2, '0')).join('');
  }

  function visibleVersions(cat) {
    const pins = {};
    for (const o of cat.operations) {
      if (!pins[o.service]) pins[o.service] = [];
      if (!pins[o.service].includes(o.version)) pins[o.service].push(o.version);
    }
    for (const key of Object.keys(pins)) pins[key].sort();
    return pins;
  }

  async function handleApi(path, init = {}) {
    const method = (init.method || 'GET').toUpperCase();
    const [pathname, search = ''] = path.split('?');
    const params = new URLSearchParams(search);

    if (pathname === 'catalog' && method === 'GET') {
      const { scope, error } = parseScope(params);
      if (error) return fail(400, error);
      const raw = await getRawCatalog();
      const { catalog, error: catErr } = buildScopedCatalog(raw, scope, params.get('query') || '');
      if (catErr) return fail(400, catErr);
      return jsonResponse(200, {
        project: 'demo',
        user: 'demo',
        admin: true,
        demo: true,
        environment: scope.environment,
        at: scope.at,
        environments: ['demo'],
        modes: [],
        defaultMode: 'off',
        operations: catalog.operations,
        ...listed(catalog.gaps)
      });
    }

    if (pathname === 'graph' && method === 'GET') {
      const { scope, error } = parseScope(params);
      if (error) return fail(400, error);
      const raw = await getRawCatalog();
      const { catalog, error: catErr } = buildScopedCatalog(raw, scope);
      if (catErr) return fail(400, catErr);
      const { nodes, links, gaps } = buildCallGraph(catalog);
      return jsonResponse(200, {
        project: 'demo',
        user: 'demo',
        demo: true,
        environment: scope.environment,
        at: scope.at,
        environments: ['demo'],
        nodes,
        links,
        ...listed(gaps)
      });
    }

    if (pathname === 'graph/internals' && method === 'GET') {
      const service = params.get('service') || '';
      const operation = params.get('operation') || '';
      const version = params.get('version') || '';
      const protocol = params.get('protocol') || '';
      if (!service || !operation || !version || (protocol !== 'http' && protocol !== 'ui')) {
        return fail(400, say('internals_query_incomplete'));
      }
      const internals = await getRawInternals();
      const found = internals[`${operation}@${version}`];
      if (!found) {
        return jsonResponse(200, {
          state: 'unavailable',
          entry: 0,
          truncated: false,
          nodes: [],
          links: [],
          ...listed([say('internals_unavailable')])
        });
      }
      return jsonResponse(200, found);
    }

    if (pathname === 'reports' && method === 'POST') {
      let req;
      try {
        req = JSON.parse(init.body || '{}');
      } catch {
        return fail(400, say('case_invalid'));
      }
      const scope = {
        environment: req.environment || 'demo',
        at: req.at || DEFAULT_AT,
        versions: req.versions || {}
      };
      const raw = await getRawCatalog();
      const { catalog, error: catErr } = buildScopedCatalog(raw, scope);
      if (catErr) return fail(400, catErr);

      const mode = req.mode || 'off';
      if (mode !== 'off') return fail(400, say('ai_mode_unavailable'));

      const { result, error: impactErr } = analyzeImpact(catalog, req);
      if (impactErr) return fail(400, impactErr);

      const pins = { ...visibleVersions(catalog) };
      for (const [svc, vs] of Object.entries(scope.versions || {})) {
        pins[svc] = [...vs];
      }
      const report = {
        id: randomHex32(),
        created: new Date().toISOString(),
        request: {
          environment: scope.environment,
          at: scope.at,
          versions: pins,
          operation: req.operation,
          version: req.version,
          changes: req.changes,
          mode
        },
        ...result,
        ai: { status: 'off' }
      };
      memoryReports.set(report.id, report);
      saveStoredReport(report);
      return jsonResponse(200, report, { ETag: `"${report.id}"` });
    }

    if (pathname.startsWith('reports/') && method === 'GET') {
      const id = decodeURIComponent(pathname.slice('reports/'.length));
      const report = memoryReports.get(id) || loadStoredReports()[id];
      if (!report) return fail(404, say('report_not_found'));
      const etag = `"${report.id}"`;
      const ifNoneMatch = init.headers?.['If-None-Match'] || init.headers?.get?.('If-None-Match');
      if (ifNoneMatch === etag) {
        return new Response(null, { status: 304, headers: { ETag: etag } });
      }
      return jsonResponse(200, report, { ETag: etag });
    }

    if (pathname === 'settings' && method === 'GET') {
      return jsonResponse(200, { defaultMode: 'off', providers: [] });
    }

    return fail(404, { text: '找不到示範端點' });
  }

  window.fetch = async (input, init) => {
    const rawUrl = typeof input === 'string' ? input : input?.url || '';
    const resolved = new URL(rawUrl, location.href);
    const apiIdx = resolved.pathname.indexOf('/api/');
    if (apiIdx !== -1) {
      const apiPath = resolved.pathname.slice(apiIdx + '/api/'.length) + resolved.search;
      return handleApi(apiPath, init);
    }
    return realFetch(input, init);
  };
})();
