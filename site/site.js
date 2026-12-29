import {
  EXPLORE_GRAPH_BY_LOCALE,
  SCENARIOS_BY_LOCALE,
  VERDICTS_BY_LOCALE
} from './demo-data.js';

const LOCALE_KEY = 'bloodhound.site.locale';
const $ = id => document.getElementById(id);

const I18N = {
  en: {
    'meta.title': 'Bloodhound · API Change Impact Analysis & Architecture Explorer',
    'meta.desc': 'Bloodhound traces HTTP API and SAP RFC field changes hop-by-hop across real service versions, separating Affected, Needs Review, and Excluded downstream paths with source-code evidence.',
    'a11y.skip': 'Skip to main content',
    'nav.toggle': 'Toggle navigation menu',
    'nav.brandAria': 'Bloodhound Home',
    'nav.primary': 'Primary navigation',
    'nav.coreValue': 'Core Value',
    'nav.preview': 'UI Preview',
    'nav.verdicts': 'Verdicts & Rules',
    'nav.quickstart': 'Quick Start',
    'nav.langGroup': 'Language switcher',
    'nav.demo': 'Live Demo',
    'hero.badge': 'Go Single Binary',
    'hero.kicker': 'API Field Change Impact Analysis · Source-Backed Evidence',
    'hero.title': 'Know which services and screens break before you ship an API field change',
    'hero.lead': 'When you rename a field, add a property, or change a tax rule in an HTTP API or SAP RFC, Bloodhound traces every downstream service and UI screen hop-by-hop across real deployed versions—clearly separating <strong>Affected</strong>, <strong>Needs Review</strong>, and <strong>Excluded</strong> paths with source-code proof.',
    'hero.ctaDemo': 'Open Live Demo',
    'hero.ctaPreview': 'Try UI Preview',
    'hero.ctaQuickstart': 'Quick Start',
    'hero.fact1Title': 'Cross-Protocol Tracing',
    'hero.fact1Desc': 'HTTP API · SAP RFC · Frontend Screens',
    'hero.fact2Title': 'Version Accuracy',
    'hero.fact2Desc': 'Scoped by deploy time or pinned commits',
    'hero.fact3Title': 'Re-Verified Reports',
    'hero.fact3Desc': 'Access & source rechecked on every open',
    'hero.artAlt': 'Bloodhound tracing field changes across interconnected services and UI screens',
    'hero.diagramTitle': 'Hop-by-Hop Trace',
    'hero.diagramAria': 'Flow diagram from upstream operation through downstream service and API to frontend screen',
    'diag.origin': 'Upstream Op',
    'diag.service': 'Downstream',
    'diag.api': 'API',
    'diag.screen': 'UI Screen',
    'cv.eyebrow': 'Core Value',
    'cv.heading': 'Stop guessing who breaks when an API field changes',
    'cv.desc': 'Teams change contracts every week, yet discovering downstream blast radius still relies on tribal knowledge and manual code searches. Bloodhound replaces guesswork with source-backed answers.',
    'cv.painBadge': 'Before Bloodhound · Pain Points',
    'cv.painTitle': 'Why API & RFC changes cause surprises in production',
    'cv.pain1Title': 'Blind API field changes across teams',
    'cv.pain1Desc': 'When you switch an SAP order amount from tax-excluded to tax-included—or rename an HTTP JSON field—searching your own repo misses downstream services that forward or re-multiply that value.',
    'cv.pain2Title': 'Missed UI breaks & strict-parser crashes',
    'cv.pain2Desc': 'Even adding an "optional" output field can fail strict deserializers in legacy services, while checkout screens three hops away silently display double-taxed totals.',
    'cv.pain3Title': 'Stale diagrams & false sense of safety',
    'cv.pain3Desc': 'Wiki architecture maps quickly drift from deployed commits, and assuming "no match in search" means "safe" overlooks dynamic key lookups and unindexed services.',
    'cv.solBadge': 'With Bloodhound · Solution',
    'cv.solTitle': 'Hop-by-hop field tracing anchored to real code & versions',
    'cv.sol1Title': 'Follow every field hop-by-hop to the UI',
    'cv.sol1Desc': 'Start from one upstream HTTP endpoint or SAP RFC, trace through field renames, calculations, and pass-throughs, and spot multi-field interactions like amount + currency on checkout screens.',
    'cv.sol2Title': 'Separate Affected, Needs Review, and Excluded',
    'cv.sol2Desc': 'Bloodhound only marks a path Excluded when tolerant-parser evidence proves it is safe. Missing data or dynamic access stays Needs Review—never silently marked safe.',
    'cv.sol3Title': 'Check exact deploy snapshots with re-verified access',
    'cv.sol3Desc': 'Analyze what is running at a specific deploy time or pinned commit SHA, inspect line-level source excerpts, and re-verify reader permissions whenever a report link is reopened.',
    'wb.eyebrow': 'UI / UX Preview',
    'wb.heading': 'Impact Analysis Workbench',
    'wb.desc': 'Explore the built-in synthetic benchmark (<code>fixtures/go-demo</code>). Switch scenarios on the left, click verdict counts or filters, or inspect source-code evidence on any hop.',
    'wb.openDemo': 'Open Full Live Demo',
    'wb.ctxProject': 'Demo Project',
    'wb.ctxPage': 'Impact Analysis',
    'wb.ctxPill': 'Synthetic Demo Data',
    'wb.asideAria': 'Change Case Setup',
    'wb.caseTitle': 'Change Case',
    'wb.caseHint': 'Switch scenarios below',
    'wb.scenariosAria': 'Synthetic demo scenarios',
    'wb.envLabel': 'Environment',
    'wb.envHint': 'Current deployment',
    'wb.opLabel': 'Upstream Operation',
    'wb.changesLabel': 'Field Changes',
    'wb.aiLabel': 'AI Review',
    'wb.aiAria': 'AI Review Pipeline',
    'wb.modeOff': 'Disabled (Deterministic)',
    'wb.modeLlm': 'Direct LLM',
    'wb.modeA2a': 'External Agent · A2A',
    'wb.modeCorgi': 'Corgi Agent',
    'wb.runBtn': 'Re-run Analysis',
    'wb.reportTitle': 'Impact Report',
    'wb.stateDone': 'Analysis Complete',
    'wb.stateRunning': 'Analyzing…',
    'wb.stateDoneAi': 'Analysis Complete (Deterministic + AI Preview)',
    'wb.expandAll': 'Expand All',
    'wb.collapseAll': 'Collapse All',
    'wb.copySummary': 'Copy Summary',
    'wb.statsAria': 'Analysis Summary',
    'wb.pathsTitle': 'Impact Paths',
    'wb.searchPlaceholder': 'Search service, operation, field, or version',
    'wb.searchAria': 'Search impact paths',
    'wb.filtersAria': 'Path Filters',
    'wb.statServices': 'Services',
    'wb.statApis': 'APIs',
    'wb.statScreens': 'UI Screens',
    'wb.filterAll': 'All',
    'wb.filterRisk': 'With Risk',
    'wb.filterMulti': 'Multi-Field',
    'wb.changePrefix': 'Change',
    'wb.hopsUnit': 'hops',
    'wb.viewEvidence': 'View source evidence',
    'wb.emptyPaths': 'No matching paths found.',
    'wb.showingPaths': 'Showing {shown} of {total} sample paths',
    'wb.filterTooltip': 'Filter "{label}" paths',
    'wb.toastApplied': 'Applied synthetic scenario "{title}"',
    'wb.toastRerun': 'Synthetic scenario re-run complete',
    'wb.toastCopied': 'Copied {label}',
    'wb.toastCopyFallback': 'Clipboard unavailable; please select and copy manually',
    'wb.summaryLabel': 'analysis summary',
    'ex.eyebrow': 'Read-Only Call Graph · Dark Canvas',
    'ex.heading': 'Architecture Explorer',
    'ex.desc': 'The call graph points from Caller to Callee (the opposite of field-impact flow), helping engineers locate an entry point, distinguish direct calls from inferred links, and expand internal methods based on read permissions.',
    'ex.trailAria': 'Current operation trail',
    'ex.trailProject': 'Demo Project',
    'ex.toggleInternal': 'Expand Internal Methods (OrderClient::fetch)',
    'ex.svgAria': 'Synthetic call graph for GET /orders/{id}; click any node to inspect details',
    'ex.legendAria': 'Legend',
    'ex.legHttp': 'HTTP Circle',
    'ex.legSap': 'SAP Diamond',
    'ex.legUi': 'UI Rounded Box',
    'ex.legStart': 'Start #FFD23F',
    'ex.legDirect': 'Direct Call',
    'ex.legInferred': 'Inferred Call',
    'ex.notice': 'No line does not guarantee no call. Dynamic calls and unindexed services may be missing.',
    'ex.detailAria': 'Node Details',
    'ex.countsBase': '8 nodes · 7 links',
    'ex.countsExpanded': '9 nodes · 8 links (14 / 14 in live demo)',
    'ex.protoHttp': 'HTTP API',
    'ex.protoSap': 'SAP RFC',
    'ex.protoUi': 'Frontend Screen',
    'ex.protoInternal': 'Internal Method',
    'ex.detailService': 'Service:',
    'ex.detailVersion': 'Version:',
    'ex.detailCallers': 'Callers ({count})',
    'ex.detailCallees': 'Callees ({count})',
    'ex.detailNoCallers': 'No upstream callers',
    'ex.detailNoCallees': 'No downstream callees',
    'ex.detailAnalyze': 'Analyze This Version',
    'cap.eyebrow': 'Design Contract & Verdict Rules',
    'cap.heading': 'How Bloodhound verdicts & safety boundaries work',
    'cap.desc': 'Knowing that one service calls another is not enough to judge field impact. Bloodhound separates deterministic source evidence from optional AI commentary so every path remains verifiable.',
    'cap.legendAria': 'Three Verdict Types',
    'cap.vAffectedTitle': 'Affected',
    'cap.vAffectedDesc': 'Source evidence shows the change affects downstream behavior—including forwarded outputs, derived calculations, UI display, or strict deserializers.',
    'cap.vUnknownTitle': 'Needs Review',
    'cap.vUnknownDesc': 'Missing source proof, dynamic key lookups, or unindexed snapshots stay flagged for human review. Missing data is never treated as zero impact.',
    'cap.vExcludedTitle': 'Excluded',
    'cap.vExcludedDesc': 'After checking parsing, usage, and forwarding, complete source evidence proves this path safely ignores the changed field.',
    'cap.c1Title': 'Cross-Protocol Field Tracing',
    'cap.c1Desc': 'Start from SAP RFC (input, output, changing, tables) or HTTP APIs, follow field renames, calculations, and object forwarding to UI screens, and detect multi-field joint usage.',
    'cap.c2Title': 'Deploy-Time & Version Scope',
    'cap.c2Desc': 'Build analysis scope from an exact deployment timestamp or pinned service commits (Git SHAs). Supports parallel versions and explicitly surfaces version gaps.',
    'cap.c3Title': 'Three AI Review Pipelines',
    'cap.c3Desc': 'Persist the deterministic report first, then optionally run Direct LLM, External Agent (A2A + MCP), or Corgi Agent in the background. AI suggests verification steps without rewriting verdicts.',
    'cap.c4Title': 'Re-Verified on Every Read',
    'cap.c4Desc': 'Production sites authenticate via reverse proxy, restrict saved reports to their author, and recheck reader permissions on every evidence click—with zero external CDN dependencies.',
    'qs.eyebrow': 'Single Go Binary · Embedded Web UI',
    'qs.heading': 'Quick Start with Synthetic Data',
    'qs.desc': 'Requires Go 1.26+. Demo mode runs completely locally with synthetic fixtures—skipping proxy auth and external AI calls—or launch the static <a href="./demo/">Live Demo</a> directly in your browser.',
    'qs.copyBtn': 'Copy Command',
    'qs.copyLabel': 'quick-start command',
    'qs.docsTitle': 'Documentation & Guides',
    'qs.d1Title': 'User Guide',
    'qs.d1Desc': 'Create change cases, filter impact paths, and navigate the call graph',
    'qs.d2Title': 'Deployment Guide',
    'qs.d2Desc': 'Production reverse-proxy auth, PostgreSQL adapters, and service setup',
    'qs.d3Title': 'CI Indexing Examples',
    'qs.d3Desc': 'Generate versioned indexes for Nuxt/Vue and Spring Java services',
    'qs.d4Title': 'Design Specification (DESIGN.md)',
    'qs.d4Desc': 'Semantic colors, WCAG 2.2 AA accessibility, and cross-suite alignment',
    'footer.navAria': 'Footer navigation',
    'footer.demo': 'Live Demo',
    'footer.repo': 'GitHub Repository',
    'footer.spec': 'Product Spec',
    'footer.license': 'License',
    'modal.title': 'Source Evidence',
    'modal.closeAria': 'Close',
    'modal.note': 'Production sites re-verify the reader’s snapshot permission every time source evidence is opened.'
  },

  'zh-TW': {
    'meta.title': 'Bloodhound · API 欄位變更影響分析與架構探索',
    'meta.desc': 'Bloodhound 從 HTTP API 或 SAP RFC 的欄位變更出發，逐跳列出有影響、待確認與已排除的下游路徑，附版本、理由與原始碼證據。',
    'a11y.skip': '跳至主要內容',
    'nav.toggle': '開啟主導覽',
    'nav.brandAria': 'Bloodhound 首頁',
    'nav.primary': '主要導覽',
    'nav.coreValue': '核心價值',
    'nav.preview': '介面預覽',
    'nav.verdicts': '判定與原則',
    'nav.quickstart': '快速試跑',
    'nav.langGroup': '語言切換',
    'nav.demo': '線上展示',
    'hero.badge': 'Go 單程序',
    'hero.kicker': 'API 欄位變更影響分析 · 逐跳證據重驗',
    'hero.title': 'API 欄位還沒上線改動，就先知道哪些服務與畫面會受影響',
    'hero.lead': '當你準備修改 HTTP API 或 SAP RFC 的欄位名稱、型別或計稅規則時，<strong>Bloodhound</strong> 會沿著真實部署版本逐跳追查下游服務與前端畫面，清楚區分<strong>有影響</strong>、<strong>待確認</strong>與<strong>已排除</strong>，並附上原始碼證據與風險提示。',
    'hero.ctaDemo': '開啟 Live Demo',
    'hero.ctaPreview': '體驗介面預覽',
    'hero.ctaQuickstart': '快速試跑',
    'hero.fact1Title': '跨協定追查',
    'hero.fact1Desc': 'HTTP API · SAP RFC · 前端畫面',
    'hero.fact2Title': '版本一致性',
    'hero.fact2Desc': '依部署時間或指定版本核對',
    'hero.fact3Title': '可重驗報告',
    'hero.fact3Desc': '每次讀取重驗權限與來源證據',
    'hero.artAlt': 'Bloodhound 尋血獵犬追蹤系統連線插畫',
    'hero.diagramTitle': '逐跳路徑示意',
    'hero.diagramAria': '從上游操作分流至下游服務與 API，再匯入前端功能的影響追查流向圖',
    'diag.origin': '上游操作',
    'diag.service': '下游服務',
    'diag.api': 'API',
    'diag.screen': '前端功能',
    'cv.eyebrow': '核心價值',
    'cv.heading': '改一個 API 欄位，不再靠人工猜測會不會弄壞下游',
    'cv.desc': '團隊每週都在調整 API 契約，但評估影響範圍卻常仰賴資深成員記憶與跨 repo 搜尋。Bloodhound 用真實原始碼證據取代猜測。',
    'cv.painBadge': '導入前 · 常見痛點',
    'cv.painTitle': '為什麼欄位異動總是在上線後才爆出意外？',
    'cv.pain1Title': '盲改 API 欄位、找不到間接轉傳',
    'cv.pain1Desc': '將 SAP 訂單金額從未稅改為含稅，或修改 HTTP JSON 欄位時，只搜自己專案的程式碼根本找不到三跳之外轉傳或重算的下游服務。',
    'cv.pain2Title': '漏掉前端畫面異常與嚴格解析炸裂',
    'cv.pain2Desc': '就算只是「新增選填欄位」，也可能讓舊服務的嚴格解析器直接拋錯；或是讓結帳畫面悄悄發生重複課稅。',
    'cv.pain3Title': '靜態架構圖過期、把沒查到當成安全',
    'cv.pain3Desc': 'Wiki 上的呼叫圖很快與線上部署版本脫節，而把「搜尋沒結果」誤判為「沒有影響」，往往會漏掉動態鍵值存取與未索引的服務。',
    'cv.solBadge': '使用 Bloodhound · 解決方案',
    'cv.solTitle': '以真實版本與原始碼為依據，逐跳追到前端畫面',
    'cv.sol1Title': '沿欄位逐跳追蹤，直到前端頁面',
    'cv.sol1Desc': '從單一 HTTP API 或 SAP RFC 出發，追過欄位改名、衍生計算與整包轉傳，並自動標示結帳畫面同時用到金額與幣別的多欄位共線。',
    'cv.sol2Title': '嚴格區分有影響、待確認與已排除',
    'cv.sol2Desc': '只有在具備寬鬆解析與未使用證據時才標為已排除；缺少來源或動態存取一律標為待確認，絕不把無資料解讀為無影響。',
    'cv.sol3Title': '依時間點與版本核對，重開連結再驗權限',
    'cv.sol3Desc': '依實際部署時間或指定 Git SHA 建案，點開任一跳即見原始碼行號節錄，且每次重開報告都重驗讀權。',
    'wb.eyebrow': 'UI / UX 介面預覽',
    'wb.heading': '影響分析工作台',
    'wb.desc': '以下使用專案內建合成驗收基準（<code>fixtures/go-demo</code>）。點擊左側套用案例、上方判定數字或路徑來源，即可體驗完整互動流程。',
    'wb.openDemo': '開啟完整 Live Demo',
    'wb.ctxProject': '示範專案',
    'wb.ctxPage': '影響分析',
    'wb.ctxPill': '合成示範資料',
    'wb.asideAria': '變更案設定',
    'wb.caseTitle': '變更案',
    'wb.caseHint': '可切換下方案例',
    'wb.scenariosAria': '試跑合成案例',
    'wb.envLabel': '部署環境',
    'wb.envHint': '目前部署版本',
    'wb.opLabel': '上游操作',
    'wb.changesLabel': '欄位變更',
    'wb.aiLabel': 'AI 判讀',
    'wb.aiAria': 'AI 判讀管道',
    'wb.modeOff': '停用（固定分析）',
    'wb.modeLlm': '直連 LLM',
    'wb.modeA2a': '外部 Agent · A2A',
    'wb.modeCorgi': 'Corgi Agent',
    'wb.runBtn': '重新執行分析',
    'wb.reportTitle': '分析報告',
    'wb.stateDone': '分析完成',
    'wb.stateRunning': '分析中…',
    'wb.stateDoneAi': '分析完成（固定分析＋AI 判讀預覽）',
    'wb.expandAll': '全部展開',
    'wb.collapseAll': '全部收合',
    'wb.copySummary': '複製摘要',
    'wb.statsAria': '分析統計',
    'wb.pathsTitle': '影響路徑',
    'wb.searchPlaceholder': '搜尋服務、操作、欄位或版本',
    'wb.searchAria': '搜尋影響路徑',
    'wb.filtersAria': '路徑篩選',
    'wb.statServices': '服務',
    'wb.statApis': 'API',
    'wb.statScreens': '前端功能',
    'wb.filterAll': '全部',
    'wb.filterRisk': '有風險',
    'wb.filterMulti': '多欄位',
    'wb.changePrefix': '變更',
    'wb.hopsUnit': '跳',
    'wb.viewEvidence': '檢視來源證據',
    'wb.emptyPaths': '沒有符合條件的路徑。',
    'wb.showingPaths': '顯示 {shown} / {total} 條範例路徑',
    'wb.filterTooltip': '篩選「{label}」路徑',
    'wb.toastApplied': '已套用合成案例「{title}」',
    'wb.toastRerun': '已完成合成案例重跑',
    'wb.toastCopied': '已複製{label}',
    'wb.toastCopyFallback': '瀏覽器不支援自動複製，請手動選取文字',
    'wb.summaryLabel': '分析摘要',
    'ex.eyebrow': '唯讀呼叫圖 · 深色視圖',
    'ex.heading': '架構探索',
    'ex.desc': '呼叫圖由呼叫端指向被呼叫端（與欄位影響流向相反），協助工程師定位起點、區分直接呼叫與推論關係，並依權限展開內部方法。',
    'ex.trailAria': '目前操作路徑',
    'ex.trailProject': '示範專案',
    'ex.toggleInternal': '展開內部方法（OrderClient::fetch）',
    'ex.svgAria': 'GET /orders/{id} 的合成呼叫圖，可點擊節點檢視明細',
    'ex.legendAria': '圖例說明',
    'ex.legHttp': 'HTTP 圓形',
    'ex.legSap': 'SAP 菱形',
    'ex.legUi': '前端 圓角方形',
    'ex.legStart': '起點 #FFD23F',
    'ex.legDirect': '直接呼叫',
    'ex.legInferred': '推論呼叫',
    'ex.notice': '沒有線不代表沒有呼叫。動態呼叫與未索引的服務可能缺漏。',
    'ex.detailAria': '節點明細',
    'ex.countsBase': '8 節點 · 7 關係',
    'ex.countsExpanded': '9 節點 · 8 關係（實機完整展開 14 / 14）',
    'ex.protoHttp': 'HTTP API',
    'ex.protoSap': 'SAP RFC',
    'ex.protoUi': '前端功能',
    'ex.protoInternal': '內部方法',
    'ex.detailService': '服務：',
    'ex.detailVersion': '版本：',
    'ex.detailCallers': '呼叫端（Callers · {count}）',
    'ex.detailCallees': '被呼叫端（Callees · {count}）',
    'ex.detailNoCallers': '無上游呼叫端',
    'ex.detailNoCallees': '無下游被呼叫端',
    'ex.detailAnalyze': '帶入此版本建立影響分析',
    'cap.eyebrow': '設計契約與架構原則',
    'cap.heading': '如何閱讀判定與核心設計',
    'cap.desc': '僅知道有呼叫關係不足以判定影響。Bloodhound 將固定分析證據與 AI 判讀嚴格分離，確保每條路徑皆可重驗。',
    'cap.legendAria': '三種判定說明',
    'cap.vAffectedTitle': '有影響',
    'cap.vAffectedDesc': '證據顯示變更會影響下游行為，包含轉傳改變輸出、衍生計算或嚴格解析器拋錯。',
    'cap.vUnknownTitle': '待確認',
    'cap.vUnknownDesc': '缺少來源、動態鍵值存取或未索引快照，保留人工查證。絕不將無資料解讀為無影響。',
    'cap.vExcludedTitle': '已排除',
    'cap.vExcludedDesc': '完整核對解析、使用與傳遞後，具備充分原始碼證據可排除此路徑的影響。',
    'cap.c1Title': '跨協定逐跳追查',
    'cap.c1Desc': '從 SAP RFC（輸入、輸出、雙向、表格）或 HTTP API 出發，追過欄位改名、衍生計算、整包轉傳直到前端畫面，並自動標示多欄位共同用途。',
    'cap.c2Title': '版本與時間點一致',
    'cap.c2Desc': '依實際部署時間或逐服務指定候選版本（Git SHA）建立分析範圍。支援並存版本與版本缺口提示，不跨版本借用證據。',
    'cap.c3Title': '三種 AI 判讀管道',
    'cap.c3Desc': '先保存固定分析，再背景執行直連 LLM、外部 Agent（A2A + MCP）或 Corgi Agent。AI 僅引用本案證據提出驗證建議，絕不改寫原判定。',
    'cap.c4Title': '每次讀取重驗權限',
    'cap.c4Desc': '正式環境由站點反向代理驗證身分，報告限原建案者開啟，點閱來源證據與重開報告皆重驗當下讀權，零外部 CDN 依賴。',
    'qs.eyebrow': '單一 Go 二進位 · 內嵌網頁',
    'qs.heading': '本機試跑合成案例',
    'qs.desc': '需要 Go 1.26 以上。示範模式僅使用合成資料、略過登入並停用對外判讀，或直接開啟瀏覽器體驗靜態 <a href="./demo/">Live Demo</a>。',
    'qs.copyBtn': '複製指令',
    'qs.copyLabel': '試跑指令',
    'qs.docsTitle': '專案文件導覽',
    'qs.d1Title': '使用指南',
    'qs.d1Desc': '學會建案、篩選路徑、閱讀報告與探索呼叫圖',
    'qs.d2Title': '部署設定指南',
    'qs.d2Desc': '正式站點反向代理登入、PostgreSQL 與系統部署',
    'qs.d3Title': '服務索引 CI/CD 範例',
    'qs.d3Desc': '替 Nuxt／Vue 與 Spring Java 服務建立版本化索引',
    'qs.d4Title': '介面設計規範（DESIGN.md）',
    'qs.d4Desc': '色彩語意、無障礙目標（WCAG 2.2 AA）與跨專案設計聯動',
    'footer.navAria': '頁尾連結',
    'footer.demo': '線上展示',
    'footer.repo': 'GitHub 儲存庫',
    'footer.spec': '產品規格',
    'footer.license': '授權條款',
    'modal.title': '來源證據',
    'modal.closeAria': '關閉',
    'modal.note': '正式站點於每次開啟來源時皆會重新驗證使用者對該快照的讀權。'
  }
};

let currentLocale = 'en';
try {
  const saved = localStorage.getItem(LOCALE_KEY);
  if (saved === 'en' || saved === 'zh-TW') currentLocale = saved;
} catch {
  // Ignore storage access errors.
}

function t(key, vars = {}) {
  const dict = I18N[currentLocale] || I18N.en;
  let value = dict[key] ?? I18N.en[key] ?? key;
  for (const [k, v] of Object.entries(vars)) {
    value = value.replaceAll(`{${k}}`, String(v));
  }
  return value;
}

function getScenarios() {
  return SCENARIOS_BY_LOCALE[currentLocale] || SCENARIOS_BY_LOCALE.en;
}

function getVerdicts() {
  return VERDICTS_BY_LOCALE[currentLocale] || VERDICTS_BY_LOCALE.en;
}

function getExploreGraph() {
  return EXPLORE_GRAPH_BY_LOCALE[currentLocale] || EXPLORE_GRAPH_BY_LOCALE.en;
}

let toastTimer;
function showToast(message) {
  const el = $('toast');
  el.textContent = message;
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, 2800);
}

async function copyText(text, label) {
  try {
    await navigator.clipboard.writeText(text);
    showToast(t('wb.toastCopied', { label }));
  } catch {
    showToast(t('wb.toastCopyFallback'));
  }
}

/* Responsive Topbar Navigation (DESIGN.md 960px breakpoint) */
const headerBar = $('header-bar');
const headerCta = $('header-cta');
const navToggle = $('nav-toggle');
const siteNav = $('site-nav');
const narrow = matchMedia('(max-width: 960px)');

function syncNav() {
  const isNarrow = narrow.matches;
  siteNav.hidden = isNarrow;
  navToggle.setAttribute('aria-expanded', 'false');
  if (isNarrow) {
    if (!siteNav.contains(headerCta)) siteNav.append(headerCta);
  } else {
    if (!headerBar.contains(headerCta) || headerCta.parentElement !== headerBar) headerBar.append(headerCta);
  }
}
syncNav();
narrow.addEventListener('change', syncNav);

navToggle.addEventListener('click', () => {
  const expanded = navToggle.getAttribute('aria-expanded') === 'true';
  navToggle.setAttribute('aria-expanded', String(!expanded));
  siteNav.hidden = expanded;
  if (!expanded) siteNav.querySelector('a')?.focus();
});

siteNav.addEventListener('click', event => {
  if (narrow.matches && event.target.closest('a')) {
    siteNav.hidden = true;
    navToggle.setAttribute('aria-expanded', 'false');
  }
});

document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && narrow.matches && !siteNav.hidden) {
    siteNav.hidden = true;
    navToggle.setAttribute('aria-expanded', 'false');
    navToggle.focus();
  }
});

document.addEventListener('click', event => {
  if (narrow.matches && !siteNav.hidden && !navToggle.contains(event.target) && !siteNav.contains(event.target)) {
    siteNav.hidden = true;
    navToggle.setAttribute('aria-expanded', 'false');
  }
});

/* Evidence Dialog */
const evidenceDialog = $('evidence-dialog');
const evidenceBody = $('evidence-body');
$('evidence-close').addEventListener('click', () => evidenceDialog.close());
evidenceDialog.addEventListener('click', event => {
  if (event.target === evidenceDialog) evidenceDialog.close();
});

function openEvidence(hop) {
  $('evidence-title').textContent = `${t('modal.title')} · ${hop.file}`;
  evidenceBody.innerHTML = '';

  const meta = document.createElement('div');
  meta.className = 'evidence-meta';
  meta.innerHTML = `
    <span class="protocol">${hop.service}</span>
    <span class="mono">${hop.op}@${hop.version}</span>
    <span class="field">${hop.field}</span>`;

  const desc = document.createElement('p');
  desc.textContent = hop.use;

  const pre = document.createElement('pre');
  const code = document.createElement('code');
  code.textContent = (hop.context || [hop.excerpt]).join('\n');
  pre.append(code);

  const note = document.createElement('p');
  note.className = 'hint';
  note.textContent = t('modal.note');

  evidenceBody.append(meta, desc, pre, note);
  evidenceDialog.showModal();
}

/* Interactive Workbench */
let currentScenarioKey = 'tax';
let activeFilter = 'all';
let searchQuery = '';
let allExpanded = false;
const pathExpansion = new Map();
let analysisState = 'wb.stateDone';
let analysisTimer;

function iconSvg(name) {
  return `<svg class="icon" aria-hidden="true"><use href="#i-${name}"/></svg>`;
}

function renderScenarioSwitcher() {
  const container = $('scenario-switcher');
  container.innerHTML = '';
  for (const scenario of Object.values(getScenarios())) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'example';
    btn.setAttribute('aria-pressed', String(scenario.id === currentScenarioKey));
    btn.innerHTML = `
      <span class="icon-badge">${iconSvg(scenario.icon)}</span>
      <span><strong>${scenario.title}</strong><span class="hint">${scenario.subtitle}</span></span>`;
    btn.addEventListener('click', () => selectScenario(scenario.id, true));
    container.append(btn);
  }
}

function renderCasePanel(scenario) {
  $('wb-env').textContent = scenario.environment;
  const op = scenario.operation;
  $('wb-op').innerHTML = `
    <div class="fake-op-meta">
      <span class="protocol">${op.protocol}</span>
      <span>${op.service}${op.module ? ` · ${op.module}` : ''}</span>
      <span class="mono">@${op.version}</span>
    </div>
    <strong class="mono">${op.name}</strong>`;

  $('wb-change-count').textContent = String(scenario.changes.length);
  const changesEl = $('wb-changes');
  changesEl.innerHTML = '';
  for (const ch of scenario.changes) {
    const card = document.createElement('div');
    card.className = 'change-card';
    card.innerHTML = `
      <div class="row">
        <span class="change-num">${t('wb.changePrefix')} ${ch.num}</span>
        <span class="hint">${ch.kind} · ${ch.direction}</span>
      </div>
      <div><code class="field">${ch.field}</code><span class="hint mono">${ch.type}</span></div>
      <div class="change-rule"><span>${ch.before}</span><span class="arrow">→</span><strong>${ch.after}</strong></div>`;
    changesEl.append(card);
  }
}

function renderStats(scenario) {
  const s = scenario.stats;
  const statsEl = $('wb-stats');
  statsEl.innerHTML = '';

  const staticItems = [
    [t('wb.statServices'), s.services],
    [t('wb.statApis'), s.apis],
    [t('wb.statScreens'), s.screens]
  ];
  for (const [label, val] of staticItems) {
    const div = document.createElement('div');
    div.innerHTML = `<span>${label}</span><strong>${val}</strong>`;
    statsEl.append(div);
  }

  const verdicts = getVerdicts();
  const verdictItems = [
    ['affected', verdicts.affected.label, s.affected],
    ['unknown', verdicts.unknown.label, s.unknown],
    ['excluded', verdicts.excluded.label, s.excluded]
  ];
  for (const [key, label, val] of verdictItems) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = key;
    btn.title = t('wb.filterTooltip', { label });
    btn.innerHTML = `<span>${iconSvg(verdicts[key].icon)}${label}</span><strong>${val}</strong>`;
    btn.addEventListener('click', () => {
      searchQuery = '';
      $('wb-search').value = '';
      activeFilter = key;
      renderFilters(scenario);
      renderPaths(scenario);
    });
    statsEl.append(btn);
  }
}

function renderFilters(scenario) {
  const paths = scenario.paths;
  const verdicts = getVerdicts();
  const counts = {
    all: paths.length,
    affected: paths.filter(p => p.verdict === 'affected').length,
    unknown: paths.filter(p => p.verdict === 'unknown').length,
    excluded: paths.filter(p => p.verdict === 'excluded').length,
    risk: paths.filter(p => Boolean(p.risk)).length,
    multi: paths.filter(p => Boolean(p.multiField)).length
  };

  const defs = [
    ['all', t('wb.filterAll'), counts.all],
    ['affected', verdicts.affected.label, counts.affected],
    ['unknown', verdicts.unknown.label, counts.unknown],
    ['excluded', verdicts.excluded.label, counts.excluded]
  ];
  if (counts.risk > 0) defs.push(['risk', t('wb.filterRisk'), counts.risk]);
  if (counts.multi > 0) defs.push(['multi', t('wb.filterMulti'), counts.multi]);

  const filtersEl = $('wb-filters');
  filtersEl.innerHTML = '';
  for (const [key, label, count] of defs) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'filter';
    btn.setAttribute('aria-pressed', String(activeFilter === key));
    btn.innerHTML = `${label} <span>${count}</span>`;
    btn.addEventListener('click', () => {
      activeFilter = key;
      renderFilters(scenario);
      renderPaths(scenario);
    });
    filtersEl.append(btn);
  }
}

function matchesSearch(path, q) {
  if (!q) return true;
  const needle = q.toLowerCase();
  const hay = [
    path.endpoint,
    path.reason,
    path.risk || '',
    ...path.route,
    ...path.changeRefs,
    ...path.hops.map(h => `${h.service} ${h.op} ${h.version} ${h.field} ${h.file}`)
  ].join(' ').toLowerCase();
  return hay.includes(needle);
}

function renderPaths(scenario, captureExpansion = true) {
  const listEl = $('wb-paths');
  if (captureExpansion) {
    for (const details of listEl.querySelectorAll('details[data-path-id]')) {
      pathExpansion.set(details.dataset.pathId, details.open);
    }
  }
  const filtered = scenario.paths.filter(p => {
    if (activeFilter === 'risk' && !p.risk) return false;
    if (activeFilter === 'multi' && !p.multiField) return false;
    if (['affected', 'unknown', 'excluded'].includes(activeFilter) && p.verdict !== activeFilter) return false;
    return matchesSearch(p, searchQuery);
  });

  $('wb-path-count').textContent = t('wb.showingPaths', { shown: filtered.length, total: scenario.paths.length });
  listEl.innerHTML = '';

  if (!filtered.length) {
    const empty = document.createElement('div');
    empty.className = 'empty panel';
    empty.innerHTML = `<p>${t('wb.emptyPaths')}</p>`;
    listEl.append(empty);
    return;
  }

  const verdicts = getVerdicts();
  for (const item of filtered) {
    const details = document.createElement('details');
    details.className = 'path panel';
    details.dataset.pathId = item.id;
    details.open = pathExpansion.get(item.id) ?? (allExpanded || Boolean(item.defaultOpen));

    const v = verdicts[item.verdict];
    const routeHtml = item.route
      .map((step, idx) => `${idx ? '<span class="arrow">→</span>' : ''}<span>${step}</span>`)
      .join('');
    const refsHtml = item.changeRefs.map(r => `<span class="change-ref">${r}</span>`).join('');
    const riskHtml = item.risk
      ? `<div class="risk">${iconSvg('warn')}<span>${item.risk}</span></div>`
      : '';

    const summary = document.createElement('summary');
    summary.innerHTML = `
      <div class="path-top">
        <span class="status ${item.verdict}">${iconSvg(v.icon)}${v.label}</span>
        <span class="route">${routeHtml}</span>
        <span class="hint">${item.hopsCount} ${t('wb.hopsUnit')}</span>
      </div>
      <div class="change-refs">
        ${refsHtml}
        <span class="endpoint">${item.endpoint}</span>
      </div>
      ${riskHtml}
      <p class="reason">${item.reason}</p>`;

    const ol = document.createElement('ol');
    ol.className = 'hops';
    item.hops.forEach((hop, idx) => {
      const li = document.createElement('li');
      li.className = 'hop';

      const num = document.createElement('span');
      num.className = 'hop-number';
      num.textContent = String(idx + 1);

      const content = document.createElement('div');
      content.className = 'hop-content';
      content.innerHTML = `
        <div class="hop-heading">
          <strong>${hop.service}</strong>
          <code>${hop.op}@${hop.version}</code>
        </div>
        <p><span class="field">${hop.field}</span>${hop.use}</p>`;

      const srcBtn = document.createElement('button');
      srcBtn.type = 'button';
      srcBtn.className = 'source-link';
      srcBtn.textContent = `${t('wb.viewEvidence')}: ${hop.file} — ${hop.excerpt}`;
      srcBtn.addEventListener('click', () => openEvidence(hop));

      content.append(srcBtn);
      li.append(num, content);
      ol.append(li);
    });

    details.append(summary, ol);
    listEl.append(details);
  }
}

function renderWorkbench(scenario, captureExpansion = true) {
  $('wb-expand-all').textContent = allExpanded ? t('wb.collapseAll') : t('wb.expandAll');
  $('wb-state').textContent = t(analysisState);
  renderScenarioSwitcher();
  renderCasePanel(scenario);
  renderStats(scenario);
  renderFilters(scenario);
  renderPaths(scenario, captureExpansion);
}

function selectScenario(key, announce = false) {
  currentScenarioKey = key;
  activeFilter = 'all';
  searchQuery = '';
  allExpanded = false;
  pathExpansion.clear();
  clearTimeout(analysisTimer);
  analysisState = 'wb.stateDone';
  $('wb-search').value = '';

  const scenario = getScenarios()[key];
  renderWorkbench(scenario, false);

  if (announce) {
    showToast(t('wb.toastApplied', { title: scenario.title }));
  }
}

$('wb-search').addEventListener('input', event => {
  searchQuery = event.target.value.trim();
  renderPaths(getScenarios()[currentScenarioKey]);
});

$('wb-expand-all').addEventListener('click', () => {
  allExpanded = !allExpanded;
  $('wb-expand-all').textContent = allExpanded ? t('wb.collapseAll') : t('wb.expandAll');
  const scenario = getScenarios()[currentScenarioKey];
  for (const path of scenario.paths) pathExpansion.set(path.id, allExpanded);
  renderPaths(scenario, false);
});

$('wb-copy-summary').addEventListener('click', () => {
  copyText(getScenarios()[currentScenarioKey].summaryText, t('wb.summaryLabel'));
});

$('wb-run').addEventListener('click', () => {
  const mode = $('wb-mode').value;
  clearTimeout(analysisTimer);
  analysisState = 'wb.stateRunning';
  $('wb-state').textContent = t(analysisState);
  analysisTimer = setTimeout(() => {
    analysisState = mode === 'off' ? 'wb.stateDone' : 'wb.stateDoneAi';
    $('wb-state').textContent = t(analysisState);
    showToast(t('wb.toastRerun'));
  }, 240);
});

/* Interactive Dark-Mode Architecture Explorer */
let showInternal = false;
let selectedNodeId = 'orders';

function protocolLabel(protocol) {
  if (protocol === 'sap') return t('ex.protoSap');
  if (protocol === 'ui') return t('ex.protoUi');
  if (protocol === 'internal') return t('ex.protoInternal');
  return t('ex.protoHttp');
}

function renderExploreGraph() {
  const graph = getExploreGraph();
  const svg = $('ex-svg');
  const visibleNodes = graph.nodes.filter(n => showInternal || !n.internal);
  const nodeMap = new Map(visibleNodes.map(n => [n.id, n]));
  const visibleEdges = graph.edges.filter(e => {
    if (e.internalOnly && !showInternal) return false;
    if (e.hideWhenInternal && showInternal) return false;
    return nodeMap.has(e.from) && nodeMap.has(e.to);
  });

  $('ex-counts').textContent = showInternal ? t('ex.countsExpanded') : t('ex.countsBase');

  const ns = 'http://www.w3.org/2000/svg';
  svg.innerHTML = `
    <defs>
      <marker id="arrow-direct" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
        <path d="M0 1 L10 5 L0 9 z" fill="#6980ad"/>
      </marker>
      <marker id="arrow-inferred" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
        <path d="M0 1 L10 5 L0 9 z" fill="#f0b565"/>
      </marker>
    </defs>`;

  for (const edge of visibleEdges) {
    const from = nodeMap.get(edge.from);
    const to = nodeMap.get(edge.to);
    const dx = to.x - from.x;
    const dy = to.y - from.y;
    const dist = Math.hypot(dx, dy) || 1;
    const padStart = 24;
    const padEnd = 28;
    const x1 = from.x + (dx / dist) * padStart;
    const y1 = from.y + (dy / dist) * padStart;
    const x2 = to.x - (dx / dist) * padEnd;
    const y2 = to.y - (dy / dist) * padEnd;

    const line = document.createElementNS(ns, 'line');
    line.setAttribute('x1', x1.toFixed(1));
    line.setAttribute('y1', y1.toFixed(1));
    line.setAttribute('x2', x2.toFixed(1));
    line.setAttribute('y2', y2.toFixed(1));
    line.setAttribute('class', `ex-edge ${edge.kind}`);
    line.setAttribute('marker-end', `url(#arrow-${edge.kind})`);
    svg.append(line);
  }

  for (const node of visibleNodes) {
    const g = document.createElementNS(ns, 'g');
    g.setAttribute('transform', `translate(${node.x} ${node.y})`);
    g.setAttribute('class', `ex-node${node.id === selectedNodeId ? ' selected' : ''}`);
    g.setAttribute('tabindex', '0');
    g.setAttribute('role', 'button');
    g.setAttribute('aria-label', `${node.service} ${node.label} ${protocolLabel(node.protocol)}`);

    const halo = document.createElementNS(ns, 'circle');
    halo.setAttribute('r', '26');
    halo.setAttribute('class', 'ex-halo');
    g.append(halo);

    if (node.protocol === 'sap') {
      const poly = document.createElementNS(ns, 'polygon');
      poly.setAttribute('points', '0,-20 20,0 0,20 -20,0');
      poly.setAttribute('fill', node.color);
      poly.setAttribute('stroke', '#060b17');
      poly.setAttribute('stroke-width', '2');
      g.append(poly);
    } else if (node.protocol === 'ui') {
      const rect = document.createElementNS(ns, 'rect');
      rect.setAttribute('x', '-17');
      rect.setAttribute('y', '-17');
      rect.setAttribute('width', '34');
      rect.setAttribute('height', '34');
      rect.setAttribute('rx', '7');
      rect.setAttribute('fill', node.color);
      rect.setAttribute('stroke', '#060b17');
      rect.setAttribute('stroke-width', '2');
      g.append(rect);
    } else {
      const circle = document.createElementNS(ns, 'circle');
      circle.setAttribute('r', node.focus ? '20' : node.internal ? '14' : '17');
      circle.setAttribute('fill', node.color);
      circle.setAttribute('stroke', '#060b17');
      circle.setAttribute('stroke-width', '2');
      g.append(circle);
    }

    const label = document.createElementNS(ns, 'text');
    label.setAttribute('y', '35');
    label.textContent = node.label;

    const sub = document.createElementNS(ns, 'text');
    sub.setAttribute('y', '48');
    sub.setAttribute('class', 'ex-sub');
    sub.textContent = `${node.service}@${node.version}`;

    g.append(label, sub);

    const activate = () => {
      selectedNodeId = node.id;
      renderExploreGraph();
      renderExploreDetail(node);
    };
    g.addEventListener('click', activate);
    g.addEventListener('keydown', event => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        activate();
      }
    });

    svg.append(g);
  }
}

function renderExploreDetail(node) {
  const detail = $('ex-detail');
  detail.innerHTML = `
    <span class="ex-badge">${protocolLabel(node.protocol)}</span>
    <h3 class="mono">${node.label}</h3>
    <div class="ex-meta">
      <span>${t('ex.detailService')} <strong>${node.service}</strong></span>
      <span>${t('ex.detailVersion')} <code class="mono">${node.version}</code></span>
    </div>
    <p class="ex-note">${node.note}</p>
    <div>
      <div class="ex-list-title">${t('ex.detailCallers', { count: node.callers.length })}</div>
      <ul class="ex-list">${node.callers.length ? node.callers.map(c => `<li>· ${c}</li>`).join('') : `<li class="hint">${t('ex.detailNoCallers')}</li>`}</ul>
    </div>
    <div>
      <div class="ex-list-title">${t('ex.detailCallees', { count: node.callees.length })}</div>
      <ul class="ex-list">${node.callees.length ? node.callees.map(c => `<li>· ${c}</li>`).join('') : `<li class="hint">${t('ex.detailNoCallees')}</li>`}</ul>
    </div>`;

  if (node.canAnalyze) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'primary';
    btn.textContent = t('ex.detailAnalyze');
    btn.addEventListener('click', () => {
      selectScenario(node.canAnalyze, true);
      $('workbench').scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
    });
    detail.append(btn);
  }
}

$('ex-toggle-internal').addEventListener('click', event => {
  showInternal = !showInternal;
  event.currentTarget.setAttribute('aria-pressed', String(showInternal));
  const graph = getExploreGraph();
  if (!showInternal && selectedNodeId === 'order-client') {
    selectedNodeId = graph.focusId;
  }
  const active = graph.nodes.find(n => n.id === selectedNodeId) || graph.nodes[0];
  renderExploreGraph();
  renderExploreDetail(active);
});

/* Quick Start Copy */
$('copy-quickstart').addEventListener('click', () => {
  copyText($('qs-code').textContent.trim(), t('qs.copyLabel'));
});

/* Bilingual Locale Switcher */
const RICH_KEYS = new Set(['hero.lead', 'wb.desc', 'qs.desc']);

function applyLocale(locale, persist = true) {
  const nextLocale = locale === 'zh-TW' ? 'zh-TW' : 'en';
  if (persist && nextLocale === currentLocale) return;
  currentLocale = nextLocale;
  if (persist) {
    try {
      localStorage.setItem(LOCALE_KEY, currentLocale);
    } catch {
      // Ignore storage errors.
    }
  }

  document.documentElement.lang = currentLocale === 'zh-TW' ? 'zh-Hant-TW' : 'en';
  document.title = t('meta.title');
  const metaDesc = document.querySelector('meta[name="description"]');
  if (metaDesc) metaDesc.setAttribute('content', t('meta.desc'));

  for (const btn of document.querySelectorAll('.locale-btn[data-locale]')) {
    const active = btn.dataset.locale === currentLocale;
    btn.classList.toggle('active', active);
    btn.setAttribute('aria-pressed', String(active));
  }

  for (const el of document.querySelectorAll('[data-i18n]')) {
    const key = el.dataset.i18n;
    const translated = t(key);
    if (RICH_KEYS.has(key)) el.innerHTML = translated;
    else el.textContent = translated;
  }
  for (const el of document.querySelectorAll('[data-i18n-placeholder]')) {
    el.setAttribute('placeholder', t(el.dataset.i18nPlaceholder));
  }
  for (const el of document.querySelectorAll('[data-i18n-aria]')) {
    el.setAttribute('aria-label', t(el.dataset.i18nAria));
  }
  for (const el of document.querySelectorAll('[data-i18n-alt]')) {
    el.setAttribute('alt', t(el.dataset.i18nAlt));
  }

  $('diag-node-origin').textContent = t('diag.origin');
  $('diag-node-service').textContent = t('diag.service');
  $('diag-node-api').textContent = t('diag.api');
  $('diag-node-screen').textContent = t('diag.screen');

  const scenario = getScenarios()[currentScenarioKey] || Object.values(getScenarios())[0];
  renderWorkbench(scenario);

  const graph = getExploreGraph();
  const activeNode = graph.nodes.find(n => n.id === selectedNodeId) || graph.nodes.find(n => n.id === graph.focusId);
  renderExploreGraph();
  renderExploreDetail(activeNode);
}

for (const btn of document.querySelectorAll('.locale-btn[data-locale]')) {
  btn.addEventListener('click', () => applyLocale(btn.dataset.locale, true));
}

/* Initial Render */
applyLocale(currentLocale, false);
